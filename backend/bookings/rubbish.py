"""Finds rubbish in the room photos with a YOLO model (.onnx) and decides: clean, dirty or unsure.

Train the model with ml/train_rubbish.py, then set RUBBISH_MODEL in .env.
Without a model every room is "unsure", so an admin decides and nobody loses money by mistake."""
import logging
import threading

import cv2
import numpy as np
from django.conf import settings

logger = logging.getLogger(__name__)
_lock = threading.Lock()      # OpenCV networks cannot be used by two threads at once
_net = None
SIZE = 640


def check(before_photo, after_photo):
    """Return the Inspection fields to save."""
    if not settings.RUBBISH_MODEL:
        return _verdict("UNSURE", None, "No rubbish model is installed yet.")
    try:
        after = detect(_load(after_photo))
        before = detect(_load(before_photo)) if before_photo else None
    except (cv2.error, OSError, ValueError) as error:
        logger.exception("Rubbish check failed")
        return _verdict("UNSURE", None, f"The check failed: {error}"[:200])
    return decide(before, after)


def decide(before, after):
    """before/after are lists of {"box", "score"}; before is None when there is no photo."""
    detections = {"before": before, "after": after}
    score = max((d["score"] for d in after), default=0.0)
    if score < settings.RUBBISH_MAYBE:
        return _verdict("CLEAN", score, "No rubbish found.", detections)
    sure = sum(d["score"] >= settings.RUBBISH_SURE for d in after)
    if not sure:
        return _verdict("UNSURE", score, "Something might be rubbish.", detections)
    if before is None:
        return _verdict("UNSURE", score, "Rubbish found, but there is no photo from before the session.", detections)
    # Count even weak detections in the "before" photo, so old rubbish is not blamed on this student
    if sure > len(before):
        return _verdict("DIRTY", score, f"{sure} item(s) of rubbish found, {len(before)} before the session.", detections)
    return _verdict("UNSURE", score, "The rubbish may have been there before the session.", detections)


def _verdict(result, score, note, detections=None):
    return {"result": result, "score": score, "note": note, "detections": detections}


def _load(photo):
    with photo.open("rb") as file:
        image = cv2.imdecode(np.frombuffer(file.read(), np.uint8), cv2.IMREAD_COLOR)
    if image is None:
        raise ValueError("the photo cannot be read")
    return image


def detect(image):
    """Run YOLO and return the rubbish boxes in pixels: [{"box": [x, y, w, h], "score": 0.8}, ...]"""
    global _net
    h, w = image.shape[:2]
    scale = SIZE / max(h, w)
    canvas = np.full((SIZE, SIZE, 3), 114, np.uint8)
    small = cv2.resize(image, (round(w * scale), round(h * scale)))
    canvas[:small.shape[0], :small.shape[1]] = small
    blob = cv2.dnn.blobFromImage(canvas, 1 / 255, (SIZE, SIZE), swapRB=True)
    with _lock:
        if _net is None:
            _net = cv2.dnn.readNetFromONNX(str(settings.RUBBISH_MODEL))
        _net.setInput(blob)
        rows = _net.forward()[0].T           # one row per candidate: cx, cy, w, h, score of each class
    return parse(rows, scale)


def parse(rows, scale):
    scores = rows[:, 4:].max(axis=1)
    keep = scores >= settings.RUBBISH_MAYBE
    rows, scores = rows[keep], scores[keep]
    boxes = np.column_stack([rows[:, 0] - rows[:, 2] / 2, rows[:, 1] - rows[:, 3] / 2, rows[:, 2], rows[:, 3]]) / scale
    chosen = cv2.dnn.NMSBoxes(boxes.tolist(), scores.tolist(), settings.RUBBISH_MAYBE, 0.45)
    return [{"box": [round(float(v)) for v in boxes[i]], "score": round(float(scores[i]), 3)}
            for i in np.array(chosen).flatten()]
