from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path, PurePosixPath
import shutil
import stat
import sys
from typing import Any
import zipfile


DATASET_REF = "rinatkharisov/detectron2ra"
DATASET_VERSION = 24
EXPECTED_ARCHIVE_BYTES = 4_515_324_521
EXPECTED_SPLITS: dict[str, dict[str, int]] = {
    "public_training_set_release_2.1": {"images": 54_392, "annotations": 100_256, "categories": 323},
    "public_validation_set_release_2.1": {"images": 946, "annotations": 1_708, "categories": 323},
}
IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png"}
EXPORT_AND_TRAIN_RESERVE_BYTES = 3_000_000_000
WINDOWS_RESERVED_NAMES = {
    "con", "prn", "aux", "nul",
    *(f"com{i}" for i in range(1, 10)),
    *(f"lpt{i}" for i in range(1, 10)),
}


class ArchiveError(ValueError):
    pass


def _safe_member_parts(name: str) -> tuple[str, ...]:
    if not isinstance(name, str) or not name or "\x00" in name or "\\" in name:
        raise ArchiveError("ZIP member has an empty or unsafe name")
    raw = name[:-1] if name.endswith("/") else name
    if not raw or raw.startswith("/"):
        raise ArchiveError(f"absolute or empty ZIP path: {name!r}")
    parts = tuple(raw.split("/"))
    if any(part in {"", ".", ".."} or ":" in part for part in parts):
        raise ArchiveError(f"traversal or drive path in ZIP member: {name!r}")
    for part in parts:
        if part.rstrip(" .") != part or part.casefold().split(".", 1)[0] in WINDOWS_RESERVED_NAMES:
            raise ArchiveError(f"Windows-unsafe ZIP path component: {name!r}")
    return parts


def _validate_zip_info(info: zipfile.ZipInfo) -> tuple[str, ...]:
    parts = _safe_member_parts(info.filename)
    mode = info.external_attr >> 16
    file_type = stat.S_IFMT(mode)
    if file_type == stat.S_IFLNK:
        raise ArchiveError(f"symlink member is not allowed: {info.filename!r}")
    if file_type not in {0, stat.S_IFREG, stat.S_IFDIR}:
        raise ArchiveError(f"special file member is not allowed: {info.filename!r}")
    if info.flag_bits & 0x1:
        raise ArchiveError(f"encrypted member is not allowed: {info.filename!r}")
    if info.file_size < 0 or info.compress_size < 0:
        raise ArchiveError(f"negative ZIP member size: {info.filename!r}")
    if info.file_size > 1_000_000 and info.file_size / max(info.compress_size, 1) > 1_000:
        raise ArchiveError(f"suspicious decompression ratio: {info.filename!r}")
    return parts


def _read_coco(archive: zipfile.ZipFile, info: zipfile.ZipInfo) -> dict[str, Any]:
    try:
        with archive.open(info, "r") as stream:
            value = json.load(stream)
    except (OSError, EOFError, UnicodeDecodeError, json.JSONDecodeError, zipfile.BadZipFile) as exc:
        raise ArchiveError(f"cannot decode or CRC-check {info.filename}: {type(exc).__name__}") from exc
    if not isinstance(value, dict) or any(not isinstance(value.get(key), list) for key in ("images", "annotations", "categories")):
        raise ArchiveError(f"COCO annotation document has invalid top-level lists: {info.filename}")
    return value


