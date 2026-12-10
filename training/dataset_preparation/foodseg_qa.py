from __future__ import annotations

import hashlib
import json
import math
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any

import cv2
import numpy as np
from PIL import Image, UnidentifiedImageError

from .contracts import DatasetContractError


_SPLITS = ("train", "val")
_BACKGROUND_ID = 0
_AREA_CUTOFF = 0.05
_COMPONENT_BINS = ((1, 1, "single"), (2, 4, "few"), (5, 1_000_000, "many"))


@dataclass(frozen=True, slots=True)
class FoodSegQASummary:
    output_dir: Path
    samples: int
    verified_image_bytes: int
    verified_mask_bytes: int
    class_count: int
    selected_review_samples: int
    manifest_sha256: str


def _no_reparse_points(path: Path) -> None:
    absolute = path.absolute()
    current = Path(absolute.anchor)
    for part in absolute.parts[1:]:
        current = current / part
        if current.is_symlink() or (hasattr(current, "is_junction") and current.is_junction()):
            raise DatasetContractError("dataset review paths cannot contain symlinks or junctions")


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _safe_asset(root: Path, relative: object) -> Path:
    if not isinstance(relative, str) or not relative:
        raise DatasetContractError("candidate manifest asset path must be a nonempty string")
    candidate = PurePosixPath(relative.replace("\\", "/"))
    if candidate.is_absolute() or any(part in {"", ".", ".."} for part in candidate.parts):
        raise DatasetContractError("candidate manifest asset path escapes its dataset root")
    path = root.joinpath(*candidate.parts)
    _no_reparse_points(path)
    try:
        resolved = path.resolve(strict=True)
        resolved.relative_to(root)
    except (OSError, ValueError) as exc:
        raise DatasetContractError("candidate manifest asset is missing or outside its dataset root") from exc
    if not resolved.is_file():
        raise DatasetContractError("candidate manifest asset is not a regular file")
    return resolved


def _component_geometry(mask: np.ndarray, class_id: int) -> tuple[list[dict[str, int]], int, int]:
    count, _labels, stats, _centroids = cv2.connectedComponentsWithStats(
        (mask == class_id).astype(np.uint8), connectivity=8
    )
    boxes: list[dict[str, int]] = []
    small_count = 0
    total_pixels = 0
    image_pixels = int(mask.shape[0] * mask.shape[1])
    for index in range(1, count):
        x, y, width, height, area = (int(value) for value in stats[index])
        if area <= 0:
            continue
        boxes.append({"x_min": x, "y_min": y, "x_max": x + width, "y_max": y + height, "area_pixels": area})
        total_pixels += area
        if area / image_pixels < _AREA_CUTOFF:
            small_count += 1
    return boxes, small_count, total_pixels


def analyze_foodseg_mask(mask: np.ndarray) -> dict[str, Any]:
    """Return mask IDs, coverage and 8-connected component geometry without promoting labels."""
    if mask.ndim != 2 or not np.issubdtype(mask.dtype, np.integer):
        raise DatasetContractError("FoodSeg103 QA requires a single-channel integer mask")
    image_pixels = int(mask.shape[0] * mask.shape[1])
    if image_pixels <= 0:
        raise DatasetContractError("FoodSeg103 QA mask is empty")
    ids, counts = np.unique(mask, return_counts=True)
    id_counts = {int(class_id): int(count) for class_id, count in zip(ids, counts, strict=True)}
    classes: dict[int, dict[str, Any]] = {}
    for class_id in sorted(set(id_counts) - {_BACKGROUND_ID}):
        boxes, small_count, pixels = _component_geometry(mask, class_id)
        classes[class_id] = {
            "pixels": pixels,
            "image_fraction": pixels / image_pixels,
            "component_count": len(boxes),
            "component_area_below_5_percent_count": small_count,
            "components": boxes,
        }
    return {
        "height": int(mask.shape[0]),
        "width": int(mask.shape[1]),
        "image_pixels": image_pixels,
        "background_fraction": id_counts.get(_BACKGROUND_ID, 0) / image_pixels,
        "class_ids": sorted(id_counts),
        "classes": classes,
    }


