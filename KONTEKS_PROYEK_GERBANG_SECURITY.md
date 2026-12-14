# Konteks Proyek: Gerbang Security IoT (Face Recognition Multi-Sudut)

Dokumen ini merangkum seluruh isi percakapan: kebutuhan, analisis, rancangan, kode yang dibuat, hasil uji, tutorial (CMD), Git, dan status terkini. Dapat ditempel ke chat baru sebagai konteks (lihat bagian 18).

Dibuat: 14 Desember 2026.

---

## 1. Ringkasan

- **Proyek:** UAS *Gerbang Security IoT* (Python, ESP32, MQTT, Node-RED).
- **Tujuan:** pengenalan wajah yang menyerupai cara kerja Face ID, yaitu mengenali wajah dari berbagai sudut dan cepat, tanpa membuat kamera lag.
- **Pendekatan:** memperbaiki program lama (bukan membuat dari nol) dengan arsitektur multi-thread, pendaftaran wajah multi-sudut, dan verifikasi identitas yang stabil.
- **Hasil:** paket `Gerbang_Security_IoT_Terintegrasi_V2.zip` dan skrip uji `test_kamera_pendaftaran.py`.
- **Catatan jujur:** webcam biasa tidak punya sensor kedalaman/inframerah, jadi sistem ini **tidak setara Face ID** dan tidak punya anti-spoofing.

## 2. Kebutuhan dari pengguna

### 2.1 Masalah yang ingin diperbaiki
**A. Pengenalan wajah**
- Wajah hanya dikenali saat menghadap lurus; menoleh kiri/kanan sering gagal.
- Pendaftaran harus menyimpan beberapa sampel dari depan, kiri, kanan, atas, bawah.
- Sistem harus memastikan posisi wajah sesuai instruksi sebelum menyimpan foto.

**B. Performa kamera**
- FPS turun drastis saat pengenalan berjalan; kamera tersendat.
- Pengenalan tidak boleh dilakukan di setiap frame.

### 2.2 Target sistem
1. **Multi-Angle Face Enrollment:** 5 posisi, beberapa sampel per posisi, deteksi pose kepala, data lokal di folder dataset.
2. **Multi-Angle Face Recognition:** bandingkan dengan banyak embedding (bukan satu rata-rata), tetap memakai threshold/jarak, verifikasi stabil.
3. **Optimasi FPS:** pisahkan kamera/deteksi/pengenalan, threading, DeepFace tidak per frame, frame kecil untuk pengenalan, model dimuat sekali, thread berhenti benar saat program ditutup.
4. **Gesture Recognition:** tetap dipakai; gestur hanya diproses setelah identitas terverifikasi; kamera tidak berebut; mekanisme gestur lama dipertahankan.
5. **MQTT & ESP32:** jangan merusak komunikasi; topic lama dipertahankan; wajah tak dikenal menghasilkan penolakan/anomali; status tetap dikirim ke ESP32 dan Node-RED.
6. **Dataset & administrasi:** folder per ID anggota, subfolder per posisi wajah, pendaftaran lewat dashboard admin Node-RED, pertahankan fitur hapus anggota jika ada, **jangan hapus dataset lama tanpa backup/migrasi**.

### 2.3 Aturan kerja yang diminta
1. Periksa seluruh kode terlebih dahulu. 2. Jangan buat ulang dari nol. 3. Jangan hapus fitur yang berjalan. 4. Pertahankan MQTT/ESP32/Node-RED. 5. Jangan ganti nama topic tanpa alasan. 6. Jangan ganti library/arsitektur sembarangan. 7. Sebut nama file dan alasan jika diganti. 8. Berikan kode lengkap per file. 9. Beri lokasi penyimpanan file. 10. Beri langkah instalasi dan cara menjalankan. 11. Beri prosedur migrasi yang aman bila struktur dataset berubah. 12. **Jangan mengklaim sudah diuji di perangkat pengguna bila belum.**

### 2.4 Permintaan tambahan selama percakapan
- Tutorial pemasangan sampai selesai.
- Zip siap coba.
- Tutorial upload ke Git dari awal sampai selesai.
- File uji kamera untuk pendaftaran wajah + tutorialnya.
- Petunjuk memakai **CMD** (bukan PowerShell).
- Dokumen konteks ini.

## 3. Lingkungan dan teknologi

| Item | Nilai |
|---|---|
| Laptop | Intel Core i3 Gen 12, RAM 8 GB, webcam bawaan |
| OS | Windows (pengguna memakai CMD) |
| Bahasa | Python 3.10 (disarankan) |
| Library | OpenCV, MediaPipe, DeepFace (Facenet512), Paho MQTT |
| IoT | ESP32 (PlatformIO), Mosquitto, Node-RED Dashboard 2.0 |

`requirements.txt` (tidak diubah dari versi pengguna):

```
opencv-python==4.10.0.84
mediapipe==0.10.14
deepface==0.0.93
tensorflow==2.15.1
tf-keras==2.15.0
numpy==1.26.4
paho-mqtt==1.6.1
Pillow
```

Catatan: `paho-mqtt` sengaja tetap 1.6.1 (versi 2.x mengubah API `Client`). Di sandbox uji, `mediapipe==0.10.14` tidak tersedia; pengujian memakai 0.10.15 (API `mp.solutions` yang dipakai sama, tetapi belum diuji pada 0.10.14).

