"""
face_engine.py - Face recognition multi-sudut untuk Gerbang Security IoT (V2).

Isi modul:
  * FaceAnalyzer      : deteksi wajah + pose kepala (yaw/pitch) dengan MediaPipe Face Mesh.
  * align_crop        : crop wajah 160x160 yang sudah diluruskan (alignment mata).
  * FaceEmbedder      : model Facenet512 (DeepFace) dimuat SEKALI, dipakai ulang.
  * FaceDatabase      : banyak embedding per anggota (tidak dirata-rata), file models/embeddings_v2.pkl.
  * IdentityVerifier  : verifikasi stabil (voting beberapa hasil + TTL).
  * EnrollmentSession : logika pendaftaran depan/kiri/kanan/atas/bawah.
  * archive_member / rebuild_database : administrasi dataset TANPA menghapus data (selalu backup).

Struktur dataset:
  dataset/wajah/<id_anggota>/<front|left|right|up|down>/*.jpg   (crop 160x160)
  dataset/wajah/<id_anggota>/meta.json
  dataset/_trash/<id>_<waktu>/   <- hasil "hapus anggota" (dipindahkan, bukan dihapus)
  dataset/_legacy/<nama>/        <- folder lama setelah dimigrasi
"""
import os

os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "2")
os.environ.setdefault("TF_ENABLE_ONEDNN_OPTS", "0")

import json
import math
import pickle
import re
import shutil
import threading
import time
from collections import deque
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import cv2
import numpy as np

import config as _cfg


def cfgv(name, default):
    """Baca parameter config.py dengan nilai bawaan (config lama tetap kompatibel)."""
    return getattr(_cfg, name, default)


BASE = Path(__file__).resolve().parent
DATASET = BASE / "dataset" / "wajah"
TRASH_DIR = BASE / "dataset" / "_trash"
LEGACY_DIR = BASE / "dataset" / "_legacy"
MODEL_DIR = BASE / "models"
EMBEDDINGS_FILE_LEGACY = MODEL_DIR / "embeddings.pkl"   # format lama, TIDAK disentuh
EMBEDDINGS_FILE = MODEL_DIR / "embeddings_v2.pkl"       # format baru (multi-embedding)
MODEL_NAME = "Facenet512"
CROP_SIZE = 160
IMAGE_EXT = {".jpg", ".jpeg", ".png"}

POSES = ("front", "left", "right", "up", "down")
POSE_INSTRUCTION = {
    "front": "Hadap LURUS ke kamera",
    "left": "Tengok ke KIRI (arah kiri Anda)",
    "right": "Tengok ke KANAN (arah kanan Anda)",
    "up": "Angkat dagu / lihat ke ATAS",
    "down": "Tundukkan kepala / lihat ke BAWAH",
}


def safe_id(text):
    """Nama folder aman dari ID anggota. Mengembalikan "" jika tidak valid."""
    return re.sub(r"[^A-Za-z0-9_-]+", "_", str(text)).strip("_")


# =====================================================================
# Pose kepala + deteksi wajah (MediaPipe Face Mesh)
# =====================================================================
# Titik landmark Face Mesh untuk solvePnP: ujung hidung, dagu, sudut luar mata,
# sudut mulut. 33/61 berada di sisi KIRI gambar kamera (mata/mulut kanan subjek).
_PNP_IDX = [1, 152, 33, 263, 61, 291]
# Model 3D wajah generik (sumbu kamera: x kanan, y bawah, z menjauhi kamera).
_PNP_MODEL = np.array([
    [0.0, 0.0, 0.0],          # ujung hidung
    [0.0, 330.0, 65.0],       # dagu
    [-225.0, -170.0, 135.0],  # sudut luar mata (sisi kiri gambar)
    [225.0, -170.0, 135.0],   # sudut luar mata (sisi kanan gambar)
    [-150.0, 150.0, 125.0],   # sudut mulut (sisi kiri gambar)
    [150.0, 150.0, 125.0],    # sudut mulut (sisi kanan gambar)
], dtype=np.float64)


