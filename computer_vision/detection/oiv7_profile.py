"""Pinned food-only class mapping for the official YOLOv8m Open Images V7 model."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from computer_vision.preprocessing.pipeline import ProcessingConfig, ROI

from .yolo_adapter import LocalYoloDetector


_PROFILE = Path(__file__).with_name("oiv7_food_demo_model.json")
_BASE_PROFILE = Path(__file__).with_name("food_demo_model.json")
_EXPECTED_CLASSES = (
    (10, "Apple", "myfoodrepo-v2.1:apple", "apple"),
    (21, "Banana", "myfoodrepo-v2.1:banana", "banana"),
    (65, "Bread", "myfoodrepo-v2.1:bread", "bread"),
    (92, "Carrot", "myfoodrepo-v2.1:carrot", "carrot"),
    (146, "Cucumber", "myfoodrepo-v2.1:cucumber", "cucumber"),
    (178, "Egg (Food)", "myfoodrepo-v2.1:egg", "egg"),
    (207, "French fries", "myfoodrepo-v2.1:chips_french_fries", "chips_french_fries"),
    (356, "Orange", "myfoodrepo-v2.1:orange", "orange"),
    (404, "Potato", "myfoodrepo-v2.1:potato", "potato"),
    (540, "Tomato", "myfoodrepo-v2.1:tomato", "tomato"),
)


def _read_profile(
    profile_path: Path | None = None,
    *,
    project_root: Path | None = None,
) -> tuple[Path, dict[str, Any]]:
    path = Path(profile_path) if profile_path is not None else _PROFILE
    root = Path(project_root).resolve(strict=True) if project_root is not None else _PROFILE.parents[2]
    if not path.is_absolute():
        path = root / path
    path = path.resolve(strict=True)
    try:
        path.relative_to(root)
    except ValueError as exc:
        raise ValueError("OIV7 profile must remain inside the workspace") from exc
    try:
        profile = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("OIV7 model profile is unavailable or invalid JSON") from exc
    if not isinstance(profile, dict) or profile.get("schema_version") != 1:
        raise ValueError("unsupported OIV7 model profile schema")

    model = profile.get("model")
    taxonomy = profile.get("taxonomy")
    rows = profile.get("classes")
    input_profile = profile.get("input")
    inference = profile.get("inference")
    if not all(isinstance(value, dict) for value in (model, taxonomy, input_profile, inference)):
        raise ValueError("OIV7 model profile is missing required metadata")
    if (
        model.get("family") != "YOLOv8m"
        or model.get("dataset") != "Open Images V7"
        or model.get("task") != "detect"
        or model.get("class_count") != 601
        or model.get("checkpoint_bytes") != 52732835
        or model.get("checkpoint_sha256") != "21ffa3718c577ac23e708e4c0544c49a20682efa03914d5f816166b54e8fd3fe"
        or model.get("source_url") != "https://github.com/ultralytics/assets/releases/download/v8.4.0/yolov8m-oiv7.pt"
        or model.get("license") != "AGPL-3.0"
        or model.get("ultralytics_version") != "8.4.230"
    ):
        raise ValueError("OIV7 checkpoint provenance or runtime metadata changed")

    base = json.loads(_BASE_PROFILE.read_text(encoding="utf-8"))
    base_taxonomy = base.get("taxonomy", {})
    if (
        taxonomy.get("version") != base_taxonomy.get("version")
        or taxonomy.get("sha256") != base_taxonomy.get("sha256")
    ):
        raise ValueError("OIV7 profile does not reuse the approved SmartNutri taxonomy")
    base_foods = {row["food_id"]: row for row in base.get("classes", [])}
    if not isinstance(rows, list) or len(rows) != len(_EXPECTED_CLASSES):
        raise ValueError("OIV7 supported class mapping must contain exactly the reviewed foods")
    for row, expected in zip(rows, _EXPECTED_CLASSES, strict=True):
        class_id, model_name, food_id, display_name = expected
        if not isinstance(row, dict) or row != {
            "model_class_id": class_id,
            "model_name": model_name,
            "food_id": food_id,
            "display_name": display_name,
        }:
            raise ValueError("OIV7 class IDs or exact class names do not match the verified checkpoint")
        if food_id not in base_foods or base_foods[food_id].get("display_name") != display_name:
            raise ValueError("OIV7 food mapping is not in the reviewed SmartNutri taxonomy")

    checkpoint_relative = Path(str(model.get("checkpoint_path", "")))
    if checkpoint_relative.is_absolute():
        raise ValueError("OIV7 checkpoint path must be workspace-relative")
    checkpoint = (root / checkpoint_relative).resolve(strict=False)
    try:
        checkpoint.relative_to(root)
    except ValueError as exc:
        raise ValueError("OIV7 checkpoint must remain inside the workspace") from exc

    if (
        input_profile.get("size") != 640
        or input_profile.get("batch") != 1
        or input_profile.get("device") != 0
        or not isinstance(input_profile.get("roi_normalized_xywh"), list)
        or len(input_profile["roi_normalized_xywh"]) != 4
    ):
        raise ValueError("OIV7 input size or ROI profile is invalid")
    roi = ROI(*(float(value) for value in input_profile["roi_normalized_xywh"]))
    roi.to_pixels(1000, 1000)

    confidence = inference.get("confidence")
    iou = inference.get("iou_threshold")
    max_det = inference.get("max_det")
    if (
        not isinstance(confidence, (int, float))
        or isinstance(confidence, bool)
        or not 0 < confidence < 1
        or not isinstance(iou, (int, float))
        or isinstance(iou, bool)
        or not 0 < iou <= 1
        or type(max_det) is not int
        or not 1 <= max_det <= 3000
        or inference.get("nms") != "YOLOv8 standard class-aware NMS"
        or inference.get("filter_before_nms") is not True
        or inference.get("test_time_augmentation") is not False
    ):
        raise ValueError("OIV7 NMS, confidence, or inference options are invalid")
    return root, profile


def load_oiv7_demo_detector(
    profile_path: Path | None = None,
    *,
    project_root: Path | None = None,
) -> LocalYoloDetector:
    """Create a lazy, hash-pinned adapter that emits only nutrition-backed food classes."""
    root, profile = _read_profile(profile_path, project_root=project_root)
    model = profile["model"]
    rows = profile["classes"]
    class_map = {row["model_class_id"]: row["food_id"] for row in rows}
    class_names = {row["model_class_id"]: row["model_name"] for row in rows}
    return LocalYoloDetector(
        (root / model["checkpoint_path"]).resolve(strict=False),
        class_map,
        class_names=class_names,
        taxonomy_version=profile["taxonomy"]["version"],
        checkpoint_sha256=model["checkpoint_sha256"],
        trusted_checkpoint=True,
        expected_ultralytics_version=model["ultralytics_version"],
        image_size=profile["input"]["size"],
        device=profile["input"]["device"],
        confidence_threshold=profile["inference"]["confidence"],
        nms=None,
        iou_threshold=profile["inference"]["iou_threshold"],
        max_det=profile["inference"]["max_det"],
        allowed_class_ids=frozenset(class_map),
        rectangular_inference=False,
        filter_before_nms=profile["inference"]["filter_before_nms"],
    )


def oiv7_processing_config(
    profile_path: Path | None = None,
    *,
    project_root: Path | None = None,
) -> ProcessingConfig:
    """Return the measured surface ROI from the same pinned OIV7 profile."""
    _, profile = _read_profile(profile_path, project_root=project_root)
    return ProcessingConfig(roi=ROI(*profile["input"]["roi_normalized_xywh"]))
