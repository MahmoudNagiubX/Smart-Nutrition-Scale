from __future__ import annotations

import argparse
import cv2
import importlib
import json
import math
import numbers
import os
from pathlib import Path
import socket
import sys
import time
from unittest.mock import patch

from training.config import (
    ConfigurationError,
    EvaluationCondition,
    EvaluationConfig,
    EvaluationPlan,
    _file_sha256,
    _no_reparse_points,
    _safe_manifest_asset,
    validate_evaluation_config,
)
from training.dataset_preparation.taxonomy import Taxonomy


_OFFLINE_ENV = {
    "HF_HUB_OFFLINE": "1",
    "TRANSFORMERS_OFFLINE": "1",
    "YOLO_OFFLINE": "1",
    "ULTRALYTICS_OFFLINE": "true",
    "YOLO_AUTOINSTALL": "false",
    "WANDB_DISABLED": "true",
    "DO_NOT_TRACK": "1",
}


def _finite_number(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, numbers.Real):
        return None
    try:
        number = float(value)
    except (OverflowError, TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _as_sequence(value: object) -> list[object]:
    if value is None or isinstance(value, (str, bytes, dict)):
        return []
    if hasattr(value, "detach"):
        value = value.detach()
    if hasattr(value, "cpu"):
        value = value.cpu()
    if hasattr(value, "tolist"):
        value = value.tolist()
    try:
        return list(value)
    except TypeError:
        return []


def _class_name(names: object, class_id: int) -> str:
    if isinstance(names, dict):
        value = names.get(class_id, names.get(str(class_id), class_id))
    elif isinstance(names, (list, tuple)) and 0 <= class_id < len(names):
        value = names[class_id]
    else:
        value = class_id
    return str(value)


def summarize_validation_result(results: object) -> dict[str, object]:
    """Extract only finite metrics available in the installed framework result."""
    raw_metrics = getattr(results, "results_dict", {})
    if not isinstance(raw_metrics, dict):
        raw_metrics = {}
    metrics = {
        str(key): number
        for key, value in raw_metrics.items()
        if (number := _finite_number(value)) is not None
    }
    box = getattr(results, "box", None)
    class_ids_raw = _as_sequence(getattr(box, "ap_class_index", None)) if box is not None else []
    arrays = {
        "precision": _as_sequence(getattr(box, "p", None)) if box is not None else [],
        "recall": _as_sequence(getattr(box, "r", None)) if box is not None else [],
        "f1": _as_sequence(getattr(box, "f1", None)) if box is not None else [],
        "ap50": _as_sequence(getattr(box, "ap50", None)) if box is not None else [],
        "ap50_95": _as_sequence(getattr(box, "ap", None)) if box is not None else [],
    }
    class_ids: list[int] = []
    if all(isinstance(value, numbers.Integral) and not isinstance(value, bool) and value >= 0 for value in class_ids_raw):
        class_ids = [int(value) for value in class_ids_raw]
    positions: list[int] = []
    reason: str | None = None
    if not class_ids:
        reason = "framework returned no per-class indices"
    elif len(set(class_ids)) != len(class_ids):
        reason = "framework returned duplicate per-class indices"
    elif all(len(values) == len(class_ids) for values in arrays.values()):
        positions = list(range(len(class_ids)))
    elif all(len(values) > max(class_ids) for values in arrays.values()):
        positions = class_ids
    else:
        reason = "framework per-class metric arrays are absent or have incompatible lengths"

    per_class: list[dict[str, object]] = []
    status = "UNAVAILABLE" if reason else "AVAILABLE"
    if positions:
        names = getattr(results, "names", {})
        for class_id, position in zip(class_ids, positions):
            values = {key: _finite_number(array[position]) for key, array in arrays.items()}
            if any(value is None for value in values.values()):
                status = "PARTIAL"
            per_class.append(
                {
                    "class_id": class_id,
                    "class_name": _class_name(names, class_id),
                    **values,
                }
            )
        if status == "PARTIAL":
            reason = "framework returned missing or non-finite per-class values"

    raw_speed = getattr(results, "speed", None)
    speed = (
        {str(key): number for key, value in raw_speed.items() if (number := _finite_number(value)) is not None}
        if isinstance(raw_speed, dict)
        else None
    )
    return {
        "metrics": metrics,
        "per_class_metrics": per_class,
        "per_class_metrics_status": {"status": status, "reason": reason},
        "host_validation_speed_ms_per_image": speed,
    }


def _load_condition_samples(condition: EvaluationCondition, split: str) -> list[dict[str, object]]:
    manifest_path = condition.manifest_path
    expected_hash = condition.manifest_sha256
    if _file_sha256(manifest_path) != expected_hash:
        raise ConfigurationError("evaluation manifest changed after preflight")
    samples: list[dict[str, object]] = []
    sample_keys: set[tuple[str, str]] = set()
    for line_number, line in enumerate(manifest_path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ConfigurationError(f"evaluation manifest line {line_number} is malformed") from exc
        if not isinstance(row, dict) or row.get("split") != split:
            continue
        source, sample_id = row.get("source"), row.get("sample_id")
        if not isinstance(source, str) or not isinstance(sample_id, str) or not source or not sample_id:
            raise ConfigurationError(f"evaluation manifest line {line_number} lacks source/sample identity")
        key = (source, sample_id)
        if key in sample_keys:
            raise ConfigurationError("evaluation manifest contains duplicate source/sample IDs")
        sample_keys.add(key)
        image_path = _safe_manifest_asset(manifest_path.parent, row.get("image"), "image")
        label_path = _safe_manifest_asset(manifest_path.parent, row.get("label_file"), "label")
        image_sha, annotation_sha = row.get("sha256"), row.get("annotation_sha256")
        if not isinstance(image_sha, str) or _file_sha256(image_path) != image_sha:
            raise ConfigurationError(f"evaluation image hash changed for sample {sample_id}")
        if not isinstance(annotation_sha, str) or _file_sha256(label_path) != annotation_sha:
            raise ConfigurationError(f"evaluation annotation hash changed for sample {sample_id}")
        samples.append(
            {
                "source": source,
                "sample_id": sample_id,
                "image_path": image_path,
                "image_sha256": image_sha,
                "annotation_sha256": annotation_sha,
                "label_path": label_path,
            }
        )
    if not samples:
        raise ConfigurationError(f"evaluation manifest contains no {split} samples")
    return sorted(samples, key=lambda sample: (str(sample["source"]), str(sample["sample_id"])))


def _taxonomy_class_map(taxonomy_path: Path, expected_sha256: str, expected_version: str) -> dict[int, dict[str, str]]:
    if _file_sha256(taxonomy_path) != expected_sha256:
        raise ConfigurationError("taxonomy changed after evaluation preflight")
    try:
        taxonomy = Taxonomy.from_dict(json.loads(taxonomy_path.read_text(encoding="utf-8")))
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        raise ConfigurationError("evaluation taxonomy is missing or invalid") from exc
    if taxonomy.version != expected_version:
        raise ConfigurationError("evaluation taxonomy version changed after preflight")
    if taxonomy.status != "ready":
        raise ConfigurationError("actual evaluation requires a reviewed ready taxonomy")
    return {
        index: {"food_id": food_id, "display_name": taxonomy.canonical_classes[food_id]}
        for food_id, index in taxonomy.class_ids.items()
    }


def _verify_model_class_names(model: object, class_map: dict[int, dict[str, str]]) -> None:
    raw_names = getattr(model, "names", None)
    if isinstance(raw_names, dict):
        try:
            names = {int(index): str(name) for index, name in raw_names.items()}
        except (TypeError, ValueError) as exc:
            raise ConfigurationError("checkpoint class names are malformed") from exc
    elif isinstance(raw_names, (list, tuple)):
        names = {index: str(name) for index, name in enumerate(raw_names)}
    else:
        raise ConfigurationError("checkpoint does not expose a usable class-name map")
    expected = {index: value["display_name"] for index, value in class_map.items()}
    if names != expected:
        raise ConfigurationError("checkpoint class names do not match the pinned taxonomy")


def _ground_truth_rows(label_path: Path, width: int, height: int, class_map: dict[int, dict[str, str]]) -> list[dict[str, object]]:
    ground_truth: list[dict[str, object]] = []
    for line in label_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        values = line.split()
        if len(values) != 5:
            raise ConfigurationError("evaluation label row is malformed")
        try:
            class_id = int(values[0])
        except ValueError as exc:
            raise ConfigurationError("evaluation label class ID is malformed") from exc
        coords = [_finite_number(float(value)) for value in values[1:]]
        mapping = class_map.get(class_id)
        if mapping is None or any(value is None for value in coords):
            raise ConfigurationError("evaluation label contains an invalid or unmapped class")
        center_x, center_y, box_width, box_height = (float(value) for value in coords if value is not None)
        if not (0 <= center_x <= 1 and 0 <= center_y <= 1 and 0 < box_width <= 1 and 0 < box_height <= 1):
            raise ConfigurationError("evaluation label coordinates are outside normalized image bounds")
        x0, y0 = (center_x - box_width / 2) * width, (center_y - box_height / 2) * height
        x1, y1 = (center_x + box_width / 2) * width, (center_y + box_height / 2) * height
        if x0 < 0 or y0 < 0 or x1 > width or y1 > height:
            raise ConfigurationError("evaluation ground-truth box extends outside the image")
        ground_truth.append(
            {
                "class_id": class_id,
                "canonical_food_id": mapping["food_id"],
                "class_name": mapping["display_name"],
                "bbox_xyxy": [x0, y0, x1, y1],
            }
        )
    return ground_truth


def _box_iou(first: list[float], second: list[float]) -> float:
    width = max(0.0, min(first[2], second[2]) - max(first[0], second[0]))
    height = max(0.0, min(first[3], second[3]) - max(first[1], second[1]))
    intersection = width * height
    area_first = (first[2] - first[0]) * (first[3] - first[1])
    area_second = (second[2] - second[0]) * (second[3] - second[1])
    union = area_first + area_second - intersection
    return intersection / union if union > 0 else 0.0


def _error_categories(
    predictions: list[dict[str, object]],
    ground_truth: list[dict[str, object]],
    confidence_threshold: float,
    iou_threshold: float,
) -> dict[str, object]:
    localization_iou_floor = min(0.1, iou_threshold)
    counts = {
        "true_positive": 0,
        "class_confusion": 0,
        "localization": 0,
        "combined_classification_localization": 0,
        "duplicate": 0,
        "background_false_positive": 0,
        "missed_ground_truth": 0,
    }
    matched: set[int] = set()
    for prediction in sorted(predictions, key=lambda item: float(item["score"]), reverse=True):
        overlaps = [
            (_box_iou(prediction["bbox_xyxy"], truth["bbox_xyxy"]), index, truth)
            for index, truth in enumerate(ground_truth)
        ]
        same_class = [item for item in overlaps if item[2]["class_id"] == prediction["class_id"]]
        available_match = [item for item in same_class if item[0] >= iou_threshold and item[1] not in matched]
        if available_match:
            best = max(available_match, key=lambda item: item[0])
            matched.add(best[1])
            counts["true_positive"] += 1
        elif any(item[0] >= iou_threshold for item in overlaps if item[2]["class_id"] != prediction["class_id"]):
            counts["class_confusion"] += 1
        elif any(item[0] >= iou_threshold for item in same_class):
            counts["duplicate"] += 1
        elif any(item[0] > localization_iou_floor for item in overlaps if item[2]["class_id"] != prediction["class_id"]):
            counts["combined_classification_localization"] += 1
        elif any(item[0] > localization_iou_floor for item in same_class):
            counts["localization"] += 1
        else:
            counts["background_false_positive"] += 1
    counts["missed_ground_truth"] = len(ground_truth) - len(matched)
    return {
        "status": "COMPUTED",
        "confidence_threshold": confidence_threshold,
        "iou_threshold": iou_threshold,
        "localization_iou_floor": localization_iou_floor,
        "counts": counts,
        "denominators": {"ground_truth": len(ground_truth), "predictions": len(predictions)},
    }


def _prediction_rows(
    result: object,
    sample: dict[str, object],
    class_map: dict[int, dict[str, str]],
    confidence_threshold: float,
    iou_threshold: float,
) -> dict[str, object]:
    boxes = getattr(result, "boxes", None)
    if boxes is None:
        raw_xyxy = raw_classes = raw_scores = []
    else:
        raw_xyxy = _as_sequence(getattr(boxes, "xyxy", None))
        raw_classes = _as_sequence(getattr(boxes, "cls", None))
        raw_scores = _as_sequence(getattr(boxes, "conf", None))
    if not (len(raw_xyxy) == len(raw_classes) == len(raw_scores)):
        raise ConfigurationError("prediction box, class, and confidence arrays have different lengths")
    original_shape = _as_sequence(getattr(result, "orig_shape", None))
    if len(original_shape) != 2 or any(not isinstance(value, numbers.Integral) or int(value) <= 0 for value in original_shape):
        raise ConfigurationError("prediction result lacks valid original image dimensions")
    height, width = (int(value) for value in original_shape)
    predictions: list[dict[str, object]] = []
    for raw_box, raw_class, raw_score in zip(raw_xyxy, raw_classes, raw_scores):
        coordinates = _as_sequence(raw_box)
        if len(coordinates) != 4:
            raise ConfigurationError("prediction contains a malformed box")
        box = [_finite_number(value) for value in coordinates]
        class_number, score = _finite_number(raw_class), _finite_number(raw_score)
        if (
            any(value is None for value in box)
            or class_number is None
            or not class_number.is_integer()
            or score is None
            or not 0 <= score <= 1
        ):
            raise ConfigurationError("prediction contains non-finite or out-of-range values")
        x0, y0, x1, y1 = (float(value) for value in box if value is not None)
        class_id = int(class_number)
        if x0 < 0 or y0 < 0 or x1 > width or y1 > height or x1 <= x0 or y1 <= y0:
            raise ConfigurationError("prediction box must have positive area within its original image")
        mapping = class_map.get(class_id)
        if mapping is None:
            raise ConfigurationError(f"prediction contains an unmapped class ID: {class_id}")
        predictions.append(
            {
                "class_id": class_id,
                "canonical_food_id": mapping["food_id"],
                "class_name": mapping["display_name"],
                "bbox_xyxy": [x0, y0, x1, y1],
                "score": score,
            }
        )
    predictions.sort(key=lambda prediction: (prediction["class_id"], prediction["bbox_xyxy"], prediction["score"]))
    ground_truth = _ground_truth_rows(Path(sample["label_path"]), width, height, class_map)
    image = getattr(result, "orig_img", None)
    image_luminance_mean: float | None = None
    image_luminance_stddev: float | None = None
    if image is not None and getattr(image, "size", 0) > 0:
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY) if len(image.shape) == 3 else image
        image_luminance_mean = float(gray.mean())
        image_luminance_stddev = float(gray.std())
    box_area_fractions = [
        ((truth["bbox_xyxy"][2] - truth["bbox_xyxy"][0]) * (truth["bbox_xyxy"][3] - truth["bbox_xyxy"][1])) / (width * height)
        for truth in ground_truth
    ]
    return {
        "source": sample["source"],
        "sample_id": sample["sample_id"],
        "image_path": str(Path(sample["image_path"]).resolve()),
        "image_sha256": sample["image_sha256"],
        "annotation_sha256": sample["annotation_sha256"],
        "image_width": width,
        "image_height": height,
        "image_context": {
            "annotation_object_count": len(ground_truth),
            "small_object_count_under_1pct_image_area": sum(area < 0.01 for area in box_area_fractions),
            "very_small_object_count_under_0_25pct_image_area": sum(area < 0.0025 for area in box_area_fractions),
            "mean_box_area_fraction": sum(box_area_fractions) / len(box_area_fractions) if box_area_fractions else None,
            "mean_grayscale_luminance_0_255": image_luminance_mean,
            "grayscale_contrast_stddev_0_255": image_luminance_stddev,
            "occlusion_annotation_available": False,
        },
        "ground_truth": ground_truth,
        "predictions": predictions,
        "error_categories": _error_categories(predictions, ground_truth, confidence_threshold, iou_threshold),
    }


def _write_prediction_records(
    model: object,
    samples: list[dict[str, object]],
    output_path: Path,
    class_map: dict[int, dict[str, str]],
    *,
    image_size: int,
    confidence_threshold: float,
    iou_threshold: float,
    batch_size: int,
    nms: bool | None,
    augment: bool,
    max_det: int,
    agnostic_nms: bool,
) -> dict[str, object]:
    by_path = {
        os.path.normcase(str(Path(sample["image_path"]).resolve(strict=True))): sample
        for sample in samples
    }
    seen_paths: set[str] = set()
    aggregate_counts = {
        "true_positive": 0,
        "class_confusion": 0,
        "localization": 0,
        "combined_classification_localization": 0,
        "duplicate": 0,
        "background_false_positive": 0,
        "missed_ground_truth": 0,
    }
    denominators = {"ground_truth": 0, "predictions": 0}
    output_path.parent.mkdir(parents=True, exist_ok=True)
    prediction_started = time.perf_counter()
    with output_path.open("x", encoding="utf-8", newline="\n") as stream:
        for offset in range(0, len(samples), 64):
            batch = samples[offset : offset + 64]
            source_paths = [str(sample["image_path"]) for sample in batch]
            results = model.predict(
                source=source_paths,
                imgsz=image_size,
                conf=confidence_threshold,
                iou=iou_threshold,
                batch=batch_size,
                nms=nms,
                augment=augment,
                max_det=max_det,
                agnostic_nms=agnostic_nms,
                device=0,
                verbose=False,
                save=False,
                stream=True,
            )
            for result in results:
                raw_path = getattr(result, "path", None)
                if not isinstance(raw_path, (str, os.PathLike)):
                    raise ConfigurationError("prediction result lacks its local image path")
                key = os.path.normcase(str(Path(raw_path).resolve(strict=True)))
                sample = by_path.get(key)
                if sample is None or key in seen_paths:
                    raise ConfigurationError("prediction results do not match the pinned evaluation images")
                record = _prediction_rows(result, sample, class_map, confidence_threshold, iou_threshold)
                stream.write(json.dumps(record, sort_keys=True, separators=(",", ":")) + "\n")
                for count_name, value in record["error_categories"]["counts"].items():
                    aggregate_counts[count_name] += value
                for denominator_name, value in record["error_categories"]["denominators"].items():
                    denominators[denominator_name] += value
                seen_paths.add(key)
    if seen_paths != set(by_path):
        raise ConfigurationError("prediction pass did not return exactly one record per evaluation image")
    prediction_wall_seconds = time.perf_counter() - prediction_started
    return {
        "sample_count": len(seen_paths),
        "counts": aggregate_counts,
        "denominators": denominators,
        "confidence_threshold": confidence_threshold,
        "iou_threshold": iou_threshold,
        "host_prediction_pass_wall_seconds": prediction_wall_seconds,
        "host_prediction_pass_ms_per_image": prediction_wall_seconds * 1000 / len(seen_paths),
        "host_prediction_pass_images_per_second": len(seen_paths) / prediction_wall_seconds if prediction_wall_seconds > 0 else None,
    }


def run_evaluation(plan: EvaluationPlan) -> Path:
    if os.environ.get("SMARTNUTRI_ALLOW_EVALUATION") != "1":
        raise ConfigurationError("actual evaluation requires SMARTNUTRI_ALLOW_EVALUATION=1")
    plan = validate_evaluation_config(plan.config)
    if plan.run_gates:
        raise ConfigurationError("evaluation is gated: " + "; ".join(plan.run_gates))
    config = plan.config
    _no_reparse_points(config.model.output_dir.parent)
    output_root = config.model.output_dir.parent.resolve(strict=True) / config.model.output_dir.name
    if output_root.exists() or output_root.is_symlink() or (hasattr(output_root, "is_junction") and output_root.is_junction()):
        raise ConfigurationError("evaluation output directory must remain new until execution")
    class_map = _taxonomy_class_map(
        config.model.taxonomy_path,
        config.model.taxonomy_sha256,
        config.model.taxonomy_version,
    )
    output_root.mkdir()
    results_summary: list[dict[str, object]] = []
    gpu_name: str | None = None
    peak_allocated_bytes: int | None = None
    peak_reserved_bytes: int | None = None

    def deny_network(*_args: object, **_kwargs: object) -> None:
        raise OSError("network access is blocked by the local evaluation harness")

    with (
        patch.dict(os.environ, _OFFLINE_ENV),
        patch.object(socket.socket, "connect", side_effect=deny_network),
        patch.object(socket.socket, "connect_ex", side_effect=deny_network),
        patch.object(socket.socket, "sendto", side_effect=deny_network),
        patch.object(socket, "create_connection", side_effect=deny_network),
    ):
        try:
            torch = importlib.import_module("torch")
            if not torch.cuda.is_available():
                raise ConfigurationError("CUDA device 0 is unavailable; refusing an unmeasured CPU evaluation")
            gpu_name = str(torch.cuda.get_device_name(0))
            torch.cuda.reset_peak_memory_stats(0)
            ultralytics = importlib.import_module("ultralytics")
            settings = getattr(ultralytics, "settings", None)
            if settings is not None:
                for key in ("sync", "clearml", "comet", "dvc", "mlflow", "raytune", "wandb", "tensorboard"):
                    settings[key] = False
            model = ultralytics.YOLO(str(config.model.checkpoint_path))
            _verify_model_class_names(model, class_map)
            for condition in plan.conditions:
                samples = _load_condition_samples(condition, config.split)
                if len(samples) != plan.matched_sample_count:
                    raise ConfigurationError("evaluation sample count changed after preflight")
                native_model = getattr(model, "model", None)
                previous_end2end: bool | None = None
                change_end2end = config.nms is not None
                if change_end2end:
                    if native_model is None or not hasattr(native_model, "end2end"):
                        raise ConfigurationError("installed model cannot select the requested one-to-one or NMS head")
                    previous_end2end = bool(native_model.end2end)
                    # Both DetectionValidator and DetectionPredictor read the
                    # native model's end2end flag. Keep the selected head mode
                    # active for both passes so their metrics describe the same
                    # inference path.
                    native_model.end2end = config.nms is False
                try:
                    if config.augment:
                        summary = {
                            "status": "NOT_RUN",
                            "reason": "Ultralytics 8.4.230 DetectionValidator does not forward augment to model.forward; inference metrics are computed from the separate predict pass",
                            "per_class_metrics": [],
                            "per_class_metrics_status": {"status": "COMPUTED_FROM_PREDICTIONS"},
                            "host_validation_speed_ms_per_image": None,
                        }
                    else:
                        results = model.val(
                            data=str(condition.data_yaml),
                            split=config.split,
                            imgsz=config.model.image_size,
                            conf=config.confidence_threshold,
                            iou=config.iou_threshold,
                            batch=config.model.batch,
                            nms=config.nms,
                            max_det=config.max_det,
                            agnostic_nms=config.agnostic_nms,
                            device=0,
                            plots=config.plots,
                            save_json=False,
                            verbose=False,
                            project=str(output_root),
                            name=condition.name,
                            exist_ok=False,
                        )
                        summary = summarize_validation_result(results)
                    prediction_path = output_root / "predictions" / f"{condition.name}.jsonl"
                    prediction_summary = _write_prediction_records(
                        model,
                        samples,
                        prediction_path,
                        class_map,
                        image_size=config.model.image_size,
                        confidence_threshold=config.confidence_threshold,
                        iou_threshold=config.iou_threshold,
                        batch_size=int(config.model.batch) if isinstance(config.model.batch, int) else 1,
                        nms=config.nms,
                        augment=config.augment,
                        max_det=config.max_det,
                        agnostic_nms=config.agnostic_nms,
                    )
                finally:
                    if change_end2end and previous_end2end is not None:
                        native_model.end2end = previous_end2end
                results_summary.append(
                    {
                        "condition": condition.name,
                        "manifest_sha256": condition.manifest_sha256,
                        "prediction_records": prediction_path.relative_to(output_root).as_posix(),
                        "prediction_sample_count": prediction_summary["sample_count"],
                        "prediction_pass_timing": {
                            "host_wall_seconds": prediction_summary["host_prediction_pass_wall_seconds"],
                            "host_wall_ms_per_image": prediction_summary["host_prediction_pass_ms_per_image"],
                            "images_per_second": prediction_summary["host_prediction_pass_images_per_second"],
                            "scope": "end-to-end host pass over image paths, including decoding and predictor setup; not camera capture latency",
                        },
                        "error_categories": prediction_summary,
                        **summary,
                        "known_acceptance": {"status": "NOT_COMPUTED", "denominator": None, "reason": "requires an explicit known-food acceptance protocol and labeled denominator"},
                        "unknown_rejection": {"status": "NOT_COMPUTED", "denominator": None, "reason": "requires a separately labeled unknown-food evaluation set and denominator"},
                    }
                )
            peak_allocated_bytes = int(torch.cuda.max_memory_allocated(0))
            peak_reserved_bytes = int(torch.cuda.max_memory_reserved(0))
        except Exception as exc:
            raise ConfigurationError(f"local offline evaluation failed: {type(exc).__name__}") from exc
    (output_root / "evaluation-summary.json").write_text(
        json.dumps(
            {
                "checkpoint_sha256": config.model.checkpoint_sha256,
                "taxonomy_version": config.model.taxonomy_version,
                "split": config.split,
                "matched_sample_count": plan.matched_sample_count,
                "image_size": config.model.image_size,
                "class_map": {str(index): value for index, value in sorted(class_map.items())},
                "confidence_threshold": config.confidence_threshold,
                "iou_threshold": config.iou_threshold,
                "inference_settings": {
                    "nms": config.nms,
                    "augment": config.augment,
                    "agnostic_nms": config.agnostic_nms,
                    "max_det": config.max_det,
                    "batch": config.model.batch,
                    "plots": config.plots,
                },
                "gpu": {
                    "name": gpu_name,
                    "peak_cuda_allocated_bytes": peak_allocated_bytes,
                    "peak_cuda_reserved_bytes": peak_reserved_bytes,
                },
                "latency_method": {
                    "source": "Ultralytics validation results.speed",
                    "units": "milliseconds per image",
                    "limits": "host validation timing only; excludes separate prediction-recording pass and physical camera capture",
                },
                "conditions": results_summary,
            },
            sort_keys=True,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    return output_root


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Matched local-only detector evaluation harness")
    parser.add_argument("--config", type=Path, required=True, help="local JSON evaluation config")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dry-run", action="store_true", help="validate local assets and matched IDs without importing Ultralytics")
    mode.add_argument("--run", action="store_true", help="evaluate only when gates pass and SMARTNUTRI_ALLOW_EVALUATION=1")
    args = parser.parse_args(argv)
    try:
        document = json.loads(args.config.read_text(encoding="utf-8"))
        config = EvaluationConfig.from_dict(document)
        plan = validate_evaluation_config(config)
        if args.dry_run:
            print(
                json.dumps(
                    {
                        "validation": "PASS",
                        "mode": "DRY_RUN",
                        "split": config.split,
                        "matched_sample_count": plan.matched_sample_count,
                        "conditions": [
                            {"name": condition.name, "manifest_sha256": condition.manifest_sha256}
                            for condition in plan.conditions
                        ],
                        "execution_ready": plan.execution_ready,
                        "run_gates": plan.run_gates,
                        "output_dir": str(config.model.output_dir),
                        "known_acceptance": "NOT_COMPUTED: no real inference or acceptance protocol",
                        "unknown_rejection": "NOT_COMPUTED: no labeled unknown set",
                    },
                    sort_keys=True,
                    indent=2,
                )
            )
            return 0
        if os.environ.get("SMARTNUTRI_ALLOW_EVALUATION") != "1":
            raise ConfigurationError("actual evaluation requires SMARTNUTRI_ALLOW_EVALUATION=1 in addition to all verified gates")
        output = run_evaluation(plan)
        print(json.dumps({"evaluation_status": "COMPLETED", "output_dir": str(output)}, sort_keys=True))
        return 0
    except (ConfigurationError, OSError, json.JSONDecodeError, TypeError, ValueError) as exc:
        print(f"evaluation refused: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