## 4. Struktur proyek

### 4.1 Zip asli yang diunggah (`..._STRUKTUR_SESI14.zip`)
```
Gerbang_Security_IoT_Terintegrasi/
  README.txt
  Python/  config.py, face_engine.py, gesture_engine.py, main_security.py, requirements.txt, dataset/wajah/, models/
  PlatformIO/SESI14/  platformio.ini, include/ (app_config.h, secrets.h, mqtt_manager.h, wifi_manager.h), src/ (main.cpp, mqtt_manager.cpp, wifi_manager.cpp)
  Node-RED/Gerbang-Security-Dashboard-2.0-FIXED.json
```

### 4.2 Paket V2 (hasil perbaikan)
```
Gerbang_Security_IoT_Terintegrasi_V2/
  README.txt, PANDUAN_PEMASANGAN.md, CATATAN_PERUBAHAN.md
  Python/
    config.py            (ditambah; nilai lama dipertahankan)
    face_engine.py       (DIGANTI)
    main_security.py     (DIGANTI)
    pipeline.py          (BARU: CameraThread + FaceWorker)
    migrate_dataset.py   (BARU: migrasi aman)
    gesture_engine.py    (diperbarui: THUMBS_UP + OPEN_PALM, deteksi berbasis sudut sendi)
    test_kamera_pendaftaran.py (BARU, dikirim terpisah)
    setup_windows.bat, jalankan_windows.bat (BARU, belum diuji di Windows)
    requirements.txt     (TIDAK diubah)
    dataset/wajah/, models/
  Node-RED/
    Gerbang-Security-Dashboard-2.0-V2.json (BARU)
    Gerbang-Security-Dashboard-2.0-FIXED.json (lama, cadangan)
  PlatformIO/SESI14/ (TIDAK diubah)
```

## 5. Hasil analisis kode asli

### 5.1 Penyebab wajah tidak dikenali saat menoleh
1. Pendaftaran memakai Haar cascade *frontal* (`haarcascade_frontalface_default`) dan mengambil 12 foto berurutan dalam sekitar 1 detik: hanya wajah depan dan hampir kembar.
2. `train_database` memakai satu embedding rata-rata (`np.mean`) per orang.
3. Pengenalan memakai `DeepFace.represent(..., detector_backend="opencv")` (Haar). Saat menoleh, wajah tidak terdeteksi, hasil `(None, None)` dianggap "tidak dikenal" dan memicu `ANOMALY_UNKNOWN_FACE`. Ruangan kosong pun memicu anomali tiap 5 detik.
4. Keputusan dari satu frame, tanpa voting/margin; identitas lama dipakai sampai pengecekan berikutnya.
5. **Urutan warna tidak konsisten (terukur):** foto pendaftaran dibaca dari file (BGR benar), frame live dikirim dalam RGB ke DeepFace yang menganggap BGR. Pada satu foto uji, jarak embedding akibat ini sekitar 0.045 (vs 0.011 bila konsisten).

### 5.2 Penyebab FPS turun
1. `DeepFace.represent` dipanggil sinkron di loop utama tiap `FACE_CHECK_INTERVAL = 1.0` detik pada frame penuh, sehingga `camera.read()` dan `imshow` berhenti.
2. Setiap pendaftaran, `train_database()` menghitung ulang embedding semua foto semua anggota di thread utama.
3. Resolusi/backend kamera tidak diatur; MediaPipe Hands berkompleksitas default.

### 5.3 Bug dan temuan lain
- `enroll_from_camera` memakai variabel `camera` yang tidak ada di scopenya (`NameError` saat pendaftaran lewat dashboard).
- `id_anggota` tidak dipakai; folder dataset memakai nama; tidak ada subfolder pose.
- Python tidak pernah mengirim `ACCESS_DENIED` ke ESP32, padahal firmware mendukungnya.
- Fitur hapus anggota **belum ada** (Node-RED maupun Python).
- Node-RED: setiap pesan menimpa semua kartu (mis. `python/status` menimpa kartu gerbang dengan "Menunggu data..."); status "Tidak dikenal" tercatat sebagai anomali tiap detik; tabel anggota hanya di memori flow.

## 6. Rancangan V2

### 6.1 Arsitektur thread
- `CameraThread` (`pipeline.py`): **satu-satunya pemilik kamera**; hanya menyimpan frame terbaru (640x480, buffer 1, backend DSHOW, MJPG).
- `FaceWorker` (`pipeline.py`): thread terpisah; memuat model sekali; Face Mesh/pose sekitar 10x per detik; embedding + pencocokan sekitar 2-3x per detik (1x per detik saat sudah terverifikasi); menjalankan sesi pendaftaran.
- Thread utama (`main_security.py`): tampilan OpenCV, gestur (hanya bila terverifikasi), MQTT, perintah admin.
- Semua thread berhenti lewat `threading.Event` dan `join()`.

