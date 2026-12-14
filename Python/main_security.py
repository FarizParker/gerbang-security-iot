"""
main_security.py - Gerbang Security IoT (V2)

Arsitektur:
  CameraThread  -> satu-satunya pemilik kamera (hanya menyimpan frame terbaru)
  FaceWorker    -> thread terpisah: Face Mesh/pose + embedding + pendaftaran multi-sudut
  Thread utama  -> tampilan (OpenCV), gestur tangan (hanya jika identitas terverifikasi), MQTT

Topic MQTT TIDAK diubah:
  gerbang/admin/register         (masuk)  {"command":"register_member","nama":..,"id_anggota":..}
  gerbang/admin/register/status  (keluar) status/progres pendaftaran
  gerbang/python/status          (keluar) tiap 1 detik
  gerbang/python/event           (keluar) ACCESS_GRANTED / ACCESS_CLOSED / ANOMALY_UNKNOWN_FACE
  gerbang/esp32/command          (keluar) ACCESS_GRANTED / GATE_CLOSE (+ ACCESS_DENIED jika SEND_DENIED_TO_ESP32)
Topic TAMBAHAN (baru, tidak mengganti yang lama):
  gerbang/admin/delete           (masuk)  {"command":"delete_member","id_anggota":..}
  gerbang/admin/delete/status    (keluar)
  gerbang/admin/members          (keluar, retained) daftar anggota sesuai dataset

Tombol di jendela kamera: Q = keluar, C = batalkan pendaftaran yang sedang berjalan.

Pratinjau kamera untuk dashboard (di luar MQTT):
  http://<ip-laptop>:8081/video     (MJPEG), /snapshot (JPEG), /health (JSON)
"""
import json
import queue
import threading
import time

import cv2
import paho.mqtt.client as mqtt

from config import *  # noqa: F401,F403  (nama lama: MQTT_HOST, TOPIC_PREFIX, CAMERA_INDEX, ...)
from face_engine import (FaceDatabase, FaceEmbedder, IdentityVerifier, archive_member, cfgv, safe_id)
from gesture_engine import GestureEngine
from pipeline import CameraThread, FaceWorker
from preview_server import PreviewServer

WINDOW = "Gerbang Security - Face & Gesture"
GREEN, RED, AMBER, WHITE = (30, 190, 130), (40, 60, 220), (0, 170, 255), (240, 240, 240)

stop_event = threading.Event()      # dipakai uji otomatis atau pemanggil luar untuk menghentikan program
commands = queue.Queue()


def publish(client, suffix, payload, retain=False):
    client.publish(f"{TOPIC_PREFIX}/{suffix}", json.dumps(payload, ensure_ascii=False), qos=0, retain=retain)


def face_text(snap):
    state = snap["state"]
    if state == "VERIFIED":
        return f"Dikenali: {snap['nama']}"
    return {
        "LOADING": "Memuat model...",
        "ERROR": "Model gagal dimuat",
        "ENROLL": "Pendaftaran berlangsung",
        "NO_MEMBERS": "Belum ada anggota",
        "NO_FACE": "Tidak ada wajah",
        "VERIFYING": "Memverifikasi...",
        "UNKNOWN": "Tidak dikenal",
    }.get(state, state)


# ------------------------------------------------------------------ tampilan
def put(frame, text, pos, color=WHITE, scale=0.6, thick=2):
    cv2.putText(frame, text, pos, cv2.FONT_HERSHEY_SIMPLEX, scale, (0, 0, 0), thick + 2, cv2.LINE_AA)
    cv2.putText(frame, text, pos, cv2.FONT_HERSHEY_SIMPLEX, scale, color, thick, cv2.LINE_AA)