def _validate_coco_document(document: dict[str, Any], prefix: str, actual_image_paths: set[str]) -> dict[str, Any]:
    images = document["images"]
    annotations = document["annotations"]
    categories = document["categories"]
    image_ids: set[str] = set()
    image_paths: set[str] = set()
    image_dimensions: dict[str, tuple[int, int]] = {}
    for image in images:
        if not isinstance(image, dict):
            raise ArchiveError(f"non-object image entry under {prefix}")
        image_id = image.get("id")
        file_name = image.get("file_name")
        if isinstance(image_id, bool) or not isinstance(image_id, (int, str)) or not str(image_id):
            raise ArchiveError(f"invalid COCO image ID under {prefix}")
        normalized_id = str(image_id)
        if normalized_id in image_ids:
            raise ArchiveError(f"duplicate COCO image ID {normalized_id} under {prefix}")
        image_ids.add(normalized_id)
        parts = _safe_member_parts(file_name)
        relative_image = parts if parts[0] == "images" else ("images", *parts)
        expected_path = "/".join((prefix, *relative_image))
        if expected_path in image_paths:
            raise ArchiveError(f"duplicate COCO image filename {expected_path}")
        image_paths.add(expected_path)
        width, height = image.get("width"), image.get("height")
        if isinstance(width, bool) or isinstance(height, bool) or not isinstance(width, int) or not isinstance(height, int) or width <= 0 or height <= 0:
            raise ArchiveError(f"invalid COCO dimensions for {expected_path}")
        image_dimensions[normalized_id] = (width, height)
    missing_images = image_paths - actual_image_paths
    if missing_images:
        sample = sorted(missing_images)[:5]
        raise ArchiveError(f"COCO references missing image files under {prefix}: {sample}")

    category_ids: set[str] = set()
    category_names: set[str] = set()
    category_identity: list[tuple[str, str]] = []
    for category in categories:
        if not isinstance(category, dict):
            raise ArchiveError(f"non-object category entry under {prefix}")
        category_id, name = category.get("id"), category.get("name")
        if isinstance(category_id, bool) or not isinstance(category_id, (int, str)) or not str(category_id):
            raise ArchiveError(f"invalid COCO category ID under {prefix}")
        if not isinstance(name, str) or not name.strip():
            raise ArchiveError(f"invalid COCO category name under {prefix}")
        normalized_id, normalized_name = str(category_id), name.strip().casefold()
        if normalized_id in category_ids or normalized_name in category_names:
            raise ArchiveError(f"duplicate COCO category ID or name under {prefix}")
        category_ids.add(normalized_id)
        category_names.add(normalized_name)
        category_identity.append((normalized_id, normalized_name))

    annotation_ids: set[str] = set()
    category_id_set = category_ids
    orphan_annotations = 0
    unknown_categories = 0
    invalid_boxes = 0
    crowd_annotations = 0
    ignored_annotations = 0
    for annotation in annotations:
        if not isinstance(annotation, dict):
            raise ArchiveError(f"non-object COCO annotation under {prefix}")
        annotation_id, image_id, category_id = annotation.get("id"), annotation.get("image_id"), annotation.get("category_id")
        if isinstance(annotation_id, bool) or not isinstance(annotation_id, (int, str)) or not str(annotation_id):
            raise ArchiveError(f"invalid COCO annotation ID under {prefix}")
        normalized_annotation_id = str(annotation_id)
        if normalized_annotation_id in annotation_ids:
            raise ArchiveError(f"duplicate COCO annotation ID {normalized_annotation_id} under {prefix}")
        annotation_ids.add(normalized_annotation_id)
        normalized_image_id = str(image_id) if not isinstance(image_id, bool) and isinstance(image_id, (int, str)) else ""
        if normalized_image_id not in image_ids:
            orphan_annotations += 1
            continue
        normalized_category_id = str(category_id) if not isinstance(category_id, bool) and isinstance(category_id, (int, str)) else ""
        if normalized_category_id not in category_id_set:
            unknown_categories += 1
        bbox = annotation.get("bbox")
        if not isinstance(bbox, list) or len(bbox) != 4 or any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) for v in bbox):
            invalid_boxes += 1
        else:
            x, y, width, height = (float(v) for v in bbox)
            image_width, image_height = image_dimensions[normalized_image_id]
            if width <= 0 or height <= 0 or x < 0 or y < 0 or x + width > image_width + 1e-3 or y + height > image_height + 1e-3:
                invalid_boxes += 1
        if annotation.get("iscrowd", 0) not in (0, False):
            crowd_annotations += 1
        if annotation.get("ignore", 0) not in (0, False):
            ignored_annotations += 1
    return {
        "images": len(images),
        "annotations": len(annotations),
        "categories": len(categories),
        "_category_identity": sorted(category_identity),
        "referenced_image_files": len(image_paths),
        "_referenced_image_paths": sorted(image_paths),
        "unreferenced_image_files": len(actual_image_paths - image_paths),
        "orphan_annotations": orphan_annotations,
        "unknown_category_annotations": unknown_categories,
        "invalid_boxes": invalid_boxes,
        "crowd_annotations": crowd_annotations,
        "ignored_annotations": ignored_annotations,
    }


