# Catatan Perubahan V2 (hasil analisis + perbaikan)

## A. Penyebab masalah di kode lama (dari membaca dan menguji kode Anda)

**Wajah tidak dikenali saat menoleh**
1. Pendaftaran memakai Haar cascade *frontal* dan mengambil 12 foto berurutan dalam sekitar 1 detik: hanya wajah depan, nyaris kembar.
2. `train_database` memakai **satu embedding rata-rata** per orang (`np.mean`).
3. Pengenalan juga memakai detektor Haar via DeepFace (`detector_backend="opencv"`). Saat kepala menoleh wajah tidak terdeteksi -> hasilnya `(None, None)` -> dianggap "tidak dikenal" -> memicu `ANOMALY_UNKNOWN_FACE`. Ruangan kosong pun memicu anomali tiap 5 detik.
4. Keputusan dari satu frame, tanpa voting/margin, dan identitas lama dipakai sampai pengecekan berikutnya.
5. **Urutan warna tidak konsisten (terukur)**: foto pendaftaran dibaca dari file (BGR benar), tetapi frame live dikirim dalam RGB ke DeepFace yang mengasumsikan BGR. Pada satu foto uji, jarak embedding akibat ini +/- 0.045 (vs 0.011 bila konsisten), tergeser mendekati threshold 0.30.

**FPS turun**
1. `DeepFace.represent` dipanggil langsung di loop utama tiap 1 detik pada frame penuh -> kamera dan `imshow` berhenti selama inferensi.
2. Setiap pendaftaran, `train_database()` menghitung ulang embedding semua foto semua anggota di thread utama.
3. Resolusi/backend kamera tidak diatur; MediaPipe Hands memakai kompleksitas default.

**Bug lain**
- `enroll_from_camera` memakai variabel `camera` yang tidak ada di scopenya (`NameError` saat pendaftaran dari dashboard).
- `id_anggota` tidak dipakai; folder dataset memakai nama.
- Python tidak pernah mengirim `ACCESS_DENIED` ke ESP32 padahal firmware mendukungnya.
- Node-RED: tiap pesan menimpa semua kartu (`python/status` menimpa kartu gerbang dengan "Menunggu data..."), status "Tidak dikenal" tercatat sebagai anomali tiap detik, tabel anggota hanya di memori. Fitur hapus anggota **belum ada** sebelumnya.

## B. File yang diganti / ditambah

| File | Lokasi | Tindakan | Alasan |
|---|---|---|---|
| `face_engine.py` | `Python/` | **Diganti** | Face Mesh + pose (yaw/pitch), alignment, embedding sekali-muat, database multi-embedding, verifikator, sesi pendaftaran, arsip/rebuild |
| `main_security.py` | `Python/` | **Diganti** | Thread kamera + worker, state akses, MQTT, perbaikan bug pendaftaran |
| `pipeline.py` | `Python/` | **Baru** | `CameraThread` (satu-satunya pemilik kamera) dan `FaceWorker` |
| `migrate_dataset.py` | `Python/` | **Baru** | Migrasi aman dengan backup |
| `config.py` | `Python/` | **Ditambah** | Nilai lama dipertahankan; parameter baru ber-default di kode |
| `gesture_engine.py` | `Python/` | Diubah 1 baris | `model_complexity=0`; logika gestur sama |
| `setup_windows.bat`, `jalankan_windows.bat` | `Python/` | Baru | Kemudahan; belum diuji di Windows |
| `Gerbang-Security-Dashboard-2.0-V2.json` | `Node-RED/` | **Baru** (file FIXED lama tetap) | Perbaikan parser, sinkron anggota, progres, hapus anggota |
| `requirements.txt`, seluruh `PlatformIO/` | | **Tidak diubah** | |

## C. Topic MQTT

Tidak ada topic yang diganti nama. Payload `python/status` dan `python/event` mempertahankan key lama; hanya ada key tambahan (`state`, `id_anggota`, `camera_fps`, `recognition_ms`).
Penambahan: `gerbang/admin/delete`, `gerbang/admin/delete/status`, `gerbang/admin/members` (retained), serta status `in_progress`/`cancelled` pada `gerbang/admin/register/status` (status lama `success`/`failed` tetap).
Perubahan perilaku (dapat dimatikan): `ACCESS_DENIED` kini dikirim ke ESP32 (`SEND_DENIED_TO_ESP32`), ACCESS_GRANTED diberi jeda 3 detik (`GRANT_COOLDOWN`; dulu dikirim ulang tiap 4 frame), dan `FACE_CHECK_INTERVAL` kini berarti jeda pengenalan di thread terpisah (0.4 detik).

## D. Yang sudah saya uji, dan yang belum

Diuji di sandbox Linux (Python 3.10, TensorFlow 2.15.1, DeepFace 0.0.93, **MediaPipe 0.10.15**), 1 core CPU, dengan Mosquitto sungguhan dan "kamera" berupa video dari satu foto wajah:
- Matematika yang menghitung arah kepala: sudut sintetis terbaca benar dan tanda kiri/kanan serta atas/bawah sudah sesuai.
- Alignment stabil terhadap rotasi gambar (jarak embedding 0.004); konsistensi warna embedding diverifikasi terhadap jalur normal DeepFace.
- Logika database multi-embedding, verifikator (voting + TTL), dan sesi pendaftaran (unit test).
- **Alur penuh** lewat MQTT: wajah tak dikenal -> `ANOMALY_UNKNOWN_FACE` + `ACCESS_DENIED`; pendaftaran -> progres + `success` + daftar anggota retained; verifikasi -> `ACCESS_GRANTED`; hapus anggota -> foto ke `_trash`; thread berhenti bersih.
- Migrasi dataset lama (backup, pemindahan, embedding baru, `embeddings.pkl` lama utuh).
- Kelancaran: pembacaan frame tetap 29 fps dengan jeda maksimum 40 ms saat FaceWorker aktif, versus pola lama (pengenalan sinkron di loop) 21,5 fps dengan jeda sampai 268 ms. Ini mengukur pembacaan frame di sandbox 1 core, bukan laptop Anda.
- Kode function Node-RED dijalankan di Node.js dan struktur JSON divalidasi (jumlah wire, target node).

**Belum diuji (perlu Anda cek):**
- Webcam asli, **pendaftaran kiri/kanan/atas/bawah dengan kepala sungguhan** dan keakuratan arah yang dilaporkan (satu-satunya input wajah saya foto frontal). Jika terbalik, ada saklar `FLIP_YAW`/`FLIP_PITCH`. Pitch absolut dari model wajah generik bisa bias, karena itu pendaftaran memakai patokan pose depan Anda sendiri.
- Akurasi dengan beberapa orang, kalibrasi threshold, dan FPS di i3 Gen 12.
- Windows (DSHOW/MJPG, `.bat`), MediaPipe **0.10.14** (di sandbox hanya 0.10.15 tersedia; API yang dipakai sama), Node-RED Dashboard 2.0 sungguhan (impor flow baru), serta ESP32.
- Pendaftaran saat gestur tangan sungguhan (di uji, gestur diganti stub).

## E. Batasan
Bukan setara Face ID, tanpa liveness/anti-spoofing; foto atau layar dapat menipu. Satu anggota saja berarti hanya threshold yang melindungi (tanpa pembanding margin).
