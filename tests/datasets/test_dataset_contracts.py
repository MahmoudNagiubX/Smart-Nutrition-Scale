from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from training.dataset_preparation.audit import audit_dataset
from training.dataset_preparation.cli import main as dataset_cli_main
from training.dataset_preparation.contracts import (
    Annotation,
    BBox,
    DatasetContractError,
    SampleRecord,
)
from training.dataset_preparation.export_yolo import estimate_yolo_export_bytes, export_yolo
from training.dataset_preparation.foodseg103 import semantic_mask_candidates
from training.dataset_preparation.myfoodrepo import read_coco
from training.dataset_preparation.taxonomy import Taxonomy


def taxonomy() -> Taxonomy:
    return Taxonomy.from_dict(
        {
            "version": "fixture-taxonomy-v1",
            "status": "fixture_only",
            "canonical_classes": [
                {"food_id": "apple", "display_name": "Apple"},
                {"food_id": "bread", "display_name": "Bread"},
            ],
            "source_mappings": [
                {"source": "fixture", "source_class_id": 1, "canonical_food_id": "apple"},
                {"source": "fixture", "source_class_id": 2, "canonical_food_id": "bread"},
            ],
        }
    )


def write_image(path: Path, color: tuple[int, int, int] = (30, 90, 150)) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (16, 12), color).save(path, format="JPEG")
    return hashlib.sha256(path.read_bytes()).hexdigest()


def record(
    sample_id: str,
    digest: str,
    split: str = "train",
    *,
    group_id: str | None = None,
) -> SampleRecord:
    return SampleRecord(
        source="fixture",
        source_version="1",
        sample_id=sample_id,
        relative_image_path=f"{sample_id}.jpg",
        width=16,
        height=12,
        split=split,
        sha256=digest,
        group_id=group_id,
        annotations=(
            Annotation(
                source_class_id=1,
                canonical_food_id="apple",
                bbox=BBox(2, 3, 10, 9),
                provenance="source_bbox",
                reviewed=True,
            ),
        ),
        annotation_completeness="complete",
    )


def test_bbox_rejects_nonfinite_zero_area_and_out_of_image_coordinates() -> None:
    with pytest.raises(DatasetContractError):
        BBox(0, 0, float("nan"), 2).validate_for(16, 12)
    with pytest.raises(DatasetContractError):
        BBox(4, 4, 4, 6).validate_for(16, 12)
    with pytest.raises(DatasetContractError):
        BBox(-1, 0, 3, 4).validate_for(16, 12)


def test_sample_rejects_nonboolean_negative_and_review_flags() -> None:
    with pytest.raises(DatasetContractError, match="verified_negative must be boolean"):
        SampleRecord(
            source="fixture", source_version="1", sample_id="negative", relative_image_path="negative.jpg",
            width=16, height=12, split="train", sha256="b" * 64, group_id=None, annotations=(),
            annotation_completeness="complete", verified_negative=1,
        )
    with pytest.raises(DatasetContractError, match="reviewed must be boolean"):
        Annotation(source_class_id=1, canonical_food_id="apple", bbox=BBox(1, 1, 4, 4), reviewed=1)


def test_taxonomy_rejects_duplicate_source_mapping_and_unknown_target() -> None:
    base = {
        "version": "v1",
        "status": "ready",
        "canonical_classes": [{"food_id": "apple", "display_name": "Apple"}],
        "source_mappings": [
            {"source": "s", "source_class_id": 1, "canonical_food_id": "apple"},
            {"source": "s", "source_class_id": 1, "canonical_food_id": "apple"},
        ],
    }
    with pytest.raises(DatasetContractError, match="duplicate"):
        Taxonomy.from_dict(base)
    base["source_mappings"] = [
        {"source": "s", "source_class_id": 1, "canonical_food_id": "missing"}
    ]
    with pytest.raises(DatasetContractError, match="unknown canonical"):
        Taxonomy.from_dict(base)
    assert taxonomy().class_ids == {"apple": 0, "bread": 1}


