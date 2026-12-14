
import cv2
import mediapipe as mp

# ==================================
# INISIALISASI KAMERA
# ==================================

kamera = cv2.VideoCapture(0, cv2.CAP_DSHOW)

kamera.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
kamera.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)

if not kamera.isOpened():
    print("Kamera gagal dibuka!")
    exit()

# ==================================
# DETEKSI WAJAH
# ==================================

face_cascade = cv2.CascadeClassifier(
    cv2.data.haarcascades +
    "haarcascade_frontalface_default.xml"
)

# ==================================
# DETEKSI TANGAN
# ==================================

mp_hands = mp.solutions.hands
mp_draw = mp.solutions.drawing_utils

hands = mp_hands.Hands(
    static_image_mode=False,
    max_num_hands=1,
    model_complexity=0,
    min_detection_confidence=0.6,
    min_tracking_confidence=0.6
)

print("Kamera aktif!")
print("Tekan Q untuk keluar.")

# ==================================
# PROGRAM UTAMA
# ==================================

while True:

    berhasil, frame = kamera.read()

    if not berhasil:
        print("Gagal membaca kamera!")
        break

    frame = cv2.flip(frame, 1)

    # Deteksi wajah
    abu = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)

    wajah = face_cascade.detectMultiScale(
        abu,
        scaleFactor=1.2,
        minNeighbors=5,
        minSize=(60, 60)
    )

    for (x, y, w, h) in wajah:
        cv2.rectangle(
            frame,
            (x, y),
            (x + w, y + h),
            (0, 255, 0),
            2
        )

        cv2.putText(
            frame,
            "WAJAH TERDETEKSI",
            (x, y - 10),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.6,
            (0, 255, 0),
            2
        )

    # Deteksi tangan
    rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)

    hasil_tangan = hands.process(rgb)

    status_gestur = "TIDAK ADA GESTUR"

    if hasil_tangan.multi_hand_landmarks:

        for landmark in hasil_tangan.multi_hand_landmarks:

            mp_draw.draw_landmarks(
                frame,
                landmark,
                mp_hands.HAND_CONNECTIONS
            )

            status_gestur = "TANGAN TERDETEKSI"

    # Tampilkan status
    cv2.putText(
        frame,
        status_gestur,
        (20, 40),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.7,
        (255, 255, 0),
        2
    )

    cv2.imshow("GERBANG SECURITY IOT", frame)

    if cv2.waitKey(1) & 0xFF == ord('q'):
        break

# ==================================
# MENUTUP KAMERA
# ==================================

kamera.release()
hands.close()
cv2.destroyAllWindows()

print("Program selesai.")
