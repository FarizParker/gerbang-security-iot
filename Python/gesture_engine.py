"""gesture_engine.py - deteksi gestur tangan (V2).

Gestur yang dikenali:
  THUMBS_UP  -> buka gerbang (hanya diproses setelah wajah terverifikasi)
  OPEN_PALM  -> tutup gerbang
  NONE       -> tidak ada tangan
  INVALID    -> tangan terlihat, tetapi bukan gestur yang dikenal

Deteksi memakai sudut sendi (PIP) dan jarak antar-landmark, bukan hanya
koordinat y, supaya tetap bekerja saat tangan sedikit miring, menghadap
kamera, atau membelakangi kamera.
"""
import math

import cv2
import mediapipe as mp


class GestureEngine:
    def __init__(self):
        # model_complexity=0 = model tangan paling ringan agar hemat CPU.
        self.hands = mp.solutions.hands.Hands(
            static_image_mode=False, max_num_hands=1, model_complexity=0,
            min_detection_confidence=0.6, min_tracking_confidence=0.6,
        )
        self.drawer = mp.solutions.drawing_utils

    @staticmethod
    def _dist(a, b):
        return math.hypot(a.x - b.x, a.y - b.y)

    @classmethod
    def _angle(cls, a, b, c):
        """Sudut di titik b (derajat) antara garis b->a dan b->c."""
        v1 = (a.x - b.x, a.y - b.y)
        v2 = (c.x - b.x, c.y - b.y)
        n1 = math.hypot(*v1)
        n2 = math.hypot(*v2)
        if n1 * n2 == 0:
            return 0.0
        dot = max(-1.0, min(1.0, (v1[0] * v2[0] + v1[1] * v2[1]) / (n1 * n2)))
        return math.degrees(math.acos(dot))

    def detect(self, frame):
        result = self.hands.process(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
        if not result.multi_hand_landmarks:
            return "NONE"

        hand = result.multi_hand_landmarks[0]
        lm = hand.landmark
        self.drawer.draw_landmarks(frame, hand, mp.solutions.hands.HAND_CONNECTIONS)

        # Jari terentang jika sudut di sendi PIP mendekati lurus (180 derajat).
        # Jari terlipat membentuk sudut tajam. Ambang 145 memisahkan keduanya
        # dan tidak bergantung pada rotasi tangan.
        pip_angles = [
            self._angle(lm[mcp], lm[pip], lm[tip])
            for mcp, pip, tip in ((5, 6, 8), (9, 10, 12), (13, 14, 16), (17, 18, 20))
        ]
        extended_count = sum(1 for a in pip_angles if a > 145)

        # Ibu jari terentang jika lurus di sendi IP dan ujungnya menjauh dari
        # telapak (dibandingkan dengan sendi MCP ibu jari).
        thumb_straight = self._angle(lm[2], lm[3], lm[4]) > 140
        thumb_away = self._dist(lm[4], lm[17]) > self._dist(lm[2], lm[17]) * 1.10
        thumb_extended = thumb_straight and thumb_away

        # THUMBS_UP: ibu jari menunjuk ke atas, empat jari lain terlipat
        # (paling banyak satu jari yang terlihat setengah terentang).
        thumb_points_up = (
            lm[4].y < lm[3].y - 0.015
            and lm[4].y < lm[2].y - 0.035
            and lm[4].y < lm[5].y - 0.020
        )
        if thumb_extended and thumb_points_up and extended_count <= 1:
            return "THUMBS_UP"

        # OPEN_PALM: minimal tiga jari terentang dan ibu jari terbuka.
        if thumb_extended and extended_count >= 3:
            return "OPEN_PALM"

        return "INVALID"

    def close(self):
        self.hands.close()
