from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

import computer_vision.detection.demo_profile as demo_profile
import computer_vision.detection.oiv7_profile as oiv7_profile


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


def test_load_oiv7_detector_uses_native_ids_exact_food_names_and_surface_roi(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    source = Path(__file__).resolve().parents[2] / "computer_vision" / "detection" / "oiv7_food_demo_model.json"
    profile = json.loads(source.read_text(encoding="utf-8"))
    profile_path = tmp_path / "computer_vision" / "detection" / source.name
    profile_path.parent.mkdir(parents=True)
    profile_path.write_text(json.dumps(profile), encoding="utf-8")
    captured: dict[str, object] = {}

    class FakeDetector:
        def __init__(self, checkpoint: Path, class_map: dict[int, str], **kwargs: object) -> None:
            captured.update(checkpoint=checkpoint, class_map=class_map, **kwargs)

    monkeypatch.setattr(oiv7_profile, "LocalYoloDetector", FakeDetector)
    detector = oiv7_profile.load_oiv7_demo_detector(profile_path, project_root=tmp_path)

    assert isinstance(detector, FakeDetector)
    assert captured["checkpoint"] == tmp_path / ".cache" / "models" / "yolov8m-oiv7.pt"
    assert captured["class_map"] == {
        10: "myfoodrepo-v2.1:apple",
        21: "myfoodrepo-v2.1:banana",
        65: "myfoodrepo-v2.1:bread",
        92: "myfoodrepo-v2.1:carrot",
        146: "myfoodrepo-v2.1:cucumber",
        178: "myfoodrepo-v2.1:egg",
        207: "myfoodrepo-v2.1:chips_french_fries",
        356: "myfoodrepo-v2.1:orange",
        404: "myfoodrepo-v2.1:potato",
        540: "myfoodrepo-v2.1:tomato",
    }
    assert captured["class_names"][540] == "Tomato"
    assert captured["device"] == 0
    assert captured["allowed_class_ids"] == frozenset(captured["class_map"])
    assert captured["nms"] is None
    assert captured["filter_before_nms"] is True
    assert captured["confidence_threshold"] == 0.25

    processing = oiv7_profile.oiv7_processing_config(profile_path, project_root=tmp_path)
    assert processing.roi == oiv7_profile.ROI(0.045, 0.015, 0.885, 0.875)


def test_oiv7_profile_rejects_generic_or_mismatched_open_images_classes(tmp_path: Path) -> None:
    source = Path(__file__).resolve().parents[2] / "computer_vision" / "detection" / "oiv7_food_demo_model.json"
    profile = json.loads(source.read_text(encoding="utf-8"))
    profile["classes"][0]["model_name"] = "Fruit"
    profile_path = tmp_path / "oiv7.json"
    profile_path.write_text(json.dumps(profile), encoding="utf-8")

    with pytest.raises(ValueError, match="exact class names"):
        oiv7_profile.oiv7_processing_config(profile_path, project_root=tmp_path)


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


def test_approved_demo_handoff_records_ordered_classes_and_held_out_limits() -> None:
    root = Path(__file__).resolve().parents[2]
    profile = json.loads((root / "computer_vision/detection/food_demo_model.json").read_text(encoding="utf-8"))
    selected = profile["inference"]["selected_class_ids"]
    names = [profile["classes"][class_id]["display_name"] for class_id in selected]
    assert names == [
        "apple", "banana", "orange", "tomato", "cucumber", "carrot", "potato",
        "salad_leaf_salad_green", "egg", "bread", "yogurt", "rice", "chips_french_fries", "almonds",
    ]
    assert profile["model"]["checkpoint_sha256"] == "9540319da1e8085eca66eb5e7c66b460fc9986f718e88c955d39f485739e8a71"
    assert profile["handoff"]["production_qualified"] is False
    assert profile["evaluation"]["micro"] == {
        "precision": 0.8,
        "recall": 0.38461538461538464,
        "true_positives": 60,
        "false_positives": 15,
        "false_negatives": 96,
    }
    assert profile["license_review"]["checkpoint_redistribution"] == "unresolved; weights remain local-only"
    assert profile["nutrition_catalog"] == {
        "mapping_status": "reviewed_preparation_defaults",
        "production_records_available": 14,
        "selected_class_count": 14,
        "candidate_records_awaiting_preparation_confirmation": 0,
        "classes_without_a_qualified_record": 0,
        "catalog_version": "usda-sr-legacy-2018-04-fixed14-defaults-v1",
        "catalog_sha256": "972e67b8230f8b9db7d48b883ad96418ef9daa284f9b5f6ad1be7b418b968bc7",
        "review_path": "docs/nutrition/fixed14-class-review.md",
    }


def test_every_approved_demo_food_has_a_registered_vector_illustration() -> None:
    root = Path(__file__).resolve().parents[2]
    profile = json.loads((root / "computer_vision/detection/food_demo_model.json").read_text(encoding="utf-8"))
    artwork = (root / "mobile/smartnutri_app/lib/src/pantry_art.dart").read_text(encoding="utf-8")
    for class_id in profile["inference"]["selected_class_ids"]:
        food_id = profile["classes"][class_id]["food_id"].removeprefix("myfoodrepo-v2.1:")
        assert food_id in artwork, f"No vector art family references {food_id}"
