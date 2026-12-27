"""Face recognition and blink check, using OpenCV only (YuNet + SFace + a tiny open/closed eye model).
The website makes the student's vector with the same models (backend/accounts/face_engine.py)."""
from pathlib import Path

import cv2
import numpy as np

FOLDER = Path(__file__).resolve().parent
YUNET = FOLDER / "face_detection_yunet_2023mar.onnx"
SFACE = FOLDER / "face_recognition_sface_2021dec.onnx"
EYES = FOLDER / "open_closed_eye.onnx"


class FaceEngine:
    def __init__(self):
        for model in (YUNET, SFACE, EYES):
            if not model.exists():
                raise SystemExit(f"{model.name} is missing. Run: python download_models.py")
        self.detector = cv2.FaceDetectorYN.create(str(YUNET), "", (320, 320), 0.8, 0.3, 50)
        self.recognizer = cv2.FaceRecognizerSF.create(str(SFACE), "")
        self.eyes = cv2.dnn.readNetFromONNX(str(EYES))

    def largest_face(self, frame):
        """The face closest to the camera, or None. Values: x, y, w, h, 5 landmarks, score."""
        self.detector.setInputSize((frame.shape[1], frame.shape[0]))
        _, faces = self.detector.detect(frame)
        return None if faces is None or len(faces) == 0 else max(faces, key=lambda f: f[2] * f[3])

    def embed(self, frame, face):
        vector = self.recognizer.feature(self.recognizer.alignCrop(frame, face)).flatten()
        return vector / np.linalg.norm(vector)

    def eyes_open(self, frame, face):
        """How open the two eyes are, each 0 (closed) to 1 (open). None if an eye is outside the picture."""
        distance = np.hypot(face[4] - face[6], face[5] - face[7])
        result = []
        for i in (4, 6):
            x, y = int(face[i]), int(face[i + 1])
            scores = []
            # A tight and a wider cut-out: with only the wide one, eyebrows can make a closed eye look open
            for part in (0.25, 0.35):
                size = int(distance * part)
                if size < 6 or x - size < 0 or y - size < 0 or x + size > frame.shape[1] or y + size > frame.shape[0]:
                    return None
                crop = frame[y - size:y + size, x - size:x + size]
                self.eyes.setInput(cv2.dnn.blobFromImage(crop, 1 / 255, (32, 32), (127, 127, 127)))
                scores.append(float(self.eyes.forward().ravel()[1]))
            result.append(sum(scores) / len(scores))
        return result


class BlinkCheck:
    """True once the same face was seen with eyes open, then closed, then open again.
    This stops printed photos. It does not stop a video of the student."""
    MAX_CLOSED = 2.0      # seconds; people blink slowly when they are asked to

    def __init__(self):
        self.reset()

    def reset(self):
        self.was_open = False
        self.closed_at = None
        self.box = None

    def update(self, face, eyes, now):
        x, y, w, h = face[:4]
        if self.box is not None:
            px, py, pw, ph = self.box
            moved = max(abs(x + w / 2 - px - pw / 2), abs(y + h / 2 - py - ph / 2))
            if moved > pw * 0.4 or not 0.7 < w / pw < 1.4:      # another face, or a photo pushed in front
                self.reset()
        self.box = (x, y, w, h)
        if eyes is None:
            return False
        if min(eyes) > 0.6:
            blinked = self.closed_at is not None and now - self.closed_at <= self.MAX_CLOSED
            self.was_open, self.closed_at = True, None
            return blinked
        if max(eyes) < 0.4 and self.was_open and self.closed_at is None:
            self.closed_at = now
        return False