def estimate_pose(points_px, frame_w, frame_h):
    """
    Perkirakan (yaw, pitch, roll) dalam derajat dari landmark Face Mesh (koordinat piksel frame penuh).
    Konvensi hasil (sudut pandang PENGGUNA, frame belum dimirror):
      yaw   > 0 : kepala menoleh ke KIRI pengguna  (hidung bergeser ke kanan gambar kamera)
      pitch > 0 : kepala mendongak ke ATAS
    Mengembalikan None jika perhitungan gagal.
    """
    img_pts = np.ascontiguousarray(points_px[_PNP_IDX], dtype=np.float64)
    f = float(frame_w)
    cam = np.array([[f, 0, frame_w / 2.0], [0, f, frame_h / 2.0], [0, 0, 1]], dtype=np.float64)
    try:
        ok, rvec, tvec = cv2.solvePnP(_PNP_MODEL, img_pts, cam, None, flags=cv2.SOLVEPNP_ITERATIVE)
    except cv2.error:
        return None
    if not ok or tvec[2, 0] <= 0:
        return None
    rot, _ = cv2.Rodrigues(rvec)
    yaw_r = math.degrees(math.asin(max(-1.0, min(1.0, -rot[2, 0]))))
    pitch_r = math.degrees(math.atan2(rot[2, 1], rot[2, 2]))
    roll = math.degrees(math.atan2(rot[1, 0], rot[0, 0]))
    yaw, pitch = -yaw_r, -pitch_r          # ke sudut pandang pengguna (lihat docstring)
    if cfgv("FLIP_YAW", False):
        yaw = -yaw
    if cfgv("FLIP_PITCH", False):
        pitch = -pitch
    if abs(yaw) > 89 or abs(pitch) > 89:
        return None
    return yaw, pitch, roll


@dataclass
class FaceObservation:
    points: np.ndarray            # (468, 2) piksel frame penuh
    bbox: tuple                   # (x1, y1, x2, y2) piksel frame penuh
    face_px: float                # lebar wajah (piksel)
    yaw: float = 0.0
    pitch: float = 0.0
    roll: float = 0.0
    pose_ok: bool = False


class FaceAnalyzer:
    """Pembungkus MediaPipe Face Mesh. Buat dan pakai di SATU thread saja."""

    def __init__(self, detect_width=None):
        import mediapipe as mp
        self.detect_width = int(detect_width or cfgv("FACE_DETECT_WIDTH", 320))
        self._mesh = mp.solutions.face_mesh.FaceMesh(
            static_image_mode=False, max_num_faces=2, refine_landmarks=False,
            min_detection_confidence=0.5, min_tracking_confidence=0.5,
        )

    def analyze(self, frame_bgr):
        """Mengembalikan daftar FaceObservation (terbesar lebih dulu). Kosong jika tidak ada wajah."""
        h, w = frame_bgr.shape[:2]
        if w > self.detect_width:
            scale = self.detect_width / float(w)
            small = cv2.resize(frame_bgr, (self.detect_width, max(1, int(round(h * scale)))),
                               interpolation=cv2.INTER_AREA)
        else:
            small = frame_bgr
        rgb = cv2.cvtColor(small, cv2.COLOR_BGR2RGB)
        rgb.flags.writeable = False
        result = self._mesh.process(rgb)
        if not result.multi_face_landmarks:
            return []
        faces = []
        for face_lm in result.multi_face_landmarks:
            pts = np.array([(p.x, p.y) for p in face_lm.landmark], dtype=np.float32)
            pts[:, 0] *= w
            pts[:, 1] *= h
            x1, y1 = pts.min(axis=0)
            x2, y2 = pts.max(axis=0)
            obs = FaceObservation(points=pts, bbox=(int(x1), int(y1), int(x2), int(y2)),
                                  face_px=float(x2 - x1))
            pose = estimate_pose(pts, w, h)
            if pose is not None:
                obs.yaw, obs.pitch, obs.roll = pose
                obs.pose_ok = True
            faces.append(obs)
        faces.sort(key=lambda o: (o.bbox[2] - o.bbox[0]) * (o.bbox[3] - o.bbox[1]), reverse=True)
        return faces

    def close(self):
        try:
            self._mesh.close()
        except Exception:
            pass