def test_coco_reader_normalizes_xywh_and_rejects_unmapped_samples(tmp_path: Path) -> None:
    image_root = tmp_path / "images"
    digest = write_image(image_root / "train" / "a.jpg")
    write_image(image_root / "train" / "b.jpg", (10, 20, 30))
    annotation_file = tmp_path / "annotations.json"
    annotation_file.write_text(
        json.dumps(
            {
                "images": [
                    {"id": 10, "file_name": "train/a.jpg", "width": 16, "height": 12},
                    {"id": 11, "file_name": "train/b.jpg", "width": 16, "height": 12},
                ],
                "categories": [{"id": 1, "name": "apple"}, {"id": 99, "name": "unknown"}],
                "annotations": [
                    {"id": 20, "image_id": 10, "category_id": 1, "bbox": [2, 3, 8, 6]},
                    {"id": 21, "image_id": 11, "category_id": 99, "bbox": [1, 1, 4, 4]},
                ],
            }
        ),
        encoding="utf-8",
    )

    result = read_coco(
        annotation_file,
        image_root,
        taxonomy(),
        source="fixture",
        source_version="1",
        split="train",
    )

    assert len(result.records) == 1
    assert result.records[0].sha256 == digest
    assert result.records[0].annotations[0].bbox == BBox(2, 3, 10, 9)
    assert result.records[0].source_split == "train"
    assert result.rejected[0].reason == "unmapped_class"


def test_coco_reader_rejects_path_escape_and_unannotated_images(tmp_path: Path) -> None:
    image_root = tmp_path / "images"
    write_image(image_root / "ok.jpg")
    annotation_file = tmp_path / "annotations.json"
    annotation_file.write_text(
        json.dumps({
            "images": [
                {"id": 1, "file_name": "../outside.jpg", "width": 16, "height": 12},
                {"id": 2, "file_name": "ok.jpg", "width": 16, "height": 12},
            ],
            "categories": [{"id": 1, "name": "apple"}],
            "annotations": [],
        }),
        encoding="utf-8",
    )
    result = read_coco(annotation_file, image_root, taxonomy(), source="fixture", source_version="1", split="train")
    assert not result.records
    assert {item.reason for item in result.rejected} == {"unsafe_path", "no_annotations"}


def test_coco_reader_rejects_images_with_ignored_annotations(tmp_path: Path) -> None:
    image_root = tmp_path / "images"
    write_image(image_root / "ignored.jpg")
    annotation_file = tmp_path / "annotations.json"
    annotation_file.write_text(
        json.dumps({
            "images": [{"id": 1, "file_name": "ignored.jpg", "width": 16, "height": 12}],
            "annotations": [{"id": 1, "image_id": 1, "category_id": 1, "bbox": [2, 3, 8, 6], "ignore": 1}],
        }),
        encoding="utf-8",
    )

    result = read_coco(annotation_file, image_root, taxonomy(), source="fixture", source_version="1", split="train")

    assert not result.records
    assert result.rejected[0].reason == "ignore_region"


def test_coco_reader_rejects_non_normalized_exif_orientation(tmp_path: Path) -> None:
    image_root = tmp_path / "images"
    image_path = image_root / "rotated.jpg"
    image_path.parent.mkdir(parents=True)
    exif = Image.Exif()
    exif[274] = 6
    Image.new("RGB", (16, 12), (80, 100, 120)).save(image_path, format="JPEG", exif=exif)
    annotation_file = tmp_path / "annotations.json"
    annotation_file.write_text(
        json.dumps(
            {
                "images": [{"id": 1, "file_name": "rotated.jpg", "width": 16, "height": 12}],
                "annotations": [{"id": 1, "image_id": 1, "category_id": 1, "bbox": [2, 3, 8, 6]}],
            }
        ),
        encoding="utf-8",
    )

    result = read_coco(annotation_file, image_root, taxonomy(), source="fixture", source_version="1", split="train")

    assert not result.records
    assert result.rejected[0].reason == "exif_orientation_requires_normalization"


def test_coco_reader_rejects_duplicate_annotation_ids(tmp_path: Path) -> None:
    image_root = tmp_path / "images"
    write_image(image_root / "duplicate.jpg")
    annotation_file = tmp_path / "annotations.json"
    annotation_file.write_text(
        json.dumps({
            "images": [{"id": 1, "file_name": "duplicate.jpg", "width": 16, "height": 12}],
            "annotations": [
                {"id": 7, "image_id": 1, "category_id": 1, "bbox": [2, 3, 8, 6]},
                {"id": 7, "image_id": 1, "category_id": 1, "bbox": [1, 1, 4, 4]},
            ],
        }),
        encoding="utf-8",
    )

    result = read_coco(annotation_file, image_root, taxonomy(), source="fixture", source_version="1", split="train")

    assert not result.records
    assert result.rejected[0].reason == "duplicate_annotation_id"