def draw_overlay(display, snap, camera, disp_fps, gesture):
    h, w = display.shape[:2]
    state = snap["state"]
    color = GREEN if state == "VERIFIED" else (RED if state == "UNKNOWN" else AMBER)
    put(display, f"WAJAH: {face_text(snap)}", (15, 30), color, 0.65)
    put(display, f"GESTUR: {gesture}", (15, 60), GREEN, 0.65)
    bbox = snap.get("bbox")
    if bbox and snap.get("face_present"):
        x1, y1, x2, y2 = bbox
        x1m, x2m = w - x2, w - x1                     # tampilan dicerminkan
        cv2.rectangle(display, (x1m, y1), (x2m, y2), color, 2)
    if snap.get("hint") and state != "ENROLL":
        put(display, snap["hint"], (15, 90), AMBER, 0.55)
    if state == "ENROLL" and snap.get("enroll"):
        en = snap["enroll"]
        cv2.rectangle(display, (0, h - 150), (w, h), (30, 30, 30), -1)
        put(display, f"PENDAFTARAN {en['nama']}: {en['collected']}/{en['total']}", (15, h - 122), GREEN, 0.65)
        put(display, en["instruction"], (15, h - 92), WHITE, 0.8, 2)
        put(display, snap.get("hint", ""), (15, h - 64), AMBER, 0.6)
        bar_w = w - 30
        cv2.rectangle(display, (15, h - 48), (15 + bar_w, h - 36), (90, 90, 90), -1)
        done = int(bar_w * en["collected"] / max(1, en["total"]))
        cv2.rectangle(display, (15, h - 48), (15 + done, h - 36), GREEN, -1)
        names = {"front": "DEPAN", "left": "KIRI", "right": "KANAN", "up": "ATAS", "down": "BAWAH"}
        line = "  ".join(f"{names[p]} {en['counts'].get(p, 0)}/{en['per_pose']}" for p in en["poses"])
        put(display, line, (15, h - 14), WHITE, 0.5, 1)
    if state == "VERIFIED":
        put(display, "THUMBS_UP: buka | OPEN_PALM: tutup", (15, 146), WHITE, 0.5, 1)
    if cfgv("SHOW_DEBUG", True):
        dist = snap.get("dist")
        dist_txt = f"jarak {dist:.3f} ({snap['recog_ms']:.0f} ms)" if dist is not None else "jarak -"
        put(display, f"cam {camera.fps:.0f} fps | tampil {disp_fps:.0f} fps | yaw {snap['yaw']:+.0f} "
                     f"pitch {snap['pitch']:+.0f} | {dist_txt}", (15, 118 if state != "ENROLL" else 90),
            WHITE, 0.45, 1)
        if state != "ENROLL":
            put(display, "Q: keluar", (w - 100, h - 12), WHITE, 0.45, 1)
        else:
            put(display, "Q: keluar | C: batal", (w - 190, 24), WHITE, 0.45, 1)


