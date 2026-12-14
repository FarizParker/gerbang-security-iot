# =====================================================================
# config.py - Gerbang Security IoT (V2: multi-angle face + threading)
# Nilai-nilai lama dipertahankan; parameter baru ada di bagian bawah.
# Semua parameter baru punya nilai bawaan di kode, jadi file config.py
# versi lama pun tetap bisa dipakai.
# =====================================================================

# ---------------- MQTT (tidak diubah) ----------------
# Sesuaikan dengan jaringan dan broker MQTT yang digunakan Node-RED.
MQTT_HOST = "127.0.0.1"  # Jika broker di komputer yang sama.
MQTT_PORT = 1883
MQTT_USER = ""
MQTT_PASSWORD = ""
TOPIC_PREFIX = "gerbang"

# ---------------- Kamera & pengenalan (nilai lama) ----------------
CAMERA_INDEX = 0
FACE_DISTANCE_THRESHOLD = 0.30   # jarak cosine maksimum agar dianggap cocok (makin kecil = makin ketat)
FACE_CHECK_INTERVAL = 0.4        # (dulu 1.0) jeda antar pengenalan di thread terpisah, dalam detik

# ---------------- Pendaftaran multi-sudut ----------------
ENROLL_POSES = ["front", "left", "right", "up", "down"]  # urutan pose
ENROLL_SAMPLES_PER_POSE = 5
ENROLLMENT_SAMPLES = ENROLL_SAMPLES_PER_POSE * len(ENROLL_POSES)  # alias kompatibilitas nama lama
ENROLL_POSE_TIMEOUT = 40.0       # detik maksimum per pose; pose yang tidak tercapai dilewati
ENROLL_MIN_INTERVAL = 0.6        # jeda minimum antar foto (detik) agar sampel tidak kembar
ENROLL_YAW_MIN = 20.0            # derajat tengok kiri/kanan minimum dari posisi lurus
ENROLL_YAW_MAX = 65.0
ENROLL_PITCH_MIN = 12.0          # derajat angkat/tunduk minimum dari posisi lurus
ENROLL_PITCH_MAX = 45.0
ENROLL_OFFAXIS_MAX = 18.0        # sumbu lain tidak boleh melenceng lebih dari ini
ENROLL_FRONT_YAW_MAX = 12.0
ENROLL_FRONT_PITCH_MAX = 45.0     # longgar: pitch absolut dari model generik bisa bias; patokan sebenarnya = rata-rata pose depan
ENROLL_MIN_FACE_PX = 110         # lebar wajah minimum (piksel) saat pendaftaran

# ---------------- Verifikasi identitas yang stabil ----------------
FACE_MATCH_TOPK = 3              # rata-rata k jarak terkecil ke embedding milik satu anggota
FACE_MATCH_MARGIN = 0.04         # anggota terbaik harus lebih dekat dari anggota kedua minimal sebesar ini
VERIFY_WINDOW = 5                # jumlah hasil terakhir yang dipertimbangkan
VERIFY_REQUIRED = 3              # minimal 3 dari 5 hasil harus cocok dengan anggota yang sama
VERIFY_TTL = 3.0                 # detik; verifikasi gugur jika tidak ada konfirmasi selama ini
UNKNOWN_CONFIRM_COUNT = 3        # penolakan beruntun (wajah terlihat jelas) sebelum dianggap tidak dikenal
FACE_CHECK_INTERVAL_VERIFIED = 1.0  # jeda pengenalan ulang saat sudah terverifikasi (hemat CPU)
RECOG_MAX_YAW = 50.0             # di luar sudut ini wajah tidak dihitung (tidak dianggap "tidak dikenal")
RECOG_MAX_PITCH = 60.0
RECOG_MIN_FACE_PX = 90           # wajah lebih kecil dari ini terlalu jauh untuk dikenali
MIN_SHARPNESS = 15.0             # ambang ketajaman (varian Laplacian) crop wajah
MIN_BRIGHTNESS = 40.0
MAX_BRIGHTNESS = 235.0

# ---------------- Performa ----------------
CAMERA_WIDTH = 640
CAMERA_HEIGHT = 480
CAMERA_BACKEND = "dshow"         # "dshow" (disarankan di Windows), "msmf", atau "auto"
CAMERA_FOURCC = "MJPG"           # "" untuk menonaktifkan; MJPG biasanya memberi FPS lebih tinggi
FACE_DETECT_WIDTH = 320          # lebar frame untuk Face Mesh (frame diperkecil)
FACE_MESH_INTERVAL = 0.10        # detik antar analisis pose/Face Mesh (~10x per detik)
TF_THREADS = 2                   # batasi thread TensorFlow agar kamera tidak kehabisan CPU
GESTURE_EVERY_N_FRAMES = 1       # 1 = setiap frame; naikkan ke 2 jika FPS masih kurang

# ---------------- Gestur & akses ----------------
GESTURE_STABLE_FRAMES = 4        # frame berturut-turut untuk THUMBS_UP (buka gerbang)
GESTURE_CLOSE_STABLE_FRAMES = 6  # frame berturut-turut untuk OPEN_PALM (tutup gerbang)
GRANT_COOLDOWN = 3.0             # detik jeda sebelum ACCESS_GRANTED boleh dikirim lagi
CLOSE_COOLDOWN = 3.0             # detik jeda sebelum GATE_CLOSE boleh dikirim lagi
SEND_DENIED_TO_ESP32 = True      # kirim ACCESS_DENIED ke gerbang/esp32/command saat wajah tidak dikenal
DENIED_COOLDOWN = 5.0
ESP32_RESET_AFTER = 0.0          # >0: kirim GATE_CLOSE ke ESP32 sekian detik setelah GRANTED/DENIED (0 = mati)

# ---------------- Tampilan ----------------
SHOW_WINDOW = True
SHOW_DEBUG = True                # tampilkan yaw/pitch/jarak/FPS di jendela kamera
FLIP_YAW = False                 # ubah ke True jika "kiri/kanan" saat pendaftaran terasa terbalik
FLIP_PITCH = False               # ubah ke True jika "atas/bawah" terbalik

# ---------------- Pratinjau kamera di dashboard (MJPEG) ----------------
PREVIEW_ENABLED = True
PREVIEW_HOST = "0.0.0.0"         # 0.0.0.0 agar dashboard dari HP/LAN bisa membuka pratinjau
PREVIEW_PORT = 8081              # alamat: http://<ip-laptop>:8081/video
PREVIEW_FPS = 10                 # laju encode JPEG (hemat CPU); kamera tetap 30 fps di jendela
PREVIEW_QUALITY = 70             # kualitas JPEG 30-95
