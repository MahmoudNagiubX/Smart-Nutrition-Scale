"""Load a validation-selected demo profile into the regular detector adapter."""
from hashlib import sha256
import json
from pathlib import Path

from .yolo_adapter import LocalYoloDetector


def load_demo_detector(profile_path: Path, taxonomy_path: Path) -> LocalYoloDetector:
    profile = json.loads(profile_path.read_text(encoding="utf-8"))
    taxonomy_bytes = taxonomy_path.read_bytes()
    if sha256(taxonomy_bytes).hexdigest() != profile["taxonomy_sha256"]:
        raise ValueError("Demo profile taxonomy hash mismatch")
    taxonomy = json.loads(taxonomy_bytes)
    rows = taxonomy["canonical_classes"]
    model_ids = profile["model_ids"] if profile["model_ids"] is not None else list(range(len(rows)))
    model_index = {original_id: index for index, original_id in enumerate(model_ids)}
    selected = profile["selected_ids"]
    allowed = frozenset(model_index[original_id] for original_id in selected)
    thresholds = {
        model_index[selected[int(subset_index)]]: threshold
        for subset_index, threshold in profile["per_class"].items()
    }
    return LocalYoloDetector(
        Path(profile["checkpoint"]),
        {index: rows[original_id]["food_id"] for index, original_id in enumerate(model_ids)},
        class_names={index: rows[original_id]["display_name"] for index, original_id in enumerate(model_ids)},
        taxonomy_version=taxonomy["version"],
        checkpoint_sha256=profile["checkpoint_sha256"],
        trusted_checkpoint=True,
        expected_ultralytics_version="8.4.230",
        image_size=profile["size"],
        confidence_threshold=profile["confidence"],
        class_confidence_thresholds=thresholds,
        allowed_class_ids=allowed,
        rectangular_inference=False,
        nms=profile["mode"] == "many",
    )


def load_food_demo_detector(
    profile_path: Path | None = None,
    *,
    project_root: Path | None = None,
) -> LocalYoloDetector:
    """Load the versioned, fixed-14-food YOLO26s profile for the main API.

    The checkpoint stays in the preserved local recovery directory. The
    committed manifest pins its relative path and hash, class mapping,
    inference settings, and taxonomy provenance without copying model weights.
    """
    default_profile = Path(__file__).with_name("food_demo_model.json")
    selected_profile = Path(profile_path) if profile_path is not None else default_profile
    if not selected_profile.is_absolute():
        selected_profile = (Path(project_root) if project_root is not None else Path.cwd()) / selected_profile
    selected_profile = selected_profile.resolve(strict=True)
    profile_bytes = selected_profile.read_bytes()
    try:
        profile = json.loads(profile_bytes)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("Food demo model manifest is not valid UTF-8 JSON") from exc
    if not isinstance(profile, dict) or profile.get("schema_version") != 1:
        raise ValueError("Unsupported food demo model manifest version")

    root = Path(project_root).resolve(strict=True) if project_root is not None else selected_profile.parents[2]
    model = profile.get("model")
    taxonomy = profile.get("taxonomy")
    inference = profile.get("inference")
    rows = profile.get("classes")
    if not isinstance(model, dict) or not isinstance(taxonomy, dict) or not isinstance(inference, dict):
        raise ValueError("Food demo model manifest is missing model, taxonomy, or inference metadata")
    if not isinstance(rows, list) or model.get("class_count") != len(rows) or not rows:
        raise ValueError("Food demo class count does not match the class map")

    class_map: dict[int, str] = {}
    class_names: dict[int, str] = {}
    for expected_id, row in enumerate(rows):
        if not isinstance(row, dict) or row.get("model_class_id") != expected_id:
            raise ValueError("Food demo class IDs must be contiguous and ordered")
        food_id = row.get("food_id")
        display_name = row.get("display_name")
        if not isinstance(food_id, str) or not food_id or not isinstance(display_name, str) or not display_name:
            raise ValueError("Food demo class map requires canonical IDs and display names")
        class_map[expected_id] = food_id
        class_names[expected_id] = display_name
    if len(set(class_map.values())) != len(class_map):
        raise ValueError("Food demo canonical food IDs must be unique")

    selected_ids = inference.get("selected_class_ids")
    if (
        not isinstance(selected_ids, list)
        or not selected_ids
        or any(type(class_id) is not int for class_id in selected_ids)
        or len(set(selected_ids)) != len(selected_ids)
        or not set(selected_ids).issubset(class_map)
    ):
        raise ValueError("Food demo selected class IDs must be unique members of the checkpoint class map")

    checkpoint_relative = Path(model.get("checkpoint_path", ""))
    if checkpoint_relative.is_absolute():
        raise ValueError("Food demo checkpoint path must be relative to the workspace")
    checkpoint = (root / checkpoint_relative).resolve(strict=False)
    try:
        checkpoint.relative_to(root)
    except ValueError as exc:
        raise ValueError("Food demo checkpoint path must remain inside the workspace") from exc

    expected_taxonomy_hash = taxonomy.get("sha256")
    expected_taxonomy_version = taxonomy.get("version")
    if not isinstance(expected_taxonomy_hash, str) or len(expected_taxonomy_hash) != 64:
        raise ValueError("Food demo taxonomy SHA-256 is invalid")
    if not isinstance(expected_taxonomy_version, str) or not expected_taxonomy_version:
        raise ValueError("Food demo taxonomy version is required")
    local_taxonomy = root / "data" / "processed" / "myfoodrepo-v2.1-yolo" / "taxonomy.json"
    if local_taxonomy.is_file():
        taxonomy_bytes = local_taxonomy.read_bytes()
        if sha256(taxonomy_bytes).hexdigest() != expected_taxonomy_hash:
            raise ValueError("Food demo taxonomy hash does not match the local prepared taxonomy")
        local_rows = json.loads(taxonomy_bytes).get("canonical_classes", [])
        local_mapping = [
            {"model_class_id": index, "food_id": row.get("food_id"), "display_name": row.get("display_name")}
            for index, row in enumerate(local_rows)
        ]
        if local_mapping != rows:
            raise ValueError("Food demo class map does not match the local prepared taxonomy")

    if model.get("family") != "YOLO26s" or model.get("task") != "detect":
        raise ValueError("Food demo model family or task is unsupported")
    mode = inference.get("mode")
    if mode != "many":
        raise ValueError("The approved food demo profile requires the one-to-many head with NMS")
    if type(inference.get("augment")) is not bool or type(inference.get("agnostic_nms")) is not bool:
        raise ValueError("Food demo augmentation and NMS flags must be booleans")
    if type(inference.get("image_size")) is not int or type(inference.get("max_det")) is not int:
        raise ValueError("Food demo image size and maximum detections must be integers")

    return LocalYoloDetector(
        checkpoint,
        class_map,
        class_names=class_names,
        taxonomy_version=expected_taxonomy_version,
        checkpoint_sha256=model.get("checkpoint_sha256", ""),
        trusted_checkpoint=True,
        expected_ultralytics_version=model.get("ultralytics_version", ""),
        image_size=inference["image_size"],
        confidence_threshold=inference.get("confidence"),
        nms=True,
        iou_threshold=inference.get("iou_threshold", 0.7),
        augment=inference["augment"],
        agnostic_nms=inference["agnostic_nms"],
        max_det=inference["max_det"],
        allowed_class_ids=frozenset(selected_ids),
        rectangular_inference=inference.get("rectangular_inference", False),
    )