### 6.2 Deteksi wajah, pose, dan crop
- MediaPipe Face Mesh (frame diperkecil ke lebar 320) memberi landmark; `solvePnP` dengan 6 titik (hidung, dagu, sudut mata, sudut mulut) memberi yaw/pitch.
- Konvensi: **yaw positif = menoleh ke KIRI pengguna; pitch positif = mendongak ke ATAS**. Saklar `FLIP_YAW`/`FLIP_PITCH` tersedia bila terbalik.
- Pitch absolut dari model wajah generik bisa bias; karena itu pendaftaran memakai **patokan pose depan milik pengguna** (selisih sudut), dan gerbang pitch absolut dilonggarkan.
- `align_crop`: mata diluruskan, crop persegi 160x160 lewat satu kali `warpAffine`.
- Embedding Facenet512 (DeepFace) memakai `detector_backend="skip"`. **Temuan penting:** mode `skip` membalik channel sekali lagi, sehingga crop dikirim dalam urutan RGB agar model menerima urutan sama dengan jalur deteksi normal (jarak ke jalur normal 0.066 vs 0.130 bila BGR).

### 6.3 Database multi-embedding
- `models/embeddings_v2.pkl` (file lama `embeddings.pkl` tidak disentuh): semua embedding tiap anggota disimpan.
- Skor anggota = rata-rata `FACE_MATCH_TOPK` (3) jarak cosine terkecil. Diterima bila skor <= `FACE_DISTANCE_THRESHOLD` (0.30) dan unggul dari anggota kedua minimal `FACE_MATCH_MARGIN` (0.04) bila ada lebih dari satu anggota.

### 6.4 Verifikasi stabil (`IdentityVerifier`)
- Status: `NO_FACE`, `VERIFYING`, `VERIFIED`, `UNKNOWN` (+ `LOADING`, `ENROLL`, `NO_MEMBERS`, `ERROR` dari worker).
- `VERIFIED` bila minimal 3 dari 5 hasil terakhir cocok dengan anggota yang sama; bertahan selama ada konfirmasi dalam `VERIFY_TTL` (3 detik).
- `UNKNOWN` bila 3 penolakan beruntun pada wajah yang terlihat jelas. Wajah tidak ada atau pose di luar batas dihitung **netral**, bukan "tidak dikenal".

### 6.5 Pendaftaran multi-sudut (`EnrollmentSession`)
- Urutan: depan -> kiri -> kanan -> atas -> bawah; 5 foto per pose (25 total).
- Foto disimpan hanya bila: pose sesuai (selisih dari patokan depan), tepat satu wajah, lebar wajah >= 110 px, cukup tajam dan terang, jeda >= 0.6 detik.
- Pose yang tidak tercapai dalam 40 detik dilewati; pendaftaran tetap jadi bila sampel depan cukup (minimal 3).
- Embedding dihitung di thread worker setelah semua foto terkumpul (kamera tetap berjalan).
- Yang disimpan: crop wajah 160x160 yang sudah diluruskan, bukan frame penuh.

### 6.6 Struktur dataset V2
```
dataset/wajah/<id_anggota>/<front|left|right|up|down>/*.jpg
dataset/wajah/<id_anggota>/meta.json
dataset/_trash/<id>_<waktu>/        <- hasil "hapus anggota" (dipindahkan, bukan dihapus)
dataset/_legacy/<nama>_<waktu>/     <- folder lama setelah migrasi
backup_<tanggal>/                   <- backup penuh dari migrate_dataset.py
```
ID dibersihkan dengan `safe_id` (huruf, angka, `_`, `-`). Pendaftaran ditolak bila ID sudah ada (hapus anggota dulu).

### 6.7 Migrasi aman (`migrate_dataset.py`)
1. Backup seluruh `dataset/` dan `models/embeddings.pkl` ke `backup_<tanggal>/` (tidak pernah menimpa).
2. Tanya ID untuk tiap folder lama (atau `--map map.json`).
3. Salin foto ke `dataset/wajah/<id>/front/`; pindahkan folder lama ke `dataset/_legacy/`.
4. Bangun `embeddings_v2.pkl`. `--rebuild` hanya menghitung ulang embedding.
Foto lama hanya frontal, jadi anggota sebaiknya didaftarkan ulang agar multi-sudut.

### 6.8 Alur akses
- Wajah terverifikasi -> gestur diproses -> jempol ke atas stabil 4 frame (+ cooldown 3 detik) -> `ACCESS_GRANTED` (event + perintah ESP32).
- Wajah terverifikasi -> gestur diproses -> telapak terbuka stabil 6 frame (+ cooldown 3 detik) -> `ACCESS_CLOSED` (event) + `GATE_CLOSE` ke ESP32.
- Wajah terlihat tetapi tidak dikenal -> `ANOMALY_UNKNOWN_FACE` (event) + `ACCESS_DENIED` ke ESP32 (cooldown 5 detik).
- Tidak ada wajah -> tidak ada anomali.
- Opsional: `ESP32_RESET_AFTER` > 0 mengirim `GATE_CLOSE` setelah GRANTED/DENIED. Jika telapak terbuka dipakai, biarkan 0 agar gerbang bertahan terbuka sampai gestur tutup.

## 7. MQTT

Broker: `127.0.0.1:1883` (Mosquitto). Prefix: `gerbang`.

