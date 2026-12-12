"""
pipeline.py - Thread kamera dan thread pengenalan wajah (V2).

  CameraThread : SATU-SATUNYA pemilik kamera. Membaca terus-menerus dan hanya menyimpan
                 frame terbaru, jadi tampilan tetap lancar berapa pun lamanya proses lain.
  FaceWorker   : memuat model sekali, lalu (di thread sendiri) menjalankan Face Mesh/pose
                 sekitar 10x per detik dan embedding + pencocokan sekitar 2-3x per detik,
                 atau menjalankan sesi pendaftaran multi-sudut. Tidak pernah dipanggil per frame.
"""
import os
import queue
import threading
import time
import traceback

import cv2
import numpy as np

from face_engine import (
    DATASET, POSE_INSTRUCTION, EnrollmentSession, FaceAnalyzer, align_crop, archive_member,
    cfgv, crop_quality, safe_id, write_meta,
)


# =====================================================================
class CameraThread(threading.Thread):
    def __init__(self, source=0, width=640, height=480, backend="auto", fourcc="MJPG"):
        super().__init__(daemon=True, name="CameraThread")
        self.source = source
        self.width, self.height = int(width), int(height)
        self.backend = str(backend).lower()
        self.fourcc = fourcc
        self.stop_event = threading.Event()
        self.ready_event = threading.Event()
        self._lock = threading.Lock()
        self._frame = None
        self._fid = 0
        self.online = False
        self.fps = 0.0
        self.error = ""
        self._is_file = not isinstance(source, int)

    def _open(self):
        cap = None
        if isinstance(self.source, int) and os.name == "nt":
            flag = {"dshow": cv2.CAP_DSHOW, "msmf": cv2.CAP_MSMF}.get(self.backend)
            if flag is not None:
                cap = cv2.VideoCapture(self.source, flag)
                if not cap.isOpened():
                    cap.release()
                    cap = None
        if cap is None:
            cap = cv2.VideoCapture(self.source)
        if cap.isOpened() and not self._is_file:
            if self.fourcc:
                cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*self.fourcc))
            cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.width)
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.height)
            cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        return cap

    def run(self):
        cap, fails, n, t0 = None, 0, 0, time.time()
        file_delay = 0.0
        try:
            while not self.stop_event.is_set():
                if cap is None:
                    cap = self._open()
                    if not cap.isOpened():
                        self.error = "Kamera tidak dapat dibuka"
                        self.online = False
                        cap.release()
                        cap = None
                        self.ready_event.set()
                        self.stop_event.wait(1.0)
                        continue
                    if self._is_file:
                        file_delay = 1.0 / max(1.0, cap.get(cv2.CAP_PROP_FPS) or 15.0)
                ok, frame = cap.read()
                if not ok or frame is None:
                    if self._is_file:                      # video uji: ulang dari awal
                        cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                        continue
                    fails += 1
                    if fails >= 60:                         # kamera hilang: buka ulang
                        self.online = False
                        cap.release()
                        cap = None
                        fails = 0
                    self.stop_event.wait(0.03)
                    continue
                fails = 0
                self.online = True
                self.error = ""
                with self._lock:
                    self._frame = frame
                    self._fid += 1
                self.ready_event.set()
                n += 1
                now = time.time()
                if now - t0 >= 1.0:
                    self.fps = n / (now - t0)
                    n, t0 = 0, now
                if self._is_file:
                    self.stop_event.wait(file_delay)
        finally:
            if cap is not None:
                cap.release()
            self.online = False

    def latest(self, last_id=-1):
        """(frame, id) jika ada frame baru sejak last_id, selain itu (None, last_id)."""
        with self._lock:
            if self._frame is None or self._fid == last_id:
                return None, last_id
            return self._frame, self._fid

    def stop(self):
        self.stop_event.set()
        self.join(timeout=3.0)


