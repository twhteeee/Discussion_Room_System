"""Download the AI models that are too large for Git. Run once on the Pi and once on the backend computer:
    python download_models.py"""
import hashlib
import urllib.request
from pathlib import Path

FOLDER = Path(__file__).resolve().parent / "face_recognition"
MODELS = {
    "face_recognition_sface_2021dec.onnx": (
        "https://github.com/opencv/opencv_zoo/raw/main/models/face_recognition_sface/face_recognition_sface_2021dec.onnx",
        "0ba9fbfa01b5270c96627c4ef784da859931e02f04419c829e83484087c34e79"),
    "open_closed_eye.onnx": (
        "https://storage.openvinotoolkit.org/repositories/open_model_zoo/public/2022.1/open-closed-eye-0001/open_closed_eye.onnx",
        "4daa100034482525a26c9afb9297c16580a531189e66e3d2b2ac7d32becfd593"),
}

for name, (url, sha256) in MODELS.items():
    path = FOLDER / name
    if path.exists() and hashlib.sha256(path.read_bytes()).hexdigest() == sha256:
        print(f"{name}: already here")
        continue
    print(f"{name}: downloading...")
    with urllib.request.urlopen(url, timeout=120) as response:
        data = response.read()
    if hashlib.sha256(data).hexdigest() != sha256:
        raise SystemExit(f"{name}: the download is damaged or the file changed. Nothing was saved.")
    path.write_bytes(data)
    print(f"{name}: done")