| Topic | Arah | Isi |
|---|---|---|
| `gerbang/admin/register` | Node-RED -> Python | `{"command":"register_member","nama":"..","id_anggota":".."}` |
| `gerbang/admin/register/status` | Python -> | `success`/`failed` (lama); baru: `in_progress`, `cancelled` |
| `gerbang/python/status` | Python -> | tiap 1 detik: `face_status`, `name`, `gesture_status`, `camera_status`, `gate_status`; baru: `state`, `id_anggota`, `camera_fps`, `recognition_ms` |
| `gerbang/python/event` | Python -> | `ACCESS_GRANTED` / `ACCESS_CLOSED` / `ANOMALY_UNKNOWN_FACE` |
| `gerbang/esp32/command` | Python -> ESP32 | teks: `ACCESS_GRANTED`, `ACCESS_DENIED` (baru), `GATE_CLOSE` (opsional / gestur telapak terbuka) |
| `gerbang/esp32/status` | ESP32 -> | `{"device","esp32_status":"ONLINE","gate_status":".."}` (retained) |
| **Baru** `gerbang/admin/delete` | Node-RED -> Python | `{"command":"delete_member","id_anggota":".."}` |
| **Baru** `gerbang/admin/delete/status` | Python -> | `success`/`failed` |
| **Baru** `gerbang/admin/members` | Python -> | daftar anggota sesuai dataset (retained) |

Topic lama tidak diganti nama. Perubahan perilaku yang disengaja: `ACCESS_DENIED` kini dikirim ke ESP32 (`SEND_DENIED_TO_ESP32`), `ACCESS_GRANTED` punya cooldown (`GRANT_COOLDOWN`), dan `FACE_CHECK_INTERVAL` kini jeda pengenalan di thread terpisah (0.4 detik).

### Perubahan Node-RED (V2)
- Parser berbasis topic: kartu tidak lagi saling menimpa; gema perintah diabaikan.
- Riwayat anomali hanya mencatat event nyata.
- Tabel anggota sinkron dengan dataset Python (lewat `gerbang/admin/members`); progres pendaftaran ditampilkan.
- Kartu kamera di header Admin/Monitoring menampilkan pratinjau MJPEG langsung dari Python (`http://<host>:8081/video`), dengan teks cadangan bila server belum aktif.
- Status gerbang memakai `gerbang/esp32/status` (retained) bila ada; jika belum, memakai `gate_status` dari `gerbang/python/status` ditambah keterangan `ESP32 belum terhubung`.
- Widget **Status Gerbang / ESP32** berbentuk kartu visual: ikon gerbang SVG dengan dua daun yang membuka/menutup sesuai status (`Terbuka` hijau, `Peringatan` merah, menunggu data abu-abu).
- Form **Hapus Anggota** baru.
- Divalidasi: struktur JSON dan kode function dijalankan di Node.js. Impor ke Node-RED Dashboard 2.0 sungguhan **belum** diuji.

## 8. Parameter `config.py`

| Kelompok | Parameter (nilai awal) |
|---|---|
| MQTT | `MQTT_HOST="127.0.0.1"`, `MQTT_PORT=1883`, `TOPIC_PREFIX="gerbang"` |
| Pengenalan | `FACE_DISTANCE_THRESHOLD=0.30`, `FACE_CHECK_INTERVAL=0.4`, `FACE_CHECK_INTERVAL_VERIFIED=1.0`, `FACE_MATCH_TOPK=3`, `FACE_MATCH_MARGIN=0.04` |
| Verifikasi | `VERIFY_WINDOW=5`, `VERIFY_REQUIRED=3`, `VERIFY_TTL=3.0`, `UNKNOWN_CONFIRM_COUNT=3` |
| Batas pengenalan | `RECOG_MAX_YAW=50`, `RECOG_MAX_PITCH=60`, `RECOG_MIN_FACE_PX=90`, `MIN_SHARPNESS=15`, `MIN_BRIGHTNESS=40`, `MAX_BRIGHTNESS=235` |
| Pendaftaran | `ENROLL_POSES=[front,left,right,up,down]`, `ENROLL_SAMPLES_PER_POSE=5`, `ENROLL_POSE_TIMEOUT=40`, `ENROLL_MIN_INTERVAL=0.6`, `ENROLL_YAW_MIN=20`, `ENROLL_YAW_MAX=65`, `ENROLL_PITCH_MIN=12`, `ENROLL_PITCH_MAX=45`, `ENROLL_OFFAXIS_MAX=18`, `ENROLL_FRONT_YAW_MAX=12`, `ENROLL_FRONT_PITCH_MAX=45`, `ENROLL_MIN_FACE_PX=110` |
| Performa | `CAMERA_INDEX=0`, `CAMERA_WIDTH=640`, `CAMERA_HEIGHT=480`, `CAMERA_BACKEND="dshow"`, `CAMERA_FOURCC="MJPG"`, `FACE_DETECT_WIDTH=320`, `FACE_MESH_INTERVAL=0.10`, `TF_THREADS=2`, `GESTURE_EVERY_N_FRAMES=1` |
| Gestur & akses | `GESTURE_STABLE_FRAMES=4`, `GESTURE_CLOSE_STABLE_FRAMES=6`, `GRANT_COOLDOWN=3.0`, `CLOSE_COOLDOWN=3.0`, `SEND_DENIED_TO_ESP32=True`, `DENIED_COOLDOWN=5.0`, `ESP32_RESET_AFTER=0.0` |
| Tampilan | `SHOW_WINDOW=True`, `SHOW_DEBUG=True`, `FLIP_YAW=False`, `FLIP_PITCH=False` |
| Pratinjau dashboard | `PREVIEW_ENABLED=True`, `PREVIEW_HOST="0.0.0.0"`, `PREVIEW_PORT=8081`, `PREVIEW_FPS=10`, `PREVIEW_QUALITY=70` |