# =====================================================================
class FaceWorker(threading.Thread):
    def __init__(self, camera, embedder, database, verifier, notify):
        """notify(suffix, payload, retain=False) -> publikasi MQTT (thread-safe)."""
        super().__init__(daemon=True, name="FaceWorker")
        self.camera, self.embedder, self.db, self.verifier = camera, embedder, database, verifier
        self.notify = notify
        self.stop_event = threading.Event()
        self.cancel_event = threading.Event()
        self._cmd = queue.Queue()
        self._lock = threading.Lock()
        self._busy = False
        self._enroll = None
        self.analyzer = None
        self._last_fid = -1
        self._last_mesh = 0.0
        self._last_embed = 0.0
        self._view = dict(mode="LOADING", bbox=None, yaw=0.0, pitch=0.0, face_px=0.0,
                          dist=None, second=None, reason="", recog_ms=0.0, hint="",
                          enroll=None, face_present=False, message="Memuat model...")

    # ----- API untuk thread utama -----
    @property
    def busy(self):
        return self._busy

    def request_enrollment(self, nama, member_id):
        with self._lock:
            if self._busy:
                return False
            self._busy = True
        self._cmd.put((nama, member_id))
        return True

    def cancel_enrollment(self):
        self.cancel_event.set()

    def snapshot(self):
        now = time.time()
        with self._lock:
            view = dict(self._view)
        verified, mid, nama = self.verifier.current(now)
        mode = view["mode"]
        if mode == "RECOGNIZE":
            if self.db.count() == 0:
                state = "NO_MEMBERS"
            elif verified:
                state = "VERIFIED"
            else:
                state = self.verifier.state
        else:
            state = mode            # LOADING / ENROLL / ERROR
        view.update(state=state, verified=verified and mode == "RECOGNIZE",
                    member_id=mid, nama=nama)
        return view

    def stop(self):
        self.stop_event.set()
        self.join(timeout=5.0)

    # ----- internal -----
    def _set(self, **kw):
        with self._lock:
            self._view.update(kw)

    def run(self):
        try:
            self.analyzer = FaceAnalyzer()
            self.embedder.load()
        except Exception as exc:
            traceback.print_exc()
            self._set(mode="ERROR", message=f"Model gagal dimuat: {exc}")
            print("[face] Model gagal dimuat. Pastikan internet aktif saat PERTAMA kali dijalankan "
                  "(bobot Facenet512 diunduh sekali), lalu jalankan ulang.")
            self.stop_event.wait()
            return
        self._set(mode="RECOGNIZE", message="Siap")
        print("[face] Model siap.")
        try:
            while not self.stop_event.is_set():
                try:
                    self._handle_commands()
                    self._tick()
                except Exception:
                    traceback.print_exc()
                    self.stop_event.wait(0.5)
                self.stop_event.wait(0.01)
        finally:
            if self.analyzer:
                self.analyzer.close()

    def _handle_commands(self):
        try:
            nama, member_id = self._cmd.get_nowait()
        except queue.Empty:
            return
        self._begin_enroll(nama, member_id)

    def _tick(self):
        frame, fid = self.camera.latest(self._last_fid)
        if frame is None:
            return
        self._last_fid = fid
        if self._enroll is not None:
            self._tick_enroll(frame)
        else:
            self._tick_recognize(frame)

    # ----- pengenalan -----
    def _tick_recognize(self, frame):
        now = time.time()
        if now - self._last_mesh < float(cfgv("FACE_MESH_INTERVAL", 0.10)):
            return
        self._last_mesh = now
        faces = self.analyzer.analyze(frame)
        if not faces:
            self.verifier.on_no_face(now)
            self._set(mode="RECOGNIZE", bbox=None, face_present=False, hint="")
            return
        f = faces[0]
        self._set(mode="RECOGNIZE", bbox=f.bbox, yaw=f.yaw, pitch=f.pitch, face_px=f.face_px,
                  face_present=True)
        if self.db.count() == 0:
            self._set(hint="")
            return
        usable = (f.pose_ok and f.face_px >= float(cfgv("RECOG_MIN_FACE_PX", 90))
                  and abs(f.yaw) <= float(cfgv("RECOG_MAX_YAW", 50))
                  and abs(f.pitch) <= float(cfgv("RECOG_MAX_PITCH", 60)))
        if not usable:
            self.verifier.on_unusable(now)
            if f.face_px < float(cfgv("RECOG_MIN_FACE_PX", 90)):
                self._set(hint="Dekatkan wajah ke kamera")
            else:
                self._set(hint="Hadapkan wajah ke kamera")
            return
        interval = float(cfgv("FACE_CHECK_INTERVAL_VERIFIED", 1.0)) if self.verifier.is_verified(now) \
            else float(cfgv("FACE_CHECK_INTERVAL", 0.4))
        if now - self._last_embed < interval:
            return
        crop = align_crop(frame, f.points)
        sharp, bright = crop_quality(crop)
        if sharp < float(cfgv("MIN_SHARPNESS", 15)) or not (
                float(cfgv("MIN_BRIGHTNESS", 40)) <= bright <= float(cfgv("MAX_BRIGHTNESS", 235))):
            self.verifier.on_unusable(now)
            self._set(hint="Gambar kurang tajam / pencahayaan kurang")
            return
        t0 = time.time()
        emb = self.embedder.embed(crop)
        match = self.db.identify(emb)
        self._last_embed = time.time()
        self.verifier.on_match(match, self._last_embed)
        self._set(hint="", dist=match.distance, second=match.second, reason=match.reason,
                  recog_ms=(self._last_embed - t0) * 1000.0)

    # ----- pendaftaran multi-sudut -----
    def _fail_enroll(self, nama, member_id, reason):
        print(f"[daftar] Gagal: {reason}")
        self.notify("admin/register/status",
                    {"status": "failed", "nama": nama, "id_anggota": member_id, "reason": reason})
        self._enroll = None
        self.cancel_event.clear()
        self._set(mode="RECOGNIZE", enroll=None, hint="")
        self._busy = False

    def _begin_enroll(self, nama, member_id_raw):
        mid = safe_id(member_id_raw)
        if not mid:
            return self._fail_enroll(nama, member_id_raw, "ID anggota tidak valid")
        if not self.embedder.ready:
            return self._fail_enroll(nama, mid, "Model belum siap, coba lagi beberapa detik")
        if self.db.has(mid):
            return self._fail_enroll(nama, mid, "ID sudah terdaftar. Hapus anggota dahulu jika ingin mendaftar ulang")
        folder = DATASET / mid
        if folder.exists():
            moved = archive_member(mid)          # sisa folder lama dicadangkan, bukan dihapus
            print(f"[daftar] Folder lama {mid} dicadangkan ke {moved}")
        now = time.time()
        session = EnrollmentSession(mid, nama, now=now)
        self._enroll = {"session": session, "folder": folder, "crops": [], "counter": 0}
        self.cancel_event.clear()
        self.verifier.reset()
        self._last_mesh = 0.0
        print(f"[daftar] Mulai pendaftaran {nama} ({mid}). Ikuti instruksi di jendela kamera.")
        self._publish_progress()
        self._update_enroll_view(hint="Hadapkan wajah lurus ke kamera")

    def _update_enroll_view(self, **kw):
        e = self._enroll
        s = e["session"]
        pose = s.current
        info = {"pose": pose, "instruction": POSE_INSTRUCTION.get(pose, "Selesai"),
                "collected": s.collected, "total": s.total, "per_pose": s.per_pose,
                "counts": dict(s.counts), "poses": list(s.poses), "nama": s.nama,
                "member_id": s.member_id, "processing": False}
        self._set(mode="ENROLL", enroll=info, **kw)

    def _publish_progress(self, extra=None):
        e = self._enroll
        s = e["session"]
        payload = {"status": "in_progress", "nama": s.nama, "id_anggota": s.member_id,
                   "pose": s.current, "instruction": POSE_INSTRUCTION.get(s.current, ""),
                   "collected": s.collected, "total": s.total}
        if extra:
            payload.update(extra)
        self.notify("admin/register/status", payload)

    def _cleanup_partial(self):
        e = self._enroll
        if e and e["folder"].exists():
            archive_member(e["session"].member_id)

    def _tick_enroll(self, frame):
        e = self._enroll
        s = e["session"]
        now = time.time()
        if self.cancel_event.is_set():
            nama, mid = s.nama, s.member_id
            self._cleanup_partial()
            self.notify("admin/register/status",
                        {"status": "cancelled", "nama": nama, "id_anggota": mid})
            print("[daftar] Dibatalkan.")
            self._enroll = None
            self.cancel_event.clear()
            self._set(mode="RECOGNIZE", enroll=None, hint="")
            self._busy = False
            return
        if now - self._last_mesh < 0.07:
            return
        self._last_mesh = now
        skipped = s.check_timeout(now)
        if skipped:
            print(f"[daftar] Pose '{skipped}' dilewati (waktu habis).")
            self._publish_progress({"skipped": skipped})
        if s.done:
            return self._finish_enroll()
        faces = self.analyzer.analyze(frame)
        if not faces:
            return self._update_enroll_view(bbox=None, face_present=False, hint="Wajah tidak terlihat")
        if len(faces) > 1:
            return self._update_enroll_view(bbox=faces[0].bbox, face_present=True,
                                            hint="Hanya satu wajah dalam frame")
        f = faces[0]
        base = dict(bbox=f.bbox, yaw=f.yaw, pitch=f.pitch, face_px=f.face_px, face_present=True)
        if not f.pose_ok:
            return self._update_enroll_view(hint="Pose wajah tidak terbaca", **base)
        if f.face_px < float(cfgv("ENROLL_MIN_FACE_PX", 110)):
            return self._update_enroll_view(hint="Dekatkan wajah ke kamera", **base)
        ok, hint = s.evaluate(f.yaw, f.pitch)
        if not ok:
            return self._update_enroll_view(hint=hint, **base)
        if now - s.last_save < float(cfgv("ENROLL_MIN_INTERVAL", 0.6)):
            return self._update_enroll_view(hint=hint, **base)
        crop = align_crop(frame, f.points)
        sharp, bright = crop_quality(crop)
        if sharp < float(cfgv("MIN_SHARPNESS", 15)):
            return self._update_enroll_view(hint="Gambar kurang tajam, tahan posisi", **base)
        if not (float(cfgv("MIN_BRIGHTNESS", 40)) <= bright <= float(cfgv("MAX_BRIGHTNESS", 235))):
            return self._update_enroll_view(hint="Pencahayaan kurang / terlalu terang", **base)
        pose = s.current
        e["counter"] += 1
        pose_dir = e["folder"] / pose
        pose_dir.mkdir(parents=True, exist_ok=True)
        path = pose_dir / f"{pose}_{e['counter']:02d}_{int(now * 1000)}.jpg"
        cv2.imwrite(str(path), crop, [cv2.IMWRITE_JPEG_QUALITY, 95])
        e["crops"].append((pose, crop))
        s.add_sample(f.yaw, f.pitch, now)
        self._publish_progress()
        if s.done:
            return self._finish_enroll()
        self._update_enroll_view(hint="Tersimpan. " + hint, **base)

    def _finish_enroll(self):
        e = self._enroll
        s = e["session"]
        nama, mid = s.nama, s.member_id
        if s.counts.get("front", 0) < 3:
            self._cleanup_partial()
            return self._fail_enroll(nama, mid, "Sampel wajah depan tidak cukup (kamera tidak melihat wajah dengan baik)")
        crops = e["crops"]
        vectors, poses = [], []
        for i, (pose, crop) in enumerate(crops, 1):
            info = {"pose": pose, "instruction": f"Menghitung embedding {i}/{len(crops)}",
                    "collected": s.collected, "total": s.total, "per_pose": s.per_pose,
                    "counts": dict(s.counts), "poses": list(s.poses), "nama": nama,
                    "member_id": mid, "processing": True}
            self._set(mode="ENROLL", enroll=info, hint="Mohon tunggu...")
            vectors.append(self.embedder.embed(crop))
            poses.append(pose)
        self.db.add_member(mid, nama, np.vstack(vectors), poses)
        write_meta(e["folder"], {
            "id_anggota": mid, "nama": nama, "model": "Facenet512",
            "dibuat": time.strftime("%Y-%m-%d %H:%M:%S"),
            "jumlah_sampel": len(poses), "pose": dict(s.counts), "dilewati": list(s.skipped),
            "yaw_pitch_patokan_depan": [round(s.baseline[0], 1), round(s.baseline[1], 1)],
        })
        payload = {"status": "success", "nama": nama, "id_anggota": mid, "samples": len(poses),
                   "total_anggota": self.db.count(), "poses": dict(s.counts)}
        if s.skipped:
            payload["skipped"] = list(s.skipped)
        self.notify("admin/register/status", payload)
        self.notify("admin/members", {"members": self.db.list_members(), "total": self.db.count()}, True)
        print(f"[daftar] Selesai: {nama} ({mid}), {len(poses)} sampel. Dilewati: {s.skipped or '-'}")
        self._enroll = None
        self.verifier.reset()
        self._set(mode="RECOGNIZE", enroll=None, hint="")
        self._busy = False