def inspect_archive(
    archive_path: Path,
    *,
    expected_counts: dict[str, dict[str, int]] | None = None,
    expected_archive_bytes: int | None = EXPECTED_ARCHIVE_BYTES,
    expected_sha256: str | None = None,
) -> dict[str, Any]:
    if archive_path.is_symlink() or (hasattr(archive_path, "is_junction") and archive_path.is_junction()):
        raise ArchiveError("archive path cannot be a symlink or junction")
    archive_path = archive_path.resolve(strict=True)
    archive_bytes = archive_path.stat().st_size
    if expected_archive_bytes is not None and archive_bytes != expected_archive_bytes:
        raise ArchiveError(f"archive size mismatch: got {archive_bytes}, expected {expected_archive_bytes}")
    digest = hashlib.sha256()
    with archive_path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(4 * 1024 * 1024), b""):
            digest.update(chunk)
    archive_sha256 = digest.hexdigest()
    if expected_sha256 and archive_sha256.lower() != expected_sha256.lower():
        raise ArchiveError("archive SHA-256 does not match the downloaded artifact manifest")

    counts = expected_counts if expected_counts is not None else EXPECTED_SPLITS
    with zipfile.ZipFile(archive_path, "r") as archive:
        infos = archive.infolist()
        if not infos:
            raise ArchiveError("ZIP archive is empty")
        seen_paths: set[str] = set()
        normalized_by_name: dict[str, zipfile.ZipInfo] = {}
        for info in infos:
            parts = _validate_zip_info(info)
            normalized = "/".join(parts).casefold()
            if normalized in seen_paths:
                raise ArchiveError(f"case-insensitive ZIP path collision: {info.filename!r}")
            seen_paths.add(normalized)
            normalized_by_name[info.filename.rstrip("/")] = info

        selected: list[zipfile.ZipInfo] = []
        split_summaries: dict[str, dict[str, Any]] = {}
        category_identities: dict[str, list[tuple[str, str]]] = {}
        for split_name, expected in counts.items():
            prefix = split_name + "/"
            split_infos = [info for info in infos if info.filename.startswith(prefix) and not info.is_dir()]
            annotation_infos = [
                info for info in split_infos
                if len(_safe_member_parts(info.filename)) == 2 and info.filename.casefold().endswith(".json")
            ]
            if len(annotation_infos) != 1:
                raise ArchiveError(f"expected exactly one root COCO JSON under {split_name}, found {len(annotation_infos)}")
            annotation_info = annotation_infos[0]
            image_infos = [
                info for info in split_infos
                if len(_safe_member_parts(info.filename)) >= 3
                and _safe_member_parts(info.filename)[1].casefold() == "images"
                and Path(info.filename).suffix.casefold() in IMAGE_SUFFIXES
            ]
            actual_image_paths = {info.filename for info in image_infos}
            document = _read_coco(archive, annotation_info)
            summary = _validate_coco_document(document, split_name, actual_image_paths)
            referenced_image_paths = summary.pop("_referenced_image_paths")
            category_identities[split_name] = summary.pop("_category_identity")
            for key in ("images", "annotations", "categories"):
                if summary[key] != expected[key]:
                    raise ArchiveError(f"{split_name} {key} count is {summary[key]}, expected {expected[key]}")
            if summary["orphan_annotations"] or summary["unknown_category_annotations"]:
                raise ArchiveError(f"{split_name} contains orphan annotations or unknown category IDs")
            if len(image_infos) < summary["referenced_image_files"]:
                raise ArchiveError(f"{split_name} image file list is incomplete")
            selected.extend([annotation_info, *(normalized_by_name[name] for name in referenced_image_paths)])
            split_summaries[split_name] = {
                **summary,
                "annotation_member": annotation_info.filename,
                "selected_uncompressed_bytes": annotation_info.file_size + sum(normalized_by_name[name].file_size for name in actual_image_paths),
                "unreferenced_image_files": summary["unreferenced_image_files"],
            }
        if len({json.dumps(identity, separators=(",", ":")) for identity in category_identities.values()}) > 1:
            raise ArchiveError("train and validation category IDs/names do not match")
        selected_names = {info.filename for info in selected}
        selected_uncompressed_bytes = sum(info.file_size for info in selected)
        return {
            "dataset": DATASET_REF,
            "dataset_version": DATASET_VERSION,
            "archive_bytes": archive_bytes,
            "archive_sha256": archive_sha256,
            "archive_member_count": len(infos),
            "selected_member_count": len(selected_names),
            "selected_uncompressed_bytes": selected_uncompressed_bytes,
            "splits": split_summaries,
            "_selected_names": sorted(selected_names),
        }


