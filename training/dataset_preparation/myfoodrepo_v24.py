from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from dataclasses import replace
import hashlib
import json
from pathlib import Path, PurePosixPath
import sys
from typing import Any

from .audit import audit_dataset, near_duplicate_candidates
from .contracts import DatasetContractError, SampleRecord
from .export_yolo import estimate_yolo_export_bytes, export_yolo
from .myfoodrepo import read_coco
from .taxonomy import Taxonomy


SOURCE = "myfoodrepo_v2.1"
SOURCE_VERSION = "kaggle-v24"
RELEASES = {
    "train": ("public_training_set_release_2.1", {"images": 54_392, "annotations": 100_256, "categories": 323}),
    "official_validation": ("public_validation_set_release_2.1", {"images": 946, "annotations": 1_708, "categories": 323}),
}


class _UnionFind:
    def __init__(self, keys: list[tuple[str, str]]) -> None:
        self.parent = {key: key for key in keys}
        self.rank = {key: 0 for key in keys}

    def find(self, key: tuple[str, str]) -> tuple[str, str]:
        parent = self.parent[key]
        if parent != key:
            self.parent[key] = self.find(parent)
        return self.parent[key]

    def union(self, first: tuple[str, str], second: tuple[str, str]) -> None:
        first_root, second_root = self.find(first), self.find(second)
        if first_root == second_root:
            return
        if self.rank[first_root] < self.rank[second_root]:
            first_root, second_root = second_root, first_root
        self.parent[second_root] = first_root
        if self.rank[first_root] == self.rank[second_root]:
            self.rank[first_root] += 1


def assign_grouped_validation(
    records: list[SampleRecord] | tuple[SampleRecord, ...],
    *,
    seed: int,
    fraction: float = 0.1,
) -> tuple[SampleRecord, ...]:
    """Assign whole stable groups to selection validation and cover every train-supported class."""
    if not records or not 0 < fraction < 1 or isinstance(seed, bool) or seed < 0:
        raise DatasetContractError("grouped validation requires records, a nonnegative seed, and fraction in (0, 1)")
    groups: dict[str, list[SampleRecord]] = defaultdict(list)
    for record in records:
        if record.split != "train":
            raise DatasetContractError("selection validation accepts training-source records only")
        groups[record.group_id or f"sample:{record.source}:{record.sample_id}"].append(record)
    if len(groups) < 2:
        raise DatasetContractError("at least two independent groups are required for a train/selection split")

    def rank(group_id: str) -> str:
        return hashlib.sha256(f"{seed}\0{group_id}".encode("utf-8")).hexdigest()

    group_ids = sorted(groups, key=lambda value: (rank(value), value))
    validation_groups = {
        group_id
        for group_id in group_ids
        if int(rank(group_id)[:16], 16) < int(fraction * (1 << 64))
    }
    target_samples = max(1, round(len(records) * fraction))
    class_images: dict[str, set[str]] = defaultdict(set)
    class_groups: dict[str, set[str]] = defaultdict(set)
    for group_id, group_records in groups.items():
        for record in group_records:
            for category in {annotation.canonical_food_id for annotation in record.annotations}:
                class_images[category].add(f"{record.source}:{record.sample_id}")
                class_groups[category].add(group_id)
    validation_classes = {
        annotation.canonical_food_id
        for group_id in validation_groups
        for record in groups[group_id]
        for annotation in record.annotations
    }
    required_classes = {category for category, images in class_images.items() if len(images) >= 2}
    for category in sorted(required_classes - validation_classes):
        candidates = [group_id for group_id in class_groups[category] if group_id not in validation_groups]
        if candidates:
            validation_groups.add(min(candidates, key=lambda value: (rank(value), value)))
    validation_count = sum(len(groups[group_id]) for group_id in validation_groups)
    for group_id in group_ids:
        if validation_count >= target_samples:
            break
        if group_id not in validation_groups:
            validation_groups.add(group_id)
            validation_count += len(groups[group_id])
    if not validation_groups or len(validation_groups) == len(groups):
        raise DatasetContractError("grouped validation split left an empty train or validation partition")

    result = []
    for group_id, group_records in groups.items():
        split = "val" if group_id in validation_groups else "train"
        result.extend(replace(record, split=split) for record in group_records)
    return tuple(sorted(result, key=lambda item: (item.source, item.sample_id)))


