from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image
import pytest

from training.dataset_preparation.contracts import DatasetContractError
from training.dataset_preparation.foodseg_qa import analyze_foodseg_mask, audit_foodseg_candidate_export


def test_analyze_foodseg_mask_reports_components_and_small_regions() -> None:
    mask = np.zeros((100, 100), dtype=np.uint8)
    mask[5:25, 5:25] = 1
    mask[40:45, 40:45] = 1
    mask[50:90, 50:90] = 2

    analysis = analyze_foodseg_mask(mask)

    assert analysis["class_ids"] == [0, 1, 2]
    assert analysis["background_fraction"] == pytest.approx(0.7975)
    assert analysis["classes"][1]["component_count"] == 2
    assert analysis["classes"][1]["component_area_below_5_percent_count"] == 2
    assert analysis["classes"][1]["image_fraction"] == pytest.approx(0.0425)
    assert analysis["classes"][2]["component_count"] == 1
    assert analysis["classes"][2]["components"][0] == {
        "x_min": 50,
        "y_min": 50,
        "x_max": 90,
        "y_max": 90,
        "area_pixels": 1600,
    }


def test_analyze_foodseg_mask_rejects_color_images() -> None:
    with pytest.raises(DatasetContractError, match="single-channel"):
        analyze_foodseg_mask(np.zeros((10, 10, 3), dtype=np.uint8))


def test_candidate_qa_verifies_payloads_and_writes_review_only_packet(tmp_path: Path) -> None:
    dataset = tmp_path / "candidates"
    (dataset / "images" / "train").mkdir(parents=True)
    (dataset / "images" / "val").mkdir(parents=True)
    (dataset / "masks" / "train").mkdir(parents=True)
    (dataset / "masks" / "val").mkdir(parents=True)
    (dataset / "taxonomy-candidate.json").write_text(
        json.dumps(
            {
                "version": "foodseg103-v1-candidate",
                "status": "pending_cross_dataset_review",
                "canonical_classes": [{"food_id": "apple", "display_name": "apple"}],
                "source_mappings": [
                    {"source": "foodseg103", "source_class_id": 1, "canonical_food_id": "apple"}
                ],
            }
        ),
        encoding="utf-8",
    )

    rows = []
    for split, color in (("train", (180, 30, 30)), ("val", (30, 180, 30))):
        image_path = dataset / "images" / split / f"{split}-000001.jpg"
        mask_path = dataset / "masks" / split / f"{split}-000001.png"
        Image.new("RGB", (64, 64), color).save(image_path, format="JPEG")
        mask = np.zeros((64, 64), dtype=np.uint8)
        mask[8:40, 8:40] = 1
        Image.fromarray(mask, mode="L").save(mask_path, format="PNG")
        rows.append(
            {
                "source": "foodseg103",
                "sample_id": f"{split}-1",
                "split": split,
                "image": f"images/{split}/{split}-000001.jpg",
                "mask": f"masks/{split}/{split}-000001.png",
                "image_sha256": hashlib.sha256(image_path.read_bytes()).hexdigest(),
                "mask_sha256": hashlib.sha256(mask_path.read_bytes()).hexdigest(),
                "dimensions": [64, 64],
                "class_ids": [0, 1],
                "annotation_completeness": "partial",
                "annotations_reviewed": False,
                "annotations": [
                    {
                        "source_class_id": 1,
                        "canonical_food_id": "apple",
                        "bbox_xyxy": [8, 8, 40, 40],
                        "provenance": "semantic_component_candidate",
                        "reviewed": False,
                    }
                ],
            }
        )
    (dataset / "candidate-manifest.jsonl").write_text(
        "".join(json.dumps(row, sort_keys=True, separators=(",", ":")) + "\n" for row in rows),
        encoding="utf-8",
    )

    output = tmp_path / "qa-output"
    result = audit_foodseg_candidate_export(
        dataset,
        output,
        max_classes=1,
        owner_rights_confirmed=True,
    )
    summary = json.loads((output / "summary.json").read_text(encoding="utf-8"))
    review_rows = [
        json.loads(line)
        for line in (output / "review-manifest.jsonl").read_text(encoding="utf-8").splitlines()
    ]

    assert result.samples == 2
    assert result.class_count == 1
    assert result.selected_review_samples == 2
    assert summary["verified_image_and_mask_payload_hashes"] is True
    assert summary["owner_rights_confirmation"] == "confirmed for this project on 2026-12-10"
    assert summary["training_labels_written"] is False
    assert summary["data_yaml_written"] is False
    assert len(review_rows) == 2
    assert all(row["reviewed"] is False and row["review_decision"] is None for row in review_rows)
    assert (output / "contact-sheet-01.jpg").is_file()