Semua parameter baru punya nilai bawaan di kode, sehingga `config.py` lama tetap kompatibel.

## 9. Jendela kamera (window) dan tampilannya

| Jendela | Judul | Asal |
|---|---|---|
| Program utama V2 | `Gerbang Security - Face & Gesture` | `main_security.py` |
| Uji pendaftaran | `Uji Kamera Pendaftaran Wajah` | `test_kamera_pendaftaran.py` |
| (bukan dari V2) | `Kamera Gerbang Security` | `test_kamera.py` / `main_security.py` lama milik pengguna |

**Program utama:** kiri atas `WAJAH: ...` dan `GESTUR: ...`; kotak wajah (dicerminkan) berwarna hijau (dikenali), merah (tidak dikenal), oranye (memverifikasi); baris debug `cam .. fps | tampil .. fps | yaw .. pitch .. | jarak ..`. Saat pendaftaran, panel bawah menampilkan instruksi, hint, bilah progres, dan hitungan per pose. Tombol: **Q** keluar, **C** batalkan pendaftaran.

**Skrip uji:** awalnya "Memuat model..." (kamera dan penunjuk sudut sudah aktif); penunjuk horizontal (yaw) dan vertikal (pitch) dengan zona target hijau; panel pendaftaran di bawah; setelah selesai berubah menjadi **UJI PENGENALAN** dengan status dan nilai `jarak`. Tombol: **Q** keluar, **R** ulang, **C** batal. Saat keluar, ringkasan kalibrasi disimpan di `dataset_uji/<tanggal_jam>/ringkasan.txt`.

Teks di jendela hanya ASCII (keterbatasan font OpenCV).

## 10. Hasil pengujian

### Sudah diuji (sandbox Linux, Python 3.10, TF 2.15.1, DeepFace 0.0.93, MediaPipe 0.10.15, 1 core CPU, video dari satu foto wajah, Mosquitto sungguhan)
- Matematika pose (data sintetis): tanda dan besar yaw/pitch benar.
- Alignment stabil terhadap rotasi (jarak embedding 0.004); konsistensi warna embedding terhadap jalur normal DeepFace.
- Unit test database multi-embedding, verifikator (voting + TTL), dan sesi pendaftaran.
- **Alur penuh via MQTT:** wajah tak dikenal -> `ANOMALY_UNKNOWN_FACE` + `ACCESS_DENIED`; pendaftaran -> progres + `success` + daftar anggota retained; verifikasi -> `ACCESS_GRANTED`; hapus anggota -> foto ke `_trash`; berhenti bersih.
- Migrasi dataset lama: backup dibuat, foto dipindahkan (bukan dihapus), `embeddings.pkl` lama utuh, menjalankan ulang tidak melakukan apa-apa.
- Kelancaran (pembacaan frame di sandbox): dengan FaceWorker 29 fps, jeda maksimum 40 ms; pola lama (pengenalan sinkron di loop) 21,5 fps, jeda sampai 268 ms. Ini bukan angka laptop pengguna.
- Skrip uji kamera: berjalan headless dan dengan jalur tampilan jendela (frame ditangkap); panel pendaftaran tidak ikut tertangkap sehingga belum dilihat langsung.
- Kode function Node-RED di Node.js; struktur JSON valid.

### Belum diuji (perlu dicek pengguna)
- Webcam asli; **pendaftaran kiri/kanan/atas/bawah dengan kepala sungguhan** dan kebenaran arah yang dilaporkan (input uji hanya foto frontal).
- Akurasi dengan beberapa orang, kalibrasi threshold, FPS di i3 Gen 12.
- Windows (DSHOW/MJPG, file `.bat`), MediaPipe 0.10.14, Node-RED Dashboard 2.0 sungguhan, ESP32, gestur tangan sungguhan (pada uji gestur diganti stub).

## 11. Pemasangan dari nol (Windows, CMD)

### 11.1 Prasyarat
Python 3.10 (centang "Add python.exe to PATH" dan "py launcher"), Mosquitto, Node.js LTS + Node-RED (`npm install -g --unsafe-perm node-red`), VS Code + PlatformIO, internet (unduh model Facenet512 sekitar 95 MB sekali).
Cek Python: `py -3.10 --version`.

### 11.2 Mosquitto
1. Instal Mosquitto (sebagai Service).
2. Edit `C:\Program Files\mosquitto\mosquitto.conf` sebagai Administrator, tambahkan di bagian bawah:
   ```
   listener 1883
   allow_anonymous true
   ```
