from __future__ import annotations

import hashlib
import io
import json
import math
import re
import shutil
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator

import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError

from .contracts import DatasetContractError
from .foodseg103 import semantic_mask_candidate_annotations
from .taxonomy import Taxonomy


SOURCE = "foodseg103"
SOURCE_VERSION = "FoodSeg103 benchmark (local Parquet snapshot; source commit unpinned)"
BACKGROUND_ID = 0


@dataclass(frozen=True, slots=True)
class FoodSegParquetSummary:
    output_dir: Path
    train_samples: int
    validation_samples: int
    estimated_bytes: int
    output_bytes: int
    candidate_annotations: int
    exif_normalized_images: int
    cross_split_exact_duplicates: int
    manifest_sha256: str
    taxonomy_sha256: str


def _no_reparse_points(path: Path) -> None:
    absolute = path.absolute()
    current = Path(absolute.anchor)
    for part in absolute.parts[1:]:
        current = current / part
        if current.is_symlink() or (hasattr(current, "is_junction") and current.is_junction()):
            raise DatasetContractError("dataset paths cannot contain symlinks or junctions")


def _pyarrow_parquet():
    try:
        import pyarrow.parquet as parquet
    except ImportError as exc:
        raise DatasetContractError("Parquet reading requires the locally installed pyarrow package") from exc
    return parquet


