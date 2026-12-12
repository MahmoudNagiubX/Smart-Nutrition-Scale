"""Frozen EfficientNet-B2 classifier pilot for the single-food workflow."""
import argparse
from collections import Counter
import json
import os
from pathlib import Path
import random
import socket
import time

from training.demo_recovery import CORE, DATA, write
from computer_vision.detection.yolo_adapter import _sha256


def run(weights, destination, cap, detector_predictions=None, existing_head=None):
    expected = "c35c147384e385a5bab5a8eabdabbe5a3df0487ee4a554108626ae474a5bf755"
    if _sha256(weights) != expected:
        raise ValueError("Cached EfficientNet-B2 checkpoint hash differs from the reviewed artifact")
    os.environ["CUDA_VISIBLE_DEVICES"] = "-1"
    def offline(*args, **kwargs):
        raise OSError("Network disabled for the classifier pilot")
    socket.socket.connect = offline
    socket.create_connection = offline
    import torch
    from PIL import Image
    from torch import nn
    from torchvision.models import efficientnet_b2
    from torchvision.transforms import v2
    from training.evaluation_analysis import _write_confusion_svg

    torch.manual_seed(17)
    torch.set_num_threads(2)
    destination.mkdir(parents=True, exist_ok=False)
    model = efficientnet_b2(weights=None)
    model.load_state_dict(torch.load(weights, map_location="cpu", weights_only=True))
    features = model.classifier[-1].in_features
    model.classifier = nn.Identity()
    model.eval()
    transform = v2.Compose([
        v2.Resize((224, 224)), v2.ToImage(), v2.ToDtype(torch.float32, scale=True),
        v2.Normalize(mean=(.485, .456, .406), std=(.229, .224, .225)),
    ])
    taxonomy = json.loads((DATA / "taxonomy.json").read_text())["canonical_classes"]
    lookup = {entry["display_name"]: index for index, entry in enumerate(taxonomy)}
    selected = {lookup[name]: index for index, name in enumerate(CORE)}
    rows = [json.loads(line) for line in (DATA / "manifest.jsonl").read_text().splitlines()]
    rows = [row for row in rows if row["split"] in ("train", "val")]
    random.Random(17).shuffle(rows)
    groups = {}
    data = {"train-crops": [], "val-crops": [], "val-full": [], "val-unsupported": []}
    train_count = Counter()
    for row in rows:
        split = row["split"]
        group = row["group_id"]
        if groups.setdefault(group, split) != split:
            raise ValueError("Image group crosses train and validation")
        labels = {tuple(map(float, line.split())) for line in
                  (DATA / row["label_file"]).read_text().splitlines() if line.strip()}
        # One annotated item avoids multi-item crops and ambiguous frame labels.
        if len(labels) != 1 or row["annotation_completeness"] != "complete":
            continue
        original, x, y, w, h = next(iter(labels))
        label = selected.get(int(original))
        if label is None:
            if split == "val":
                data["val-unsupported"].append((row["image"], None, -1))
            continue
        if split == "train" and train_count[label] >= cap:
            continue
        if not (w * h >= .025 and 0 <= x - w/2 < x + w/2 <= 1 and 0 <= y - h/2 < y + h/2 <= 1):
            continue
        box = (x - w/2, y - h/2, x + w/2, y + h/2)
        data[f"{split}-crops"].append((row["image"], box, label))
        if split == "train":
            train_count[label] += 1
        else:
            data["val-full"].append((row["image"], None, label))
    write(destination / "samples.json", data)
    if len(train_count) != len(CORE):
        raise ValueError(f"Missing training examples for selected classes: {train_count}")
    print({key: len(samples) for key, samples in data.items()}, flush=True)

    def embeddings(samples):
        if not samples:
            raise ValueError("The selected single-food split has no eligible images")
        vectors = []
        started = time.perf_counter()
        with torch.inference_mode():
            for start in range(0, len(samples), 16):
                images = []
                for path, box, _ in samples[start:start+16]:
                    with Image.open(DATA / path) as image:
                        image = image.convert("RGB")
                        if box:
                            image = image.crop(tuple(round(value * dimension) for value, dimension in
                                               zip(box, (image.width, image.height) * 2, strict=True)))
                        images.append(transform(image))
                vectors.append(model(torch.stack(images)))
                if start % 256 == 0:
                    print(f"Extracted {min(start + 16, len(samples))}/{len(samples)} embeddings", flush=True)
        return torch.cat(vectors).clone(), torch.tensor([row[2] for row in samples]), (
            time.perf_counter() - started) * 1000 / len(samples)

    head = nn.Linear(features, len(CORE))
    history = []
    if existing_head is not None:
        head.load_state_dict(torch.load(existing_head, map_location="cpu", weights_only=True))
    else:
        x, y, _ = embeddings(data["train-crops"])
        optimizer = torch.optim.AdamW(head.parameters(), lr=.003)
        counts = torch.bincount(y, minlength=len(CORE)).float()
        loss = nn.CrossEntropyLoss(weight=counts.rsqrt(), label_smoothing=.03)
        for epoch in range(8):
            losses = []
            for indices in torch.randperm(len(y)).split(64):
                optimizer.zero_grad()
                value = loss(head(x[indices]), y[indices])
                value.backward()
                optimizer.step()
                losses.append(float(value.detach()))
            history.append({"epoch": epoch + 1, "train_loss": sum(losses) / len(losses)})
    torch.save(head.state_dict(), destination / "classifier-head.pt")
    report = {"taxonomy": CORE, "pretrained_sha256": _sha256(weights), "training_history": history,
              "sample_counts": {name: len(rows) for name, rows in data.items()},
              "training_examples_per_food": {food: train_count[index] for index, food in enumerate(CORE)}}
    scores = {}
    for name in ("val-crops", "val-full", "val-unsupported"):
        z, truth, latency = embeddings(data[name])
        with torch.no_grad():
            confidence, predicted = head(z).softmax(dim=1).max(dim=1)
        scores[name] = confidence, predicted, truth, latency
    confidence, predicted, truth, _ = scores["val-full"]
    unsupported_confidence = scores["val-unsupported"][0]
    curve = []
    for threshold in sorted(set(confidence.tolist()) | {0.0}):
        accepted = confidence >= threshold
        tp = int(((predicted == truth) & accepted).sum())
        n = int(accepted.sum())
        unknown = float((unsupported_confidence >= threshold).float().mean())
        curve.append((tp / n, n / len(truth), threshold, unknown))
    eligible = [row for row in curve if row[0] >= .80 and row[1] >= .75]
    # Among usable operating points, minimize unsupported-food acceptance.
    threshold = min(eligible, key=lambda row: (row[3], -row[0], -row[1]))[2] if eligible else 0.0
    report["confidence_threshold"] = threshold
    report["validation_target_met"] = bool(eligible)
    report["validation_precision_coverage_curve"] = curve
    report["validation_curve_columns"] = ["precision", "known_coverage", "threshold", "unsupported_acceptance"]
    for name, (confidence, predicted, truth, latency) in scores.items():
        accepted = confidence >= threshold
        report[name] = {"coverage": float(accepted.float().mean()), "ms_per_image": latency}
        if name == "val-unsupported":
            report[name]["false_acceptance"] = report[name]["coverage"]
            continue
        matrix = [[0] * len(CORE) for _ in CORE]
        per_class = []
        for actual, guess in zip(truth.tolist(), predicted.tolist(), strict=True):
            matrix[actual][guess] += 1
        for index in range(len(CORE)):
            tp = int(((truth == index) & (predicted == index) & accepted).sum())
            support = int((truth == index).sum())
            n = int(((predicted == index) & accepted).sum())
            p = tp / n if n else 0
            r = tp / support if support else 0
            per_class.append({"food": CORE[index], "support": support, "precision": p, "recall": r,
                              "f1": 2*p*r/(p+r) if p+r else 0})
        report[name].update(top1_accuracy=float((predicted == truth).float().mean()),
                            micro_precision=float((predicted[accepted] == truth[accepted]).float().mean()),
                            per_class=per_class)
        for metric in ("precision", "recall", "f1"):
            report[name][f"macro_{metric}"] = sum(row[metric] for row in per_class) / len(per_class)
        _write_confusion_svg(destination / f"{name}-confusion.svg", matrix, list(CORE),
                             title="Single-food classification confusion matrix",
                             predicted_axis="Predicted class before confidence rejection")
    full = report["val-full"]
    report["validation_target_met"] = (
        report["validation_target_met"] and full["top1_accuracy"] >= .80
        and full["macro_precision"] >= .80
    )
    if detector_predictions is not None:
        from training.demo_recovery import analyze

        original_ids = list(selected)
        prediction_records = [json.loads(line) for line in detector_predictions.read_text().splitlines()]
        if {row["sample_id"] for row in prediction_records} != {
            row["sample_id"] for row in rows if row["split"] == "val"
        }:
            raise ValueError("Hybrid inputs must cover the original selection-validation split")
        refs, crops = [], []
        for record in prediction_records:
            with Image.open(DATA / record["image"]) as image:
                width, height = image.size
            for prediction in record["predictions"]:
                if prediction["score"] < .20:
                    continue
                x0, y0, x1, y1 = prediction["bbox_xyxy"]
                box = (max(0, x0 / width), max(0, y0 / height),
                       min(1, x1 / width), min(1, y1 / height))
                if box[2] > box[0] and box[3] > box[1]:
                    refs.append((record, prediction))
                    crops.append((record["image"], box, -1))
            record["predictions"] = []
        z, _, latency = embeddings(crops)
        with torch.no_grad():
            probabilities, guesses = head(z).softmax(dim=1).max(dim=1)
        corrected = incorrect = 0
        from training.evaluate import _box_iou
        for (record, prediction), probability, guess in zip(
            refs, probabilities.tolist(), guesses.tolist(), strict=True,
        ):
            new_class = original_ids[guess]
            if new_class != prediction["class_id"]:
                actual = {item["class_id"] for item in record["ground_truth"]
                          if _box_iou(item["bbox_xyxy"], prediction["bbox_xyxy"]) >= .5}
                corrected += new_class in actual and prediction["class_id"] not in actual
                incorrect += new_class not in actual and prediction["class_id"] in actual
            record["predictions"].append(dict(
                prediction, class_id=new_class, score=prediction["score"] * probability,
            ))
        hybrid = destination / "hybrid-validation"
        hybrid.mkdir()
        detector = analyze(prediction_records, original_ids,
                           {key: taxonomy[key]["display_name"] for key in original_ids}, hybrid)
        report["hybrid"] = {"corrected_candidate_predictions": corrected,
                            "incorrect_candidate_relabels": incorrect,
                            "added_ms_per_candidate": latency,
                            "end_to_end": detector["micro"],
                            "image_coverage": detector["image_coverage"]}
    write(destination / "classifier-report.json", report)
    print(json.dumps({name: values for name, values in report.items() if name.startswith("val-")}), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--weights", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--cap", type=int, default=90)
    parser.add_argument("--detector-predictions", type=Path)
    parser.add_argument("--existing-head", type=Path)
    args = parser.parse_args()
    run(args.weights, args.output, args.cap, args.detector_predictions, args.existing_head)