3. Restart layanan: `services.msc` -> Mosquitto Broker -> Restart (atau di CMD Administrator: `net stop mosquitto` lalu `net start mosquitto`).
4. Firewall (CMD Administrator):
   ```
   netsh advfirewall firewall add rule name="Mosquitto 1883" dir=in action=allow protocol=TCP localport=1883
   ```
5. Catat IPv4 laptop: `ipconfig`.
6. Uji (dua jendela CMD, folder `C:\Program Files\mosquitto`):
   ```
   mosquitto_sub -h 127.0.0.1 -t "gerbang/#" -v
   mosquitto_pub -h 127.0.0.1 -t "gerbang/tes" -m "halo"
   ```

### 11.3 Python
```
cd /d C:\Gerbang-Security\Python
py -3.10 -m venv .venv
.venv\Scripts\activate
python -m pip install --upgrade pip
pip install -r requirements.txt
python main_security.py
```
(`setup_windows.bat` melakukan langkah venv + install.) Pertama kali jalan: "Memuat model..." 10-60 detik, lalu terminal menulis `MQTT terhubung` dan `[face] Model siap.`

### 11.4 Migrasi dataset lama (jika ada foto lama)
```
python migrate_dataset.py
```
Atau dengan pemetaan ID: `python migrate_dataset.py --map map.json` (isi: `{"NamaFolderLama": "2023001"}`). Hitung ulang embedding saja: `python migrate_dataset.py --rebuild`.

### 11.5 Node-RED
1. `node-red`, buka `http://localhost:1880`.
2. Menu -> Manage palette -> Install -> `@flowfuse/node-red-dashboard`.
3. Menu -> Import -> `Node-RED\Gerbang-Security-Dashboard-2.0-V2.json` (hapus tab lama agar tidak dobel).
4. Pastikan node MQTT memakai `127.0.0.1:1883`, klik **Deploy**.
5. Dashboard: `http://localhost:1880/dashboard`.

### 11.6 ESP32 (PlatformIO, firmware tidak diubah)
1. VS Code -> Open Folder -> `PlatformIO\SESI14`.
2. Edit `include\secrets.h`: `WIFI_SSID`, `WIFI_PASSWORD`, `MQTT_HOST` = IPv4 laptop (bukan `127.0.0.1`).
3. Periksa pin LED/buzzer di `include\app_config.h`.
4. Upload lalu Monitor (115200). `mosquitto_sub` harus menampilkan `gerbang/esp32/status` dengan `"esp32_status":"ONLINE"`.

### 11.7 Urutan harian
Mosquitto (layanan) -> `node-red` -> nyalakan ESP32 -> `python main_security.py`.

### 11.8 Mendaftar anggota lewat dashboard
Halaman Admin: isi Nama dan ID/NIM -> **Kirim Pendaftaran** -> ikuti instruksi di jendela kamera (depan, kiri, kanan, atas, bawah). Hapus/daftar ulang: form **Hapus Anggota** (foto dipindahkan ke `dataset\_trash`).

## 12. Tutorial uji kamera pendaftaran (CMD)

Taruh `test_kamera_pendaftaran.py` di folder `Python` (sejajar `main_security.py`), tutup aplikasi lain yang memakai kamera (Zoom, Teams, dll.), pastikan internet aktif saat pertama kali.

```
cd /d C:\Gerbang-Security\Python
.venv\Scripts\activate
python test_kamera_pendaftaran.py
```

Opsi: `--kamera 1` (webcam lain), `--pose front` (hanya pose depan), `--sampel 3` (3 foto per pose), `--nama "Budi"`.

**Tahap 1, pendaftaran:** duduk 50-70 cm dari kamera, cahaya merata, satu wajah di frame. Gerakkan kepala **pelan** ke zona hijau pada penunjuk dan tahan sampai "OK, tahan posisi"; foto tersimpan otomatis.

| Pose | Gerakan |
|---|---|
| DEPAN | lurus ke kamera |
| KIRI | tengok ke kiri **Anda** (di layar wajah bergeser ke kiri) |
| KANAN | tengok ke kanan Anda |
| ATAS | angkat dagu |
| BAWAH | tundukkan kepala |

Hint umum: "Tengok lebih ke kiri/kanan", "Angkat dagu lebih tinggi / Tundukkan lebih rendah", "Terlalu jauh, kurangi sedikit", "Jaga dagu tetap sejajar", "Dekatkan wajah ke kamera", "Gambar kurang tajam", "Pencahayaan kurang/terlalu terang", "Hanya satu wajah dalam frame". Pose dilewati otomatis setelah 40 detik.

**Tahap 2, uji pengenalan** (otomatis setelah 25 foto): hadap lurus (harus DIKENALI, jarak < 0.30), menoleh kiri/kanan sampai sekitar 30-40 derajat, mendongak/menunduk, ubah cahaya/kacamata, lalu minta teman menghadap kamera (harus TIDAK DIKENAL, jarak jauh di atas 0.30).

**Selesai:** tekan **Q**. Ringkasan dicetak dan disimpan di `dataset_uji\<tanggal_jam>\ringkasan.txt`: sudut yang tercapai per pose, serta jarak pengenalan per sudut yaw (n, rata-rata, maks, persen diterima). Threshold yang aman ada di antara jarak maksimum Anda dan jarak minimum orang lain.

## 13. Git/GitHub (CMD)

