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
