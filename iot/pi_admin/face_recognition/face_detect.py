"""Live face detection on the Raspberry Pi with a USB webcam.

Uses OpenCV's YuNet, a small deep-learning (CNN) face detector.

Run on the Pi's desktop (shows a window, press q to quit):
    python3 face_detect.py
Run over SSH (no window; prints detections and saves detected.jpg):
    python3 face_detect.py --headless
Other options:
    --camera 1          use /dev/video1 instead of /dev/video0
    --threshold 0.9     only accept more confident detections (0-1)
"""
import argparse
import time
from pathlib import Path

import cv2

MODEL = Path(__file__).with_name("face_detection_yunet_2023mar.onnx")


def parse_args():
    p = argparse.ArgumentParser(description="Live face detection (YuNet)")
    p.add_argument("--camera", default="0", help="camera number (0 = /dev/video0) or a video file path")
    p.add_argument("--width", type=int, default=640)
    p.add_argument("--height", type=int, default=480)
    p.add_argument("--threshold", type=float, default=0.8, help="minimum face confidence, 0-1")
    p.add_argument("--headless", action="store_true", help="no window: print results and save detected.jpg")
    return p.parse_args()


def open_camera(source, width, height):
    # Use the Linux V4L2 backend for webcams (avoids OpenCV trying other camera types)
    cap = cv2.VideoCapture(int(source), cv2.CAP_V4L2) if source.isdigit() else cv2.VideoCapture(source)
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
    if not cap.isOpened():
        raise SystemExit(
            f"Could not open camera {source}. Close Guvcview (only one program can use the camera), "
            "check the number with v4l2-ctl --list-devices, and make sure you are in the 'video' group."
        )
    return cap


def draw_faces(frame, faces):
    """Draw a box, confidence and the 5 face landmarks (eyes, nose, mouth corners)."""
    for f in faces:
        x, y, w, h = (int(v) for v in f[:4])
        score = float(f[14])
        cv2.rectangle(frame, (x, y), (x + w, y + h), (0, 200, 0), 2)
        cv2.putText(frame, f"{score:.0%}", (x, max(y - 8, 15)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 200, 0), 2, cv2.LINE_AA)
        for i in range(5):
            cv2.circle(frame, (int(f[4 + 2 * i]), int(f[5 + 2 * i])), 2, (0, 255, 255), -1)


def main():
    args = parse_args()
    if not MODEL.exists():
        raise SystemExit(f"Model file not found: {MODEL}\nDownload it first (see the instructions).")

    cap = open_camera(args.camera, args.width, args.height)
    ok, frame = cap.read()
    if not ok:
        raise SystemExit("Camera opened but returned no image.")

    h, w = frame.shape[:2]
    detector = cv2.FaceDetectorYN.create(str(MODEL), "", (w, h), args.threshold, 0.3, 5000)
    print(f"Camera {args.camera} running at {w}x{h}. {'Press Ctrl+C to stop.' if args.headless else 'Press q to quit.'}")

    fps, prev, last_report = 0.0, time.time(), 0.0
    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                print("No more frames from the camera.")
                break
            if frame.shape[1] != w or frame.shape[0] != h:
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

            if args.headless:
                # Report at most once per second; save the latest frame that contains a face
                if now - last_report >= 1.0:
                    print(f"{time.strftime('%H:%M:%S')}  faces: {len(faces)}  fps: {fps:.1f}")
                    if len(faces):
                        cv2.imwrite("detected.jpg", frame)
                    last_report = now
            else:
                cv2.imshow("Face detection - press q to quit", frame)
                if cv2.waitKey(1) & 0xFF in (ord("q"), 27):   # q or Esc
                    break
    except KeyboardInterrupt:
        pass
    finally:
        cap.release()
        cv2.destroyAllWindows()
        print("Stopped.")


if __name__ == "__main__":
    main()