def _dataset_inputs(source_root: Path) -> tuple[Path, list[Path], dict[int, str]]:
    _no_reparse_points(source_root)
    try:
        root = source_root.resolve(strict=True)
    except FileNotFoundError as exc:
        raise DatasetContractError("FoodSeg103 source root does not exist") from exc
    if not root.is_dir():
        raise DatasetContractError("FoodSeg103 source root must be a directory")
    data_dir = root / "data"
    if data_dir.is_symlink() or (hasattr(data_dir, "is_junction") and data_dir.is_junction()) or not data_dir.is_dir():
        raise DatasetContractError("FoodSeg103 data directory is missing or unsafe")
    parquet_files = sorted(data_dir.glob("*.parquet"))
    if not parquet_files or any(path.is_symlink() or (hasattr(path, "is_junction") and path.is_junction()) for path in parquet_files):
        raise DatasetContractError("FoodSeg103 Parquet shards are missing or unsafe")
    names = [path.name for path in parquet_files]
    if any(not (name.startswith("train-") or name.startswith("validation-")) for name in names):
        raise DatasetContractError("unexpected FoodSeg103 Parquet shard name")
    if not any(name.startswith("train-") for name in names) or not any(name.startswith("validation-") for name in names):
        raise DatasetContractError("FoodSeg103 train and validation shards are both required")
    label_path = root / "id2label.json"
    if label_path.is_symlink() or (hasattr(label_path, "is_junction") and label_path.is_junction()):
        raise DatasetContractError("FoodSeg103 label map cannot be a symlink or junction")
    try:
        raw_labels = json.loads(label_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise DatasetContractError("cannot read FoodSeg103 id2label.json") from exc
    if not isinstance(raw_labels, dict):
        raise DatasetContractError("FoodSeg103 label map must be a JSON object")
    labels: dict[int, str] = {}
    try:
        for key, value in raw_labels.items():
            if not isinstance(key, str) or not key.isdecimal() or not isinstance(value, str) or not value.strip():
                raise DatasetContractError("FoodSeg103 label map has an invalid entry")
            labels[int(key)] = value.strip()
    except ValueError as exc:
        raise DatasetContractError("FoodSeg103 label IDs must be decimal integers") from exc
    if set(labels) != set(range(104)) or labels.get(BACKGROUND_ID, "").casefold() != "background":
        raise DatasetContractError("FoodSeg103 label map must contain background 0 and food IDs 1 through 103")
    return root, parquet_files, labels


def build_foodseg103_taxonomy_candidate(labels: dict[int, str]) -> Taxonomy:
    """Create a one-to-one FoodSeg mapping that remains pending cross-source review."""
    if labels.get(BACKGROUND_ID, "").strip().casefold() != "background":
        raise DatasetContractError("FoodSeg103 label map must declare background as ID 0")
    food_ids = sorted(set(labels) - {BACKGROUND_ID})
    if food_ids != list(range(1, 104)):
        raise DatasetContractError("FoodSeg103 food IDs must be exactly 1 through 103")
    canonical_classes: list[dict[str, str]] = []
    source_mappings: list[dict[str, object]] = []
    used_slugs: set[str] = set()
    for source_id in food_ids:
        display_name = labels[source_id].strip()
        food_id = re.sub(r"[^a-z0-9]+", "_", display_name.casefold()).strip("_")
        if not food_id or food_id in used_slugs:
            raise DatasetContractError(f"FoodSeg103 labels do not form unique canonical candidates: {display_name}")
        used_slugs.add(food_id)
        canonical_classes.append({"food_id": food_id, "display_name": display_name})
        source_mappings.append({"source": SOURCE, "source_class_id": source_id, "canonical_food_id": food_id})
    return Taxonomy.from_dict(
        {
            "version": "foodseg103-v1-candidate",
            "status": "pending_cross_dataset_review",
            "canonical_classes": canonical_classes,
            "source_mappings": source_mappings,
        }
    )


def estimate_foodseg103_candidate_export_bytes(source_root: Path) -> int:
    """Estimate expanded images, masks, manifest and candidate annotation storage from Parquet metadata."""
    _root, parquet_files, _labels = _dataset_inputs(source_root)
    parquet = _pyarrow_parquet()
    payload_bytes = 0
    sample_count = 0
    for path in parquet_files:
        file = parquet.ParquetFile(path)
        sample_count += file.metadata.num_rows
        for row_group_index in range(file.metadata.num_row_groups):
            row_group = file.metadata.row_group(row_group_index)
            for column_index in range(row_group.num_columns):
                column = row_group.column(column_index)
                if column.path_in_schema in {"image.bytes", "label.bytes"}:
                    payload_bytes += column.total_uncompressed_size
    # Reserve 25% for JSON candidates, directory entries and JPEG EXIF normalization.
    return math.ceil(payload_bytes * 1.25) + sample_count * 4096 + 65_536


def _image_and_mask(row: dict[str, object], *, labels: dict[int, str]):
    image_field = row.get("image")
    label_field = row.get("label")
    if not isinstance(image_field, dict) or not isinstance(label_field, dict):
        raise DatasetContractError("FoodSeg103 image and label columns must be embedded structs")
    image_bytes, mask_bytes = image_field.get("bytes"), label_field.get("bytes")
    if not isinstance(image_bytes, bytes) or not image_bytes or not isinstance(mask_bytes, bytes) or not mask_bytes:
        raise DatasetContractError("FoodSeg103 row lacks embedded image or mask bytes")
    try:
        with Image.open(io.BytesIO(image_bytes)) as source_image:
            source_image.load()
            if source_image.format != "JPEG" or source_image.mode != "RGB":
                raise DatasetContractError("FoodSeg103 source image must be an RGB JPEG")
            original_size = source_image.size
            orientation = int(source_image.getexif().get(274, 1))
            normalized = ImageOps.exif_transpose(source_image).convert("RGB")
            width, height = normalized.size
            if orientation in range(2, 9):
                image_buffer = io.BytesIO()
                normalized.save(image_buffer, format="JPEG", quality=95, subsampling=0, optimize=False)
                normalized_image_bytes = image_buffer.getvalue()
            else:
                normalized_image_bytes = image_bytes
        with Image.open(io.BytesIO(mask_bytes)) as mask_image:
            mask_image.load()
            if mask_image.format != "PNG" or mask_image.mode != "L":
                raise DatasetContractError("FoodSeg103 segmentation mask must be an indexed grayscale PNG")
            if mask_image.size != (width, height):
                raise DatasetContractError("EXIF-normalized image dimensions do not match its mask")
            mask = np.asarray(mask_image).copy()
    except (OSError, UnidentifiedImageError) as exc:
        raise DatasetContractError("corrupt FoodSeg103 image or mask") from exc
    mask_ids = set(int(value) for value in np.unique(mask))
    if not mask_ids <= set(labels):
        raise DatasetContractError(f"FoodSeg103 mask has unmapped label IDs: {sorted(mask_ids - set(labels))}")
    declared = row.get("classes_on_image")
    if not isinstance(declared, list) or any(isinstance(value, bool) or not isinstance(value, int) for value in declared):
        raise DatasetContractError("FoodSeg103 classes_on_image must contain integer IDs")
    if set(declared) != mask_ids:
        raise DatasetContractError("FoodSeg103 declared classes do not match the mask label IDs")
    return image_bytes, normalized_image_bytes, mask_bytes, mask, original_size, (width, height), orientation, mask_ids


def export_foodseg103_candidate_data(
    source_root: Path,
    output_dir: Path,
    *,
    disk_budget_bytes: int,
    expected_train_rows: int | None = 4_983,
    expected_validation_rows: int | None = 2_135,
) -> FoodSegParquetSummary:
    """Extract local Parquet images/masks and write explicitly unreviewed box candidates."""
    if isinstance(disk_budget_bytes, bool) or not isinstance(disk_budget_bytes, int) or disk_budget_bytes <= 0:
        raise DatasetContractError("disk budget must be a positive integer byte count")
    root, parquet_files, labels = _dataset_inputs(source_root)
    parquet = _pyarrow_parquet()
    counts = Counter()
    for path in parquet_files:
        file = parquet.ParquetFile(path)
        expected_columns = {"image", "label", "classes_on_image", "id"}
        if not expected_columns <= set(file.schema_arrow.names):
            raise DatasetContractError(f"unexpected FoodSeg103 Parquet schema in {path.name}")
        split_key = "validation" if path.name.startswith("validation-") else "train"
        counts[split_key] += file.metadata.num_rows
    if expected_train_rows is not None and counts["train"] != expected_train_rows:
        raise DatasetContractError(f"expected {expected_train_rows} train rows, found {counts['train']}")
    if expected_validation_rows is not None and counts["validation"] != expected_validation_rows:
        raise DatasetContractError(f"expected {expected_validation_rows} validation rows, found {counts['validation']}")
    estimate = estimate_foodseg103_candidate_export_bytes(root)
    if estimate > disk_budget_bytes:
        raise DatasetContractError(f"disk budget too small: need approximately {estimate} bytes")

    parent = output_dir.absolute().parent
    try:
        parent.relative_to(root)
    except ValueError:
        pass
    else:
        raise DatasetContractError("candidate output cannot be placed inside the source dataset")
    _no_reparse_points(parent)
    parent.mkdir(parents=True, exist_ok=True)
    _no_reparse_points(parent)
    parent = parent.resolve(strict=True)
    target = parent / output_dir.name
    if target.exists() or target.is_symlink():
        raise DatasetContractError("output directory already exists")
    try:
        target.relative_to(root)
    except ValueError:
        pass
    else:
        raise DatasetContractError("candidate output cannot be written inside the source dataset")
    if shutil.disk_usage(parent).free < estimate:
        raise DatasetContractError(f"insufficient disk space: need approximately {estimate} bytes")

    taxonomy = build_foodseg103_taxonomy_candidate(labels)
    taxonomy_text = json.dumps(taxonomy.to_dict(), ensure_ascii=False, sort_keys=True, indent=2) + "\n"
    taxonomy_bytes = taxonomy_text.encode("utf-8")
    taxonomy_hash = hashlib.sha256(taxonomy_bytes).hexdigest()
    class_ids = {source_id: taxonomy.map_source(SOURCE, source_id) for source_id in range(1, 104)}
    target.mkdir()
    for split in ("train", "val"):
        (target / "images" / split).mkdir(parents=True)
        (target / "masks" / split).mkdir(parents=True)

    manifest_path = target / "candidate-manifest.jsonl.partial"
    manifest_hash = hashlib.sha256()
    output_bytes = 0
    annotation_count = 0
    normalized_count = 0
    class_images = {"train": Counter(), "val": Counter()}
    image_split_by_hash: dict[str, str] = {}
    cross_split_duplicates: set[str] = set()
    seen_ids: dict[str, set[int]] = {"train": set(), "validation": set()}
    actual_counts = Counter()
    manifest_bytes = 0

    with manifest_path.open("wb") as manifest_stream:
        for shard in parquet_files:
            source_split = "validation" if shard.name.startswith("validation-") else "train"
            split = "val" if source_split == "validation" else "train"
            file = parquet.ParquetFile(shard)
            for batch in file.iter_batches(batch_size=16, columns=["image", "label", "classes_on_image", "id"]):
                for row in batch.to_pylist():
                    source_id = row.get("id")
                    if isinstance(source_id, bool) or not isinstance(source_id, int) or source_id < 0:
                        raise DatasetContractError("FoodSeg103 row IDs must be nonnegative integers")
                    if source_id in seen_ids[source_split]:
                        raise DatasetContractError(f"duplicate FoodSeg103 ID within {source_split}: {source_id}")
                    seen_ids[source_split].add(source_id)
                    (
                        source_image_bytes,
                        image_bytes,
                        mask_bytes,
                        mask,
                        original_size,
                        dimensions,
                        orientation,
                        mask_ids,
                    ) = _image_and_mask(row, labels=labels)
                    source_digest = hashlib.sha256(source_image_bytes).hexdigest()
                    image_digest = hashlib.sha256(image_bytes).hexdigest()
                    mask_digest = hashlib.sha256(mask_bytes).hexdigest()
                    previous_split = image_split_by_hash.setdefault(source_digest, split)
                    if previous_split != split:
                        cross_split_duplicates.add(source_digest)
                    row_candidates = semantic_mask_candidate_annotations(
                        mask,
                        taxonomy=taxonomy,
                        label_map={key: value for key, value in class_ids.items() if value is not None},
                        background_id=BACKGROUND_ID,
                        ignore_id=None,
                    )
                    filename = f"{split}-{source_id:06d}"
                    image_relative = f"images/{split}/{filename}.jpg"
                    mask_relative = f"masks/{split}/{filename}.png"
                    image_path = target / image_relative
                    mask_path = target / mask_relative
                    image_path.write_bytes(image_bytes)
                    mask_path.write_bytes(mask_bytes)
                    output_bytes += len(image_bytes) + len(mask_bytes)
                    annotation_count += len(row_candidates)
                    if orientation in range(2, 9):
                        normalized_count += 1
                    for source_class_id in mask_ids - {BACKGROUND_ID}:
                        class_images[split][source_class_id] += 1
                    record = {
                        "source": SOURCE,
                        "source_version": SOURCE_VERSION,
                        "source_split": source_split,
                        "split": split,
                        "source_row_id": source_id,
                        "sample_id": f"{source_split}-{source_id}",
                        "image": image_relative,
                        "mask": mask_relative,
                        "source_image_sha256": source_digest,
                        "image_sha256": image_digest,
                        "mask_sha256": mask_digest,
                        "original_dimensions": list(original_size),
                        "dimensions": list(dimensions),
                        "exif_orientation": orientation,
                        "class_ids": sorted(mask_ids),
                        "canonical_food_ids": [class_ids[key] for key in sorted(mask_ids - {BACKGROUND_ID})],
                        "annotation_completeness": "partial",
                        "annotation_provenance": "semantic_component_candidate",
                        "annotations_reviewed": False,
                        "annotations": [
                            {
                                "source_class_id": annotation.source_class_id,
                                "canonical_food_id": annotation.canonical_food_id,
                                "bbox_xyxy": [
                                    annotation.bbox.x_min,
                                    annotation.bbox.y_min,
                                    annotation.bbox.x_max,
                                    annotation.bbox.y_max,
                                ],
                                "provenance": annotation.provenance,
                                "reviewed": False,
                            }
                            for annotation in row_candidates
                        ],
                    }
                    line = (json.dumps(record, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8")
                    if output_bytes + manifest_bytes + len(line) + len(taxonomy_bytes) > disk_budget_bytes:
                        raise DatasetContractError("candidate export exceeded its disk budget")
                    manifest_stream.write(line)
                    manifest_hash.update(line)
                    manifest_bytes += len(line)
                    actual_counts[source_split] += 1

    if actual_counts != counts:
        raise DatasetContractError("FoodSeg103 row counts changed while exporting")
    manifest_final = target / "candidate-manifest.jsonl"
    manifest_path.replace(manifest_final)
    (target / "taxonomy-candidate.json").write_bytes(taxonomy_bytes)
    summary = {
        "status": "candidate_only_not_training_ready",
        "source": SOURCE,
        "source_version": SOURCE_VERSION,
        "source_root": str(root),
        "source_commit": None,
        "source_image_rights": "benchmark/mirror declares Apache-2.0; upstream image rights remain unverified",
        "taxonomy_status": taxonomy.status,
        "taxonomy_classes": len(taxonomy.canonical_classes),
        "train_samples": actual_counts["train"],
        "validation_samples": actual_counts["validation"],
        "candidate_annotations": annotation_count,
        "exif_normalized_images": normalized_count,
        "cross_split_exact_duplicate_images": len(cross_split_duplicates),
        "class_sample_counts": {
            split: {str(key): value for key, value in sorted(counter.items())}
            for split, counter in class_images.items()
        },
        "estimated_output_bytes": estimate,
        "image_and_mask_bytes_written": output_bytes,
        "candidate_manifest_sha256": manifest_hash.hexdigest(),
        "taxonomy_candidate_sha256": taxonomy_hash,
        "training_gate": "requires cross-dataset taxonomy review and manual candidate-box review; no YOLO labels exported",
    }
    (target / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    output_bytes += len(taxonomy_bytes) + manifest_final.stat().st_size + (target / "summary.json").stat().st_size
    if output_bytes > disk_budget_bytes:
        raise DatasetContractError("candidate export exceeded its disk budget")
    return FoodSegParquetSummary(
        output_dir=target,
        train_samples=actual_counts["train"],
        validation_samples=actual_counts["validation"],
        estimated_bytes=estimate,
        output_bytes=output_bytes,
        candidate_annotations=annotation_count,
        exif_normalized_images=normalized_count,
        cross_split_exact_duplicates=len(cross_split_duplicates),
        manifest_sha256=manifest_hash.hexdigest(),
        taxonomy_sha256=taxonomy_hash,
    )
