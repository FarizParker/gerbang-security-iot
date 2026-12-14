# Panduan Pemasangan - Gerbang Security IoT V2

Panduan ini membawa Anda dari nol sampai sistem berjalan: Mosquitto, Python, Node-RED, ESP32, lalu pengujian.
Kerjakan berurutan. Estimasi: 45-60 menit (sebagian besar waktu menunggu unduhan).

Isi paket:

```
Gerbang_Security_IoT_Terintegrasi_V2/
  Python/          <- program utama (DIGANTI/DITAMBAH, lihat CATATAN_PERUBAHAN.md)
  Node-RED/        <- flow V2 (flow lama FIXED tetap ada sebagai cadangan)
  PlatformIO/      <- firmware ESP32 (TIDAK diubah)
  PANDUAN_PEMASANGAN.md, CATATAN_PERUBAHAN.md, README.txt
```

---

## 1. Prasyarat (Windows)

| Perangkat lunak | Catatan |
|---|---|
| Python **3.10** (64-bit) | python.org/downloads. Saat instalasi centang **"Add python.exe to PATH"** dan "py launcher". |
| Mosquitto MQTT Broker | mosquitto.org/download (Windows 64-bit). |
| Node.js LTS + Node-RED | nodejs.org lalu di terminal: `npm install -g --unsafe-perm node-red` |
| VS Code + ekstensi PlatformIO IDE | Untuk upload firmware ESP32. |
| Koneksi internet | Dibutuhkan **sekali** saat pertama jalan (unduh model Facenet512, +/- 95 MB). |

Cek versi Python: buka PowerShell, ketik `py -3.10 --version`.

## 2. Mosquitto (broker MQTT)

ESP32 berada di jaringan Wi-Fi, jadi broker harus bisa diakses dari luar laptop.

1. Instal Mosquitto (pilih "Service" bila ditawari).
2. Buka `C:\Program Files\mosquitto\mosquitto.conf` sebagai Administrator, tambahkan di bagian paling bawah:
   ```
   listener 1883
   allow_anonymous true
   ```
   (Cukup untuk jaringan lab/rumah. Jangan dibuka ke internet publik.)
3. Restart layanan: tekan `Win+R`, ketik `services.msc`, cari **Mosquitto Broker**, klik kanan -> Restart.
4. Izinkan port 1883 di firewall (PowerShell **Administrator**):
   ```
   netsh advfirewall firewall add rule name="Mosquitto 1883" dir=in action=allow protocol=TCP localport=1883
   ```
5. Catat IPv4 laptop: `ipconfig` -> "IPv4 Address" (mis. `192.168.1.10`). Dipakai di langkah ESP32.
6. Uji (dua jendela terminal, folder `C:\Program Files\mosquitto`):
   ```
   mosquitto_sub -h 127.0.0.1 -t "gerbang/#" -v
   mosquitto_pub -h 127.0.0.1 -t "gerbang/tes" -m "halo"
   ```
   Pesan `gerbang/tes halo` harus muncul di jendela pertama. Biarkan jendela `mosquitto_sub` terbuka, berguna untuk memantau.

## 3. Python

1. Salin folder `Python` ke laptop, misalnya `C:\Gerbang-Security\Python`.
2. Buka PowerShell di folder itu, lalu:
   ```
   py -3.10 -m venv .venv
   .venv\Scripts\activate
   python -m pip install --upgrade pip
   pip install -r requirements.txt
   ```
   Alternatif: klik dua kali `setup_windows.bat` (melakukan langkah yang sama). `requirements.txt` **tidak diubah** dari versi Anda.
   Unduhan TensorFlow cukup besar, tunggu sampai selesai tanpa error.
3. Periksa `config.py`:
   - `MQTT_HOST = "127.0.0.1"` (broker di laptop yang sama).
   - `CAMERA_INDEX = 0` (ganti 1 jika webcam eksternal).
   - Parameter lain sudah punya nilai awal yang masuk akal; penjelasannya ada di bagian 9.
4. **Jalankan pertama kali** (internet harus aktif):
   ```
   python main_security.py
   ```
   - Jendela kamera langsung muncul dengan tulisan **"Memuat model..."**. Ini normal: model Facenet512 diunduh dan dimuat di thread terpisah (10-60 detik; kamera tetap lancar).
   - Di terminal akan muncul `MQTT terhubung` dan `[face] Model siap.`
   - Setelah siap, tulisan berubah menjadi **"Belum ada anggota"**. Lanjut ke langkah 5-8, lalu daftarkan anggota di bagian 7.
   - Tombol di jendela kamera: **Q** keluar, **C** batalkan pendaftaran yang sedang berjalan.
   - Pratinjau kamera untuk dashboard aktif di `http://<ip-laptop>:8081/video` (server MJPEG ringan dari Python, terpisah dari MQTT).