def test_coco_reader_requires_explicit_complete_negative_semantics(tmp_path: Path) -> None:
    image_root = tmp_path / "images"
    write_image(image_root / "empty.jpg")
    annotation_file = tmp_path / "annotations.json"
    annotation_file.write_text(
        json.dumps({"images": [{"id": 3, "file_name": "empty.jpg", "width": 16, "height": 12}], "annotations": []}),
        encoding="utf-8",
    )
    result = read_coco(annotation_file, image_root, taxonomy(), source="fixture", source_version="1", split="train", no_annotations_are_negative=True)
    assert result.records[0].verified_negative
    assert audit_dataset(result.records, taxonomy()).accepted == result.records


def test_semantic_mask_yields_unreviewed_candidate_boxes(tmp_path: Path) -> None:
    image_path = tmp_path / "image.jpg"
    write_image(image_path)
    mask_path = tmp_path / "mask.png"
    mask = np.zeros((12, 16), dtype=np.uint8)
    mask[2:5, 3:7] = 4
    Image.fromarray(mask).save(mask_path)

    sample = semantic_mask_candidates(
        image_path=image_path,
        mask_path=mask_path,
        source="foodseg-fixture",
        source_version="fixture-v1",
        sample_id="mask-1",
        split="train",
        taxonomy=taxonomy(),
        label_map={4: "apple"},
        background_id=0,
        ignore_id=255,
    )
    assert sample.annotations[0].bbox == BBox(3, 2, 7, 5)
    assert sample.annotations[0].provenance == "semantic_component_candidate"
    assert not sample.annotations[0].reviewed
    assert sample.annotation_completeness == "partial"


def test_audit_rejects_cross_split_hash_and_group_leakage() -> None:
    t = taxonomy()
    digest = "a" * 64
    result = audit_dataset(
        [record("a", digest, "train", group_id="plate-1"), record("b", digest, "test", group_id="plate-1")],
        t,
    )
    assert not result.accepted
    assert result.duplicate_hashes[digest] == ("fixture:a", "fixture:b")
    assert "cross_split_duplicate" in {item.code for item in result.issues}
    assert "cross_split_group" in {item.code for item in result.issues}


def test_audit_accepts_only_explicit_complete_negative_and_enforces_source_map() -> None:
    t = taxonomy()
    empty = SampleRecord(
        source="fixture",
        source_version="1",
        sample_id="negative",
        relative_image_path="negative.jpg",
        width=16,
        height=12,
        split="train",
        sha256="b" * 64,
        group_id=None,
        annotations=(),
        annotation_completeness="complete",
        verified_negative=True,
    )
    assert audit_dataset([empty], t).accepted == (empty,)
    mismatch = record("mismatch", "c" * 64)
    wrong_source = SampleRecord(
        source="other",
        source_version=mismatch.source_version,
        sample_id=mismatch.sample_id,
        relative_image_path=mismatch.relative_image_path,
        width=mismatch.width,
        height=mismatch.height,
        split=mismatch.split,
        sha256=mismatch.sha256,
        group_id=None,
        annotations=mismatch.annotations,
        annotation_completeness="complete",
    )
    assert "taxonomy_mismatch" in {item.code for item in audit_dataset([wrong_source], t).issues}


def test_near_duplicate_candidates_are_manual_review_only(tmp_path: Path) -> None:
    from training.dataset_preparation.audit import near_duplicate_candidates

    root = tmp_path / "near"
    digest_a = write_image(root / "a.jpg", (80, 80, 80))
    digest_b = write_image(root / "b.jpg", (90, 90, 90))
    candidates = near_duplicate_candidates([record("a", digest_a), record("b", digest_b)], root, max_hamming_distance=2)
    assert [(item.sample_id_a, item.sample_id_b) for item in candidates] == [("a", "b")]
    assert candidates[0].hamming_distance <= 2