def align_crop(frame_bgr, points_px, size=CROP_SIZE, expand=0.10):
    """
    Crop wajah persegi, mata diluruskan (rotasi), diubah ke size x size.
    Satu kali warpAffine langsung ke ukuran keluaran (cepat).
    """
    pts = np.asarray(points_px, dtype=np.float32)
    left_eye = pts[[33, 133]].mean(axis=0)      # sisi kiri gambar
    right_eye = pts[[263, 362]].mean(axis=0)    # sisi kanan gambar
    dx, dy = (right_eye - left_eye)
    angle = math.degrees(math.atan2(dy, dx))
    center = (float((left_eye[0] + right_eye[0]) / 2), float((left_eye[1] + right_eye[1]) / 2))
    rot = cv2.getRotationMatrix2D(center, angle, 1.0)            # 2x3
    rpts = pts @ rot[:, :2].T + rot[:, 2]
    x1, y1 = rpts.min(axis=0)
    x2, y2 = rpts.max(axis=0)
    cx, cy = (x1 + x2) / 2.0, (y1 + y2) / 2.0
    side = max(x2 - x1, y2 - y1) * (1.0 + expand)
    scale = size / max(side, 1.0)
    rot3 = np.vstack([rot, [0, 0, 1]])
    trans = np.array([[scale, 0, -scale * (cx - side / 2.0)],
                      [0, scale, -scale * (cy - side / 2.0)],
                      [0, 0, 1]], dtype=np.float64)
    matrix = (trans @ rot3)[:2]
    return cv2.warpAffine(frame_bgr, matrix, (size, size), flags=cv2.INTER_LINEAR,
                          borderMode=cv2.BORDER_REPLICATE)


def crop_quality(crop_bgr):
    """(ketajaman, kecerahan) crop wajah."""
    gray = cv2.cvtColor(crop_bgr, cv2.COLOR_BGR2GRAY)
    return float(cv2.Laplacian(gray, cv2.CV_64F).var()), float(gray.mean())


# =====================================================================
# Embedding (DeepFace Facenet512, dimuat sekali)
# =====================================================================
class FaceEmbedder:
    def __init__(self):
        self.ready = False
        self._lock = threading.Lock()
        self._deepface = None

    def load(self):
        """Muat model sekali + pemanasan. Panggil di thread worker, bukan di loop kamera."""
        try:
            import tensorflow as tf
            n = int(cfgv("TF_THREADS", 2))
            tf.config.threading.set_intra_op_parallelism_threads(n)
            tf.config.threading.set_inter_op_parallelism_threads(1)
        except Exception as exc:     # sudah terinisialisasi / versi lain: abaikan
            print(f"[face] Pengaturan thread TensorFlow dilewati: {exc}")
        from deepface import DeepFace
        self._deepface = DeepFace
        DeepFace.build_model(MODEL_NAME)
        self.embed(np.full((CROP_SIZE, CROP_SIZE, 3), 127, dtype=np.uint8))   # pemanasan
        self.ready = True

    def embed(self, crop_bgr):
        """
        Embedding ter-normalisasi L2 (512 dimensi) dari crop wajah BGR.
        Catatan: pada mode detector_backend="skip", DeepFace membalik channel sekali lagi,
        sehingga crop dikirim dalam urutan RGB agar model menerima urutan yang sama dengan
        jalur deteksi normal (sudah diverifikasi dengan membandingkan kedua jalur).
        """
        rgb = cv2.cvtColor(crop_bgr, cv2.COLOR_BGR2RGB)
        with self._lock:
            result = self._deepface.represent(
                img_path=rgb, model_name=MODEL_NAME, detector_backend="skip",
                enforce_detection=False, align=False,
            )
        vec = np.asarray(result[0]["embedding"], dtype=np.float32)
        norm = float(np.linalg.norm(vec))
        return vec / norm if norm > 0 else vec


# =====================================================================
# Database multi-embedding
# =====================================================================
@dataclass
class MatchResult:
    member_id: Optional[str] = None
    nama: Optional[str] = None
    distance: Optional[float] = None
    second: Optional[float] = None
    accepted: bool = False
    reason: str = ""


