from __future__ import annotations

import hashlib
import json
from collections import Counter
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any

from PIL import Image, UnidentifiedImageError

from .contracts import Annotation, BBox, DatasetContractError, RejectedSample, SampleRecord
from .taxonomy import Taxonomy


@dataclass(frozen=True, slots=True)
class CocoReadResult:
    records: tuple[SampleRecord, ...]
    rejected: tuple[RejectedSample, ...]


def _safe_image_path(image_root: Path, file_name: object) -> tuple[Path, str]:
    if not isinstance(file_name, str) or not file_name:
        raise DatasetContractError("unsafe_path")
    relative = PurePosixPath(file_name.replace("\\", "/"))
    if relative.is_absolute() or any(part in {"", ".", ".."} or ":" in part for part in relative.parts):
        raise DatasetContractError("unsafe_path")
    if image_root.is_symlink() or (hasattr(image_root, "is_junction") and image_root.is_junction()):
        raise DatasetContractError("unsafe_path")
    try:
        root = image_root.resolve(strict=True)
    except FileNotFoundError as exc:
        raise DatasetContractError("missing_image_root") from exc
    candidate = root.joinpath(*relative.parts)
    current = root
    for part in relative.parts:
        current = current / part
        if current.is_symlink() or (hasattr(current, "is_junction") and current.is_junction()):
            raise DatasetContractError("unsafe_path")
    try:
        resolved = candidate.resolve(strict=True)
    except FileNotFoundError as exc:
        raise DatasetContractError("missing_image") from exc
    try:
        resolved.relative_to(root)
    except ValueError as exc:
        raise DatasetContractError("unsafe_path") from exc
    if not resolved.is_file():
        raise DatasetContractError("missing_image")
    return resolved, relative.as_posix()


def _image_metadata(path: Path) -> tuple[int, int, str]:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    try:
        with Image.open(path) as image:
            if image.getexif().get(274, 1) != 1:
                raise DatasetContractError("exif_orientation_requires_normalization")
            image.verify()
        with Image.open(path) as image:
            width, height = image.size
    except (OSError, UnidentifiedImageError) as exc:
        raise DatasetContractError("corrupt_image") from exc
    if width <= 0 or height <= 0:
        raise DatasetContractError("invalid_dimensions")
    return width, height, digest.hexdigest()