Repo sebaiknya **Private** (data wajah).

```
git config --global user.name "Nama Anda"
git config --global user.email "email@anda.com"
```

Di GitHub: New repository, **Private**, jangan centang README/.gitignore/license. Salin URL-nya.

`.gitignore` di folder utama proyek:
```
.venv/
__pycache__/
*.pyc
Python/dataset/
Python/models/
Python/backup_*/
Python/dataset_uji/
PlatformIO/SESI14/include/secrets.h
.pio/
.vscode/
```

Buat contoh rahasia (isi dengan placeholder `NAMA_WIFI`, `PASSWORD_WIFI`, jangan data asli):
```
copy PlatformIO\SESI14\include\secrets.h PlatformIO\SESI14\include\secrets.h.example
```

Commit dan push pertama (baca `git status` dulu; pastikan tidak ada `secrets.h`, `.venv`, `dataset`, `dataset_uji`, `.pkl`):
```
git init
git branch -M main
git add .
git status
git commit -m "Versi awal: Gerbang Security IoT V2"
git remote add origin https://github.com/USERNAME/NAMA-REPO.git
git push -u origin main
```

Perubahan berikutnya: `git add .` -> `git commit -m "pesan"` -> `git push`. Unduh di komputer lain: `git clone URL`. Di sana buat ulang `secrets.h`, `.venv`, dan daftarkan ulang wajah.

Jika `secrets.h` terlanjur terunggah: ganti password Wi-Fi dan jalankan `git rm --cached PlatformIO/SESI14/include/secrets.h`, commit, push (riwayat lama tetap menyimpannya).

| Error | Solusi |
|---|---|
| `not a git repository` | `cd` ke folder proyek |
| `Author identity unknown` | atur `user.name` dan `user.email` |
| `src refspec main does not match any` | belum ada commit |
| `remote origin already exists` | `git remote set-url origin URL_BARU` |
| `rejected ... fetch first` | `git pull origin main --allow-unrelated-histories` lalu `git push` |
| Terminal meminta password | pakai Personal Access Token (izin `repo`) |

Status terkini: pengguna sudah menjalankan `git add .` dan `git status` dengan hasil yang benar (tidak ada `secrets.h`, `.venv`, `dataset`, `models`, `.pkl`; `secrets.h.example` ikut).

## 14. Kalibrasi dan pemecahan masalah

| Gejala | Tindakan (`config.py`) |
|---|---|
| Anggota sah ditolak / lama memverifikasi | Lihat `jarak` Anda; naikkan `FACE_DISTANCE_THRESHOLD` sedikit (mis. 0.34); daftar ulang dengan cahaya lebih baik |
| Orang lain diterima | Turunkan threshold (mis. 0.26), naikkan `FACE_MATCH_MARGIN`, atau `VERIFY_REQUIRED=4` |
| Menoleh jauh (>40 derajat) gagal | Batas wajar webcam; daftarkan dengan tengokan lebih lebar atau naikkan `RECOG_MAX_YAW` |
| Kiri/kanan terbalik | `FLIP_YAW=True` |
| Atas/bawah terbalik | `FLIP_PITCH=True` |
| Pose kiri/kanan sulit | Turunkan `ENROLL_YAW_MIN` (mis. 15) |
| Pose atas/bawah sulit | Turunkan `ENROLL_PITCH_MIN` (mis. 8) |
| FPS tampilan rendah | `GESTURE_EVERY_N_FRAMES=2`, `FACE_CHECK_INTERVAL=0.6`, `TF_THREADS=1`, tutup aplikasi berat |
| Kamera hitam / tidak terbuka | `CAMERA_BACKEND="msmf"` atau `"auto"`, `CAMERA_FOURCC=""`, tutup Zoom/Teams |
| Pratinjau kamera di dashboard kosong | Pastikan `main_security.py` berjalan (server `:8081`), buka `http://127.0.0.1:8081/health`; jika dashboard dibuka dari HP, buka port TCP 8081 di firewall dan gunakan `PREVIEW_HOST="0.0.0.0"` |
| "Gambar kurang tajam" terus | Bersihkan lensa; turunkan `MIN_SHARPNESS` (mis. 8) |
| Gerbang tidak menutup | `ESP32_RESET_AFTER=5.0` |
| `ModuleNotFoundError` | Aktifkan venv: `.venv\Scripts\activate` |
| Model gagal diunduh | Pastikan internet; berkas di `C:\Users\<nama>\.deepface\weights\facenet512_weights.h5` |
| pip tidak menemukan `mediapipe==0.10.14` | Ganti ke `0.10.15` atau `0.10.21` |
| Error `cv2` setelah instal | MediaPipe dapat membawa `opencv-contrib-python`; cek `pip list`; bila bentrok: `pip uninstall -y opencv-python opencv-contrib-python` lalu `pip install opencv-python==4.10.0.84` |
| Dashboard kosong | Cek titik hijau node MQTT, IP broker, dan `mosquitto_sub` |
| ESP32 tidak terhubung | `MQTT_HOST` = IPv4 laptop, firewall 1883, satu jaringan Wi-Fi |

## 15. Status terkini pengguna dan masalah yang terjadi

