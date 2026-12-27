"""Train the rubbish detector and export it for the backend. A computer with an NVIDIA GPU
(or a free Google Colab GPU) is strongly recommended.

    python ml/train_rubbish.py

Then put the printed path in backend/.env as RUBBISH_MODEL."""
import argparse
from pathlib import Path

from ultralytics import YOLO

HERE = Path(__file__).resolve().parent

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", default=str(HERE / "datasets" / "rubbish" / "data.yaml"))
    parser.add_argument("--epochs", type=int, default=100)
    args = parser.parse_args()

    # Keep yolo11: newer YOLO versions may export another output format than bookings/rubbish.py reads
    model = YOLO("yolo11n.pt")
    model.train(data=args.data, epochs=args.epochs, imgsz=640, patience=20, project=str(HERE / "runs"))
    print("Precision, recall, mAP50, mAP50-95:", model.val().mean_results())
    print("RUBBISH_MODEL=" + str(Path(model.export(format="onnx", imgsz=640, opset=12)).resolve()))