> Jika kamera tidak mau terbuka/hitam: ubah `CAMERA_BACKEND` di `config.py` menjadi `"msmf"` atau `"auto"`; ubah `CAMERA_FOURCC` menjadi `""`.

### 3a. Migrasi dataset lama (hanya jika Anda sudah punya foto anggota dari versi lama)

Folder lama berbentuk `dataset\wajah\<nama>\foto.jpg`. Struktur baru memakai ID anggota dan subfolder pose. Migrasi **tidak menghapus apa pun**:

```
python migrate_dataset.py
```

Program akan: (1) membuat `backup_<tanggal>\` berisi salinan seluruh `dataset\` dan `models\embeddings.pkl`; (2) menanyakan ID anggota untuk tiap folder lama; (3) menyalin foto ke `dataset\wajah\<id>\front\` dan memindahkan folder lama ke `dataset\_legacy\`; (4) membuat embedding baru di `models\embeddings_v2.pkl`. File `embeddings.pkl` lama tidak disentuh.
Untuk ID otomatis tanpa ditanya: buat `map.json` berisi `{"NamaFolderLama": "2023001"}` lalu `python migrate_dataset.py --map map.json`.

Foto lama hanya frontal, jadi pengenalan sudut baru akan baik setelah orangnya **didaftarkan ulang** lewat dashboard (hapus anggota lama dulu, lihat bagian 7).
Jika dataset Anda masih kosong, lewati langkah ini.

## 4. Node-RED

1. Jalankan: `node-red` (biarkan terminal terbuka). Buka `http://localhost:1880`.
2. Pasang Dashboard 2.0: menu (kanan atas) -> **Manage palette** -> tab **Install** -> cari `@flowfuse/node-red-dashboard` -> Install.
3. Menu -> **Import** -> pilih `Node-RED\Gerbang-Security-Dashboard-2.0-V2.json` -> Import.
   (Jika sebelumnya sudah ada flow lama, hapus tab lama dahulu agar tidak dobel.)
4. Klik dua kali node MQTT mana pun -> ikon pensil di samping Server: pastikan **127.0.0.1 : 1883**.
5. Klik **Deploy**. Node MQTT harus menampilkan titik hijau "connected".
6. Buka dashboard: `http://localhost:1880/dashboard` (halaman Admin dan Monitoring).

Yang berubah di flow V2: kartu status tidak lagi saling menimpa, riwayat anomali hanya mencatat event nyata (bukan setiap detik), tabel anggota sinkron dengan dataset Python, ada progres pendaftaran, dan ada form **Hapus Anggota**. Topic lama tidak diganti.

## 5. ESP32 (PlatformIO)

Firmware **tidak diubah**. Cukup:

1. VS Code -> **File -> Open Folder** -> `PlatformIO\SESI14`.
2. Edit `include\secrets.h`: isi `WIFI_SSID`, `WIFI_PASSWORD`, dan `MQTT_HOST` dengan IPv4 laptop (langkah 2.5). Jangan `127.0.0.1`.
3. Periksa pin LED dan buzzer di `include\app_config.h` sesuai rangkaian Anda.
4. Colok ESP32 -> klik ikon PlatformIO -> **Upload**, lalu **Monitor** (115200).
5. Di Serial Monitor harus muncul koneksi Wi-Fi dan MQTT. Pada `mosquitto_sub` muncul `gerbang/esp32/status` berisi `"esp32_status":"ONLINE"`.

Hal baru: saat wajah **tidak dikenal**, Python sekarang mengirim `ACCESS_DENIED` ke `gerbang/esp32/command` (firmware Anda sudah mendukungnya), sehingga LED merah/buzzer bekerja. Jika tidak diinginkan: `SEND_DENIED_TO_ESP32 = False` di `config.py`.

## 6. Urutan menjalankan sehari-hari

1. Mosquitto (otomatis sebagai layanan) -> 2. `node-red` -> 3. ESP32 dinyalakan -> 4. `python main_security.py` (atau `jalankan_windows.bat`).

## 7. Mendaftarkan anggota (multi-sudut)