def _hash_json(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _read_source_categories(raw_root: Path) -> tuple[dict[str, str], dict[str, Any]]:
    categories_by_split: dict[str, dict[str, str]] = {}
    counts: dict[str, dict[str, int]] = {}
    for split, (release, expected) in RELEASES.items():
        path = raw_root / release / "annotations.json"
        try:
            document = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise DatasetContractError(f"cannot read local {split} COCO metadata: {type(exc).__name__}") from exc
        if any(not isinstance(document.get(key), list) for key in ("images", "annotations", "categories")):
            raise DatasetContractError(f"{split} COCO document is missing a required list")
        actual = {"images": len(document["images"]), "annotations": len(document["annotations"]), "categories": len(document["categories"])}
        if actual != expected:
            raise DatasetContractError(f"{split} release counts differ from the pinned v2.1 release: {actual}")
        categories: dict[str, str] = {}
        for category in document["categories"]:
            if not isinstance(category, dict) or isinstance(category.get("id"), bool) or not isinstance(category.get("id"), (int, str)):
                raise DatasetContractError(f"{split} COCO category ID is invalid")
            if not isinstance(category.get("name"), str) or not category["name"].strip():
                raise DatasetContractError(f"{split} COCO category name is invalid")
            categories[str(category["id"])] = category["name"].strip()
        categories_by_split[split] = categories
        counts[split] = actual
    if categories_by_split["train"] != categories_by_split["official_validation"]:
        raise DatasetContractError("train and official validation COCO category ID/name maps differ")
    return categories_by_split["train"], counts


def _deduplicate_exact(records: list[SampleRecord]) -> tuple[list[SampleRecord], int, int]:
    by_hash: dict[str, list[SampleRecord]] = defaultdict(list)
    for record in records:
        by_hash[record.sha256].append(record)
    keep: list[SampleRecord] = []
    dropped = 0
    conflicting_groups = 0
    for group in by_hash.values():
        ordered = sorted(group, key=lambda item: (item.source_split != "official_validation", item.source_split or "", item.sample_id))
        if len(ordered) == 1:
            keep.extend(ordered)
            continue
        heldout = [record for record in ordered if record.source_split == "official_validation"]
        preferred = heldout or ordered
        signatures = {
            tuple(sorted((str(a.source_class_id), a.bbox.x_min, a.bbox.y_min, a.bbox.x_max, a.bbox.y_max) for a in record.annotations))
            for record in preferred
        }
        if len(signatures) == 1:
            keep.append(preferred[0])
            dropped += len(ordered) - 1
        else:
            conflicting_groups += 1
            dropped += len(ordered)
    return keep, dropped, conflicting_groups


def _connected_groups(
    records: list[SampleRecord],
    raw_root: Path,
    *,
    near_duplicate_distance: int,
) -> tuple[dict[tuple[str, str], str], tuple[Any, ...]]:
    keys = [(record.source, record.sample_id) for record in records]
    union = _UnionFind(keys)
    first_by_hash: dict[str, tuple[str, str]] = {}
    first_by_source_group: dict[tuple[str, str], tuple[str, str]] = {}
    records_by_key = {(record.source, record.sample_id): record for record in records}
    for record in records:
        key = (record.source, record.sample_id)
        previous_hash = first_by_hash.setdefault(record.sha256, key)
        union.union(previous_hash, key)
        if record.group_id:
            group_key = (record.source, record.group_id)
            previous = first_by_source_group.setdefault(group_key, key)
            union.union(previous, key)
    candidates = near_duplicate_candidates(records, raw_root, max_hamming_distance=near_duplicate_distance)
    for candidate in candidates:
        first = (candidate.source_a, candidate.sample_id_a)
        second = (candidate.source_b, candidate.sample_id_b)
        if first in records_by_key and second in records_by_key:
            union.union(first, second)
    components: dict[tuple[str, str], list[tuple[str, str]]] = defaultdict(list)
    for key in keys:
        components[union.find(key)].append(key)
    group_ids: dict[tuple[str, str], str] = {}
    for members in components.values():
        stable = "\0".join(f"{source}:{sample_id}" for source, sample_id in sorted(members))
        group_id = hashlib.sha256(stable.encode("utf-8")).hexdigest()
        for key in members:
            group_ids[key] = group_id
    return group_ids, candidates


def prepare_myfoodrepo_v24(
    raw_root: Path,
    taxonomy_path: Path,
    output_dir: Path,
    *,
    disk_budget_bytes: int,
    seed: int = 17,
    validation_fraction: float = 0.1,
    near_duplicate_distance: int = 2,
) -> dict[str, Any]:
    raw_root = Path(raw_root).resolve(strict=True)
    if not raw_root.is_dir() or raw_root.is_symlink() or (hasattr(raw_root, "is_junction") and raw_root.is_junction()):
        raise DatasetContractError("raw MyFoodRepo root must be a real local directory")
    source_manifest = raw_root / "source_manifest.json"
    if source_manifest.is_symlink() or not source_manifest.is_file():
        raise DatasetContractError("validated Kaggle v24 source manifest is missing")
    source_metadata = json.loads(source_manifest.read_text(encoding="utf-8"))
    if source_metadata.get("archive_sha256") != "9cba7d2e31d47b472cad08251b7dc2d4d0f290cb469b0411832d6d59d93061af":
        raise DatasetContractError("source manifest is not the verified Kaggle v24 archive")
    if taxonomy_path.is_symlink() or (hasattr(taxonomy_path, "is_junction") and taxonomy_path.is_junction()):
        raise DatasetContractError("taxonomy path cannot be a symlink or junction")
    taxonomy = Taxonomy.from_dict(json.loads(taxonomy_path.read_text(encoding="utf-8")))
    if taxonomy.status != "ready" or not taxonomy.canonical_classes:
        raise DatasetContractError("a ready, nonempty MyFoodRepo taxonomy is required")
    if not 0 < validation_fraction < 0.5 or near_duplicate_distance not in range(0, 5):
        raise DatasetContractError("selection validation fraction or near-duplicate distance is unsupported")
    category_names, release_counts = _read_source_categories(raw_root)
    mapped_ids = {
        class_id
        for (source, class_id) in taxonomy.source_mappings
        if source == SOURCE
    }
    unsupported_categories = [
        {"source_category_id": int(category_id), "source_name": name}
        for category_id, name in sorted(category_names.items(), key=lambda item: (item[1].casefold(), item[0]))
        if category_id not in mapped_ids
    ]

    records: list[SampleRecord] = []
    rejected_reasons: Counter[str] = Counter()
    source_rows: dict[str, int] = {}
    for source_split, (release_name, _) in RELEASES.items():
        image_root = raw_root / release_name / "images"
        result = read_coco(
            raw_root / release_name / "annotations.json",
            image_root,
            taxonomy,
            source=SOURCE,
            source_version=SOURCE_VERSION,
            split="test" if source_split == "official_validation" else "train",
        )
        source_rows[source_split] = len(result.records) + len(result.rejected)
        rejected_reasons.update(item.reason for item in result.rejected)
        for record in result.records:
            sample_id = f"{source_split}:{record.sample_id}"
            relative_path = (PurePosixPath(release_name) / "images" / record.relative_image_path).as_posix()
            records.append(
                replace(
                    record,
                    sample_id=sample_id,
                    relative_image_path=relative_path,
                    source_split=source_split,
                )
            )
    if not records:
        raise DatasetContractError("MyFoodRepo COCO reader found no usable records")

    unique_records, exact_duplicates_dropped, conflicting_duplicate_groups = _deduplicate_exact(records)
    group_ids, near_candidates = _connected_groups(
        unique_records,
        raw_root,
        near_duplicate_distance=near_duplicate_distance,
    )
    grouped_records = [
        replace(record, group_id=group_ids[(record.source, record.sample_id)])
        for record in unique_records
    ]
    records_by_group: dict[str, list[SampleRecord]] = defaultdict(list)
    for record in grouped_records:
        assert record.group_id is not None
        records_by_group[record.group_id].append(record)
    heldout_groups = {
        group_id
        for group_id, group in records_by_group.items()
        if any(record.source_split == "official_validation" for record in group)
    }
    train_cross_leakage = [
        record
        for record in grouped_records
        if record.source_split == "train" and record.group_id in heldout_groups
    ]
    training_records = [
        record
        for record in grouped_records
        if record.source_split == "train" and record.group_id not in heldout_groups
    ]
    heldout_records = [record for record in grouped_records if record.source_split == "official_validation"]
    split_training = assign_grouped_validation(training_records, seed=seed, fraction=validation_fraction)
    final_records = [*split_training, *(replace(record, split="test") for record in heldout_records)]
    final_records.sort(key=lambda item: (item.split, item.source, item.sample_id))
    audit = audit_dataset(final_records, taxonomy)
    if audit.issues or len(audit.accepted) != len(final_records):
        issue_counts = Counter(issue.code for issue in audit.issues)
        raise DatasetContractError(f"final MyFoodRepo split audit failed: {dict(issue_counts)}")
    if not all(audit.split_distribution.get(split, 0) for split in ("train", "val", "test")):
        raise DatasetContractError("train, selection-validation, and held-out splits must all be nonempty")

    output_dir = Path(output_dir)
    if output_dir.exists() or output_dir.is_symlink() or (hasattr(output_dir, "is_junction") and output_dir.is_junction()):
        raise DatasetContractError("processed dataset output must be a new directory")
    output_dir.parent.mkdir(parents=True, exist_ok=True)
    estimated_bytes = estimate_yolo_export_bytes(final_records, taxonomy, raw_root, hardlink_images=True)
    if estimated_bytes > disk_budget_bytes:
        raise DatasetContractError(f"dataset export disk budget too small: need approximately {estimated_bytes} bytes")
    exported = export_yolo(
        final_records,
        taxonomy,
        raw_root,
        output_dir,
        disk_budget_bytes=disk_budget_bytes,
        copy_images=False,
        hardlink_images=True,
    )
    class_support: dict[str, dict[str, dict[str, int]]] = {}
    for split in ("train", "val", "test"):
        split_records = [record for record in final_records if record.split == split]
        ann_counts: Counter[str] = Counter(
            annotation.canonical_food_id
            for record in split_records
            for annotation in record.annotations
        )
        unique_image_counts: dict[str, int] = defaultdict(int)
        for record in split_records:
            for category in {annotation.canonical_food_id for annotation in record.annotations}:
                unique_image_counts[category] += 1
        class_support[split] = {
            category: {"annotations": ann_counts[category], "images": unique_image_counts[category]}
            for category in sorted(taxonomy.canonical_classes)
        }

    report: dict[str, Any] = {
        "status": "READY_FOR_TRAINING",
        "dataset": "MyFoodRepo v2.1",
        "mirror": "Kaggle rinatkharisov/detectron2ra datasetVersionNumber=24",
        "archive_sha256": source_metadata["archive_sha256"],
        "taxonomy_version": taxonomy.version,
        "taxonomy_sha256": _hash_json(taxonomy_path),
        "taxonomy_classes": len(taxonomy.canonical_classes),
        "taxonomy_source_categories": len(mapped_ids),
        "unsupported_source_categories": unsupported_categories,
        "release_counts": release_counts,
        "reader_rows": source_rows,
        "reader_accepted_records_before_leakage_audit": len(records),
        "reader_rejected_reasons": dict(sorted(rejected_reasons.items())),
        "exact_duplicate_records_dropped": exact_duplicates_dropped,
        "conflicting_exact_duplicate_groups_dropped": conflicting_duplicate_groups,
        "near_duplicate_hamming_distance": near_duplicate_distance,
        "near_duplicate_candidate_pairs": len(near_candidates),
        "train_records_removed_for_official_validation_group_leakage": len(train_cross_leakage),
        "split_algorithm": "SHA-256 ordered group holdout with deterministic class coverage repair",
        "selection_validation_fraction_target": validation_fraction,
        "seed": seed,
        "final_split_distribution": audit.split_distribution,
        "class_support": class_support,
        "image_materialization": "same-volume NTFS hardlinks; no duplicate image payload bytes",
        "linked_image_payload_bytes": exported.linked_image_bytes,
        "copied_image_payload_bytes": exported.copied_bytes,
        "estimated_export_metadata_bytes": estimated_bytes,
        "manifest_sha256": exported.manifest_sha256,
        "annotation_completeness": "source COCO labels retained only when every annotation maps to the reviewed taxonomy and passes box validation",
        "nutrition_reference_status": "not resolved by detector labels; backend must keep nutrition incomplete until a verified food record is mapped",
    }
    (exported.output_dir / "dataset_audit.json").write_text(json.dumps(report, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Prepare a leakage-audited local MyFoodRepo v2.1 YOLO dataset")
    parser.add_argument("--raw-root", type=Path, required=True)
    parser.add_argument("--taxonomy", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--disk-budget-bytes", type=int, required=True)
    parser.add_argument("--seed", type=int, default=17)
    parser.add_argument("--validation-fraction", type=float, default=0.1)
    parser.add_argument("--near-duplicate-distance", type=int, default=2)
    args = parser.parse_args(argv)
    try:
        result = prepare_myfoodrepo_v24(
            args.raw_root,
            args.taxonomy,
            args.output,
            disk_budget_bytes=args.disk_budget_bytes,
            seed=args.seed,
            validation_fraction=args.validation_fraction,
            near_duplicate_distance=args.near_duplicate_distance,
        )
        print(json.dumps(result, sort_keys=True, indent=2))
        return 0
    except (DatasetContractError, OSError, json.JSONDecodeError, TypeError, ValueError) as exc:
        print(f"MyFoodRepo preparation refused: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
