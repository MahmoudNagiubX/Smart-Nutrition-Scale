"""Evaluate a practical subset of the existing 83-class MyFoodRepo detector."""
import argparse
from collections import Counter
from hashlib import sha256
import json
import os
from pathlib import Path
import socket
import time
from statistics import median

from training.evaluate import _error_categories, _ground_truth_rows
from training.evaluation_analysis import (
    _best_f1, _confusion_matrix, _global_curve, _match_by_class,
    _maximum_recall_at_precision, _metrics_at_threshold, _prediction_detection_metrics,
    _regularized_class_thresholds, _write_confusion_svg, _write_curve_csv, _write_simple_svg,
)

DATA = Path("data/processed/myfoodrepo-v2.1-yolo")
FOODS = (
    "apple", "banana", "orange", "pear", "tomato", "cucumber", "carrot", "potato",
    "salad_leaf_salad_green", "onion", "egg", "feta", "bread", "yogurt", "rice",
    "pasta_n_s", "chicken", "chips_french_fries", "dark_chocolate", "almonds",
)
CORE = tuple(name for name in FOODS if name not in {
    "pear", "onion", "pasta_n_s", "chicken", "feta", "dark_chocolate",
})


def write(path, value):
    path.write_text(json.dumps(value, indent=2), encoding="utf-8")


def number_labels(samples, ids):
    counts = {split: Counter() for split in ("train", "val", "test")}
    images = {split: Counter() for split in counts}
    for sample in samples:
        split = sample["split"]
        if split not in counts:
            continue
        rows = set(tuple(map(float, line.split())) for line in
                   (DATA / sample["label_file"]).read_text().splitlines() if line.strip())
        classes = [int(row[0]) for row in rows if int(row[0]) in ids]
        counts[split].update(classes)
        images[split].update(set(classes))
    return counts, images


def validation_key(metrics):
    micro = metrics["micro"]
    p, r = micro["precision"], micro["recall"]
    return (p >= .80 and r >= .50, p >= .80 and r >= .30,
            r if p >= .80 and r >= .30 else micro["f1"])


def precision_class_thresholds(by_class, threshold):
    """Use the same error cost for all foods, with shrinkage for sparse classes."""
    thresholds = {}
    for class_id, data in by_class.items():
        support = data["ground_truth"]
        if support < 30 or len(data["detections"]) < 20:
            thresholds[class_id] = threshold
            continue
        curve = _global_curve({class_id: data}, support)
        # One false positive costs four true positives at the 80% precision target.
        choice = max(curve, key=lambda row: (
            row["true_positives"] - 4 * row["false_positives"],
            row["true_positives"], row["confidence"],
        ))
        delta = (min(1.0, choice["confidence"]) - threshold) * support / (support + 50)
        thresholds[class_id] = min(1.0, max(0.0, threshold + max(-.20, min(.20, delta))))
    return thresholds


def infer(samples, checkpoint, classes, mode, size, device, output, model_ids=None):
    import cv2
    import numpy as np
    import torch
    from ultralytics import YOLO

    model = YOLO(str(checkpoint))
    model_ids = model_ids if model_ids is not None else list(classes)
    expected = {key: classes[original]["display_name"] for key, original in enumerate(model_ids)}
    if model.names != expected:
        raise ValueError("Checkpoint and dataset class order differ")
    model.model.end2end = mode == "one"
    latency = []
    records = []
    with output.open("x", encoding="utf-8") as stream:
        for start in range(0, len(samples), 8):
            batch = samples[start:start + 8]
            frames = [cv2.imdecode(np.fromfile(DATA / sample["image"], dtype=np.uint8),
                                   cv2.IMREAD_COLOR) for sample in batch]
            started = time.perf_counter()
            results = model.predict(frames, imgsz=size, conf=.01, iou=.7,
                                    nms=mode != "one", rect=False, device=device,
                                    half=False, verbose=False, max_det=300)
            if device != "cpu":
                torch.cuda.synchronize()
            if start:
                latency.append((time.perf_counter() - started) * 1000 / len(batch))
            for sample, frame, result in zip(batch, frames, results, strict=True):
                height, width = frame.shape[:2]
                truth = _ground_truth_rows(DATA / sample["label_file"], width, height, classes)
                truth = list({(row["class_id"], *row["bbox_xyxy"]): row for row in truth}.values())
                predictions = [
                    {"class_id": model_ids[int(cls)], "score": score, "bbox_xyxy": [x1, y1, x2, y2]}
                    for x1, y1, x2, y2, score, cls in result.boxes.data.cpu().tolist()
                    if x2 > x1 and y2 > y1
                ]
                record = {"source": sample["source"], "sample_id": sample["sample_id"],
                          "image": sample["image"], "ground_truth": truth, "predictions": predictions}
                stream.write(json.dumps(record) + "\n")
                records.append(record)
            if start % 256 == 0:
                print(f"{mode}/{size} {start + len(batch)}/{len(samples)}", flush=True)
    return records, median(latency) if latency else None


