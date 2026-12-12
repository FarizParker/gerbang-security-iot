import mediapipe as mp

class GestureEngine:
    def __init__(self):
        # V2: model_complexity=0 (model tangan paling ringan) agar hemat CPU di laptop i3.
        self.hands = mp.solutions.hands.Hands(
            static_image_mode=False, max_num_hands=1, model_complexity=0,
            min_detection_confidence=0.6, min_tracking_confidence=0.6
        )
        self.drawer = mp.solutions.drawing_utils

    def detect(self, frame):
        rgb = frame[:, :, ::-1]
        result = self.hands.process(rgb)
        if not result.multi_hand_landmarks:
            return "NONE"
        hand = result.multi_hand_landmarks[0]
        lm = hand.landmark
        # Thumb tip above its IP joint; other fingers folded = thumbs up.
        thumb_up = lm[4].y < lm[3].y < lm[2].y
        fingers_folded = all(lm[tip].y > lm[pip].y for tip, pip in [(8,6),(12,10),(16,14),(20,18)])
        self.drawer.draw_landmarks(frame, hand, mp.solutions.hands.HAND_CONNECTIONS)
        return "THUMBS_UP" if thumb_up and fingers_folded else "INVALID"

    def close(self):
        self.hands.close()
