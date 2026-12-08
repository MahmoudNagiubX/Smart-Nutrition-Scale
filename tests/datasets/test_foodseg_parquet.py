from __future__ import annotations

import io
import json
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

pa = pytest.importorskip("pyarrow")
pq = pytest.importorskip("pyarrow.parquet")

from training.dataset_preparation.contracts import DatasetContractError
from training.dataset_preparation.audit import audit_dataset
from training.dataset_preparation.foodseg103 import semantic_mask_candidates
from training.dataset_preparation.foodseg_parquet import (
    build_foodseg103_taxonomy_candidate,
    estimate_foodseg103_candidate_export_bytes,
    export_foodseg103_candidate_data,
)
from training.dataset_preparation.taxonomy import Taxonomy


def encoded_jpeg(size: tuple[int, int], *, orientation: int = 1) -> bytes:
    image = Image.new("RGB", size, (80, 120, 160))
    exif = Image.Exif()
    exif[274] = orientation
    stream = io.BytesIO()
    image.save(stream, format="JPEG", exif=exif)
    return stream.getvalue()


def encoded_mask(ids: np.ndarray) -> bytes:
    stream = io.BytesIO()
    Image.fromarray(ids.astype(np.uint8), mode="L").save(stream, format="PNG")
    return stream.getvalue()


def write_shard(root: Path, split: str, samples: list[tuple[int, bytes, bytes, list[int]]]) -> None:
    data_dir = root / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    struct_type = pa.struct([pa.field("bytes", pa.binary()), pa.field("path", pa.string())])
    images = pa.array([{"bytes": image, "path": None} for _, image, _, _ in samples], type=struct_type)
    masks = pa.array([{"bytes": mask, "path": None} for _, _, mask, _ in samples], type=struct_type)
    table = pa.table(
        {
            "image": images,
            "label": masks,
            "classes_on_image": pa.array([classes for _, _, _, classes in samples], type=pa.list_(pa.int64())),
            "id": pa.array([sample_id for sample_id, *_ in samples], type=pa.int64()),
        }
    )
    pq.write_table(table, data_dir / f"{split}-00000-of-00003.parquet")


def source_root(tmp_path: Path) -> tuple[Path, np.ndarray]:
    root = tmp_path / "foodseg"
    labels = {"0": "background", "1": " apple ", "2": "bread"}
    labels.update({str(index): f"unused {index}" for index in range(3, 104)})
    (root / "id2label.json").parent.mkdir(parents=True)
    (root / "id2label.json").write_text(json.dumps(labels), encoding="utf-8")

    oriented_mask = np.zeros((10, 20), dtype=np.uint8)
    oriented_mask[:, :10] = 1
    oriented_mask[:, 10:] = 2
    normal_mask = np.zeros((8, 12), dtype=np.uint8)
    normal_mask[:, 3:9] = 1
    write_shard(
        root,
        "train",
        [
            (0, encoded_jpeg((10, 20), orientation=6), encoded_mask(oriented_mask), [1, 2]),
            (1, encoded_jpeg((12, 8)), encoded_mask(normal_mask), [0, 1]),
        ],
    )
    write_shard(root, "validation", [(0, encoded_jpeg((12, 8)), encoded_mask(normal_mask), [0, 1])])
    return root, oriented_mask


def test_foodseg_candidate_taxonomy_is_one_to_one_and_pending() -> None:
    labels = {0: "background", **{index: f"food {index}" for index in range(1, 104)}}
    labels[1] = " apple "
    taxonomy = build_foodseg103_taxonomy_candidate(labels)
    assert taxonomy.status == "pending_cross_dataset_review"
    assert len(taxonomy.canonical_classes) == 103
    assert taxonomy.map_source("foodseg103", 1) == "apple"
    assert 0 not in {int(source_id) for source, source_id in taxonomy.source_mappings if source == "foodseg103"}