def read_coco(
    annotation_file: Path,
    image_root: Path,
    taxonomy: Taxonomy,
    *,
    source: str,
    source_version: str,
    split: str | None = None,
    split_map: dict[str, str] | None = None,
    no_annotations_are_negative: bool = False,
) -> CocoReadResult:
    """Read a local COCO JSON file; never fetch or execute remote content."""
    if annotation_file.is_symlink() or (hasattr(annotation_file, "is_junction") and annotation_file.is_junction()):
        raise DatasetContractError("annotation file cannot be a symlink or junction")
    try:
        document = json.loads(annotation_file.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise DatasetContractError(f"cannot read COCO JSON: {exc}") from exc
    if not isinstance(document, dict) or not isinstance(document.get("images"), list) or not isinstance(document.get("annotations"), list):
        raise DatasetContractError("COCO document requires images and annotations lists")
    by_image: dict[object, list[dict[str, Any]]] = {}
    rejected: list[RejectedSample] = []
    raw_ids = [
        str(image["id"])
        for image in document["images"]
        if isinstance(image, dict) and isinstance(image.get("id"), (int, str)) and not isinstance(image.get("id"), bool)
    ]
    duplicate_ids = {sample_id for sample_id, count in Counter(raw_ids).items() if count > 1}
    annotation_id_counts = Counter(
        str(annotation["id"])
        for annotation in document["annotations"]
        if isinstance(annotation, dict)
        and not isinstance(annotation.get("id"), bool)
        and isinstance(annotation.get("id"), (int, str))
        and str(annotation["id"])
    )
    duplicate_annotation_ids = {annotation_id for annotation_id, count in annotation_id_counts.items() if count > 1}
    duplicate_annotation_image_ids = {
        str(annotation.get("image_id"))
        for annotation in document["annotations"]
        if isinstance(annotation, dict)
        and str(annotation.get("id")) in duplicate_annotation_ids
        and not isinstance(annotation.get("image_id"), bool)
        and isinstance(annotation.get("image_id"), (int, str))
    }
    image_ids = {
        image.get("id")
        for image in document["images"]
        if isinstance(image, dict) and isinstance(image.get("id"), (int, str)) and not isinstance(image.get("id"), bool)
    }
    for annotation in document["annotations"]:
        if not isinstance(annotation, dict):
            rejected.append(RejectedSample("<unknown>", "malformed_annotation", "annotation entry is not an object"))
            continue
        annotation_image_id = annotation.get("image_id")
        if isinstance(annotation_image_id, bool) or not isinstance(annotation_image_id, (int, str)) or annotation_image_id not in image_ids:
            rejected.append(RejectedSample(str(annotation.get("image_id", "<unknown>")), "orphan_annotation", "annotation references no image"))
            continue
        by_image.setdefault(annotation_image_id, []).append(annotation)

    records: list[SampleRecord] = []
    for image in document["images"]:
        if not isinstance(image, dict) or "id" not in image or isinstance(image["id"], bool) or not isinstance(image["id"], (int, str)):
            rejected.append(RejectedSample("<unknown>", "malformed_image", "image entry lacks a valid ID"))
            continue
        sample_id = str(image["id"])
        if not sample_id or sample_id in duplicate_ids:
            rejected.append(RejectedSample(sample_id or "<unknown>", "duplicate_sample_id", "duplicate or empty COCO image ID"))
            continue
        try:
            if sample_id in duplicate_annotation_image_ids:
                raise DatasetContractError("duplicate_annotation_id")
            path, relative_path = _safe_image_path(image_root, image.get("file_name"))
            width, height, digest = _image_metadata(path)
            if image.get("width", width) != width or image.get("height", height) != height:
                raise DatasetContractError("dimension_mismatch")
            source_split = image.get("split", split)
            if not isinstance(source_split, str) or not source_split:
                raise DatasetContractError("split_required")
            sample_split = (split_map or {}).get(source_split, source_split)
            source_annotations = by_image.get(image["id"], [])
            if not source_annotations and not no_annotations_are_negative:
                raise DatasetContractError("no_annotations")
            annotations: list[Annotation] = []
            for raw in source_annotations:
                if raw.get("iscrowd", 0) not in (0, False):
                    raise DatasetContractError("crowd_annotation")
                if raw.get("ignore", 0) not in (0, False):
                    raise DatasetContractError("ignore_region")
                category = raw.get("category_id")
                canonical = taxonomy.map_source(source, category) if not isinstance(category, bool) and isinstance(category, (int, str)) else None
                if canonical is None:
                    raise DatasetContractError("unmapped_class")
                bbox = raw.get("bbox")
                if not isinstance(bbox, list) or len(bbox) != 4 or any(
                    isinstance(value, bool) or not isinstance(value, (int, float)) for value in bbox
                ):
                    raise DatasetContractError("malformed_bbox")
                x, y, box_width, box_height = (float(value) for value in bbox)
                box = BBox(x, y, x + box_width, y + box_height).validate_for(width, height)
                annotations.append(Annotation(category, canonical, box, "source_bbox", True))
            if source_annotations and not annotations:
                raise DatasetContractError("no_safe_annotations")
            records.append(
                SampleRecord(
                    source=source,
                    source_version=source_version,
                    sample_id=sample_id,
                    relative_image_path=relative_path,
                    width=width,
                    height=height,
                    split=sample_split,
                    sha256=digest,
                    group_id=str(image["group_id"]) if image.get("group_id") is not None else None,
                    annotations=tuple(annotations),
                    annotation_completeness="complete" if source_annotations or no_annotations_are_negative else "unknown",
                    verified_negative=not source_annotations and no_annotations_are_negative,
                    source_split=source_split,
                )
            )
        except (DatasetContractError, TypeError, ValueError, OverflowError, OSError) as exc:
            reason = str(exc) if isinstance(exc, DatasetContractError) else "malformed_annotation"
            rejected.append(RejectedSample(sample_id, reason, f"sample rejected: {reason}"))
    return CocoReadResult(tuple(records), tuple(rejected))
