from __future__ import annotations

import hashlib
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, UnidentifiedImageError

from .contracts import Annotation, BBox, DatasetContractError, SampleRecord
from .taxonomy import Taxonomy


def _safe_file(path: Path) -> Path:
    absolute = path.absolute()
    current = Path(absolute.anchor)
    for part in absolute.parts[1:]:
        current = current / part
        if current.is_symlink() or (hasattr(current, "is_junction") and current.is_junction()):
            raise DatasetContractError("symlinked image or mask is not allowed")
    return path.resolve(strict=True)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def semantic_mask_candidates(
    *,
    image_path: Path,
    mask_path: Path,
    source: str,
    source_version: str,
    sample_id: str,
    split: str,
    taxonomy: Taxonomy,
    label_map: dict[int, str],
    background_id: int,
    ignore_id: int | None,
    group_id: str | None = None,
) -> SampleRecord:
    """Build unreviewed component-box candidates from an explicitly mapped local mask."""
    image_file, mask_file = _safe_file(image_path), _safe_file(mask_path)
    try:
        with Image.open(image_file) as image:
            image.verify()
        with Image.open(image_file) as image:
            width, height = image.size
        with Image.open(mask_file) as mask_image:
            mask_image.load()
            mask = np.asarray(mask_image)
    except (OSError, UnidentifiedImageError) as exc:
        raise DatasetContractError("corrupt image or mask") from exc
    if mask.ndim != 2 or mask.shape != (height, width) or not np.issubdtype(mask.dtype, np.integer):
        raise DatasetContractError("mask must be a single-channel integer label map matching the image")
    if background_id == ignore_id:
        raise DatasetContractError("background and ignore IDs must differ")
    candidates = semantic_mask_candidate_annotations(
        mask,
        taxonomy=taxonomy,
        label_map=label_map,
        background_id=background_id,
        ignore_id=ignore_id,
    )
    if not candidates:
        raise DatasetContractError("mask produced no candidate boxes")
    return SampleRecord(
        source=source,
        source_version=source_version,
        sample_id=sample_id,
        relative_image_path=image_file.name,
        width=width,
        height=height,
        split=split,
        sha256=_sha256(image_file),
        group_id=group_id,
        annotations=tuple(candidates),
        annotation_completeness="partial",
        source_split=split,
    )


def semantic_mask_candidate_annotations(
    mask: np.ndarray,
    *,
    taxonomy: Taxonomy,
    label_map: dict[int, str],
    background_id: int,
    ignore_id: int | None,
) -> tuple[Annotation, ...]:
    """Build unreviewed connected-component box candidates from a label array."""
    if mask.ndim != 2 or not np.issubdtype(mask.dtype, np.integer):
        raise DatasetContractError("mask must be a single-channel integer label map")
    if background_id == ignore_id:
        raise DatasetContractError("background and ignore IDs must differ")
    foreground_ids = set(int(value) for value in np.unique(mask)) - {background_id}
    if ignore_id is not None:
        foreground_ids.discard(ignore_id)
    unknown = foreground_ids - set(label_map)
    if unknown:
        raise DatasetContractError(f"unmapped mask labels: {sorted(unknown)}")

    candidates: list[Annotation] = []
    for source_label in sorted(foreground_ids):
        canonical = label_map[source_label]
        if canonical not in taxonomy.canonical_classes:
            raise DatasetContractError(f"unknown canonical target: {canonical}")
        try:
            component_count, _labels, stats, _centroids = cv2.connectedComponentsWithStats(
                (mask == source_label).astype(np.uint8), connectivity=8
            )
        except cv2.error as exc:
            raise DatasetContractError("cannot identify semantic mask components") from exc
        for component_index in range(1, component_count):
            x, y, box_width, box_height, area = (int(value) for value in stats[component_index])
            if area <= 0:
                continue
            candidates.append(
                Annotation(
                    source_class_id=source_label,
                    canonical_food_id=canonical,
                    bbox=BBox(x, y, x + box_width, y + box_height),
                    provenance="semantic_component_candidate",
                    reviewed=False,
                )
            )
    return tuple(candidates)
