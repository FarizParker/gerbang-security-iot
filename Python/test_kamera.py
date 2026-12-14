
import cv2

# Membuka kamera laptop
kamera = cv2.VideoCapture(0, cv2.CAP_DSHOW)

# Mengatur resolusi kamera
kamera.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
kamera.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)

# Memastikan kamera berhasil dibuka
if not kamera.isOpened():
    print("Kamera gagal dibuka!")
    exit()

print("Kamera berhasil dibuka!")
print("Tekan Q untuk keluar.")

while True:
    # Membaca gambar dari kamera
    berhasil, frame = kamera.read()

    if not berhasil:
        print("Gagal mengambil gambar!")
        break

    # Membalik gambar seperti cermin
    frame = cv2.flip(frame, 1)

    # Menampilkan kamera
    cv2.imshow("Kamera Gerbang Security", frame)

    # Keluar jika tombol Q ditekan
    if cv2.waitKey(1) & 0xFF == ord('q'):
        break

# Menutup kamera
kamera.release()
cv2.destroyAllWindows()