def analyze(records, selected, names, output, frozen=None):
    remap = {old: new for new, old in enumerate(selected)}
    def restrict(rows):
        return [dict(row, class_id=remap[row["class_id"]]) for row in rows if row["class_id"] in remap]

    subset = [dict(row, ground_truth=restrict(row["ground_truth"]),
                   predictions=restrict(row["predictions"])) for row in records]
    by_class, _, _ = _match_by_class(subset, len(selected), .5)
    curve = _global_curve(by_class, sum(row["ground_truth"] for row in by_class.values()))
    if frozen is None:
        targets = {p: _maximum_recall_at_precision(curve, p / 100) for p in (70, 75, 80, 85, 90)}
        operating = targets[80] or _best_f1(curve)
        threshold = min(1.0, float(operating["confidence"]))
        regularized, _ = _regularized_class_thresholds(by_class, threshold)
        policies = [(.25, None), (threshold, None), (threshold, regularized),
                    (min(1.0, float(_best_f1(curve)["confidence"])), None),
                    (threshold, precision_class_thresholds(by_class, threshold))]
        candidates = [_metrics_at_threshold(by_class, len(records), t, per) for t, per in policies]
        index = max(range(len(candidates)), key=lambda index: validation_key(candidates[index]))
        threshold, per_class = policies[index]
        write(output / "comparison.json", {"targets": targets, "original_025": candidates[0],
                                           "global": candidates[1], "per_class": candidates[2],
                                           "balanced_f1": candidates[3],
                                           "precision_regularized_per_class": candidates[4]})
    else:
        threshold = frozen["confidence"]
        per_class = {int(k): v for k, v in frozen["per_class"].items()} or None
    metrics = _metrics_at_threshold(by_class, len(records), threshold, per_class)
    supported_images = accepted_supported = unsupported_images = accepted_unsupported = 0
    errors = Counter()
    for original, row in zip(records, subset, strict=True):
        accepted = [prediction for prediction in row["predictions"] if prediction["score"] >=
                    (per_class or {}).get(prediction["class_id"], threshold)]
        if row["ground_truth"]:
            supported_images += 1
            accepted_supported += bool(accepted)
        else:
            unsupported_images += 1
            accepted_unsupported += bool(accepted)
        original_ids = [dict(prediction, class_id=selected[prediction["class_id"]]) for prediction in accepted]
        diagnostic = _error_categories(original_ids, original["ground_truth"], threshold, .5)
        errors.update({key: value for key, value in diagnostic["counts"].items()
                       if key != "missed_ground_truth"})
    metrics["image_coverage"] = {"supported_images": supported_images, "accepted_supported_images": accepted_supported,
                                 "unsupported_only_images": unsupported_images,
                                 "accepted_unsupported_only_images": accepted_unsupported}
    metrics["errors"] = dict(errors, missed_supported=metrics["micro"]["false_negatives"])
    metrics["ap"] = _prediction_detection_metrics(by_class)
    metrics["configuration"] = {"selected_ids": selected, "confidence": threshold, "per_class": per_class or {}}
    if frozen is None:
        _write_curve_csv(output / "precision-recall.csv", curve)
    matrix = _confusion_matrix(subset, len(selected), threshold, .5, per_class)
    _write_confusion_svg(output / "confusion.svg", matrix, [names[k] for k in selected])
    if frozen is None:
        _write_simple_svg(output / "precision-recall.svg", "Detection precision and recall",
                          "Recall", "Precision",
                          [("Micro at IoU 0.50", [(p["recall"], p["precision"]) for p in curve
                                                   if p["accepted_predictions"]])])
    write(output / "metrics.json", metrics)
    return metrics


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkpoint", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--device", default="cpu")
    parser.add_argument("--mode", choices=("one", "many"), default="one")
    parser.add_argument("--size", type=int, default=640)
    parser.add_argument("--reuse-predictions", type=Path)
    parser.add_argument("--frozen", type=Path)
    parser.add_argument("--pilot-taxonomy", type=Path)
    parser.add_argument("--skip-frequencies", action="store_true")
    args = parser.parse_args()
    os.environ["YOLO_OFFLINE"] = "true"
    os.environ["YOLO_AUTOINSTALL"] = "false"
    os.environ["YOLO_VERBOSE"] = "false"
    def offline(*args, **kwargs):
        raise OSError("Network disabled for demo evaluation")
    socket.socket.connect = offline
    socket.create_connection = offline
    args.output.mkdir(parents=True, exist_ok=False)
    payload = json.loads((DATA / "taxonomy.json").read_text())
    classes = dict(enumerate(payload["canonical_classes"]))
    names = {index: item["display_name"] for index, item in classes.items()}
    reverse = {name: index for index, name in names.items()}
    manifest = [json.loads(line) for line in (DATA / "manifest.jsonl").read_text().splitlines()]
    frozen = json.loads(args.frozen.read_text()) if args.frozen else None
    model_ids = json.loads(args.pilot_taxonomy.read_text())["source_class_ids"] if args.pilot_taxonomy else None
    if frozen and model_ids != frozen["model_ids"]:
        raise ValueError("Held-out model class mapping differs from frozen selection")
    if frozen is None and not args.skip_frequencies:
        ids = [reverse[food] for food in FOODS]
        counts, images = number_labels((row for row in manifest if row["split"] != "test"), ids)
        write(args.output / "class-frequencies.json", {
            names[index]: {"original_id": index, "canonical_id": classes[index]["food_id"],
                           **{split: {"boxes": counts[split][index], "images": images[split][index]}
                              for split in ("train", "val")}} for index in ids
        })
    if frozen is not None:
        if args.reuse_predictions:
            raise ValueError("Held-out evaluation cannot reuse an unverified prediction file")
        if (args.mode, args.size, args.device) != (frozen["mode"], frozen["size"], frozen["device"]):
            raise ValueError("Held-out inference settings differ from frozen selection")
        from computer_vision.detection.yolo_adapter import _sha256
        if _sha256(args.checkpoint) != frozen["checkpoint_sha256"]:
            raise ValueError("Held-out checkpoint differs from frozen selection")
        if sha256((DATA / "taxonomy.json").read_bytes()).hexdigest() != frozen["taxonomy_sha256"]:
            raise ValueError("Held-out taxonomy differs from frozen selection")
    if args.reuse_predictions:
        records = [json.loads(line) for line in args.reuse_predictions.read_text().splitlines()]
        expected_ids = {(row["source"], row["sample_id"]) for row in manifest if row["split"] == "val"}
        actual_ids = {(row["source"], row["sample_id"]) for row in records}
        if actual_ids != expected_ids or len(records) != len(expected_ids):
            raise ValueError("Reused predictions must cover the full selection-validation split once")
        latency = None
    else:
        split = "test" if frozen else "val"
        records, latency = infer([row for row in manifest if row["split"] == split],
                                 args.checkpoint, classes, args.mode, args.size, args.device,
                                 args.output / "predictions.jsonl", model_ids)
    scopes = {"frozen": frozen["selected_ids"]} if frozen else {
        "everyday20": [reverse[food] for food in FOODS],
        "everyday14": [reverse[food] for food in CORE],
    }
    for scope, selected in scopes.items():
        if model_ids is not None and not set(selected).issubset(model_ids):
            continue
        output = args.output / scope
        output.mkdir()
        metrics = analyze(records, selected, names, output, frozen)
        from computer_vision.detection.yolo_adapter import _sha256
        config = dict(metrics["configuration"], mode=args.mode, size=args.size,
                      model_ids=model_ids, taxonomy_sha256=sha256((DATA / "taxonomy.json").read_bytes()).hexdigest(),
                      foods=[{"original_id": index, "name": names[index],
                              "food_id": classes[index]["food_id"]} for index in selected],
                      device=args.device,
                      checkpoint_sha256=_sha256(args.checkpoint), checkpoint=str(args.checkpoint.resolve()),
                      inference_ms_per_image_batch8_median=latency)
        write(output / "inference.json", config)
        print(scope, json.dumps(metrics["micro"]), flush=True)


if __name__ == "__main__":
    main()
