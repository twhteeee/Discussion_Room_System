"""Decides if a face may open the door. No camera or network here, so it is easy to test."""
from dataclasses import dataclass
from datetime import datetime

import numpy as np


@dataclass
class Decision:
    granted: bool
    reason: str
    booking: dict | None = None
    user_id: int | None = None
    person: str | None = None
    confidence: float | None = None


def decide(vector, state, now, threshold):
    """state is the answer of the website's /api/device/sync/."""
    best_id, best = None, 0.0
    for user_id, vectors in state.get("faces", {}).items():
        for known in vectors:
            score = float(np.dot(vector, known))
            if score > best:
                best_id, best = int(user_id), score
    confidence = round(best, 3)
    if best_id is None or best < threshold:
        # The Pi only knows the faces of students with a booking in the next 24 hours
        return Decision(False, "Face not recognised", confidence=confidence)

    bookings = [b for b in state["bookings"] if b["user_id"] == best_id]
    person = f"{bookings[0]['name']} ({bookings[0]['matric_no']})" if bookings else None
    for booking in bookings:
        if datetime.fromisoformat(booking["access_from"]) <= now < datetime.fromisoformat(booking["end"]):
            return Decision(True, "Booking confirmed", booking, best_id, person, confidence)
    return Decision(False, "No active booking", None, best_id, person, confidence)