def _select_review_rows(
    samples: list[dict[str, Any]],
    class_images: Counter[int],
    class_names: dict[int, str],
    *,
    max_classes: int,
) -> list[dict[str, Any]]:
    selected_classes = [class_id for class_id, _count in sorted(class_images.items(), key=lambda item: (-item[1], item[0]))[:max_classes]]
    selected: list[dict[str, Any]] = []
    for class_id in selected_classes:
        for split in _SPLITS:
            group = [
                sample for sample in samples
                if sample["split"] == split and class_id in sample["classes"]
            ]
            for minimum, maximum, complexity in _COMPONENT_BINS:
                eligible = [
                    sample for sample in group
                    if minimum <= sample["classes"][class_id]["component_count"] <= maximum
                ]
                if not eligible:
                    continue
                eligible.sort(
                    key=lambda sample: (
                        sample["classes"][class_id]["image_fraction"],
                        sample["sample_id"],
                    )
                )
                chosen = eligible[len(eligible) // 2]
                chosen = dict(chosen)
                chosen["review_class_id"] = class_id
                chosen["review_class_name"] = class_names.get(class_id, f"class_{class_id}")
                chosen["complexity_stratum"] = complexity
                chosen["selection_reason"] = "median annotated-area fraction within class, split, and connected-component-count stratum"
                selected.append(chosen)
    selected.sort(key=lambda sample: (sample["review_class_id"], sample["split"], sample["complexity_stratum"], sample["sample_id"]))
    return selected


def _review_tile(root: Path, sample: dict[str, Any]) -> np.ndarray:
    image_path = _safe_asset(root, sample["image"])
    mask_path = _safe_asset(root, sample["mask"])
    image = cv2.imread(str(image_path), cv2.IMREAD_COLOR)
    if image is None:
        raise DatasetContractError("review sample image could not be decoded")
    with Image.open(mask_path) as source_mask:
        mask = np.asarray(source_mask).copy()
    class_id = sample["review_class_id"]
    color_hsv = np.uint8([[[class_id * 37 % 180, 220, 255]]])
    color = tuple(int(value) for value in cv2.cvtColor(color_hsv, cv2.COLOR_HSV2BGR)[0, 0])
    class_mask = mask == class_id
    overlay = image.copy()
    overlay[class_mask] = (0.45 * overlay[class_mask] + 0.55 * np.asarray(color)).astype(np.uint8)
    for annotation in sample["annotations"]:
        if annotation["source_class_id"] != class_id:
            continue
        x0, y0, x1, y1 = annotation["bbox_xyxy"]
        cv2.rectangle(overlay, (int(x0), int(y0)), (int(x1) - 1, int(y1) - 1), (0, 0, 255), 2)
    height, width = overlay.shape[:2]
    scale = min(460 / width, 275 / height)
    resized = cv2.resize(overlay, (max(1, int(width * scale)), max(1, int(height * scale))), interpolation=cv2.INTER_AREA)
    tile = np.full((325, 480, 3), 26, dtype=np.uint8)
    y_offset = 42 + (275 - resized.shape[0]) // 2
    x_offset = (480 - resized.shape[1]) // 2
    tile[y_offset:y_offset + resized.shape[0], x_offset:x_offset + resized.shape[1]] = resized
    area_percent = 100 * sample["classes"][class_id]["image_fraction"]
    title = f"{sample['review_class_name']} | {sample['split']} | {sample['sample_id']}"
    detail = f"mask area {area_percent:.2f}% | components {sample['classes'][class_id]['component_count']} | stratum {sample['complexity_stratum']}"
    cv2.putText(tile, title[:65], (8, 17), cv2.FONT_HERSHEY_SIMPLEX, 0.42, (255, 255, 255), 1, cv2.LINE_AA)
    cv2.putText(tile, detail[:75], (8, 35), cv2.FONT_HERSHEY_SIMPLEX, 0.38, (200, 200, 200), 1, cv2.LINE_AA)
    return tile


def audit_foodseg_candidate_export(
    dataset_dir: Path,
    output_dir: Path,
    *,
    max_classes: int = 12,
    owner_rights_confirmed: bool = False,
) -> FoodSegQASummary:
    """Verify local candidate payloads and create a stratified human-review packet.

    This QA intentionally does not mark labels complete or write YOLO labels.
    """
    if isinstance(max_classes, bool) or not isinstance(max_classes, int) or not 1 <= max_classes <= 20:
        raise DatasetContractError("max_classes must be an integer in [1, 20]")
    _no_reparse_points(dataset_dir)
    try:
        root = dataset_dir.resolve(strict=True)
    except OSError as exc:
        raise DatasetContractError("FoodSeg103 candidate export does not exist") from exc
    if not root.is_dir():
        raise DatasetContractError("FoodSeg103 candidate export must be a directory")
    manifest = root / "candidate-manifest.jsonl"
    taxonomy_path = root / "taxonomy-candidate.json"
    if not manifest.is_file() or not taxonomy_path.is_file():
        raise DatasetContractError("candidate manifest or taxonomy is missing")
    _no_reparse_points(manifest)
    _no_reparse_points(taxonomy_path)
    try:
        taxonomy = json.loads(taxonomy_path.read_text(encoding="utf-8"))
        raw_classes = taxonomy["canonical_classes"]
        raw_mappings = taxonomy["source_mappings"]
        if not isinstance(raw_classes, list) or not isinstance(raw_mappings, list) or any(not isinstance(mapping, dict) for mapping in raw_mappings):
            raise ValueError("invalid taxonomy mappings")
        canonical_names: dict[str, str] = {}
        for item in raw_classes:
            if not isinstance(item, dict) or not isinstance(item.get("food_id"), str):
                raise ValueError("invalid taxonomy class")
            canonical_names[item["food_id"]] = str(item.get("display_name") or item["food_id"])
        class_names = {
            int(mapping["source_class_id"]): canonical_names[str(mapping["canonical_food_id"])]
            for mapping in raw_mappings
            if mapping.get("source") == "foodseg103" and str(mapping.get("canonical_food_id")) in canonical_names
        }
    except (OSError, KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
        raise DatasetContractError("candidate taxonomy is invalid") from exc

    parent = output_dir.parent
    _no_reparse_points(parent)
    try:
        output_parent = parent.resolve(strict=True)
    except OSError as exc:
        raise DatasetContractError("review output parent must already exist") from exc
    target = output_parent / output_dir.name
    if target.exists() or target.is_symlink():
        raise DatasetContractError("review output directory already exists")
    try:
        target.relative_to(root)
    except ValueError:
        pass
    else:
        raise DatasetContractError("review packet cannot be written inside the candidate dataset")

    split_counts: Counter[str] = Counter()
    class_images: Counter[int] = Counter()
    class_components: Counter[int] = Counter()
    class_small_components: Counter[int] = Counter()
    class_area_values: dict[int, list[float]] = defaultdict(list)
    samples: list[dict[str, Any]] = []
    image_bytes_verified = 0
    mask_bytes_verified = 0
    manifest_digest = hashlib.sha256()
    exact_annotation_mismatches = 0
    class_id_mismatches = 0
    nonpartial_rows = 0
    seen_sample_ids: set[tuple[str, str]] = set()

    with manifest.open("rb") as stream:
        for line_number, raw_line in enumerate(stream, start=1):
            manifest_digest.update(raw_line)
            if not raw_line.strip():
                continue
            try:
                row = json.loads(raw_line)
            except json.JSONDecodeError as exc:
                raise DatasetContractError(f"candidate manifest line {line_number} is invalid JSON") from exc
            if not isinstance(row, dict):
                raise DatasetContractError(f"candidate manifest line {line_number} is not an object")
            split = row.get("split")
            if split not in _SPLITS:
                raise DatasetContractError(f"candidate manifest line {line_number} uses an unsupported split")
            sample_id = row.get("sample_id")
            source = row.get("source")
            if not isinstance(sample_id, str) or not sample_id or not isinstance(source, str) or not source:
                raise DatasetContractError(f"candidate manifest line {line_number} lacks a source or sample ID")
            sample_key = (source, sample_id)
            if sample_key in seen_sample_ids:
                raise DatasetContractError(f"candidate manifest contains a duplicate source sample ID at line {line_number}")
            seen_sample_ids.add(sample_key)
            split_counts[split] += 1
            annotations = row.get("annotations")
            invalid_annotation_state = not isinstance(annotations, list) or any(
                not isinstance(annotation, dict)
                or annotation.get("provenance") != "semantic_component_candidate"
                or annotation.get("reviewed") is not False
                for annotation in annotations
            )
            if row.get("annotation_completeness") != "partial" or row.get("annotations_reviewed") is not False or invalid_annotation_state:
                nonpartial_rows += 1
            image_path = _safe_asset(root, row.get("image"))
            mask_path = _safe_asset(root, row.get("mask"))
            image_size = image_path.stat().st_size
            mask_size = mask_path.stat().st_size
            if _sha256(image_path) != row.get("image_sha256") or _sha256(mask_path) != row.get("mask_sha256"):
                raise DatasetContractError(f"candidate payload hash mismatch at manifest line {line_number}")
            image_bytes_verified += image_size
            mask_bytes_verified += mask_size
            try:
                with Image.open(image_path) as image_header:
                    image_header.verify()
                with Image.open(image_path) as image_header:
                    image_dimensions = list(image_header.size)
                with Image.open(mask_path) as mask_image:
                    if mask_image.format != "PNG" or mask_image.mode != "L":
                        raise DatasetContractError(f"candidate mask at line {line_number} is not grayscale PNG")
                    mask_image.load()
                    mask = np.asarray(mask_image).copy()
            except (OSError, UnidentifiedImageError, Image.DecompressionBombError) as exc:
                raise DatasetContractError(f"candidate image or mask is corrupt at manifest line {line_number}") from exc
            dimensions = row.get("dimensions")
            if dimensions != image_dimensions or mask.shape != (image_dimensions[1], image_dimensions[0]):
                raise DatasetContractError(f"candidate image/mask dimensions disagree at manifest line {line_number}")
            analysis = analyze_foodseg_mask(mask)
            declared_ids = row.get("class_ids")
            if (
                not isinstance(declared_ids, list)
                or any(isinstance(class_id, bool) or not isinstance(class_id, int) for class_id in declared_ids)
                or declared_ids != analysis["class_ids"]
            ):
                class_id_mismatches += 1
            expected_boxes: Counter[tuple[int, int, int, int, int]] = Counter()
            for class_id, class_data in analysis["classes"].items():
                for box in class_data["components"]:
                    expected_boxes[(class_id, box["x_min"], box["y_min"], box["x_max"], box["y_max"])] += 1
            raw_annotations = row.get("annotations")
            actual_boxes: Counter[tuple[int, int, int, int, int]] = Counter()
            if isinstance(raw_annotations, list):
                for annotation in raw_annotations:
                    if not isinstance(annotation, dict) or not isinstance(annotation.get("bbox_xyxy"), list) or len(annotation["bbox_xyxy"]) != 4:
                        continue
                    coordinates = annotation["bbox_xyxy"]
                    source_class_id = annotation.get("source_class_id")
                    if (
                        isinstance(source_class_id, bool)
                        or not isinstance(source_class_id, int)
                        or any(isinstance(value, bool) or not isinstance(value, int) for value in coordinates)
                    ):
                        continue
                    try:
                        x0, y0, x1, y1 = coordinates
                        actual_boxes[(source_class_id, x0, y0, x1, y1)] += 1
                    except (TypeError, ValueError):
                        continue
            if actual_boxes != expected_boxes:
                exact_annotation_mismatches += 1
            for class_id, class_data in analysis["classes"].items():
                class_images[class_id] += 1
                class_components[class_id] += class_data["component_count"]
                class_small_components[class_id] += class_data["component_area_below_5_percent_count"]
                class_area_values[class_id].append(class_data["image_fraction"])
            samples.append(
                {
                    "sample_id": row.get("sample_id", f"line-{line_number}"),
                    "split": split,
                    "image": row["image"],
                    "mask": row["mask"],
                    "annotations": raw_annotations if isinstance(raw_annotations, list) else [],
                    "classes": analysis["classes"],
                    "background_fraction": analysis["background_fraction"],
                    "annotation_completeness": row.get("annotation_completeness"),
                    "annotations_reviewed": row.get("annotations_reviewed"),
                }
            )

    if not samples:
        raise DatasetContractError("candidate manifest contains no samples")
    selected = _select_review_rows(samples, class_images, class_names, max_classes=max_classes)
    if not selected:
        raise DatasetContractError("no stratified FoodSeg103 review samples could be selected")

    target.mkdir()
    review_rows: list[dict[str, Any]] = []
    sheet_width, sheet_height, columns, rows_per_sheet = 1440, 1300, 3, 4
    tiles_per_sheet = columns * rows_per_sheet
    for sheet_index in range(math.ceil(len(selected) / tiles_per_sheet)):
        sheet = np.full((sheet_height, sheet_width, 3), 14, dtype=np.uint8)
        start = sheet_index * tiles_per_sheet
        page = selected[start:start + tiles_per_sheet]
        for local_index, sample in enumerate(page):
            tile = _review_tile(root, sample)
            x = (local_index % columns) * 480
            y = (local_index // columns) * 325
            sheet[y:y + 325, x:x + 480] = tile
            review_rows.append(
                {
                    "sample_id": sample["sample_id"],
                    "split": sample["split"],
                    "review_class_id": sample["review_class_id"],
                    "review_class_name": sample["review_class_name"],
                    "mask_area_fraction": sample["classes"][sample["review_class_id"]]["image_fraction"],
                    "connected_component_count": sample["classes"][sample["review_class_id"]]["component_count"],
                    "complexity_stratum": sample["complexity_stratum"],
                    "selection_reason": sample["selection_reason"],
                    "candidate_only": True,
                    "reviewed": False,
                    "review_decision": None,
                }
            )
        if not cv2.imwrite(str(target / f"contact-sheet-{sheet_index + 1:02d}.jpg"), sheet, [cv2.IMWRITE_JPEG_QUALITY, 92]):
            raise DatasetContractError("could not write FoodSeg103 contact sheet")

    per_class = {}
    for class_id, values in sorted(class_area_values.items()):
        ordered = sorted(values)
        per_class[str(class_id)] = {
            "candidate_name": class_names.get(class_id, f"class_{class_id}"),
            "images": class_images[class_id],
            "connected_components": class_components[class_id],
            "components_below_5_percent_image_area": class_small_components[class_id],
            "annotated_area_fraction_quantiles": {
                "minimum": ordered[0],
                "median": ordered[len(ordered) // 2],
                "maximum": ordered[-1],
            },
        }
    summary = {
        "status": "LOCAL_MASK_QA_COMPLETE_MANUAL_REVIEW_REQUIRED_NOT_TRAINING_READY",
        "source": "FoodSeg103 local candidate export",
        "owner_rights_confirmation": "confirmed for this project on 2026-12-10" if owner_rights_confirmed else "not supplied to this QA run",
        "recipe1m_registration_or_access_evidence": "not independently verified during this local audit",
        "redistribution_rights": "not established; source images remain local",
        "samples": len(samples),
        "split_counts": dict(sorted(split_counts.items())),
        "verified_image_bytes": image_bytes_verified,
        "verified_mask_bytes": mask_bytes_verified,
        "verified_image_and_mask_payload_hashes": True,
        "class_id_mismatch_samples": class_id_mismatches,
        "candidate_component_box_mismatch_samples": exact_annotation_mismatches,
        "unexpected_nonpartial_or_reviewed_rows": nonpartial_rows,
        "foreground_class_count": len(class_images),
        "review_class_policy": "top classes by image support, stratified by train/validation split and 8-connected component-count bins",
        "selected_review_samples": len(review_rows),
        "manual_review_required": True,
        "annotation_completeness": "partial for every source sample; connected semantic regions are not verified object instances",
        "unresolved_geometry": "touching or merged same-class instances cannot be separated reliably from semantic masks alone",
        "sub_5_percent_regions": "the source documentation says tiny regions below 5% of image area can be ignored; these masks cannot provide complete detection negatives for such content",
        "training_labels_written": False,
        "data_yaml_written": False,
        "class_summary": per_class,
        "review_packet": {
            "contact_sheets": math.ceil(len(review_rows) / tiles_per_sheet),
            "manifest": "review-manifest.jsonl",
            "decisions_initialized_unreviewed": True,
        },
        "manifest_sha256": manifest_digest.hexdigest(),
    }
    (target / "review-manifest.jsonl").write_text(
        "".join(json.dumps(row, sort_keys=True, separators=(",", ":")) + "\n" for row in review_rows),
        encoding="utf-8",
    )
    (target / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    return FoodSegQASummary(
        output_dir=target,
        samples=len(samples),
        verified_image_bytes=image_bytes_verified,
        verified_mask_bytes=mask_bytes_verified,
        class_count=len(class_images),
        selected_review_samples=len(review_rows),
        manifest_sha256=manifest_digest.hexdigest(),
    )