Dari dua screenshot pengguna:
- Jendela yang tampil berjudul **"Kamera Gerbang Security"** tanpa teks/penunjuk apa pun. Itu **bukan** jendela V2.
- Daftar file folder `Python` pengguna: `face_engine.py` (24,6 KB), `pipeline.py` (17,5 KB), `config.py`, `migrate_dataset.py`, `test_kamera_pendaftaran.py` (16,8 KB) tampak utuh. Namun **`main_security.py` hanya 2,59 KB** (diubah 12/14 1:35 PM), padahal V2 sekitar 14 KB (14.299 byte): file itu tertimpa file kecil lain. Ada juga `test_kamera.py` (860 byte) dan `test_mqtt.py` yang bukan dari paket V2; jendela "Kamera Gerbang Security" kemungkinan berasal dari salah satunya.

Tindakan yang disarankan (CMD):
```
cd /d C:\Gerbang-Security\Python
.venv\Scripts\activate
python test_kamera_pendaftaran.py
```
dan memulihkan `main_security.py` V2:
```
ren main_security.py main_security_lama.py
mkdir "%TEMP%\gerbang_v2"
tar -xf "C:\Users\NAMA\Downloads\Gerbang_Security_IoT_Terintegrasi_V2.zip" -C "%TEMP%\gerbang_v2"
copy "%TEMP%\gerbang_v2\Gerbang_Security_IoT_Terintegrasi_V2\Python\main_security.py" .
dir main_security.py
```
(atau `git checkout -- Python/main_security.py` bila V2 sudah ada di GitHub). Ukuran harus sekitar 14 KB.

Menunggu dari pengguna: hasil uji pertama (screenshot jendela "Uji Kamera Pendaftaran Wajah" atau pesan error CMD) dan isi `ringkasan.txt`.

## 16. Batasan keamanan

- Bukan setara Face ID: tidak ada sensor kedalaman/inframerah dan **tidak ada anti-spoofing**; foto atau layar ponsel dapat menipu sistem.
- Akurasi menurun pada sudut besar, cahaya buruk, atau kacamata berpantulan.
- Dengan satu anggota terdaftar, hanya threshold yang melindungi (tanpa pembanding margin).
- Prototipe pembelajaran; jangan jadi satu-satunya pengaman fisik. Jangan buka broker/dashboard ke internet tanpa autentikasi dan TLS. Data wajah adalah data pribadi: repo Git harus Private dan dataset tidak diunggah.

## 17. Langkah berikutnya

1. Pulihkan `main_security.py` V2 dan jalankan `test_kamera_pendaftaran.py`.
2. Selesaikan pendaftaran 5 pose; periksa apakah arah kiri/kanan dan atas/bawah benar (jika tidak, `FLIP_YAW`/`FLIP_PITCH`).
3. Uji pengenalan dengan Anda dan teman; kirim `ringkasan.txt` untuk menyetel threshold dan batas sudut.
4. Jalankan program utama bersama Mosquitto, Node-RED V2, dan ESP32; centang daftar uji di `PANDUAN_PEMASANGAN.md`.
5. Unggah ke GitHub (Private) setelah memastikan `.gitignore` benar.

## 18. Prompt untuk melanjutkan di chat baru

```
Konteks: proyek UAS "Gerbang Security IoT" (Python 3.10, OpenCV, MediaPipe 0.10.14,
DeepFace Facenet512, paho-mqtt 1.6.1, ESP32, Mosquitto, Node-RED Dashboard 2.0),
laptop i3 Gen 12 / 8 GB / webcam, Windows (pakai CMD).
Saya memakai paket V2: Python/{face_engine.py, pipeline.py (CameraThread + FaceWorker),
main_security.py, migrate_dataset.py, config.py, test_kamera_pendaftaran.py}.
Fitur: pendaftaran 5 pose (depan/kiri/kanan/atas/bawah, 5 foto per pose) dengan pose
dari MediaPipe Face Mesh + solvePnP, database multi-embedding (embeddings_v2.pkl),
verifikasi voting 3 dari 5, gestur hanya setelah terverifikasi, topic MQTT lama dipertahankan
(tambahan: gerbang/admin/delete, admin/delete/status, admin/members), ACCESS_DENIED ke ESP32.
Status: kode sudah diuji di sandbox dengan video foto frontal, belum dengan webcam/kepala sungguhan.
Masalah saya sekarang: <tulis di sini + tempel pesan error atau isi ringkasan.txt>.
Aturan: perbaiki program yang ada (jangan dari nol), jangan ganti topic MQTT, beri kode
lengkap per file beserta lokasinya, jangan klaim sudah diuji di perangkat saya.
```

---

## Lampiran: file yang dihasilkan di percakapan ini

| File | Keterangan |
|---|---|
| `Gerbang_Security_IoT_Terintegrasi_V2.zip` | Paket lengkap V2 (Python, Node-RED, PlatformIO, panduan) |
| `test_kamera_pendaftaran.py` | Skrip uji kamera + pendaftaran + pengenalan (data terpisah di `dataset_uji/`) |
| `KONTEKS_PROYEK_GERBANG_SECURITY.md` | Dokumen ini |
| Di dalam zip | `PANDUAN_PEMASANGAN.md`, `CATATAN_PERUBAHAN.md`, `README.txt` |
