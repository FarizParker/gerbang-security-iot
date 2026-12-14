"""
test_kamera_pendaftaran.py - Uji coba kamera + pendaftaran wajah multi-sudut (mandiri).

Tanpa MQTT, ESP32, Node-RED, maupun gestur. Memakai KODE YANG SAMA dengan program utama
(CameraThread, FaceWorker, EnrollmentSession), tetapi semua data disimpan di folder terpisah:
    Python/dataset_uji/<tanggal_jam>/      (dataset asli TIDAK disentuh)

Tahap 1 - PENDAFTARAN : ikuti instruksi di jendela (depan, kiri, kanan, atas, bawah).
Tahap 2 - UJI PENGENALAN (otomatis setelah pendaftaran selesai): gerakkan kepala ke berbagai
          arah; layar menampilkan jarak ke data Anda. Minta teman menghadap kamera untuk
          melihat jarak orang lain. Saat keluar, ringkasan kalibrasi dicetak dan disimpan.

Cara menjalankan (di folder Python, venv aktif):
    python test_kamera_pendaftaran.py
    python test_kamera_pendaftaran.py --kamera 1            (webcam lain)
    python test_kamera_pendaftaran.py --pose front          (hanya uji pose depan)
    python test_kamera_pendaftaran.py --sampel 3            (3 foto per pose, lebih cepat)

Tombol: Q keluar | R ulangi pendaftaran | C batalkan pendaftaran

Cara membaca layar:
    yaw   + : kepala menoleh ke KIRI Anda (di tampilan cermin: wajah bergeser ke kiri layar)
    pitch + : kepala mendongak ke ATAS
Jika arah yang diminta KIRI ternyata menghasilkan yaw NEGATIF, set FLIP_YAW = True di config.py
(begitu juga FLIP_PITCH untuk atas/bawah).
"""
import argparse
import sys
import time

import cv2
import numpy as np

import config
import face_engine as fe
import pipeline
from face_engine import FaceAnalyzer, FaceDatabase, FaceEmbedder, IdentityVerifier, cfgv
from pipeline import CameraThread, FaceWorker

WINDOW = "Uji Kamera Pendaftaran Wajah"
GREEN, RED, AMBER, WHITE, GRAY = (30, 190, 130), (40, 60, 220), (0, 170, 255), (240, 240, 240), (120, 120, 120)
NAMES = {"front": "DEPAN", "left": "KIRI", "right": "KANAN", "up": "ATAS", "down": "BAWAH"}
YAW_BUCKETS = [(-90, -40, "kanan >40"), (-40, -25, "kanan 25-40"), (-25, -10, "kanan 10-25"),
               (-10, 10, "depan +-10"), (10, 25, "kiri 10-25"), (25, 40, "kiri 25-40"), (40, 90, "kiri >40")]


def put(img, text, pos, color=WHITE, scale=0.55, thick=1):
    cv2.putText(img, text, pos, cv2.FONT_HERSHEY_SIMPLEX, scale, (0, 0, 0), thick + 2, cv2.LINE_AA)
    cv2.putText(img, text, pos, cv2.FONT_HERSHEY_SIMPLEX, scale, color, thick, cv2.LINE_AA)