class FaceDatabase:
    """Semua embedding tiap anggota disimpan (tidak dirata-rata)."""

    def __init__(self, path=EMBEDDINGS_FILE):
        self.path = Path(path)
        self._lock = threading.RLock()
        self.members = {}   # id -> {"nama": str, "embeddings": (N,512) float32, "poses": [str]}

    def load(self):
        with self._lock:
            self.members = {}
            if not self.path.exists():
                return self
            try:
                with open(self.path, "rb") as f:
                    data = pickle.load(f)
                for mid, m in data.get("members", {}).items():
                    emb = np.asarray(m["embeddings"], dtype=np.float32).reshape(-1, 512)
                    self.members[mid] = {"nama": m.get("nama", mid), "embeddings": emb,
                                         "poses": list(m.get("poses", []))}
            except Exception as exc:
                print(f"[db] Gagal membaca {self.path.name}: {exc}. Jalankan: python migrate_dataset.py --rebuild")
                self.members = {}
            return self

    def save(self):
        with self._lock:
            MODEL_DIR.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            payload = {"version": 2, "model": MODEL_NAME, "members": self.members}
            with open(tmp, "wb") as f:
                pickle.dump(payload, f)
            os.replace(tmp, self.path)

    def has(self, member_id):
        with self._lock:
            return member_id in self.members

    def count(self):
        with self._lock:
            return len(self.members)

    def add_member(self, member_id, nama, embeddings, poses):
        with self._lock:
            self.members[member_id] = {"nama": nama,
                                       "embeddings": np.asarray(embeddings, dtype=np.float32).reshape(-1, 512),
                                       "poses": list(poses)}
            self.save()

    def remove_member(self, member_id):
        with self._lock:
            existed = self.members.pop(member_id, None) is not None
            if existed:
                self.save()
            return existed

    def list_members(self):
        with self._lock:
            out = []
            for mid, m in sorted(self.members.items()):
                counts = {}
                for p in m["poses"]:
                    counts[p] = counts.get(p, 0) + 1
                out.append({"id_anggota": mid, "nama": m["nama"],
                            "samples": int(len(m["poses"])), "poses": counts})
            return out

    def identify(self, emb, threshold=None, margin=None, topk=None):
        """
        Bandingkan ke SEMUA embedding semua anggota (jarak cosine).
        Skor anggota = rata-rata k jarak terkecil. Diterima jika skor terbaik <= threshold
        DAN lebih unggul dari anggota kedua sedikitnya `margin` (jika ada >1 anggota).
        """
        threshold = cfgv("FACE_DISTANCE_THRESHOLD", 0.30) if threshold is None else threshold
        margin = cfgv("FACE_MATCH_MARGIN", 0.04) if margin is None else margin
        topk = int(cfgv("FACE_MATCH_TOPK", 3) if topk is None else topk)
        with self._lock:
            if not self.members:
                return MatchResult(reason="database_kosong")
            scores = []
            for mid, m in self.members.items():
                dist = 1.0 - m["embeddings"] @ emb
                k = max(1, min(topk, len(dist)))
                scores.append((float(np.sort(dist)[:k].mean()), mid))
            scores.sort()
            best, best_id = scores[0]
            second = scores[1][0] if len(scores) > 1 else None
            nama = self.members[best_id]["nama"]
        if best > threshold:
            return MatchResult(best_id, nama, best, second, False, "melewati_threshold")
        if second is not None and (second - best) < margin:
            return MatchResult(best_id, nama, best, second, False, "margin_kurang")
        return MatchResult(best_id, nama, best, second, True, "ok")