1. Pastikan jendela kamera menampilkan "Siap/Belum ada anggota" (model sudah dimuat).
2. Buka dashboard **Admin**, isi **Nama** dan **ID/NIM**, klik **Kirim Pendaftaran**.
3. Lihat jendela kamera. Panel bawah menampilkan instruksi dan hitungan sampel:
   **DEPAN -> KIRI -> KANAN -> ATAS -> BAWAH**, 5 foto per posisi (25 foto).
4. Cara yang benar:
   - Duduk sekitar 50-70 cm dari kamera, wajah terang merata (jangan membelakangi jendela).
   - Gerakkan kepala **pelan**, sampai petunjuk berubah menjadi "OK, tahan posisi". Foto otomatis tersimpan; jangan bergerak tiba-tiba.
   - "KIRI" = ke arah kiri **Anda** (di tampilan cermin, wajah bergeser ke kiri layar).
   - Hanya boleh satu wajah di dalam frame.
   - Posisi yang tidak tercapai dalam 40 detik dilewati; pendaftaran tetap jadi selama sampel depan cukup.
5. Setelah selesai, dashboard menampilkan "Pendaftaran berhasil" dan nama muncul di tabel. Foto ada di `Python\dataset\wajah\<ID>\<front|left|right|up|down>\`.
6. Tekan **C** di jendela kamera untuk membatalkan (foto sebagian dipindahkan ke `dataset\_trash`).

**Hapus anggota / daftar ulang**: di halaman Admin gunakan form **Hapus Anggota** (isi ID). Foto **dipindahkan** ke `Python\dataset\_trash\<ID>_<waktu>\`, bukan dihapus. Setelah itu ID boleh didaftarkan lagi.

## 8. Daftar uji (centang sendiri; saya tidak dapat menguji di laptop Anda)

- [ ] **FPS**: pada jendela kamera, baris bawah menampilkan `cam .. fps | tampil .. fps`. Saat model aktif dan ada wajah, `tampil` tetap stabil (tanpa tersendat tiap detik). Catat angkanya.
- [ ] **Pendaftaran**: 25 sampel tercatat, semua pose lengkap, tidak ada error di terminal.
- [ ] **Dikenali lurus**: wajah menghadap depan -> "Dikenali: <nama>" dalam sekitar 1-2 detik.
- [ ] **Dikenali menoleh**: tengok pelan ke kiri/kanan sekitar 25-35 derajat dan angkat/tunduk -> tetap "Dikenali".
- [ ] **Orang lain**: minta teman yang belum terdaftar menghadap kamera -> "Tidak dikenal", event `ANOMALY_UNKNOWN_FACE` muncul di dashboard, LED merah/buzzer ESP32 aktif. Catat nilai `jarak` miliknya dan milik Anda (lihat bagian 9).
- [ ] **Gestur terkunci**: saat tidak dikenali, jempol ke atas dan telapak terbuka tidak berpengaruh ("GESTUR: LOCKED").
- [ ] **Buka gerbang**: saat dikenali, jempol ke atas (tahan sekitar 0,2 detik) -> `ACCESS_GRANTED` di dashboard, LED hijau ESP32, dan jendela kamera menampilkan hint `THUMBS_UP: buka | OPEN_PALM: tutup`.
- [ ] **Tutup gerbang**: saat masih dikenali, telapak terbuka menghadap kamera (tahan sekitar 0,3 detik) -> event `ACCESS_CLOSED` di dashboard, `GATE_CLOSE` terkirim, LED kuning ESP32.
- [ ] **Tanpa wajah**: ruangan kosong -> status "Tidak ada wajah" dan TIDAK ada anomali.
- [ ] **Pratinjau dashboard**: kartu kamera di header Admin/Monitoring menampilkan video langsung (bukan ilustrasi), label `● LIVE`, dan status gerbang terisi (`Tertutup • ESP32 belum terhubung` sebelum ESP32 online).
- [ ] **MQTT**: `mosquitto_sub -t "gerbang/#" -v` menampilkan `python/status` tiap detik, `python/event`, `esp32/command`, `esp32/status`.
- [ ] **Tutup program**: tekan Q; terminal menulis "Program berhenti." dan proses benar-benar selesai.

## 9. Kalibrasi dan pemecahan masalah (semua di `Python\config.py`)

Baris debug di jendela kamera menampilkan `yaw`, `pitch`, `jarak`. **`jarak`** adalah jarak cosine ke anggota terdekat: makin kecil makin mirip.

| Gejala | Ubah |
|---|---|
| Anggota sah sering "Memverifikasi..." / ditolak | Lihat `jarak` Anda. Jika sering 0.30-0.38, naikkan `FACE_DISTANCE_THRESHOLD` sedikit (mis. 0.34). Daftar ulang dengan cahaya lebih baik juga membantu. |
| Orang lain diterima | Turunkan `FACE_DISTANCE_THRESHOLD` (mis. 0.26), naikkan `FACE_MATCH_MARGIN`, atau naikkan `VERIFY_REQUIRED` ke 4. |
| Hanya menoleh jauh (>40 derajat) gagal | Normal; batas realistis webcam. Daftarkan dengan sudut agak lebar, atau naikkan `RECOG_MAX_YAW` (hasil bisa kurang akurat). |
| Petunjuk **kiri/kanan terbalik** saat pendaftaran | `FLIP_YAW = True` |
| Petunjuk **atas/bawah terbalik** | `FLIP_PITCH = True` |
| Pose atas/bawah sulit tercapai | Turunkan `ENROLL_PITCH_MIN` (mis. 8). |
| Pose kiri/kanan sulit tercapai | Turunkan `ENROLL_YAW_MIN` (mis. 15). |
| FPS tampilan masih rendah | `GESTURE_EVERY_N_FRAMES = 2`; `CAMERA_WIDTH/HEIGHT = 640/480` (jangan lebih besar); `FACE_CHECK_INTERVAL = 0.6`; `TF_THREADS = 1`; tutup aplikasi berat lain. |
| Kamera hitam / FPS kamera rendah | `CAMERA_BACKEND = "msmf"` atau `"auto"`; `CAMERA_FOURCC = ""`; perbaiki pencahayaan (kamera menurunkan FPS di tempat gelap). |
| "Gambar kurang tajam" terus | Bersihkan lensa; turunkan `MIN_SHARPNESS` (mis. 8). |
| Gerbang ESP32 tidak menutup otomatis | Tutup dengan gestur telapak terbuka (`OPEN_PALM`). Bila ingin menutup otomatis juga, isi `ESP32_RESET_AFTER = 5.0` agar Python mengirim `GATE_CLOSE` 5 detik kemudian. |
| Telapak terbuka tidak terbaca | Pastikan seluruh telapak dan ibu jari terlihat kamera, jarak sekitar 0,5-1 m, dan cahaya cukup. Naikkan/ turunkan `GESTURE_CLOSE_STABLE_FRAMES` (6) bila terlalu sensitif atau terlalu lama. |
| `ModuleNotFoundError` | Venv belum aktif: jalankan `.venv\Scripts\activate` lalu coba lagi. |
| Model gagal diunduh | Pastikan internet aktif, jalankan ulang. Berkas tersimpan di `C:\Users\<nama>\.deepface\weights\facenet512_weights.h5`. |
| pip tidak menemukan `mediapipe==0.10.14` | Ganti baris itu menjadi `mediapipe==0.10.15` (atau 0.10.21). Kode memakai API `mp.solutions` yang sama. |
| Error terkait `cv2` setelah instal | MediaPipe dapat membawa `opencv-contrib-python`. Jalankan `pip list`; bila ada keduanya dan bermasalah: `pip uninstall -y opencv-python opencv-contrib-python` lalu `pip install opencv-python==4.10.0.84`. |
| Dashboard tidak menerima data | Periksa titik hijau node MQTT, IP broker, dan `mosquitto_sub`. |
| Pratinjau kamera di dashboard kosong / "PRATINJAU OFFLINE" | Jalankan `python main_security.py` (server `:8081`), uji `http://127.0.0.1:8081/health`. Dari HP/LAN: buka port TCP 8081 di firewall, pastikan `PREVIEW_HOST="0.0.0.0"`. |
| ESP32 tidak terhubung | `MQTT_HOST` harus IPv4 laptop; firewall port 1883; laptop dan ESP32 satu Wi-Fi. |

## 10. Batasan yang perlu Anda ketahui

- Ini **bukan** setara Face ID: webcam biasa tidak punya sensor kedalaman/inframerah. Foto atau layar ponsel yang menampilkan wajah dapat menipu sistem (tidak ada liveness detection).
- Pengenalan saat menoleh jauh lebih baik dibanding versi lama, tetapi tetap menurun pada sudut besar, cahaya buruk, atau kacamata berpantulan.
- Prototipe pembelajaran; jangan dipakai sebagai satu-satunya pengaman fisik. Jangan membuka broker/dashboard ke internet tanpa autentikasi dan TLS.
