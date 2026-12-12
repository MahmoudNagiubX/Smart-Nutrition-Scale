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


def run(weights, destination, cap, detector_predictions=None, existing_head=None,
        train_full_frames=False, frozen_policy=None):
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
    if frozen_policy is not None:
        if existing_head is None or detector_predictions or train_full_frames:
            raise ValueError("Held-out classifier evaluation requires a frozen head and policy")
        frozen = json.loads(frozen_policy.read_text(encoding="utf-8"))
        if frozen["head_sha256"] != _sha256(existing_head) or frozen["taxonomy"] != list(CORE):
            raise ValueError("Held-out head or taxonomy differs from validation selection")
        rows = [dict(row, split="val") for row in rows if row["split"] == "test"]
    else:
        frozen = None
        rows = [row for row in rows if row["split"] in ("train", "val")]
    random.Random(17).shuffle(rows)
    groups = {}
    data = {"train-crops": [], "train-unsupported": [], "val-crops": [],
            "val-full": [], "val-unsupported": []}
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
            elif (train_full_frames and row["annotations_reviewed"]
                  and len(data["train-unsupported"]) < 500):
                data["train-unsupported"].append((row["image"], None, len(CORE)))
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
    if existing_head is None and len(train_count) != len(CORE):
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

    head_size = len(CORE) + int(train_full_frames)
    if existing_head is not None:
        saved = torch.load(existing_head, map_location="cpu", weights_only=True)
        head_size = saved["weight"].shape[0]
    head = nn.Linear(features, head_size)
    history = []
    if existing_head is not None:
        head.load_state_dict(saved)
    else:
        training_samples = data["train-crops"]
        if train_full_frames:
            training_samples = training_samples + [(path, None, label)
                                                    for path, _, label in training_samples]
            training_samples += data["train-unsupported"]
        x, y, _ = embeddings(training_samples)
        optimizer = torch.optim.AdamW(head.parameters(), lr=.003)
        counts = torch.bincount(y, minlength=head_size).float()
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
              "head_sha256": _sha256(destination / "classifier-head.pt"),
              "explicit_unknown_output": head_size > len(CORE),
              "split": "test" if frozen else "val",
              "sample_counts": {name: len(rows) for name, rows in data.items()},
              "training_examples_per_food": {food: train_count[index] for index, food in enumerate(CORE)}}
    scores = {}
    for name in ("val-crops", "val-full", "val-unsupported"):
        z, truth, latency = embeddings(data[name])
        with torch.no_grad():
            scores_full = head(z).softmax(dim=1)
            top, indices = scores_full[:, :len(CORE)].topk(2, dim=1)
            runner_up = top[:, 1]
            if head_size > len(CORE):
                runner_up = torch.maximum(runner_up, scores_full[:, len(CORE)])
        scores[name] = top[:, 0], indices[:, 0], truth, latency, top[:, 0] - runner_up
    confidence, predicted, truth, _, margin = scores["val-full"]
    unsupported_confidence, _, _, _, unsupported_margin = scores["val-unsupported"]
    curve = []
    for threshold in ([] if frozen else sorted(set(confidence.tolist()) | {0.0})):
        for min_margin in (0., .1, .2, .35, .5, .65, .8):
            accepted = (confidence >= threshold) & (margin >= min_margin)
            n = int(accepted.sum())
            if not n:
                continue
            tp = int(((predicted == truth) & accepted).sum())
            unknown = float(((unsupported_confidence >= threshold) &
                             (unsupported_margin >= min_margin)).float().mean())
            curve.append((tp / n, n / len(truth), threshold, unknown, min_margin))
    eligible = [row for row in curve if row[0] >= .80 and row[1] >= .75]
    rejection_target = [row for row in curve if row[3] <= .05]
    # Among usable operating points, minimize unsupported-food acceptance.
    chosen = min(eligible, key=lambda row: (row[3], -row[0], -row[1])) if eligible else (0, 0, 0, 1, 0)
    threshold, min_margin = chosen[2], chosen[4]
    thresholds = torch.full((len(CORE),), threshold)
    unknown_predicted = scores["val-unsupported"][1]
    if frozen:
        threshold, min_margin = frozen["confidence_threshold"], frozen["margin_threshold"]
        thresholds = torch.tensor([frozen["class_confidence_thresholds"][name] for name in CORE])
    for index in ([] if frozen else range(len(CORE))):
        support = int((truth == index).sum())
        if support < 20:
            continue
        known_class = predicted == index
        unknown_class = unknown_predicted == index
        baseline = known_class & (confidence >= threshold) & (margin >= min_margin)
        for candidate in sorted({threshold, min(.999, threshold + .025), min(.999, threshold + .05)}, reverse=True):
            selected_known = known_class & (confidence >= candidate) & (margin >= min_margin)
            removed_unknown = unknown_class & (unsupported_confidence >= threshold) & (
                unsupported_confidence < candidate) & (unsupported_margin >= min_margin)
            if removed_unknown.any() and int(selected_known.sum()) == int(baseline.sum()):
                thresholds[index] = candidate
                break
    report["confidence_threshold"] = threshold
    report["margin_threshold"] = min_margin
    report["class_confidence_thresholds"] = dict(zip(CORE, thresholds.tolist(), strict=True))
    report["validation_target_met"] = bool(eligible)
    report["validation_precision_coverage_curve"] = curve
    report["validation_curve_columns"] = ["precision", "known_coverage", "threshold", "unsupported_acceptance", "margin"]
    report["best_coverage_at_five_percent_unsupported_acceptance"] = (
        max(rejection_target, key=lambda row: (row[1], row[0])) if rejection_target else None
    )
    for name, (confidence, predicted, truth, latency, margin) in scores.items():
        accepted = (confidence >= thresholds[predicted]) & (margin >= min_margin)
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
                            micro_precision=float((predicted[accepted] == truth[accepted]).float().mean()) if accepted.any() else None,
                            accepted_correct_fraction=float(((predicted == truth) & accepted).float().mean()),
                            confusion_matrix=matrix, per_class=per_class)
        for metric in ("precision", "recall", "f1"):
            report[name][f"macro_{metric}"] = sum(row[metric] for row in per_class) / len(per_class)
        _write_confusion_svg(destination / f"{name}-confusion.svg", matrix, list(CORE),
                             title="Single-food classification confusion matrix",
                             predicted_axis="Predicted class before confidence rejection")
    full = report["val-full"]
    report["validation_target_met"] = (
        report["validation_target_met"] and full["top1_accuracy"] >= .85
        and full["macro_precision"] >= .80 and report["val-unsupported"]["false_acceptance"] <= .05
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
            probabilities, guesses = head(z).softmax(dim=1)[:, :len(CORE)].max(dim=1)
        corrected = incorrect = 0
        original_by_image = {}
        from training.evaluate import _box_iou
        for (record, prediction), probability, guess in zip(
            refs, probabilities.tolist(), guesses.tolist(), strict=True,
        ):
            new_class = original_ids[guess]
            original_by_image.setdefault(record["sample_id"], []).append((prediction, new_class, probability))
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
        from training.demo_recovery import validation_key
        policies = []
        for proposal_floor in (.20, .30, .40):
            for verify_floor in (.45, .60, .75):
                screened = []
                for record in prediction_records:
                    candidates = []
                    for original, label, probability in original_by_image.get(record["sample_id"], ()):
                        if original["score"] < proposal_floor or probability < verify_floor:
                            continue
                        if original["class_id"] != label and original["score"] >= .40:
                            continue
                        candidates.append(dict(original, class_id=label,
                                               score=original["score"] * probability))
                    screened.append(dict(record, predictions=candidates))
                path = destination / f"hybrid-{proposal_floor}-{verify_floor}"
                path.mkdir()
                metrics = analyze(screened, original_ids,
                                  {key: taxonomy[key]["display_name"] for key in original_ids}, path)
                policies.append((validation_key(metrics), {
                    "proposal_floor": proposal_floor, "classifier_floor": verify_floor,
                    "end_to_end": metrics["micro"], "image_coverage": metrics["image_coverage"],
                    "added_ms_per_candidate": latency,
                }))
        report["selective_hybrid"] = max(policies, key=lambda row: row[0])[1]
    write(destination / "classifier-report.json", report)
    print(json.dumps({name: values for name, values in report.items() if name.startswith("val-")}), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--weights", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--cap", type=int, default=90)
    parser.add_argument("--detector-predictions", type=Path)
    parser.add_argument("--existing-head", type=Path)
    parser.add_argument("--train-full-frames", action="store_true")
    parser.add_argument("--frozen-policy", type=Path)
    args = parser.parse_args()
    run(args.weights, args.output, args.cap, args.detector_predictions, args.existing_head,
        args.train_full_frames, args.frozen_policy)