def extract_selected(
    archive_path: Path,
    output_root: Path,
    *,
    expected_sha256: str | None = None,
    expected_counts: dict[str, dict[str, int]] | None = None,
    expected_archive_bytes: int | None = EXPECTED_ARCHIVE_BYTES,
) -> dict[str, Any]:
    summary = inspect_archive(
        archive_path,
        expected_sha256=expected_sha256,
        expected_counts=expected_counts,
        expected_archive_bytes=expected_archive_bytes,
    )
    selected_names = set(summary.pop("_selected_names"))
    if output_root.is_symlink() or (hasattr(output_root, "is_junction") and output_root.is_junction()):
        raise ArchiveError("output root cannot be a symlink or junction")
    output_root.mkdir(parents=True, exist_ok=True)
    output_root = output_root.resolve(strict=True)
    free_bytes = shutil.disk_usage(output_root).free
    required_bytes = summary["selected_uncompressed_bytes"] + EXPORT_AND_TRAIN_RESERVE_BYTES
    if free_bytes < required_bytes:
        raise ArchiveError(f"insufficient disk space: need {required_bytes} bytes including the export/training reserve, have {free_bytes}")
    if (output_root / "source_manifest.json").exists():
        raise ArchiveError("source manifest already exists; refusing to overwrite extracted data")

    extracted_files = 0
    with zipfile.ZipFile(archive_path, "r") as archive:
        info_by_name = {info.filename: info for info in archive.infolist()}
        for member_name in sorted(selected_names):
            info = info_by_name[member_name]
            parts = _safe_member_parts(member_name)
            target = output_root.joinpath(*parts)
            current = output_root
            for part in parts[:-1]:
                current = current / part
                if current.exists() and (current.is_symlink() or (hasattr(current, "is_junction") and current.is_junction())):
                    raise ArchiveError(f"output path traverses a symlink or junction: {current}")
            target.parent.mkdir(parents=True, exist_ok=True)
            if target.exists() or target.is_symlink() or (hasattr(target, "is_junction") and target.is_junction()):
                raise ArchiveError(f"refusing to overwrite existing extracted member: {member_name}")
            written = 0
            try:
                with archive.open(info, "r") as source, target.open("xb") as destination:
                    for chunk in iter(lambda: source.read(1024 * 1024), b""):
                        written += len(chunk)
                        if written > info.file_size:
                            raise ArchiveError(f"member exceeded declared size: {member_name}")
                        destination.write(chunk)
                if written != info.file_size:
                    raise ArchiveError(f"member size mismatch: {member_name}")
            except (OSError, EOFError, zipfile.BadZipFile) as exc:
                raise ArchiveError(f"extraction/CRC verification failed for {member_name}: {type(exc).__name__}") from exc
            extracted_files += 1

    summary.pop("archive_member_count", None)
    summary["extracted_files"] = extracted_files
    summary["extraction_root"] = str(output_root)
    summary["archive_path"] = str(archive_path.resolve(strict=True))
    summary["source_license"] = "CC BY 4.0; original AIcrowd Food Recognition Benchmark 2022 / MyFoodRepo v2.1"
    summary["mirror_license_metadata"] = "Unknown; source files retained locally and not redistributed"
    summary["source_url"] = "https://www.aicrowd.com/challenges/food-recognition-benchmark-2022"
    summary["license_url"] = "https://www.aicrowd.com/challenges/food-recognition-benchmark-2022/challenge_rules"
    summary["mirror_url"] = "https://www.kaggle.com/datasets/rinatkharisov/detectron2ra"
    summary["extracted_utc"] = datetime.now(timezone.utc).isoformat()
    manifest_path = output_root / "source_manifest.json"
    manifest_path.write_text(json.dumps(summary, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    return summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Audit Kaggle MyFoodRepo v24 ZIP and extract only the v2.1 train/validation data")
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--output-root", type=Path, required=True)
    parser.add_argument("--expected-sha256", help="locally computed SHA-256 from the transfer manifest")
    parser.add_argument("--extract", action="store_true", help="extract the selected COCO annotations and referenced images")
    args = parser.parse_args(argv)
    try:
        if args.extract:
            result = extract_selected(args.archive, args.output_root, expected_sha256=args.expected_sha256)
        else:
            result = inspect_archive(args.archive, expected_sha256=args.expected_sha256)
            result.pop("_selected_names", None)
        print(json.dumps(result, sort_keys=True, indent=2))
        return 0
    except (ArchiveError, OSError, zipfile.BadZipFile, ValueError) as exc:
        print(f"MyFoodRepo archive refused: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
