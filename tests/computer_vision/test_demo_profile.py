from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

import computer_vision.detection.demo_profile as demo_profile


def _write_profile(root: Path) -> tuple[Path, dict]:
    classes = [
        {"model_class_id": 0, "food_id": "fixture:pear", "display_name": "Pear"},
        {"model_class_id": 1, "food_id": "fixture:apple", "display_name": "Apple"},
    ]
    taxonomy = {
        "version": "fixture-taxonomy-v1",
        "canonical_classes": [
            {"food_id": row["food_id"], "display_name": row["display_name"]}
            for row in classes
        ],
    }
    taxonomy_bytes = json.dumps(taxonomy, separators=(",", ":")).encode("utf-8")
    taxonomy_path = root / "data" / "processed" / "myfoodrepo-v2.1-yolo" / "taxonomy.json"
    taxonomy_path.parent.mkdir(parents=True)
    taxonomy_path.write_bytes(taxonomy_bytes)
    profile = {
        "schema_version": 1,
        "model": {
            "family": "YOLO26s",
            "task": "detect",
            "class_count": 2,
            "checkpoint_path": ".cache/models/best.pt",
            "checkpoint_sha256": "a" * 64,
            "ultralytics_version": "8.4.230",
        },
        "taxonomy": {
            "version": taxonomy["version"],
            "sha256": hashlib.sha256(taxonomy_bytes).hexdigest(),
        },
        "inference": {
            "image_size": 640,
            "confidence": 0.2922089695930481,
            "mode": "many",
            "iou_threshold": 0.7,
            "augment": False,
            "agnostic_nms": False,
            "max_det": 300,
            "rectangular_inference": False,
            "selected_class_ids": [1],
        },
        "classes": classes,
    }
    profile_path = root / "computer_vision" / "detection" / "food_demo_model.json"
    profile_path.parent.mkdir(parents=True)
    profile_path.write_text(json.dumps(profile), encoding="utf-8")
    return profile_path, profile


def test_load_food_demo_detector_pins_checkpoint_taxonomy_and_selected_classes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    profile_path, profile = _write_profile(tmp_path)
    captured: dict[str, object] = {}

    class FakeDetector:
        def __init__(self, checkpoint: Path, class_map: dict[int, str], **kwargs: object) -> None:
            captured.update(checkpoint=checkpoint, class_map=class_map, **kwargs)

    monkeypatch.setattr(demo_profile, "LocalYoloDetector", FakeDetector)
    loaded = demo_profile.load_food_demo_detector(profile_path, project_root=tmp_path)

    assert isinstance(loaded, FakeDetector)
    assert captured["checkpoint"] == tmp_path / ".cache" / "models" / "best.pt"
    assert captured["class_map"] == {0: "fixture:pear", 1: "fixture:apple"}
    assert captured["class_names"] == {0: "Pear", 1: "Apple"}
    assert captured["allowed_class_ids"] == frozenset({1})
    assert captured["nms"] is True
    assert captured["iou_threshold"] == 0.7
    assert captured["confidence_threshold"] == profile["inference"]["confidence"]
    assert captured["max_det"] == 300


def test_load_food_demo_detector_rejects_taxonomy_drift_and_workspace_escape(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    profile_path, profile = _write_profile(tmp_path)
    monkeypatch.setattr(demo_profile, "LocalYoloDetector", lambda *_args, **_kwargs: object())
    taxonomy_path = tmp_path / "data" / "processed" / "myfoodrepo-v2.1-yolo" / "taxonomy.json"
    taxonomy_path.write_text("{}", encoding="utf-8")
    with pytest.raises(ValueError, match="taxonomy hash"):
        demo_profile.load_food_demo_detector(profile_path, project_root=tmp_path)

    profile["model"]["checkpoint_path"] = "../outside/best.pt"
    profile_path.write_text(json.dumps(profile), encoding="utf-8")
    with pytest.raises(ValueError, match="inside the workspace"):
        demo_profile.load_food_demo_detector(profile_path, project_root=tmp_path)