# ------------------------------------------------------------------ utama
def main():
    database = FaceDatabase().load()
    verifier = IdentityVerifier()
    embedder = FaceEmbedder()

    client = mqtt.Client(client_id="python-gerbang-security")
    if MQTT_USER:
        client.username_pw_set(MQTT_USER, MQTT_PASSWORD)

    def publish_members():
        publish(client, "admin/members", {"members": database.list_members(), "total": database.count(),
                                          "updated": time.strftime("%Y-%m-%d %H:%M:%S")}, retain=True)

    def on_connect(cl, userdata, flags, rc):
        print("MQTT terhubung" if rc == 0 else f"MQTT gagal: {rc}")
        if rc == 0:
            cl.subscribe(f"{TOPIC_PREFIX}/admin/register")
            cl.subscribe(f"{TOPIC_PREFIX}/admin/delete")
            publish_members()

    def on_message(cl, userdata, msg):
        try:
            data = json.loads(msg.payload.decode("utf-8"))
            command = data.get("command")
            if msg.topic.endswith("/admin/register") and command == "register_member":
                commands.put(("register", data))
                print("Permintaan pendaftaran diterima:", data.get("nama"), data.get("id_anggota"))
            elif msg.topic.endswith("/admin/delete") and command == "delete_member":
                commands.put(("delete", data))
                print("Permintaan hapus anggota diterima:", data.get("id_anggota"))
        except Exception as exc:
            print("Pesan MQTT tidak valid:", exc)

    client.on_connect = on_connect
    client.on_message = on_message
    try:
        client.connect_async(MQTT_HOST, MQTT_PORT, 60)
        client.loop_start()
    except Exception as exc:
        print(f"MQTT tidak dapat dimulai: {exc}")

    camera = CameraThread(CAMERA_INDEX, cfgv("CAMERA_WIDTH", 640), cfgv("CAMERA_HEIGHT", 480),
                          cfgv("CAMERA_BACKEND", "auto"), cfgv("CAMERA_FOURCC", "MJPG"))
    worker = FaceWorker(camera, embedder, database, verifier,
                        lambda suffix, payload, retain=False: publish(client, suffix, payload, retain))
    gesture_engine = None
    preview = None
    try:
        camera.start()
        if not camera.ready_event.wait(10.0) or not camera.online:
            raise RuntimeError("Kamera tidak dapat dibuka. Periksa CAMERA_INDEX atau izin kamera.")
        worker.start()
        gesture_engine = GestureEngine()

        # Pratinjau MJPEG untuk dashboard (port terpisah, tidak mengganggu MQTT/Node-RED).
        if cfgv("PREVIEW_ENABLED", True):
            try:
                preview = PreviewServer(cfgv("PREVIEW_HOST", "0.0.0.0"), cfgv("PREVIEW_PORT", 8081),
                                        cfgv("PREVIEW_FPS", 10), cfgv("PREVIEW_QUALITY", 70))
                preview.start()
            except OSError as exc:
                preview = None
                print(f"Pratinjau kamera tidak aktif (port {cfgv('PREVIEW_PORT', 8081)}): {exc}")

        def process_commands():
            while True:
                try:
                    kind, data = commands.get_nowait()
                except queue.Empty:
                    return
                if kind == "register":
                    nama = str(data.get("nama", "")).strip()
                    mid = str(data.get("id_anggota", "")).strip()
                    if not nama or not mid:
                        publish(client, "admin/register/status",
                                {"status": "failed", "nama": nama, "id_anggota": mid,
                                 "reason": "Nama dan ID anggota wajib diisi"})
                    elif not worker.request_enrollment(nama, mid):
                        publish(client, "admin/register/status",
                                {"status": "failed", "nama": nama, "id_anggota": mid,
                                 "reason": "Pendaftaran lain sedang berjalan"})
                elif kind == "delete":
                    mid = safe_id(data.get("id_anggota", ""))
                    if not mid or not database.has(mid):
                        publish(client, "admin/delete/status",
                                {"status": "failed", "id_anggota": str(data.get("id_anggota", "")),
                                 "reason": "ID anggota tidak ditemukan"})
                    elif worker.busy:
                        publish(client, "admin/delete/status",
                                {"status": "failed", "id_anggota": mid,
                                 "reason": "Sedang ada pendaftaran berjalan"})
                    else:
                        nama = database.members[mid]["nama"]
                        database.remove_member(mid)
                        moved = archive_member(mid)          # dipindahkan ke dataset/_trash (backup)
                        if verifier.verified_id == mid:
                            verifier.reset()
                        publish(client, "admin/delete/status",
                                {"status": "success", "id_anggota": mid, "nama": nama,
                                 "backup": str(moved) if moved else "", "total_anggota": database.count()})
                        publish_members()
                        print(f"Anggota {nama} ({mid}) dihapus dari pengenalan; foto dicadangkan di {moved}")

        last_id, stable = -1, 0
        last_status = last_anomaly = 0.0
        reset_at = None
        gesture, last_gesture, frame_n = "LOCKED", "LOCKED", 0
        gesture_fired = False
        last_action = {"THUMBS_UP": 0.0, "OPEN_PALM": 0.0}
        gate_state = "Tertutup"          # status logis gerbang, dikirim ke dashboard
        disp_fps, t_prev, shown = 0.0, time.time(), 0
        every_n = max(1, int(cfgv("GESTURE_EVERY_N_FRAMES", 1)))
        show = bool(cfgv("SHOW_WINDOW", True))
        window_seen = False

        while not stop_event.is_set():
            process_commands()
            frame, fid = camera.latest(last_id)
            if frame is None:
                if show:
                    key = cv2.waitKey(4) & 0xFF
                    if key == ord("q"):
                        break
                    if key == ord("c"):
                        worker.cancel_enrollment()
                else:
                    time.sleep(0.005)
                if not camera.online and camera.error:
                    time.sleep(0.05)
                continue
            last_id = fid
            now = time.time()
            display = cv2.flip(frame, 1)
            snap = worker.snapshot()

            # Gestur hanya diproses setelah identitas terverifikasi:
            #   THUMBS_UP = buka gerbang, OPEN_PALM = tutup gerbang.
            if snap["verified"]:
                frame_n += 1
                if frame_n % every_n == 0:
                    gesture = gesture_engine.detect(display)

                # Gestur berubah = mulai hitungan baru dan buka kunci aksi.
                if gesture != last_gesture:
                    last_gesture = gesture
                    stable = 0
                    gesture_fired = False

                if gesture in ("THUMBS_UP", "OPEN_PALM"):
                    stable += 1
                    if gesture == "THUMBS_UP":
                        needed = int(cfgv("GESTURE_STABLE_FRAMES", 4))
                        cooldown = float(cfgv("GRANT_COOLDOWN", 3.0))
                    else:
                        needed = int(cfgv("GESTURE_CLOSE_STABLE_FRAMES", 6))
                        cooldown = float(cfgv("CLOSE_COOLDOWN", 3.0))

                    if (stable >= needed and not gesture_fired
                            and now - last_action[gesture] >= cooldown):
                        if gesture == "THUMBS_UP":
                            publish(client, "python/event", {
                                "event": "ACCESS_GRANTED", "name": snap["nama"],
                                "id_anggota": snap["member_id"], "face_status": "Dikenali",
                                "gesture_status": "THUMBS_UP"})
                            client.publish(f"{TOPIC_PREFIX}/esp32/command", "ACCESS_GRANTED")
                            gate_state = "Terbuka"
                            if float(cfgv("ESP32_RESET_AFTER", 0.0)) > 0:
                                reset_at = now + float(cfgv("ESP32_RESET_AFTER", 0.0))
                        else:
                            publish(client, "python/event", {
                                "event": "ACCESS_CLOSED", "name": snap["nama"],
                                "id_anggota": snap["member_id"], "face_status": "Dikenali",
                                "gesture_status": "OPEN_PALM"})
                            client.publish(f"{TOPIC_PREFIX}/esp32/command", "GATE_CLOSE")
                            gate_state = "Tertutup"
                            reset_at = None
                        last_action[gesture] = now
                        gesture_fired = True
                        stable = 0
                else:
                    stable = 0
                    gesture_fired = False
            else:
                gesture, last_gesture, stable, frame_n = "LOCKED", "LOCKED", 0, 0
                gesture_fired = False

            # Wajah terlihat jelas tetapi tidak dikenal (bukan sekadar "tidak ada wajah").
            if snap["state"] == "UNKNOWN" and now - last_anomaly >= float(cfgv("DENIED_COOLDOWN", 5.0)):
                publish(client, "python/event", {"event": "ANOMALY_UNKNOWN_FACE", "face_status": "Tidak dikenal",
                                                 "gesture_status": "Dikunci"})
                if cfgv("SEND_DENIED_TO_ESP32", True):
                    client.publish(f"{TOPIC_PREFIX}/esp32/command", "ACCESS_DENIED")
                last_anomaly = now
                if float(cfgv("ESP32_RESET_AFTER", 0.0)) > 0:
                    reset_at = now + float(cfgv("ESP32_RESET_AFTER", 0.0))

            if reset_at is not None and now >= reset_at:
                client.publish(f"{TOPIC_PREFIX}/esp32/command", "GATE_CLOSE")
                gate_state = "Tertutup"
                reset_at = None

            if now - last_status >= 1:
                publish(client, "python/status", {
                    "face_status": face_text(snap), "name": snap["nama"] or "", "gesture_status": gesture,
                    "camera_status": "ONLINE" if camera.online else "OFFLINE",
                    "gate_status": gate_state,
                    "state": snap["state"], "id_anggota": snap["member_id"] or "",
                    "camera_fps": round(camera.fps, 1), "recognition_ms": round(snap["recog_ms"], 1)})
                last_status = now

            shown += 1
            if now - t_prev >= 1.0:
                disp_fps = shown / (now - t_prev)
                shown, t_prev = 0, now

            if show or preview is not None:
                draw_overlay(display, snap, camera, disp_fps, gesture)
            if preview is not None:
                preview.update(display)
            if show:
                cv2.imshow(WINDOW, display)
                key = cv2.waitKey(1) & 0xFF
                if key == ord("q"):
                    break
                if key == ord("c"):
                    worker.cancel_enrollment()
                try:
                    if cv2.getWindowProperty(WINDOW, cv2.WND_PROP_VISIBLE) >= 1:
                        window_seen = True
                    elif window_seen:
                        break                   # jendela ditutup dengan tombol X
                except cv2.error:
                    pass
            else:
                time.sleep(0.001)
    finally:
        # Hentikan semua thread dengan benar.
        if preview is not None:
            preview.stop()
        worker.stop_event.set()
        if worker.is_alive():
            worker.join(timeout=5.0)
        camera.stop()
        if gesture_engine is not None:
            gesture_engine.close()
        cv2.destroyAllWindows()
        client.loop_stop()
        client.disconnect()
        print("Program berhenti.")


if __name__ == "__main__":
    main()