# =====================================================================
# Verifikator identitas (stabil)
# =====================================================================
class IdentityVerifier:
    """
    Status: NO_FACE, VERIFYING, VERIFIED, UNKNOWN.
    VERIFIED  : >= `required` dari `window` hasil terakhir cocok dengan anggota yang sama.
                Bertahan selama ada konfirmasi dalam `ttl` detik (menoleh sesaat tidak menggugurkan).
    UNKNOWN   : `unknown_required` penolakan beruntun pada wajah yang terlihat jelas.
    Wajah tidak ada / pose tidak layak dihitung NETRAL (bukan "tidak dikenal").
    """

    def __init__(self, window=None, required=None, ttl=None, unknown_required=None):
        self.window = int(cfgv("VERIFY_WINDOW", 5) if window is None else window)
        self.required = int(cfgv("VERIFY_REQUIRED", 3) if required is None else required)
        self.ttl = float(cfgv("VERIFY_TTL", 3.0) if ttl is None else ttl)
        self.unknown_required = int(cfgv("UNKNOWN_CONFIRM_COUNT", 3) if unknown_required is None else unknown_required)
        self._lock = threading.RLock()
        self.reset()

    def reset(self):
        with self._lock:
            self.results = deque(maxlen=self.window)
            self.unknown_streak = 0
            self.verified_id = None
            self.verified_name = None
            self.last_confirm = 0.0
            self.state = "NO_FACE"

    def _expire(self, now):
        if self.verified_id is not None and (now - self.last_confirm) > self.ttl:
            self.verified_id = None
            self.verified_name = None
            self.state = "VERIFYING" if self.results else "NO_FACE"

    def _refresh_state(self):
        if self.verified_id is not None:
            self.state = "VERIFIED"
        elif self.unknown_streak >= self.unknown_required:
            self.state = "UNKNOWN"
        else:
            self.state = "VERIFYING"

    def on_no_face(self, now):
        with self._lock:
            self.results.clear()
            self.unknown_streak = 0
            self._expire(now)
            self.state = "VERIFIED" if self.verified_id is not None else "NO_FACE"

    def on_unusable(self, now):
        with self._lock:
            self._expire(now)
            self._refresh_state()

    def on_match(self, match, now):
        with self._lock:
            if match.accepted:
                self.unknown_streak = 0
                self.results.append(match.member_id)
                if self.verified_id == match.member_id:
                    self.last_confirm = now
                elif list(self.results).count(match.member_id) >= self.required:
                    self.verified_id = match.member_id
                    self.verified_name = match.nama
                    self.last_confirm = now
            else:
                self.results.append(None)
                self.unknown_streak += 1
                if self.unknown_streak >= self.unknown_required:
                    self.verified_id = None
                    self.verified_name = None
            self._expire(now)
            self._refresh_state()

    def is_verified(self, now):
        with self._lock:
            self._expire(now)
            return self.verified_id is not None

    def current(self, now):
        """(terverifikasi?, id, nama)"""
        with self._lock:
            self._expire(now)
            return self.verified_id is not None, self.verified_id, self.verified_name