def draw_gauges(display, yaw, pitch, session):
    """Pengukur arah kepala. Arah kiri-kanan digambar seperti cermin (yaw + = ke kiri layar)."""
    h, w = display.shape[:2]
    cx, cy, half = w - 130, 60, 100
    cv2.rectangle(display, (cx - half, cy - 8), (cx + half, cy + 8), (50, 50, 50), -1)
    cv2.line(display, (cx, cy - 12), (cx, cy + 12), WHITE, 1)
    # zona target (jika sedang mendaftar pose kiri/kanan)
    if session is not None and session.current in ("left", "right"):
        y0 = session.baseline[0]
        lo, hi = float(cfgv("ENROLL_YAW_MIN", 20)), float(cfgv("ENROLL_YAW_MAX", 65))
        sign = 1 if session.current == "left" else -1
        a, b = y0 + sign * lo, y0 + sign * hi
        xa, xb = int(cx - a / 60.0 * half), int(cx - b / 60.0 * half)
        cv2.rectangle(display, (min(xa, xb), cy - 8), (max(xa, xb), cy + 8), (60, 140, 60), -1)
    mx = int(cx - max(-60, min(60, yaw)) / 60.0 * half)
    cv2.circle(display, (mx, cy), 7, AMBER, -1)
    put(display, f"yaw {yaw:+.0f}", (cx - half, cy - 18), WHITE, 0.5)
    put(display, "KIRI<-  ->KANAN", (cx - half, cy + 28), GRAY, 0.4)
    vx, vy0, vy1 = w - 22, 100, 300
    vc = (vy0 + vy1) // 2
    cv2.rectangle(display, (vx - 8, vy0), (vx + 8, vy1), (50, 50, 50), -1)
    cv2.line(display, (vx - 12, vc), (vx + 12, vc), WHITE, 1)
    if session is not None and session.current in ("up", "down"):
        p0 = session.baseline[1]
        lo, hi = float(cfgv("ENROLL_PITCH_MIN", 12)), float(cfgv("ENROLL_PITCH_MAX", 45))
        sign = 1 if session.current == "up" else -1
        a, b = p0 + sign * lo, p0 + sign * hi
        ya, yb = int(vc - a / 45.0 * (vy1 - vy0) / 2), int(vc - b / 45.0 * (vy1 - vy0) / 2)
        cv2.rectangle(display, (vx - 8, min(ya, yb)), (vx + 8, max(ya, yb)), (60, 140, 60), -1)
    my = int(vc - max(-45, min(45, pitch)) / 45.0 * (vy1 - vy0) / 2)
    cv2.circle(display, (vx, my), 7, AMBER, -1)
    put(display, f"pitch {pitch:+.0f}", (w - 110, vy1 + 20), WHITE, 0.5)
    put(display, "ATAS", (w - 52, vy0 - 6), GRAY, 0.4)


def percentile(values, q):
    return float(np.percentile(values, q)) if values else float("nan")


