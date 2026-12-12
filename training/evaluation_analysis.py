from __future__ import annotations

import argparse
import csv
import json
import math
from pathlib import Path
import sys
from xml.sax.saxutils import escape

from training.evaluate import _box_iou, _error_categories

_IOU_THRESHOLDS = tuple(round(0.50 + 0.05 * index, 2) for index in range(10))


def _finite(value: object, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(float(value)):
        raise ValueError(f"{label} must be a finite number")
    return float(value)


def _load_records(path: Path, class_count: int) -> list[dict[str, object]]:
    records: list[dict[str, object]] = []
    seen: set[tuple[str, str]] = set()
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            record = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ValueError(f"prediction line {line_number} is invalid JSON") from exc
        if not isinstance(record, dict):
            raise ValueError(f"prediction line {line_number} must contain an object")
        source, sample_id = record.get("source"), record.get("sample_id")
        if not isinstance(source, str) or not isinstance(sample_id, str) or not source or not sample_id:
            raise ValueError(f"prediction line {line_number} lacks sample identity")
        identity = source, sample_id
        if identity in seen:
            raise ValueError(f"prediction line {line_number} duplicates a sample")
        seen.add(identity)
        for key in ("ground_truth", "predictions"):
            if not isinstance(record.get(key), list):
                raise ValueError(f"prediction line {line_number} has no {key} list")
        for kind in ("ground_truth", "predictions"):
            for item in record[kind]:
                if not isinstance(item, dict):
                    raise ValueError(f"prediction line {line_number} has an invalid {kind} row")
                class_id = item.get("class_id")
                box = item.get("bbox_xyxy")
                if isinstance(class_id, bool) or not isinstance(class_id, int) or not 0 <= class_id < class_count:
                    raise ValueError(f"prediction line {line_number} has an unmapped {kind} class ID")
                if not isinstance(box, list) or len(box) != 4:
                    raise ValueError(f"prediction line {line_number} has an invalid {kind} box")
                coords = [_finite(coord, f"{kind} coordinate") for coord in box]
                if coords[2] <= coords[0] or coords[3] <= coords[1]:
                    raise ValueError(f"prediction line {line_number} has a zero-area {kind} box")
                item["bbox_xyxy"] = coords
                if kind == "predictions":
                    item["score"] = _finite(item.get("score"), "prediction score")
                    if not 0 <= float(item["score"]) <= 1:
                        raise ValueError(f"prediction line {line_number} has an out-of-range score")
        records.append(record)
    if not records:
        raise ValueError("prediction file contains no evaluation images")
    return records


def _match_by_class(
    records: list[dict[str, object]], class_count: int, iou_threshold: float
) -> tuple[
    dict[int, dict[str, object]],
    dict[tuple[str, str], set[int]],
    dict[tuple[str, str], list[dict[str, object]]],
]:
    by_class: dict[int, dict[str, object]] = {
        class_id: {"ground_truth": 0, "detections": []} for class_id in range(class_count)
    }
    matched_by_image: dict[tuple[str, str], set[int]] = {}
    detections_by_image: dict[tuple[str, str], list[dict[str, object]]] = {}
    for record in records:
        identity = str(record["source"]), str(record["sample_id"])
        ground_truth = record["ground_truth"]
        predictions = record["predictions"]
        for truth in ground_truth:
            by_class[int(truth["class_id"])]["ground_truth"] += 1
        matched: set[int] = set()
        matched_by_image[identity] = matched
        detections_by_image[identity] = []
        predictions_by_class: dict[int, list[dict[str, object]]] = {}
        for prediction in predictions:
            predictions_by_class.setdefault(int(prediction["class_id"]), []).append(prediction)
        for class_id in range(class_count):
            truths = [
                (index, truth)
                for index, truth in enumerate(ground_truth)
                if int(truth["class_id"]) == class_id
            ]
            unmatched_by_iou = {threshold: {index for index, _ in truths} for threshold in _IOU_THRESHOLDS}
            unmatched_at_operating_iou = {index for index, _ in truths}
            class_predictions = sorted(
                predictions_by_class.get(class_id, []),
                key=lambda prediction: float(prediction["score"]),
                reverse=True,
            )
            for prediction in class_predictions:
                overlaps = {
                    truth_index: _box_iou(prediction["bbox_xyxy"], truth["bbox_xyxy"])
                    for truth_index, truth in truths
                }
                true_positive_by_iou: list[bool] = []
                for threshold in _IOU_THRESHOLDS:
                    available = [
                        (overlap, truth_index)
                        for truth_index, overlap in overlaps.items()
                        if truth_index in unmatched_by_iou[threshold]
                    ]
                    best = max(available, default=(0.0, -1))
                    is_true_positive_at_threshold = best[0] >= threshold
                    true_positive_by_iou.append(is_true_positive_at_threshold)
                    if is_true_positive_at_threshold:
                        unmatched_by_iou[threshold].remove(best[1])
                available_at_operating_iou = [
                    (overlap, truth_index)
                    for truth_index, overlap in overlaps.items()
                    if truth_index in unmatched_at_operating_iou
                ]
                best_at_operating_iou = max(available_at_operating_iou, default=(0.0, -1))
                is_true_positive = best_at_operating_iou[0] >= iou_threshold
                if is_true_positive:
                    unmatched_at_operating_iou.remove(best_at_operating_iou[1])
                    matched.add(best_at_operating_iou[1])
                detection = {
                    "score": float(prediction["score"]),
                    "true_positive": bool(is_true_positive),
                    "true_positive_by_iou": true_positive_by_iou,
                    "identity": identity,
                    "prediction": prediction,
                }
                by_class[class_id]["detections"].append(detection)
                detections_by_image[identity].append(detection)
    return by_class, matched_by_image, detections_by_image


def _average_precision(recall: list[float], precision: list[float]) -> float:
    """Match Ultralytics 8.4.230's COCO 101-point precision-envelope integration."""
    import bisect

    envelope = [1.0, *precision, 0.0, 0.0]
    for index in range(len(envelope) - 2, -1, -1):
        envelope[index] = max(envelope[index], envelope[index + 1])
    thresholds = [index / 100 for index in range(101)]
    return sum(envelope[1 + bisect.bisect_left(recall, value)] for value in thresholds) / len(thresholds)


def _prediction_detection_metrics(by_class: dict[int, dict[str, object]]) -> dict[str, object]:
    class_rows: list[dict[str, object]] = []
    all_ap50: list[float] = []
    all_ap50_95: list[float] = []
    for class_id, values in sorted(by_class.items()):
        ground_truth_count = int(values["ground_truth"])
        detections = sorted(values["detections"], key=lambda item: float(item["score"]), reverse=True)
        ap_by_iou: list[float] = []
        if ground_truth_count:
            for iou_index in range(len(_IOU_THRESHOLDS)):
                cumulative_tp = 0
                recall_values: list[float] = []
                precision_values: list[float] = []
                for rank, detection in enumerate(detections, start=1):
                    cumulative_tp += int(bool(detection["true_positive_by_iou"][iou_index]))
                    recall_values.append(cumulative_tp / ground_truth_count)
                    precision_values.append(cumulative_tp / rank)
                ap_by_iou.append(_average_precision(recall_values, precision_values))
            all_ap50.append(ap_by_iou[0])
            all_ap50_95.append(sum(ap_by_iou) / len(ap_by_iou))
        class_rows.append(
            {
                "class_id": class_id,
                "ground_truth": ground_truth_count,
                "candidate_predictions": len(detections),
                "ap50": ap_by_iou[0] if ap_by_iou else None,
                "ap50_95": sum(ap_by_iou) / len(ap_by_iou) if ap_by_iou else None,
                "ap_by_iou_0_50_to_0_95": ap_by_iou,
                "status": "AVAILABLE" if ap_by_iou else "NO_GROUND_TRUTH_SUPPORT",
            }
        )
    return {
        "status": "COMPUTED_FROM_PINNED_PREDICTION_RECORDS",
        "method": "Ultralytics COCO 101-point interpolated precision envelope; greedy class-aware matching by descending confidence at IoU thresholds 0.50:0.05:0.95",
        "iou_thresholds": list(_IOU_THRESHOLDS),
        "class_count_with_ground_truth": len(all_ap50),
        "map50": sum(all_ap50) / len(all_ap50) if all_ap50 else 0.0,
        "map50_95": sum(all_ap50_95) / len(all_ap50_95) if all_ap50_95 else 0.0,
        "per_class": class_rows,
    }


def _global_curve(by_class: dict[int, dict[str, object]], total_ground_truth: int) -> list[dict[str, float | int]]:
    detections = [
        detection
        for values in by_class.values()
        for detection in values["detections"]
    ]
    detections.sort(key=lambda item: float(item["score"]), reverse=True)
    curve: list[dict[str, float | int]] = [
        {
            "confidence": 1.000001,
            "accepted_predictions": 0,
            "true_positives": 0,
            "false_positives": 0,
            "false_negatives": total_ground_truth,
            "precision": 0.0,
            "recall": 0.0,
            "f1": 0.0,
        }
    ]
    accepted = true_positives = 0
    index = 0
    while index < len(detections):
        threshold = float(detections[index]["score"])
        group_end = index
        group_true_positives = 0
        while group_end < len(detections) and float(detections[group_end]["score"]) == threshold:
            accepted += 1
            group_true_positives += int(bool(detections[group_end]["true_positive"]))
            group_end += 1
        true_positives += group_true_positives
        false_positives = accepted - true_positives
        false_negatives = total_ground_truth - true_positives
        precision = true_positives / accepted if accepted else 0.0
        recall = true_positives / total_ground_truth if total_ground_truth else 0.0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        curve.append(
            {
                "confidence": threshold,
                "accepted_predictions": accepted,
                "true_positives": true_positives,
                "false_positives": false_positives,
                "false_negatives": false_negatives,
                "precision": precision,
                "recall": recall,
                "f1": f1,
            }
        )
        index = group_end
    return curve


def _best_f1(curve: list[dict[str, float | int]]) -> dict[str, float | int]:
    candidates = [row for row in curve if int(row["accepted_predictions"]) > 0]
    if not candidates:
        return curve[0]
    return max(candidates, key=lambda row: (float(row["f1"]), float(row["precision"]), float(row["recall"]), float(row["confidence"])))


def _maximum_recall_at_precision(curve: list[dict[str, float | int]], precision: float) -> dict[str, float | int] | None:
    candidates = [
        row for row in curve
        if int(row["accepted_predictions"]) > 0 and float(row["precision"]) >= precision
    ]
    return max(candidates, key=lambda row: (float(row["recall"]), float(row["precision"]), float(row["confidence"]))) if candidates else None


def _precision_at_recall(curve: list[dict[str, float | int]], recall: float) -> dict[str, float | int] | None:
    candidates = [
        row for row in curve
        if int(row["accepted_predictions"]) > 0 and float(row["recall"]) >= recall
    ]
    return max(candidates, key=lambda row: (float(row["precision"]), float(row["recall"]), float(row["confidence"]))) if candidates else None


def _metrics_at_threshold(
    by_class: dict[int, dict[str, object]],
    image_count: int,
    global_threshold: float,
    per_class_thresholds: dict[int, float] | None = None,
) -> dict[str, object]:
    total_gt = total_predictions = total_tp = 0
    present_class_precision: list[float] = []
    present_class_recall: list[float] = []
    present_class_f1: list[float] = []
    class_rows: list[dict[str, float | int]] = []
    for class_id, values in sorted(by_class.items()):
        threshold = per_class_thresholds.get(class_id, global_threshold) if per_class_thresholds is not None else global_threshold
        detections = [item for item in values["detections"] if float(item["score"]) >= threshold]
        gt_count = int(values["ground_truth"])
        tp_count = sum(bool(item["true_positive"]) for item in detections)
        pred_count = len(detections)
        fp_count = pred_count - tp_count
        precision = tp_count / pred_count if pred_count else 0.0
        recall = tp_count / gt_count if gt_count else None
        f1 = 2 * precision * recall / (precision + recall) if recall is not None and precision + recall else 0.0
        total_gt += gt_count
        total_predictions += pred_count
        total_tp += tp_count
        if gt_count:
            present_class_precision.append(precision)
            present_class_recall.append(float(recall))
            present_class_f1.append(f1)
        class_rows.append(
            {
                "class_id": class_id,
                "ground_truth": gt_count,
                "predictions": pred_count,
                "true_positives": tp_count,
                "false_positives": fp_count,
                "false_negatives": gt_count - tp_count,
                "precision": precision,
                "recall": recall if recall is not None else 0.0,
                "f1": f1,
            }
        )
    total_fp = total_predictions - total_tp
    micro_precision = total_tp / total_predictions if total_predictions else 0.0
    micro_recall = total_tp / total_gt if total_gt else 0.0
    micro_f1 = 2 * micro_precision * micro_recall / (micro_precision + micro_recall) if micro_precision + micro_recall else 0.0
    return {
        "confidence_threshold": global_threshold,
        "threshold_policy": "class-specific regularized thresholds" if per_class_thresholds is not None else "one global threshold",
        "micro": {
            "precision": micro_precision,
            "recall": micro_recall,
            "f1": micro_f1,
            "ground_truth": total_gt,
            "accepted_predictions": total_predictions,
            "true_positives": total_tp,
            "false_positives": total_fp,
            "false_negatives": total_gt - total_tp,
            "false_positives_per_image": total_fp / image_count if image_count else 0.0,
            "prediction_coverage_of_candidate_pool": total_predictions / sum(len(item["detections"]) for item in by_class.values()) if sum(len(item["detections"]) for item in by_class.values()) else 0.0,
        },
        "macro_over_classes_with_ground_truth": {
            "class_count": len(present_class_recall),
            "precision": sum(present_class_precision) / len(present_class_precision) if present_class_precision else 0.0,
            "recall": sum(present_class_recall) / len(present_class_recall) if present_class_recall else 0.0,
            "f1": sum(present_class_f1) / len(present_class_f1) if present_class_f1 else 0.0,
        },
        "per_class": class_rows,
    }


def _regularized_class_thresholds(
    by_class: dict[int, dict[str, object]],
    global_threshold: float,
    *,
    minimum_ground_truth: int = 30,
    minimum_candidates: int = 20,
    shrinkage_prior: float = 50.0,
    maximum_deviation: float = 0.15,
) -> tuple[dict[int, float], list[dict[str, object]]]:
    thresholds: dict[int, float] = {}
    rows: list[dict[str, object]] = []
    for class_id, values in sorted(by_class.items()):
        detections = values["detections"]
        gt_count = int(values["ground_truth"])
        if gt_count < minimum_ground_truth or len(detections) < minimum_candidates:
            selected = global_threshold
            status = "global_fallback_insufficient_support"
            raw_threshold = None
        else:
            candidates = sorted(detections, key=lambda item: float(item["score"]), reverse=True)
            class_curve: list[dict[str, float | int]] = []
            accepted = tp_count = index = 0
            while index < len(candidates):
                candidate = float(candidates[index]["score"])
                group_end = index
                while group_end < len(candidates) and float(candidates[group_end]["score"]) == candidate:
                    accepted += 1
                    tp_count += int(bool(candidates[group_end]["true_positive"]))
                    group_end += 1
                precision = tp_count / accepted if accepted else 0.0
                recall = tp_count / gt_count if gt_count else 0.0
                f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
                class_curve.append({"confidence": candidate, "precision": precision, "recall": recall, "f1": f1, "accepted_predictions": accepted})
                index = group_end
            raw = _best_f1(class_curve)
            raw_threshold = float(raw["confidence"])
            shrink = gt_count / (gt_count + shrinkage_prior)
            selected = global_threshold + shrink * (raw_threshold - global_threshold)
            selected = min(global_threshold + maximum_deviation, max(global_threshold - maximum_deviation, selected))
            status = "regularized_class_f1_threshold"
        thresholds[class_id] = selected
        rows.append(
            {
                "class_id": class_id,
                "ground_truth_support": gt_count,
                "candidate_detections": len(detections),
                "global_fallback_threshold": global_threshold,
                "raw_class_f1_threshold": raw_threshold,
                "regularized_threshold": selected,
                "status": status,
                "shrinkage_prior_ground_truth_equivalents": shrinkage_prior,
                "maximum_deviation_from_global": maximum_deviation,
            }
        )
    return thresholds, rows


def _confusion_matrix(
    records: list[dict[str, object]],
    class_count: int,
    confidence_threshold: float,
    iou_threshold: float,
    per_class_thresholds: dict[int, float] | None = None,
) -> list[list[int]]:
    background = class_count
    matrix = [[0 for _ in range(class_count + 1)] for _ in range(class_count + 1)]
    for record in records:
        truths = record["ground_truth"]
        predictions = sorted(
            (
                item
                for item in record["predictions"]
                if float(item["score"]) >= (per_class_thresholds.get(int(item["class_id"]), confidence_threshold) if per_class_thresholds is not None else confidence_threshold)
            ),
            key=lambda item: float(item["score"]),
            reverse=True,
        )
        unmatched = set(range(len(truths)))
        for prediction in predictions:
            overlaps = [
                (_box_iou(prediction["bbox_xyxy"], truth["bbox_xyxy"]), index)
                for index, truth in enumerate(truths)
                if index in unmatched
            ]
            best = max(overlaps, default=(0.0, -1))
            if best[0] >= iou_threshold:
                unmatched.remove(best[1])
                matrix[int(truths[best[1]]["class_id"])][int(prediction["class_id"])] += 1
            else:
                matrix[background][int(prediction["class_id"])] += 1
        for index in unmatched:
            matrix[int(truths[index]["class_id"])][background] += 1
    return matrix


def _subgroup_recall(
    records: list[dict[str, object]], matched_by_image: dict[tuple[str, str], set[int]],
) -> list[dict[str, object]]:
    groups: dict[tuple[str, str], list[int]] = {}
    for record in records:
        identity = str(record["source"]), str(record["sample_id"])
        truths = record["ground_truth"]
        context = record.get("image_context") if isinstance(record.get("image_context"), dict) else {}
        width, height = int(record.get("image_width", 0)), int(record.get("image_height", 0))
        object_count = len(truths)
        image_groups = [
            ("image_complexity", "single_object" if object_count == 1 else "2_to_4_objects" if object_count <= 4 else "5_or_more_objects"),
        ]
        brightness = context.get("mean_grayscale_luminance_0_255")
        if isinstance(brightness, (int, float)):
            image_groups.append(("lighting_proxy", "dark_le_64" if brightness <= 64 else "bright_gt_190" if brightness > 190 else "normal"))
        else:
            image_groups.append(("lighting_proxy", "not_recorded"))
        contrast = context.get("grayscale_contrast_stddev_0_255")
        if isinstance(contrast, (int, float)):
            image_groups.append(("contrast_proxy", "low_le_30" if contrast <= 30 else "high_gt_70" if contrast > 70 else "medium"))
        else:
            image_groups.append(("contrast_proxy", "not_recorded"))
        for truth_index, truth in enumerate(truths):
            box = truth["bbox_xyxy"]
            area_fraction = ((box[2] - box[0]) * (box[3] - box[1])) / (width * height) if width > 0 and height > 0 else 0.0
            size_group = "very_small_lt_0.25pct" if area_fraction < 0.0025 else "small_0.25_to_1pct" if area_fraction < 0.01 else "medium_1_to_10pct" if area_fraction < 0.1 else "large_ge_10pct"
            groups.setdefault(("object_size", size_group), []).append(int(truth_index in matched_by_image[identity]))
            for group in image_groups:
                groups.setdefault(group, []).append(int(truth_index in matched_by_image[identity]))
    return [
        {"dimension": dimension, "group": group, "ground_truth_count": len(values), "matched_count": sum(values), "recall": sum(values) / len(values) if values else 0.0}
        for (dimension, group), values in sorted(groups.items())
    ]


def _write_curve_csv(path: Path, curve: list[dict[str, float | int]]) -> None:
    fields = ("confidence", "precision", "recall", "f1", "accepted_predictions", "true_positives", "false_positives", "false_negatives")
    with path.open("x", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(curve)


def _write_simple_svg(path: Path, title: str, x_label: str, y_label: str, series: list[tuple[str, list[tuple[float, float]]]]) -> None:
    width, height = 900, 560
    left, top, plot_width, plot_height = 82, 58, 770, 410
    lines = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<rect width="100%" height="100%" fill="white"/>',
        f'<text x="{width / 2}" y="30" text-anchor="middle" font-family="Arial" font-size="20">{escape(title)}</text>',
    ]
    for tick in range(6):
        fraction = tick / 5
        y = top + plot_height * (1 - fraction)
        x = left + plot_width * fraction
        lines.append(f'<line x1="{left}" y1="{y:.1f}" x2="{left + plot_width}" y2="{y:.1f}" stroke="#dddddd"/>')
        lines.append(f'<line x1="{x:.1f}" y1="{top}" x2="{x:.1f}" y2="{top + plot_height}" stroke="#eeeeee"/>')
        lines.append(f'<text x="{left - 12}" y="{y + 5:.1f}" text-anchor="end" font-family="Arial" font-size="12">{fraction:.1f}</text>')
        lines.append(f'<text x="{x:.1f}" y="{top + plot_height + 22}" text-anchor="middle" font-family="Arial" font-size="12">{fraction:.1f}</text>')
    colors = ("#aa1e36", "#245b9e", "#398349", "#8a5aa3")
    for index, (label, points) in enumerate(series):
        if not points:
            continue
        stride = max(1, math.ceil(len(points) / 5000))
        sampled = points[::stride]
        if sampled[-1] != points[-1]:
            sampled.append(points[-1])
        path_data = " ".join(
            ("M" if point_index == 0 else "L")
            + f"{left + min(1.0, max(0.0, x_value)) * plot_width:.2f},{top + (1 - min(1.0, max(0.0, y_value))) * plot_height:.2f}"
            for point_index, (x_value, y_value) in enumerate(sampled)
        )
        lines.append(f'<path d="{path_data}" fill="none" stroke="{colors[index % len(colors)]}" stroke-width="2"/>')
        legend_y = top + 18 + index * 22
        lines.append(f'<line x1="{left + 12}" y1="{legend_y - 4}" x2="{left + 42}" y2="{legend_y - 4}" stroke="{colors[index % len(colors)]}" stroke-width="3"/>')
        lines.append(f'<text x="{left + 50}" y="{legend_y}" font-family="Arial" font-size="13">{escape(label)}</text>')
    lines.extend(
        [
            f'<text x="{left + plot_width / 2}" y="{height - 28}" text-anchor="middle" font-family="Arial" font-size="14">{escape(x_label)}</text>',
            f'<text x="20" y="{top + plot_height / 2}" text-anchor="middle" transform="rotate(-90 20 {top + plot_height / 2})" font-family="Arial" font-size="14">{escape(y_label)}</text>',
            '</svg>',
        ]
    )
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _write_confusion_svg(
    path: Path, matrix: list[list[int]], names: list[str], *,
    title: str = "Detection confusion matrix at IoU 0.50",
    predicted_axis: str = "Predicted class (background is final row/column)",
) -> None:
    size = len(matrix)
    cell = max(4, min(10, 660 // size))
    left, top, label_space = 160, 50, 90
    width, height = left + size * cell + label_space, top + size * cell + label_space
    maximum = max((value for row in matrix for value in row), default=1) or 1
    lines = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">', '<rect width="100%" height="100%" fill="white"/>']
    lines.append(f'<text x="{width / 2}" y="24" text-anchor="middle" font-family="Arial" font-size="16">{escape(title)}</text>')
    for row in range(size):
        for column in range(size):
            value = matrix[row][column]
            intensity = int(245 - 190 * value / maximum)
            color = f"#{intensity:02x}{intensity:02x}f5"
            lines.append(f'<rect x="{left + column * cell}" y="{top + row * cell}" width="{cell}" height="{cell}" fill="{color}" stroke="#ffffff" stroke-width="0.5"/>')
    for index, name in enumerate(names):
        if index % 5 == 0 or index == size - 1:
            lines.append(f'<text x="{left - 5}" y="{top + index * cell + cell}" text-anchor="end" font-family="Arial" font-size="9">{escape(name[:20])}</text>')
            lines.append(f'<text x="{left + index * cell + cell}" y="{top + size * cell + 12}" transform="rotate(60 {left + index * cell + cell} {top + size * cell + 12})" font-family="Arial" font-size="9">{escape(name[:20])}</text>')
    lines.append(f'<text x="{left + size * cell / 2}" y="{height - 8}" text-anchor="middle" font-family="Arial" font-size="12">{escape(predicted_axis)}</text>')
    lines.append(f'<text x="16" y="{top + size * cell / 2}" text-anchor="middle" transform="rotate(-90 16 {top + size * cell / 2})" font-family="Arial" font-size="12">True class</text>')
    lines.append('</svg>')
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def analyze(
    predictions_path: Path,
    validation_summary_path: Path,
    output_dir: Path,
    *,
    condition_name: str | None = None,
    iou_threshold: float = 0.5,
    fixed_threshold: float | None = None,
    fixed_class_thresholds: dict[int, float] | None = None,
    class_thresholds_approved: bool = False,
) -> dict[str, object]:
    if output_dir.exists():
        raise ValueError(f"analysis output already exists: {output_dir}")
    evaluation = json.loads(validation_summary_path.read_text(encoding="utf-8"))
    class_map_raw = evaluation.get("class_map")
    if not isinstance(class_map_raw, dict) or not class_map_raw:
        raise ValueError("validation summary lacks its pinned class map")
    class_count = len(class_map_raw)
    class_names = [str(class_map_raw[str(index)]["display_name"]) for index in range(class_count)]
    conditions = evaluation.get("conditions")
    if not isinstance(conditions, list) or not conditions:
        raise ValueError("validation summary contains no conditions")
    selected_condition = next((item for item in conditions if condition_name is None or item.get("condition") == condition_name), None)
    if selected_condition is None:
        raise ValueError(f"condition was not found in validation summary: {condition_name}")
    split = evaluation.get("split")
    if split == "test" and fixed_threshold is None:
        raise ValueError("held-out analysis requires a confidence threshold frozen on selection validation")
    if fixed_threshold is not None and not 0 <= fixed_threshold <= 1:
        raise ValueError("fixed threshold must be in [0, 1]")
    if fixed_class_thresholds is not None:
        if any(isinstance(class_id, bool) or not isinstance(class_id, int) or not 0 <= class_id < class_count for class_id in fixed_class_thresholds):
            raise ValueError("fixed class-threshold map contains an invalid class ID")
        if any(not math.isfinite(float(value)) or not 0 <= float(value) <= 1 for value in fixed_class_thresholds.values()):
            raise ValueError("fixed class-threshold values must be finite and in [0, 1]")
    prediction_relative = selected_condition.get("prediction_records")
    if not isinstance(prediction_relative, str):
        raise ValueError("selected evaluation condition lacks its prediction-record path")
    prediction_file = predictions_path if predictions_path.is_absolute() else validation_summary_path.parent / prediction_relative
    if not prediction_file.is_file():
        raise ValueError(f"prediction records are missing: {prediction_file}")
    records = _load_records(prediction_file, class_count)
    by_class, matched_by_image, detections_by_image = _match_by_class(records, class_count, iou_threshold)
    inference_metrics = _prediction_detection_metrics(by_class)
    total_ground_truth = sum(int(values["ground_truth"]) for values in by_class.values())
    curve = _global_curve(by_class, total_ground_truth)
    if split == "test":
        threshold = float(fixed_threshold)
        operating_rule = "frozen selection-validation threshold; held-out scores were not used for threshold selection"
        precision_targets = None
        recall_targets = None
        best_f1 = None
        precision_first = None
        global_metrics = _metrics_at_threshold(by_class, len(records), threshold)
        class_thresholds = {class_id: threshold for class_id in range(class_count)}
        if fixed_class_thresholds is not None and class_thresholds_approved:
            class_thresholds.update(fixed_class_thresholds)
        class_metrics = _metrics_at_threshold(by_class, len(records), threshold, class_thresholds)
        class_threshold_rows = [
            {
                "class_id": class_id,
                "ground_truth_support": int(values["ground_truth"]),
                "candidate_detections": len(values["detections"]),
                "global_fallback_threshold": threshold,
                "raw_class_f1_threshold": None,
                "regularized_threshold": class_thresholds[class_id],
                "status": "frozen_from_selection_validation" if fixed_class_thresholds is not None and class_thresholds_approved else "frozen_global_threshold_no_test_tuning",
                "shrinkage_prior_ground_truth_equivalents": None,
                "maximum_deviation_from_global": 0.0,
            }
            for class_id, values in sorted(by_class.items())
        ]
        class_specific_f1 = float(class_metrics["macro_over_classes_with_ground_truth"]["f1"])
        class_global_f1 = float(global_metrics["macro_over_classes_with_ground_truth"]["f1"])
        class_specific_beneficial = bool(class_thresholds_approved) if fixed_class_thresholds is not None else False
    else:
        best_f1 = _best_f1(curve)
        precision_targets = {
            f"max_recall_at_precision_{int(target * 100)}pct": _maximum_recall_at_precision(curve, target)
            for target in (0.70, 0.75, 0.80)
        }
        recall_targets = {
            f"max_precision_at_recall_{int(target * 100)}pct": _precision_at_recall(curve, target)
            for target in (0.40, 0.50, 0.60)
        }
        precision_first = _maximum_recall_at_precision(curve, 0.70)
        if precision_first is not None and float(precision_first["recall"]) >= 0.40:
            operating = precision_first
            operating_rule = "maximum recall at precision >=70%, constrained to recall >=40%"
        else:
            operating = best_f1
            operating_rule = "balanced micro F1; the 70% precision and 40% recall joint target was not reached"
        threshold = min(1.0, max(0.0, float(operating["confidence"])))
        global_metrics = _metrics_at_threshold(by_class, len(records), threshold)
        class_thresholds, class_threshold_rows = _regularized_class_thresholds(by_class, threshold)
        class_metrics = _metrics_at_threshold(by_class, len(records), threshold, class_thresholds)
        class_global_f1 = float(global_metrics["macro_over_classes_with_ground_truth"]["f1"])
        class_specific_f1 = float(class_metrics["macro_over_classes_with_ground_truth"]["f1"])
        class_specific_beneficial = (
            class_specific_f1 >= class_global_f1 + 0.01
            and float(class_metrics["micro"]["recall"]) >= float(global_metrics["micro"]["recall"]) - 0.01
            and float(class_metrics["micro"]["precision"]) >= float(global_metrics["micro"]["precision"]) - 0.02
        )
    class_results = {
        int(row["class_id"]): row for row in global_metrics["per_class"]
    }
    evaluation_per_class: dict[int, dict[str, object]] = {}
    raw_per_class = selected_condition.get("per_class_metrics", [])
    if isinstance(raw_per_class, list):
        for item in raw_per_class:
            if isinstance(item, dict) and isinstance(item.get("class_id"), int):
                evaluation_per_class[int(item["class_id"])] = item
    for class_id, row in enumerate(class_threshold_rows):
        row["class_name"] = class_names[class_id]
        row["confidence_precision_at_global_threshold"] = class_results[class_id]["precision"]
        row["confidence_recall_at_global_threshold"] = class_results[class_id]["recall"]
        row["confidence_precision_at_regularized_threshold"] = class_metrics["per_class"][class_id]["precision"]
        row["confidence_recall_at_regularized_threshold"] = class_metrics["per_class"][class_id]["recall"]
        row["ap50"] = inference_metrics["per_class"][class_id]["ap50"]
        row["ap50_95"] = inference_metrics["per_class"][class_id]["ap50_95"]
        row["validator_ap50"] = evaluation_per_class.get(class_id, {}).get("ap50")
        row["validator_ap50_95"] = evaluation_per_class.get(class_id, {}).get("ap50_95")
        row["ap_status"] = inference_metrics["per_class"][class_id]["status"]
    validator_metrics = selected_condition.get("metrics", {})
    validator_map50 = validator_metrics.get("metrics/mAP50(B)") if isinstance(validator_metrics, dict) else None
    validator_map50_95 = validator_metrics.get("metrics/mAP50-95(B)") if isinstance(validator_metrics, dict) else None
    validator_crosscheck = {
        "validator_map50": validator_map50,
        "prediction_records_map50": inference_metrics["map50"],
        "absolute_difference_map50": abs(float(validator_map50) - float(inference_metrics["map50"])) if isinstance(validator_map50, (int, float)) else None,
        "validator_map50_95": validator_map50_95,
        "prediction_records_map50_95": inference_metrics["map50_95"],
        "absolute_difference_map50_95": abs(float(validator_map50_95) - float(inference_metrics["map50_95"])) if isinstance(validator_map50_95, (int, float)) else None,
        "status": "AVAILABLE" if isinstance(validator_map50, (int, float)) and isinstance(validator_map50_95, (int, float)) else "VALIDATOR_NOT_RUN_OR_METRICS_UNAVAILABLE",
    }

    error_counts: dict[str, int] = {}
    error_denominators = {"ground_truth": 0, "predictions": 0}
    high_confidence_false_positives: list[dict[str, object]] = []
    low_confidence_true_positives = 0
    error_examples: list[dict[str, object]] = []
    for record in records:
        predictions = record["predictions"]
        truths = record["ground_truth"]
        accepted = [
            item for item in predictions
            if float(item["score"]) >= class_thresholds.get(int(item["class_id"]), threshold)
        ]
        categories = _error_categories(accepted, truths, threshold, iou_threshold)
        for name, count in categories["counts"].items():
            error_counts[name] = error_counts.get(name, 0) + int(count)
        error_denominators["ground_truth"] += int(categories["denominators"]["ground_truth"])
        error_denominators["predictions"] += len(accepted)
        identity = (str(record["source"]), str(record["sample_id"]))
        detection_rows = detections_by_image[identity]
        correct_predictions = [item for item in detection_rows if item["true_positive"]]
        low_confidence_true_positives += sum(float(item["score"]) < class_thresholds.get(int(item["prediction"]["class_id"]), threshold) for item in correct_predictions)
        local_counts = categories["counts"]
        if local_counts["background_false_positive"] + local_counts["class_confusion"] + local_counts["localization"] + local_counts["combined_classification_localization"] + local_counts["duplicate"] + local_counts["missed_ground_truth"]:
            error_examples.append(
                {
                    "source": record["source"],
                    "sample_id": record["sample_id"],
                    "image_path": record.get("image_path"),
                    "ground_truth_count": len(truths),
                    "accepted_prediction_count": len(accepted),
                    "error_counts": local_counts,
                    "missed_classes": [class_names[int(truths[index]["class_id"])] for index in range(len(truths)) if index not in matched_by_image[identity]],
                }
            )
        for detection in detection_rows:
            prediction_threshold = class_thresholds.get(int(detection["prediction"]["class_id"]), threshold)
            if detection["true_positive"] or float(detection["score"]) < max(prediction_threshold, 0.70):
                continue
            prediction = detection["prediction"]
            high_confidence_false_positives.append(
                {
                    "source": record["source"],
                    "sample_id": record["sample_id"],
                    "image_path": record.get("image_path"),
                    "predicted_class": class_names[int(prediction["class_id"])],
                    "class_id": int(prediction["class_id"]),
                    "confidence": float(prediction["score"]),
                    "bbox_xyxy": prediction["bbox_xyxy"],
                }
            )
    high_confidence_false_positives.sort(key=lambda item: float(item["confidence"]), reverse=True)
    error_examples.sort(
        key=lambda item: (
            sum(int(value) for value in item["error_counts"].values()),
            int(item["ground_truth_count"]),
        ),
        reverse=True,
    )
    matrix = _confusion_matrix(records, class_count, threshold, iou_threshold, class_thresholds)
    subgroups = _subgroup_recall(records, matched_by_image)
    candidate_count = sum(len(values["detections"]) for values in by_class.values())
    summary: dict[str, object] = {
        "status": "COMPUTED",
        "split": split,
        "condition": selected_condition.get("condition"),
        "checkpoint_sha256": evaluation.get("checkpoint_sha256"),
        "sample_count": len(records),
        "class_count": class_count,
        "iou_threshold": iou_threshold,
        "candidate_confidence_floor": min((float(item["score"]) for values in by_class.values() for item in values["detections"]), default=None),
        "candidate_detection_count": candidate_count,
        "operating_point_rule": operating_rule,
        "recommended_global_confidence_threshold": threshold,
        "global_operating_point": global_metrics,
        "inference_metrics_from_prediction_records": inference_metrics,
        "ultralytics_validator_crosscheck": validator_crosscheck,
        "class_specific_regularized_thresholds": {
            "status": "IN_SAMPLE_VALIDATION_CANDIDATE" if split == "val" else "FROZEN_FROM_SELECTION_VALIDATION" if fixed_class_thresholds is not None and class_thresholds_approved else "NOT_TUNED_ON_HELD_OUT",
            "beneficial_by_predeclared_macro_f1_rule": class_specific_beneficial,
            "rule": "use class-specific thresholds only if macro F1 improves by >=0.01, micro recall falls by <=0.01, and micro precision falls by <=0.02; per-class threshold shrinks toward global threshold with prior strength 50 GTs, requires >=30 GTs and >=20 candidate detections, and is capped to +/-0.15 confidence",
            "regularized_operating_point": class_metrics,
        },
        "threshold_tradeoffs": (
            {
                "maximum_recall_at_precision": precision_targets,
                "maximum_precision_at_recall": recall_targets,
                "best_balanced_micro_f1": best_f1,
                "maximum_recall_at_70pct_precision_and_minimum_40pct_recall": precision_first,
            }
            if split == "val"
            else {"status": "NOT_OPTIMIZED_ON_HELD_OUT", "fixed_selection_validation_threshold": threshold}
        ),
        "error_analysis_at_recommended_global_threshold": {
            "counts": error_counts,
            "denominators": error_denominators,
            "high_confidence_false_positives_confidence_ge_max_global_or_0_70": len(high_confidence_false_positives),
            "low_confidence_correct_detections_below_recommended_threshold": low_confidence_true_positives,
            "ranked_causes": sorted(error_counts.items(), key=lambda item: (-item[1], item[0])),
            "occlusion_annotation_available": False,
            "lighting_and_clutter": "brightness/contrast and annotation object count are proxies only; no verified occlusion labels",
        },
        "ultralytics_metrics_for_condition": selected_condition,
        "limits": [
            "operating-point and class-threshold metrics are computed on selection validation and are not an independent estimate",
            "mAP50 and mAP50-95 come from the installed Ultralytics validator; threshold-level precision and recall use greedy class-aware matching at the configured IoU threshold",
            "unsupported foods, empty plates, and non-food rejection require a separately verified labeled evaluation set",
            "class-specific threshold status is a validation candidate and must be frozen before the single held-out evaluation",
        ],
    }
    output_dir.mkdir(parents=True, exist_ok=False)
    (output_dir / "analysis-summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True, allow_nan=False) + "\n", encoding="utf-8")
    _write_curve_csv(output_dir / "threshold-curves.csv", curve)
    with (output_dir / "per-class-performance.csv").open("x", encoding="utf-8", newline="") as stream:
        fieldnames = ("class_id", "class_name", "ground_truth", "predictions", "true_positives", "false_positives", "false_negatives", "precision", "recall", "f1", "ap50", "ap50_95", "validator_ap50", "validator_ap50_95", "ap_status")
        writer = csv.DictWriter(stream, fieldnames=fieldnames)
        writer.writeheader()
        for class_id, values in enumerate(global_metrics["per_class"]):
            writer.writerow({"class_name": class_names[class_id], **values, "ap50": inference_metrics["per_class"][class_id]["ap50"], "ap50_95": inference_metrics["per_class"][class_id]["ap50_95"], "validator_ap50": evaluation_per_class.get(class_id, {}).get("ap50"), "validator_ap50_95": evaluation_per_class.get(class_id, {}).get("ap50_95"), "ap_status": inference_metrics["per_class"][class_id]["status"]})
    with (output_dir / "per-class-confidence-thresholds.csv").open("x", encoding="utf-8", newline="") as stream:
        columns = tuple(class_threshold_rows[0].keys())
        writer = csv.DictWriter(stream, fieldnames=columns)
        writer.writeheader()
        writer.writerows(class_threshold_rows)
    with (output_dir / "confusion-matrix-iou50.csv").open("x", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["true\\predicted", *class_names, "background"])
        for class_id, row in enumerate(matrix):
            writer.writerow([class_names[class_id] if class_id < class_count else "background", *row])
    (output_dir / "error-categories.json").write_text(json.dumps({"counts": error_counts, "denominators": error_denominators, "examples": error_examples[:100], "high_confidence_false_positives": high_confidence_false_positives[:100]}, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    with (output_dir / "subgroup-recall.csv").open("x", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=("dimension", "group", "ground_truth_count", "matched_count", "recall"))
        writer.writeheader()
        writer.writerows(subgroups)
    confidence_points = [(float(row["confidence"]), float(row["precision"])) for row in reversed(curve)]
    recall_points = [(float(row["confidence"]), float(row["recall"])) for row in reversed(curve)]
    f1_points = [(float(row["confidence"]), float(row["f1"])) for row in reversed(curve)]
    pr_points = [(float(row["recall"]), float(row["precision"])) for row in reversed(curve)]
    _write_simple_svg(output_dir / "precision-recall.svg", "Precision-Recall at IoU 0.50", "Recall", "Precision", [("IoU 0.50", pr_points)])
    _write_simple_svg(output_dir / "precision-confidence.svg", "Precision by confidence", "Confidence threshold", "Precision", [("Global", confidence_points)])
    _write_simple_svg(output_dir / "recall-confidence.svg", "Recall by confidence", "Confidence threshold", "Recall", [("Global", recall_points)])
    _write_simple_svg(output_dir / "f1-confidence.svg", "F1 by confidence", "Confidence threshold", "F1", [("Global", f1_points)])
    _write_confusion_svg(output_dir / "confusion-matrix-iou50.svg", matrix, [*class_names, "background"])
    deployment_candidate = {
        "checkpoint_sha256": evaluation.get("checkpoint_sha256"),
        "evaluation_condition": selected_condition.get("condition"),
        "image_size": evaluation.get("image_size"),
        "inference_settings": evaluation.get("inference_settings"),
        "confidence_threshold": threshold,
        "class_specific_thresholds_candidate_only": {
            str(class_id): class_thresholds[class_id] for class_id in range(class_count)
        } if split == "val" else {},
        "class_specific_thresholds_beneficial_on_selection_validation": class_specific_beneficial,
        "held_out_status": "NOT_EVALUATED" if split == "val" else "EVALUATED_ONCE_AT_FROZEN_THRESHOLD",
    }
    (output_dir / "inference-candidate.json").write_text(json.dumps(deployment_candidate, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Analyze local YOLO validation predictions without running inference")
    parser.add_argument("--predictions", type=Path, help="optional path overriding the condition prediction_records path")
    parser.add_argument("--validation-summary", type=Path, required=True)
    parser.add_argument("--condition", type=str)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--iou", type=float, default=0.5)
    parser.add_argument("--fixed-threshold", type=float, help="required for split=test; freeze this value from selection validation")
    parser.add_argument("--fixed-inference-candidate", type=Path, help="selection-validation inference-candidate.json to freeze for split=test")
    args = parser.parse_args(argv)
    try:
        if not 0 < args.iou <= 1:
            raise ValueError("IoU threshold must be in (0, 1]")
        fixed_threshold = args.fixed_threshold
        fixed_class_thresholds: dict[int, float] | None = None
        class_thresholds_approved = False
        if args.fixed_inference_candidate is not None:
            candidate = json.loads(args.fixed_inference_candidate.read_text(encoding="utf-8"))
            evaluation = json.loads(args.validation_summary.read_text(encoding="utf-8"))
            if candidate.get("checkpoint_sha256") != evaluation.get("checkpoint_sha256"):
                raise ValueError("frozen inference candidate checkpoint hash does not match the held-out evaluation")
            candidate_size = candidate.get("image_size")
            if candidate_size != evaluation.get("image_size"):
                raise ValueError("frozen inference candidate image size does not match held-out evaluation")
            if candidate.get("inference_settings") != evaluation.get("inference_settings"):
                raise ValueError("frozen inference candidate settings do not match held-out evaluation")
            fixed_threshold = _finite(candidate.get("confidence_threshold"), "frozen global confidence threshold")
            class_thresholds_approved = candidate.get("class_specific_thresholds_beneficial_on_selection_validation") is True
            raw_class_thresholds = candidate.get("class_specific_thresholds_candidate_only", {})
            if class_thresholds_approved:
                if not isinstance(raw_class_thresholds, dict):
                    raise ValueError("approved class-specific thresholds are malformed")
                fixed_class_thresholds = {int(class_id): _finite(value, "frozen class confidence threshold") for class_id, value in raw_class_thresholds.items()}
        result = analyze(
            args.predictions or Path(""),
            args.validation_summary,
            args.output_dir,
            condition_name=args.condition,
            iou_threshold=args.iou,
            fixed_threshold=fixed_threshold,
            fixed_class_thresholds=fixed_class_thresholds,
            class_thresholds_approved=class_thresholds_approved,
        )
        print(json.dumps({"status": result["status"], "output_dir": str(args.output_dir), "recommended_global_confidence_threshold": result["recommended_global_confidence_threshold"]}, sort_keys=True))
        return 0
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
        print(f"evaluation analysis refused: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