def test_checked_in_foodseg_taxonomy_is_candidate_only() -> None:
    path = Path(__file__).parents[2] / "training" / "configs" / "taxonomy.foodseg103-candidate.json"
    taxonomy = Taxonomy.from_dict(json.loads(path.read_text(encoding="utf-8")))
    assert taxonomy.status == "pending_cross_dataset_review"
    assert len(taxonomy.canonical_classes) == 103
    assert len(taxonomy.source_mappings) == 103
    assert taxonomy.map_source("foodseg103", 25) == "apple"
    assert taxonomy.map_source("foodseg103", 0) is None


def test_foodseg_parquet_export_normalizes_exif_and_keeps_boxes_unreviewed(tmp_path: Path) -> None:
    root, expected_mask = source_root(tmp_path)
    output = tmp_path / "prepared" / "foodseg-candidates"
    estimate = estimate_foodseg103_candidate_export_bytes(root)
    result = export_foodseg103_candidate_data(
        root,
        output,
        disk_budget_bytes=max(estimate, 1_000_000),
        expected_train_rows=2,
        expected_validation_rows=1,
    )

    assert result.train_samples == 2
    assert result.validation_samples == 1
    assert result.exif_normalized_images == 1
    assert result.cross_split_exact_duplicates == 1
    assert (output / "images/train/train-000000.jpg").is_file()
    assert (output / "images/val/val-000000.jpg").is_file()
    assert (output / "masks/train/train-000000.png").is_file()
    with Image.open(output / "images/train/train-000000.jpg") as image:
        assert image.size == (20, 10)
        assert image.getexif().get(274) is None
    with Image.open(output / "masks/train/train-000000.png") as mask:
        assert np.array_equal(np.asarray(mask), expected_mask)

    taxonomy = json.loads((output / "taxonomy-candidate.json").read_text(encoding="utf-8"))
    assert taxonomy["status"] == "pending_cross_dataset_review"
    assert len(taxonomy["canonical_classes"]) == 103
    records = [json.loads(line) for line in (output / "candidate-manifest.jsonl").read_text(encoding="utf-8").splitlines()]
    assert len(records) == 3
    oriented = next(record for record in records if record["sample_id"] == "train-0")
    assert oriented["source_split"] == "train"
    assert oriented["dimensions"] == [20, 10]
    assert oriented["annotations_reviewed"] is False
    assert {row["provenance"] for row in oriented["annotations"]} == {"semantic_component_candidate"}
    assert {row["reviewed"] for row in oriented["annotations"]} == {False}
    assert not (output / "data.yaml").exists()
    summary = json.loads((output / "summary.json").read_text(encoding="utf-8"))
    assert summary["status"] == "candidate_only_not_training_ready"
    candidate_taxonomy = Taxonomy.from_dict(taxonomy)
    source_map = {
        source_id: canonical
        for source_id in range(1, 104)
        if (canonical := candidate_taxonomy.map_source("foodseg103", source_id)) is not None
    }
    record = semantic_mask_candidates(
        image_path=output / oriented["image"],
        mask_path=output / oriented["mask"],
        source="foodseg103",
        source_version=oriented["source_version"],
        sample_id=oriented["sample_id"],
        split=oriented["split"],
        taxonomy=candidate_taxonomy,
        label_map=source_map,
        background_id=0,
        ignore_id=None,
    )
    audit = audit_dataset([record], candidate_taxonomy)
    assert not audit.accepted
    assert {issue.code for issue in audit.issues} >= {"incomplete_annotations", "unreviewed_box"}


def test_foodseg_export_rejects_insufficient_disk_budget_before_output(tmp_path: Path) -> None:
    root, _ = source_root(tmp_path)
    output = tmp_path / "must-not-exist"
    with pytest.raises(DatasetContractError, match="disk budget too small"):
        export_foodseg103_candidate_data(
            root,
            output,
            disk_budget_bytes=1,
            expected_train_rows=2,
            expected_validation_rows=1,
        )
    assert not output.exists()