def build_summary(ranges, samples, meta_baseline, threshold, db_poses):
    lines = ["RINGKASAN UJI KAMERA", "=" * 60]
    lines.append(f"Sampel pendaftaran per pose: {db_poses or '(pendaftaran belum selesai)'}")
    if meta_baseline:
        lines.append(f"Patokan pose depan Anda: yaw {meta_baseline[0]}, pitch {meta_baseline[1]}")
    lines.append("")
    lines.append("Sudut yang TERCAPAI saat pendaftaran (min .. maks):")
    for pose, r in ranges.items():
        lines.append(f"  {NAMES.get(pose, pose):6s} yaw {r[0]:+6.1f} .. {r[1]:+6.1f} | pitch {r[2]:+6.1f} .. {r[3]:+6.1f}")
    lines.append("")
    lines.append("Jarak pengenalan terhadap data Anda per sudut yaw (makin kecil makin mirip):")
    lines.append(f"  {'sudut':14s}{'n':>5s}{'rata2':>9s}{'maks':>8s}{'diterima':>10s}")
    for lo, hi, label in YAW_BUCKETS:
        sel = [s for s in samples if lo <= s[0] < hi]
        if sel:
            d = [s[2] for s in sel]
            acc = 100.0 * sum(1 for s in sel if s[3]) / len(sel)
            lines.append(f"  {label:14s}{len(sel):5d}{np.mean(d):9.3f}{max(d):8.3f}{acc:9.0f}%")
    if samples:
        d = [s[2] for s in samples]
        lines.append("")
        lines.append(f"Seluruh sampel: n={len(d)}, rata2={np.mean(d):.3f}, persentil95={percentile(d, 95):.3f}, maks={max(d):.3f}")
        lines.append(f"Threshold sekarang (FACE_DISTANCE_THRESHOLD) = {threshold:.2f}.")
        lines.append("Jarak orang LAIN harus selalu di atas threshold; jarak ANDA di bawahnya.")
        lines.append("Jika jarak Anda sering di atas threshold, naikkan sedikit; jika jarak orang lain")
        lines.append("mendekati threshold, turunkan. Uji dengan teman sebelum mengubahnya.")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser(description="Uji kamera dan pendaftaran wajah multi-sudut (data terpisah).")
    ap.add_argument("--kamera", type=int, default=None, help="indeks kamera (bawaan: CAMERA_INDEX di config.py)")
    ap.add_argument("--sumber", default=None, help="file video sebagai pengganti kamera (uji otomatis)")
    ap.add_argument("--pose", default=",".join(cfgv("ENROLL_POSES", list(fe.POSES))),
                    help="pose yang diuji, mis. front,left,right,up,down")
    ap.add_argument("--sampel", type=int, default=None, help="foto per pose")
    ap.add_argument("--nama", default="Uji Coba")
    ap.add_argument("--tanpa-jendela", action="store_true", help="tanpa jendela (uji otomatis)")
    ap.add_argument("--detik", type=float, default=0, help="berhenti otomatis setelah sekian detik (0 = manual)")
    args = ap.parse_args()

    poses = [p.strip() for p in args.pose.split(",") if p.strip() in fe.POSES]
    if not poses:
        sys.exit("Pose tidak valid. Pilihan: front,left,right,up,down")
    config.ENROLL_POSES = poses
    if args.sampel:
        config.ENROLL_SAMPLES_PER_POSE = args.sampel
    show = not args.tanpa_jendela

    # --- Folder uji terpisah: dataset asli tidak disentuh.
    root = fe.BASE / "dataset_uji" / time.strftime("%Y%m%d_%H%M%S")
    root.mkdir(parents=True, exist_ok=True)
    fe.DATASET = root / "wajah"
    fe.TRASH_DIR = root / "_trash"
    pipeline.DATASET = fe.DATASET
    fe.DATASET.mkdir(parents=True, exist_ok=True)
    print(f"[uji] Data uji disimpan di: {root}")

    database = FaceDatabase(path=root / "embeddings_uji.pkl")
    verifier = IdentityVerifier()
    embedder = FaceEmbedder()
    last_print = {"pose": None}

    def notify(suffix, payload, retain=False):
        if suffix != "admin/register/status":
            return
        st = payload.get("status")
        if st == "in_progress":
            if payload.get("pose") != last_print["pose"] or payload.get("skipped"):
                last_print["pose"] = payload.get("pose")
                extra = f" (pose {payload['skipped']} dilewati)" if payload.get("skipped") else ""
                print(f"[uji] Pose: {payload.get('instruction') or 'selesai'} - {payload['collected']}/{payload['total']}{extra}")
        else:
            print(f"[uji] Pendaftaran {st}: {payload.get('reason') or payload}")

    source = args.sumber if args.sumber else (args.kamera if args.kamera is not None else config.CAMERA_INDEX)
    camera = CameraThread(source, cfgv("CAMERA_WIDTH", 640), cfgv("CAMERA_HEIGHT", 480),
                          cfgv("CAMERA_BACKEND", "auto"), cfgv("CAMERA_FOURCC", "MJPG"))
    worker = FaceWorker(camera, embedder, database, verifier, notify)
    analyzer = None
    ranges, samples = {}, []
    state = {"enroll_no": 0, "started": False, "last_pair": None}
    t_start = time.time()
    try:
        camera.start()
        if not camera.ready_event.wait(10.0) or not camera.online:
            sys.exit("Kamera tidak dapat dibuka. Coba --kamera 1, ubah CAMERA_BACKEND di config.py, "
                     "atau tutup aplikasi lain yang memakai kamera (Zoom, Teams, dll).")
        print("[uji] Kamera terbuka. Memuat model Facenet512 (pertama kali butuh internet, 10-60 detik)...")
        worker.start()
        analyzer = FaceAnalyzer()          # khusus tampilan pengukur sudut (terpisah dari worker)

        def start_enrollment():
            for m in database.list_members():          # hanya satu anggota uji pada satu waktu
                database.remove_member(m["id_anggota"])
            verifier.reset()
            state["enroll_no"] += 1
            last_print["pose"] = None
            ok = worker.request_enrollment(args.nama, f"uji{state['enroll_no']:02d}")
            state["started"] = ok

        last_id, last_mesh, obs = -1, 0.0, None
        disp_fps, shown, t_prev = 0.0, 0, time.time()
        gauge_yaw = gauge_pitch = 0.0
        while True:
            now = time.time()
            if args.detik and now - t_start >= args.detik:
                break
            frame, fid = camera.latest(last_id)
            if frame is None:
                if show:
                    key = cv2.waitKey(4) & 0xFF
                    if key == ord("q"):
                        break
                else:
                    time.sleep(0.005)
                continue
            last_id = fid
            display = cv2.flip(frame, 1)
            snap = worker.snapshot()

            if snap["mode"] == "ERROR":
                print("[uji] Model gagal dimuat:", snap["message"])
                break
            if snap["mode"] == "RECOGNIZE" and not state["started"] and database.count() == 0:
                print("[uji] Model siap. Mulai pendaftaran: ikuti instruksi di jendela kamera.")
                start_enrollment()

            if now - last_mesh >= 0.1:                      # pengukur sudut ~10x per detik
                last_mesh = now
                faces = analyzer.analyze(frame)
                obs = faces[0] if faces else None
                if obs is not None and obs.pose_ok:
                    gauge_yaw, gauge_pitch = obs.yaw, obs.pitch
                    en = snap.get("enroll")
                    if snap["mode"] == "ENROLL" and en and en.get("pose") and not en.get("processing"):
                        r = ranges.setdefault(en["pose"], [obs.yaw, obs.yaw, obs.pitch, obs.pitch])
                        r[0], r[1] = min(r[0], obs.yaw), max(r[1], obs.yaw)
                        r[2], r[3] = min(r[2], obs.pitch), max(r[3], obs.pitch)

            # Catat jarak pengenalan per sudut (hanya saat ada hasil pengenalan baru).
            pair = (snap["dist"], snap["recog_ms"])
            if snap["mode"] == "RECOGNIZE" and snap["dist"] is not None and pair != state["last_pair"]:
                state["last_pair"] = pair
                samples.append((snap["yaw"], snap["pitch"], snap["dist"], snap["reason"] == "ok"))

            shown += 1
            if now - t_prev >= 1.0:
                disp_fps, shown, t_prev = shown / (now - t_prev), 0, now

            if show:
                h, w = display.shape[:2]
                if snap["mode"] == "ENROLL" and snap.get("enroll"):
                    en = snap["enroll"]
                    cv2.rectangle(display, (0, h - 150), (w, h), (30, 30, 30), -1)
                    put(display, f"PENDAFTARAN: {en['collected']}/{en['total']} foto", (15, h - 122), GREEN, 0.65, 2)
                    put(display, en["instruction"], (15, h - 92), WHITE, 0.8, 2)
                    put(display, snap.get("hint", ""), (15, h - 64), AMBER, 0.6, 2)
                    bw = w - 30
                    cv2.rectangle(display, (15, h - 48), (15 + bw, h - 36), (90, 90, 90), -1)
                    cv2.rectangle(display, (15, h - 48), (15 + int(bw * en["collected"] / max(1, en["total"])), h - 36), GREEN, -1)
                    line = "  ".join(f"{NAMES[p]} {en['counts'].get(p, 0)}/{en['per_pose']}" for p in en["poses"])
                    put(display, line, (15, h - 14), WHITE, 0.5)
                elif snap["mode"] == "RECOGNIZE" and database.count() > 0:
                    ok = snap["reason"] == "ok"
                    col = GREEN if snap["state"] == "VERIFIED" else (RED if snap["state"] == "UNKNOWN" else AMBER)
                    put(display, "UJI PENGENALAN - gerakkan kepala ke berbagai arah", (15, 28), WHITE, 0.6, 2)
                    label = {"VERIFIED": f"DIKENALI ({args.nama})", "UNKNOWN": "TIDAK DIKENAL",
                             "VERIFYING": "Memverifikasi...", "NO_FACE": "Tidak ada wajah"}.get(snap["state"], snap["state"])
                    put(display, label, (15, 60), col, 0.8, 2)
                    d = snap["dist"]
                    put(display, (f"jarak {d:.3f}  (threshold {float(cfgv('FACE_DISTANCE_THRESHOLD', 0.3)):.2f})  "
                                  f"{'cocok' if ok else 'tidak cocok: ' + str(snap['reason'])}") if d is not None
                        else "jarak -", (15, 90), col, 0.55, 1)
                    if snap.get("hint"):
                        put(display, snap["hint"], (15, 118), AMBER, 0.55, 1)
                elif snap["mode"] == "LOADING":
                    put(display, "Memuat model... (kamera & pengukur sudut sudah aktif)", (15, 28), AMBER, 0.6, 2)
                if snap.get("bbox") and snap.get("face_present"):
                    x1, y1, x2, y2 = snap["bbox"]
                    cv2.rectangle(display, (w - x2, y1), (w - x1, y2), GREEN, 2)
                elif obs is not None:
                    x1, y1, x2, y2 = obs.bbox
                    cv2.rectangle(display, (w - x2, y1), (w - x1, y2), GRAY, 1)
                enroll_state = worker._enroll          # salin referensi (thread lain bisa mengosongkannya)
                draw_gauges(display, gauge_yaw, gauge_pitch, enroll_state["session"] if enroll_state else None)
                put(display, f"cam {camera.fps:.0f} fps | tampil {disp_fps:.0f} fps | wajah {obs.face_px:.0f}px"
                    if obs else f"cam {camera.fps:.0f} fps | tampil {disp_fps:.0f} fps | wajah tidak terlihat",
                    (15, h - 160 if snap["mode"] == "ENROLL" else h - 12), WHITE, 0.45)
                put(display, "Q keluar | R ulang | C batal", (w - 215, h - 160 if snap["mode"] == "ENROLL" else h - 12), GRAY, 0.4)
                cv2.imshow(WINDOW, display)
                key = cv2.waitKey(1) & 0xFF
                if key == ord("q"):
                    break
                if key == ord("c"):
                    worker.cancel_enrollment()
                if key == ord("r"):
                    if worker.busy:
                        worker.cancel_enrollment()
                        t0 = time.time()
                        while worker.busy and time.time() - t0 < 3:
                            time.sleep(0.05)
                    ranges.clear()
                    samples.clear()
                    print("[uji] Mengulang pendaftaran...")
                    start_enrollment()
                try:
                    if cv2.getWindowProperty(WINDOW, cv2.WND_PROP_VISIBLE) < 1:
                        break
                except cv2.error:
                    pass
            else:
                time.sleep(0.001)
    except KeyboardInterrupt:
        pass
    finally:
        worker.stop_event.set()
        if worker.is_alive():
            worker.join(timeout=5.0)
        camera.stop()
        if analyzer:
            analyzer.close()
        cv2.destroyAllWindows()

    members = database.list_members()
    base = None
    for meta_file in fe.DATASET.glob("*/meta.json"):
        m = fe.read_meta(meta_file.parent)
        base = m.get("yaw_pitch_patokan_depan")
    text = build_summary(ranges, samples, base, float(cfgv("FACE_DISTANCE_THRESHOLD", 0.30)),
                         members[0]["poses"] if members else None)
    print("\n" + text)
    (root / "ringkasan.txt").write_text(text, encoding="utf-8")
    print(f"\n[uji] Ringkasan disimpan: {root / 'ringkasan.txt'}")


if __name__ == "__main__":
    main()