# =====================================================================
# Sesi pendaftaran multi-sudut
# =====================================================================
class EnrollmentSession:
    def __init__(self, member_id, nama, poses=None, per_pose=None, now=0.0):
        poses = list(poses or cfgv("ENROLL_POSES", list(POSES)))
        poses = [p for p in poses if p in POSES]
        if "front" in poses:                 # pose depan wajib pertama (jadi patokan sudut)
            poses.remove("front")
        self.poses = ["front"] + poses
        self.member_id = member_id
        self.nama = nama
        self.per_pose = int(per_pose or cfgv("ENROLL_SAMPLES_PER_POSE", 5))
        self.counts = {p: 0 for p in self.poses}
        self.skipped = []
        self.idx = 0
        self.baseline = (0.0, 0.0)           # (yaw, pitch) saat menghadap depan
        self._front_angles = []
        self.pose_started = now
        self.last_save = 0.0

    @property
    def current(self):
        return self.poses[self.idx] if self.idx < len(self.poses) else None

    @property
    def done(self):
        return self.idx >= len(self.poses)

    @property
    def total(self):
        return self.per_pose * len(self.poses)

    @property
    def collected(self):
        return sum(self.counts.values())

    def evaluate(self, yaw, pitch):
        """(boleh_simpan, petunjuk) untuk pose saat ini."""
        pose = self.current
        y0, p0 = self.baseline
        dy, dp = yaw - y0, pitch - p0
        off = float(cfgv("ENROLL_OFFAXIS_MAX", 18.0))
        ymin, ymax = float(cfgv("ENROLL_YAW_MIN", 20.0)), float(cfgv("ENROLL_YAW_MAX", 65.0))
        pmin, pmax = float(cfgv("ENROLL_PITCH_MIN", 12.0)), float(cfgv("ENROLL_PITCH_MAX", 45.0))
        if pose == "front":
            ok = abs(yaw) <= float(cfgv("ENROLL_FRONT_YAW_MAX", 12.0)) and \
                 abs(pitch) <= float(cfgv("ENROLL_FRONT_PITCH_MAX", 45.0))
            return ok, "OK, tahan posisi" if ok else "Hadapkan wajah lurus ke kamera"
        if pose in ("left", "right"):
            d = dy if pose == "left" else -dy
            side = "kiri" if pose == "left" else "kanan"
            if abs(dp) > off:
                return False, "Jaga dagu tetap sejajar"
            if d < ymin:
                return False, f"Tengok lebih ke {side}"
            if d > ymax:
                return False, "Terlalu jauh, kurangi sedikit"
            return True, "OK, tahan posisi"
        if pose in ("up", "down"):
            d = dp if pose == "up" else -dp
            if abs(dy) > off:
                return False, "Jaga kepala tetap menghadap depan"
            if d < pmin:
                return False, "Angkat dagu lebih tinggi" if pose == "up" else "Tundukkan kepala lebih rendah"
            if d > pmax:
                return False, "Terlalu jauh, kurangi sedikit"
            return True, "OK, tahan posisi"
        return False, ""

    def add_sample(self, yaw, pitch, now):
        pose = self.current
        self.counts[pose] += 1
        self.last_save = now
        if pose == "front":
            self._front_angles.append((yaw, pitch))
        if self.counts[pose] >= self.per_pose:
            self._advance(now)

    def _advance(self, now):
        if self.current == "front" and self._front_angles:
            ys = sorted(a[0] for a in self._front_angles)
            ps = sorted(a[1] for a in self._front_angles)
            self.baseline = (ys[len(ys) // 2], ps[len(ps) // 2])
        self.idx += 1
        self.pose_started = now

    def check_timeout(self, now, timeout=None):
        """Lewati pose yang tidak tercapai. Mengembalikan nama pose yang dilewati atau None."""
        timeout = float(cfgv("ENROLL_POSE_TIMEOUT", 40.0) if timeout is None else timeout)
        if self.done or (now - self.pose_started) <= timeout:
            return None
        pose = self.current
        self.skipped.append(pose)
        self._advance(now)
        return pose


# =====================================================================
# Administrasi dataset (selalu backup, tidak pernah menghapus)
# =====================================================================
def write_meta(folder, meta):
    folder.mkdir(parents=True, exist_ok=True)
    with open(folder / "meta.json", "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)


def read_meta(folder):
    try:
        with open(folder / "meta.json", "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def archive_member(member_id):
    """Pindahkan folder anggota ke dataset/_trash/<id>_<waktu> (tidak dihapus). Mengembalikan path atau None."""
    src = DATASET / member_id
    if not src.exists():
        return None
    TRASH_DIR.mkdir(parents=True, exist_ok=True)
    dst = TRASH_DIR / f"{member_id}_{time.strftime('%Y%m%d_%H%M%S')}"
    shutil.move(str(src), str(dst))
    return dst


def list_image_files(member_dir):
    files = []
    for pose_dir in sorted(p for p in member_dir.iterdir() if p.is_dir()):
        for img in sorted(pose_dir.iterdir()):
            if img.suffix.lower() in IMAGE_EXT:
                files.append((pose_dir.name, img))
    return files


def embed_image_file(path, embedder, analyzer=None):
    """
    Embedding dari file foto. Crop 160x160 hasil pendaftaran V2 dipakai langsung.
    Foto lain (mis. hasil migrasi dari program lama) dicoba dideteksi+diluruskan dulu.
    """
    img = cv2.imread(str(path))
    if img is None:
        raise ValueError("file gambar tidak terbaca")
    h, w = img.shape[:2]
    if (h, w) != (CROP_SIZE, CROP_SIZE) and analyzer is not None:
        pad = int(0.35 * max(h, w))
        padded = cv2.copyMakeBorder(img, pad, pad, pad, pad, cv2.BORDER_REPLICATE)
        faces = analyzer.analyze(padded)
        if faces:
            img = align_crop(padded, faces[0].points)
    if img.shape[:2] != (CROP_SIZE, CROP_SIZE):
        img = cv2.resize(img, (CROP_SIZE, CROP_SIZE), interpolation=cv2.INTER_AREA)
    return embedder.embed(img)


def rebuild_database(embedder, analyzer=None, log=print):
    """Hitung ulang SEMUA embedding dari foto di dataset/wajah/<id>/<pose>/. File foto tidak diubah."""
    db = FaceDatabase()
    DATASET.mkdir(parents=True, exist_ok=True)
    for member_dir in sorted(p for p in DATASET.iterdir() if p.is_dir()):
        files = list_image_files(member_dir)
        if not files:
            continue
        meta = read_meta(member_dir)
        vectors, poses = [], []
        for pose, img_path in files:
            try:
                vectors.append(embed_image_file(img_path, embedder, analyzer))
                poses.append(pose)
            except Exception as exc:
                log(f"  lewati {img_path.name}: {exc}")
        if vectors:
            db.members[member_dir.name] = {"nama": meta.get("nama", member_dir.name),
                                           "embeddings": np.vstack(vectors), "poses": poses}
            log(f"  {member_dir.name}: {len(vectors)} embedding")
    db.save()
    return db