def test_export_is_deterministic_budgeted_and_does_not_overwrite(tmp_path: Path) -> None:
    source_root = tmp_path / "raw"
    digest = write_image(source_root / "a.jpg")
    sample = record("a", digest)
    out1, out2 = tmp_path / "export-1", tmp_path / "export-2"
    result1 = export_yolo([sample], taxonomy(), source_root, out1, disk_budget_bytes=100_000, copy_images=True)
    result2 = export_yolo([sample], taxonomy(), source_root, out2, disk_budget_bytes=100_000, copy_images=True)
    assert result1.manifest_sha256 == result2.manifest_sha256
    manifest_entry = json.loads((out1 / "manifest.jsonl").read_text(encoding="utf-8").splitlines()[0])
    exported_label = out1 / manifest_entry["label_file"]
    assert exported_label.is_file()
    assert hashlib.sha256(exported_label.read_bytes()).hexdigest() == manifest_entry["annotation_sha256"]
    assert b"\r\n" not in exported_label.read_bytes()
    assert "Apple" in (out1 / "data.yaml").read_text(encoding="utf-8")
    with pytest.raises(DatasetContractError, match="disk budget"):
        export_yolo([sample], taxonomy(), source_root, tmp_path / "too-small", disk_budget_bytes=1, copy_images=True)
    with pytest.raises(DatasetContractError, match="already exists"):
        export_yolo([sample], taxonomy(), source_root, out1, disk_budget_bytes=100_000, copy_images=True)


def test_yolo_box_serialization_keeps_edge_boxes_inside_after_rounding() -> None:
    box = BBox(0.0, 0.0, 4.882592975208, 3.27025638784)
    cx, cy, width, height = box.to_yolo(10, 10)
    serialized = [float(f"{value:.12f}") for value in (cx, cy, width, height)]
    cx, cy, width, height = serialized
    assert cx - width / 2 >= 0
    assert cy - height / 2 >= 0
    assert cx + width / 2 <= 1
    assert cy + height / 2 <= 1


def test_export_can_hardlink_images_without_duplicate_image_storage(tmp_path: Path) -> None:
    source_root = tmp_path / "raw"
    image_path = source_root / "a.jpg"
    digest = write_image(image_path)
    sample = record("a", digest)
    linked_export = tmp_path / "linked"

    copy_estimate = estimate_yolo_export_bytes([sample], taxonomy(), source_root)
    link_estimate = estimate_yolo_export_bytes([sample], taxonomy(), source_root, hardlink_images=True)
    assert link_estimate < copy_estimate

    result = export_yolo(
        [sample], taxonomy(), source_root, linked_export,
        disk_budget_bytes=link_estimate + 4096,
        copy_images=False,
        hardlink_images=True,
    )

    entry = json.loads((linked_export / "manifest.jsonl").read_text(encoding="utf-8").splitlines()[0])
    exported_image = linked_export / entry["image"]
    assert image_path.samefile(exported_image)
    assert result.copied_bytes == 0
    assert result.linked_image_bytes == image_path.stat().st_size


def test_export_cli_dry_run_is_local_and_does_not_create_output(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    source_root = tmp_path / "raw"
    write_image(source_root / "a.jpg")
    annotation_file = tmp_path / "annotations.json"
    annotation_file.write_text(
        json.dumps(
            {
                "images": [{"id": 1, "file_name": "a.jpg", "width": 16, "height": 12}],
                "annotations": [{"id": 2, "image_id": 1, "category_id": 1, "bbox": [2, 3, 8, 6]}],
            }
        ),
        encoding="utf-8",
    )
    taxonomy_file = tmp_path / "taxonomy.json"
    taxonomy_file.write_text(json.dumps(taxonomy().to_dict()), encoding="utf-8")
    output = tmp_path / "dry-run-output"
    code = dataset_cli_main(
        [
            "export",
            "--annotations", str(annotation_file),
            "--images", str(source_root),
            "--taxonomy", str(taxonomy_file),
            "--source", "fixture",
            "--source-version", "1",
            "--split", "train",
            "--output", str(output),
            "--disk-budget-bytes", "100000",
            "--dry-run",
        ]
    )
    report = json.loads(capsys.readouterr().out)
    assert code == 0
    assert report["export_status"] == "DRY_RUN"
    assert report["payload_downloaded"] is False
    assert report["estimated_export_bytes"] > 0
    assert not output.exists()
