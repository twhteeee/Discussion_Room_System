"""Turn the TACO litter dataset (COCO format) into a YOLO dataset with one class, "rubbish".

    git clone https://github.com/pedropro/TACO ml/datasets/TACO
    python ml/datasets/TACO/download.py --dataset_path ml/datasets/TACO/data/annotations.json
    python ml/prepare_taco.py ml/datasets/TACO/data

Add your own room photos afterwards to ml/datasets/rubbish/images/train and labels/train.
A clean room without a label file teaches the model what is NOT rubbish, so add many of those."""
import argparse
import json
import random
import shutil
from collections import defaultdict
from pathlib import Path

OUT = Path(__file__).resolve().parent / "datasets" / "rubbish"


def label(box, width, height):
    """COCO x, y, w, h in pixels -> YOLO class cx cy w h from 0 to 1, cut off at the picture edge."""
    x1, y1 = max(box[0], 0), max(box[1], 0)
    x2, y2 = min(box[0] + box[2], width), min(box[1] + box[3], height)
    if x2 <= x1 or y2 <= y1:
        return None
    return f"0 {(x1 + x2) / 2 / width:.6f} {(y1 + y2) / 2 / height:.6f} {(x2 - x1) / width:.6f} {(y2 - y1) / height:.6f}"


def main(taco, out=OUT):
    data = json.loads((taco / "annotations.json").read_text(encoding="utf-8"))
    boxes = defaultdict(list)
    for item in data["annotations"]:
        boxes[item["image_id"]].append(item["bbox"])
    images = sorted((i for i in data["images"] if (taco / i["file_name"]).exists()), key=lambda i: i["id"])
    if not images:
        raise SystemExit("No photos found. Run TACO's download.py first.")
    random.Random(1).shuffle(images)
    val = max(len(images) * 15 // 100, 1)
    for number, image in enumerate(images):
        part = "val" if number < val else "train"
        name = image["file_name"].replace("/", "_").rsplit(".", 1)
        for kind in ("images", "labels"):
            (out / kind / part).mkdir(parents=True, exist_ok=True)
        shutil.copy(taco / image["file_name"], out / "images" / part / f"{name[0]}.{name[1].lower()}")
        lines = [label(box, image["width"], image["height"]) for box in boxes[image["id"]]]
        (out / "labels" / part / f"{name[0]}.txt").write_text("\n".join(filter(None, lines)), encoding="utf-8")
    (out / "data.yaml").write_text(
        f"path: {out.as_posix()}\ntrain: images/train\nval: images/val\nnames:\n  0: rubbish\n", encoding="utf-8")
    print(f"{len(images)} of {len(data['images'])} photos ready in {out}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("taco", type=Path, help="the TACO data folder with annotations.json")
    main(parser.parse_args().taco)
