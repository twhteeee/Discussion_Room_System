"""Watch live face detection in a web browser (e.g. on your laptop).

The Pi reads the webcam, detects faces with YuNet, and streams the video as a web page.
Works over SSH and without a monitor on the Pi.

Run on the Pi:   python3 face_stream.py
Open on laptop:  http://<pi-ip>:8080      (e.g. http://172.20.10.2:8080)
Stop:            Ctrl+C

Options: --camera 1   --port 8080   --threshold 0.9
"""
import argparse
import threading
import time

import cv2
from flask import Flask, Response, jsonify

from face_detect import MODEL, draw_faces, open_camera

app = Flask(__name__)
lock = threading.Lock()
latest_jpeg = None
status = {"faces": 0, "fps": 0.0, "running": False}

PAGE = """<!doctype html>
<html><head><meta charset="utf-8"><title>Live face detection</title>
<style>
  body { margin: 0; background: #111; color: #eee; font-family: system-ui, sans-serif; text-align: center; }
  h1 { font-size: 18px; font-weight: 600; margin: 16px 0 8px; }
  #info { color: #9ad; margin-bottom: 12px; font-variant-numeric: tabular-nums; }
  img { max-width: 95vw; max-height: 80vh; border-radius: 8px; background: #000; }
</style></head>
<body>
  <h1>Discussion Room · Live face detection</h1>
  <div id="info">Connecting…</div>
  <img src="/video" alt="Live camera">
  <script>
    async function poll() {
      try {
        const s = await (await fetch('/status')).json();
        document.getElementById('info').textContent =
          s.running ? `Faces: ${s.faces}   ·   ${s.fps.toFixed(1)} FPS` : 'Camera stopped';
      } catch (e) { document.getElementById('info').textContent = 'Lost connection to the Pi'; }
    }
    setInterval(poll, 1000); poll();
  </script>
</body></html>"""


def camera_loop(cap, detector, is_file):
    """Runs in the background: read frame -> detect faces -> draw -> store as JPEG."""
    global latest_jpeg
    h, w = 0, 0
    fps, prev = 0.0, time.time()
    status["running"] = True
    while True:
        ok, frame = cap.read()
        if not ok:
            if is_file:                       # loop a test video
                cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                continue
            time.sleep(0.1)                   # webcam hiccup: try again
            continue

        if (frame.shape[1], frame.shape[0]) != (w, h):
            h, w = frame.shape[:2]
            detector.setInputSize((w, h))

        _, faces = detector.detect(frame)
        faces = [] if faces is None else faces

        now = time.time()
        fps = 0.9 * fps + 0.1 * (1.0 / max(now - prev, 1e-6))
        prev = now

        draw_faces(frame, faces)
        cv2.putText(frame, f"Faces: {len(faces)}   FPS: {fps:.1f}", (10, 25),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2, cv2.LINE_AA)

        ok, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 80])
        if ok:
            with lock:
                latest_jpeg = buf.tobytes()
                status["faces"] = len(faces)
                status["fps"] = round(fps, 1)
        if is_file:
            time.sleep(0.05)                  # play test videos at a normal speed


def mjpeg_stream():
    """Sends the newest frame to the browser over and over (MJPEG)."""
    last = None
    while True:
        with lock:
            jpg = latest_jpeg
        if jpg is not None and jpg is not last:
            last = jpg
            yield b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + jpg + b"\r\n"
        time.sleep(0.03)


@app.route("/")
def index():
    return PAGE


@app.route("/video")
def video():
    return Response(mjpeg_stream(), mimetype="multipart/x-mixed-replace; boundary=frame")


@app.route("/status")
def get_status():
    with lock:
        return jsonify(status)


def main():
    p = argparse.ArgumentParser(description="Stream live face detection to a web browser")
    p.add_argument("--camera", default="0", help="camera number (0 = /dev/video0) or a video file path")
    p.add_argument("--width", type=int, default=640)
    p.add_argument("--height", type=int, default=480)
    p.add_argument("--threshold", type=float, default=0.8, help="minimum face confidence, 0-1")
    p.add_argument("--port", type=int, default=8080)
    args = p.parse_args()

    if not MODEL.exists():
        raise SystemExit(f"Model file not found: {MODEL}")

    cap = open_camera(args.camera, args.width, args.height)
    ok, frame = cap.read()
    if not ok:
        raise SystemExit("Camera opened but returned no image.")
    h, w = frame.shape[:2]
    detector = cv2.FaceDetectorYN.create(str(MODEL), "", (w, h), args.threshold, 0.3, 5000)

    threading.Thread(target=camera_loop, args=(cap, detector, not args.camera.isdigit()),
                     daemon=True).start()

    print(f"Streaming camera {args.camera} at {w}x{h}.")
    print(f"Open http://<pi-ip>:{args.port} in your laptop's browser. Press Ctrl+C to stop.")
    app.run(host="0.0.0.0", port=args.port, threaded=True)


if __name__ == "__main__":
    main()