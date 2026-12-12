GERBANG SECURITY IOT - V2 (face recognition multi-sudut + thread terpisah)
==========================================================================

MULAI DARI SINI: baca PANDUAN_PEMASANGAN.md (langkah dari nol sampai berjalan).
Daftar perubahan, penyebab masalah lama, dan hasil uji: CATATAN_PERUBAHAN.md

Isi:
- Python/     : face recognition multi-sudut + gestur tangan + MQTT (diperbarui)
- Node-RED/   : Dashboard 2.0 V2 (flow FIXED lama tetap ada sebagai cadangan)
- PlatformIO/ : firmware ESP32 SESI14 (tidak diubah)

Ringkas menjalankan (Windows, Python 3.10):
  cd Python
  py -3.10 -m venv .venv
  .venv\Scripts\activate
  pip install -r requirements.txt
  python main_security.py        (internet aktif saat pertama kali: unduh model Facenet512)

Tombol di jendela kamera: Q keluar | C batalkan pendaftaran.

Topic MQTT yang dipakai (topic lama tidak diubah):
  gerbang/admin/register (masuk)  gerbang/admin/register/status (keluar)
  gerbang/python/status, gerbang/python/event (keluar)
  gerbang/esp32/command (keluar: ACCESS_GRANTED, ACCESS_DENIED), gerbang/esp32/status (dari ESP32)
  Baru: gerbang/admin/delete, gerbang/admin/delete/status, gerbang/admin/members

Catatan keamanan: ini prototipe pembelajaran, bukan setara Face ID, tanpa anti-spoofing.
