"""Turns a photo into a face "fingerprint" (128 numbers) with OpenCV YuNet + SFace.
The Pi uses the same models and settings (iot/pi_admin/face_recognition/recognizer.py)."""
import threading

import cv2
import numpy as np
from django.conf import settings

MODEL_NAME = "sface_2021dec"
SAME_PERSON = 0.363      # cosine score recommended by OpenCV for SFace
MIN_FACE = 90            # pixels
MAX_SIDE = 1024

_lock = threading.Lock()     # OpenCV networks cannot be used by two threads at once
_models = None


class FaceError(Exception):
    """The photo cannot be used. The message is shown to the student."""


def _load_models():
    global _models
    if _models is None:
        detector = settings.FACE_MODEL_DIR / "face_detection_yunet_2023mar.onnx"
        recognizer = settings.FACE_MODEL_DIR / "face_recognition_sface_2021dec.onnx"
        if not recognizer.exists():
            raise FileNotFoundError(f"{recognizer} is missing. Run: python iot/pi_admin/download_models.py")
        _models = (cv2.FaceDetectorYN.create(str(detector), "", (320, 320), 0.8, 0.3, 50),
                   cv2.FaceRecognizerSF.create(str(recognizer), ""))
    return _models


def embed(data):
    """data: the bytes of a JPEG/PNG that shows exactly one face."""
    image = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR) if data else None
    if image is None:
        raise FaceError("The photo cannot be read.")
    h, w = image.shape[:2]
    scale = min(MAX_SIDE / max(h, w), 1)
    if scale < 1:
        image = cv2.resize(image, (round(w * scale), round(h * scale)))
    with _lock:
        detector, recognizer = _load_models()
        detector.setInputSize((image.shape[1], image.shape[0]))
        _, faces = detector.detect(image)
        if faces is None or len(faces) == 0:
            raise FaceError("No face found. Face the camera in good light.")
        if len(faces) > 1:
            raise FaceError("More than one face found. Only you should be in the photo.")
        if min(faces[0][2:4]) < MIN_FACE:
            raise FaceError("Your face is too small. Move closer to the camera.")
        vector = recognizer.feature(recognizer.alignCrop(image, faces[0])).flatten()
    return vector / np.linalg.norm(vector)


def enrol(photos):
    """Combine several photos of the same person into one vector."""
    vectors = [embed(photo) for photo in photos]
    for vector in vectors[1:]:
        if float(np.dot(vectors[0], vector)) < SAME_PERSON:
            raise FaceError("The photos do not look like the same person. Please scan again.")
    mean = np.mean(vectors, axis=0)
    return [round(float(v), 6) for v in mean / np.linalg.norm(mean)]
