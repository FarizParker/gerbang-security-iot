"""
preview_server.py - Pratinjau kamera ringan untuk dashboard Node-RED.

Server ini TIDAK membuka kamera sendiri. Thread utama cukup mengirim frame
tampilan terbaru lewat `update(frame)`, lalu satu thread kecil meng-encode JPEG
dengan laju terbatas (PREVIEW_FPS). Semua klien HTTP berbagi JPEG terakhir,
jadi jumlah penonton tidak menambah beban encode.

Endpoint:
  /video     -> MJPEG (multipart/x-mixed-replace) untuk <img>
  /snapshot  -> satu JPEG
  /health    -> JSON status singkat

Tanpa dependensi tambahan: hanya stdlib + cv2.
"""
import json
import threading
import time
from http import server

import cv2

BOUNDARY = "gerbangframe"


class _Handler(server.BaseHTTPRequestHandler):
    server_version = "GerbangPreview/1.0"

    def log_message(self, fmt, *args):
        # Jangan penuhi konsol Python dengan log tiap frame.
        pass

    def _send_json(self, payload, code=200):
        body = json.dumps(payload).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = self.path.split("?", 1)[0]
        preview = self.server.preview

        if path == "/health":
            self._send_json(preview.status())
            return

        if path == "/snapshot":
            jpeg = preview.jpeg()
            if not jpeg:
                self._send_json({"ok": False, "reason": "Belum ada frame"}, 503)
                return
            self.send_response(200)
            self.send_header("Content-Type", "image/jpeg")
            self.send_header("Content-Length", str(len(jpeg)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            self.wfile.write(jpeg)
            return

        if path not in ("/", "/video"):
            self.send_error(404, "Gunakan /video, /snapshot, atau /health")
            return

        self.send_response(200)
        self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=" + BOUNDARY)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Pragma", "no-cache")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()

        last_seq = -1
        while not preview.stopped.is_set():
            jpeg, seq = preview.frame()
            if jpeg is None or seq == last_seq:
                time.sleep(0.03)
                continue
            last_seq = seq
            try:
                self.wfile.write(
                    (f"--{BOUNDARY}\r\nContent-Type: image/jpeg\r\n"
                     f"Content-Length: {len(jpeg)}\r\n\r\n").encode("ascii"))
                self.wfile.write(jpeg)
                self.wfile.write(b"\r\n")
            except (BrokenPipeError, ConnectionResetError, OSError):
                break


class PreviewServer:
    def __init__(self, host="0.0.0.0", port=8081, fps=10, quality=70):
        self.host = str(host)
        self.port = int(port)
        self.interval = 1.0 / max(1, int(fps))
        self.quality = max(30, min(95, int(quality)))
        self.stopped = threading.Event()
        self._lock = threading.Lock()
        self._raw = None
        self._jpeg = None
        self._seq = 0
        self._httpd = None
        self._encode_thread = None

    # ------------------------------------------------------------ lifecycle
    def start(self):
        """Mulai server HTTP + thread encode. Melempar OSError jika port dipakai."""
        httpd = server.ThreadingHTTPServer((self.host, self.port), _Handler)
        httpd.daemon_threads = True
        httpd.preview = self
        self._httpd = httpd
        threading.Thread(target=httpd.serve_forever, name="PreviewHTTP", daemon=True).start()
        self._encode_thread = threading.Thread(target=self._encode_loop, name="PreviewEncode", daemon=True)
        self._encode_thread.start()
        print(f"Pratinjau kamera aktif: http://{self.host}:{self.port}/video")
        return self

    def stop(self):
        self.stopped.set()
        if self._httpd is not None:
            try:
                self._httpd.shutdown()
                self._httpd.server_close()
            except Exception:
                pass
        if self._encode_thread is not None and self._encode_thread.is_alive():
            self._encode_thread.join(timeout=2.0)

    # ------------------------------------------------------------ data
    def update(self, frame_bgr):
        """Simpan salinan frame terbaru (aman dipanggil dari thread utama)."""
        with self._lock:
            self._raw = frame_bgr.copy()

    def _encode_loop(self):
        while not self.stopped.is_set():
            with self._lock:
                frame = self._raw
            if frame is not None:
                ok, buf = cv2.imencode(".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), self.quality])
                if ok:
                    with self._lock:
                        self._jpeg = buf.tobytes()
                        self._seq += 1
            time.sleep(self.interval)

    def frame(self):
        """(jpeg_bytes, nomor_urut) terakhir, atau (None, -1)."""
        with self._lock:
            return self._jpeg, self._seq

    def jpeg(self):
        with self._lock:
            return self._jpeg

    def status(self):
        with self._lock:
            return {
                "ok": self._jpeg is not None,
                "host": self.host,
                "port": self.port,
                "fps": round(1.0 / self.interval, 1),
                "jpeg_bytes": len(self._jpeg) if self._jpeg else 0,
                "seq": self._seq,
            }
