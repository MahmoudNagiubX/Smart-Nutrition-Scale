from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import os
import shutil
from pathlib import Path, PurePosixPath

from PIL import Image, UnidentifiedImageError

from .audit import audit_dataset
from .contracts import DatasetContractError, SampleRecord
from .taxonomy import Taxonomy


_IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}


@dataclass(frozen=True, slots=True)
class ExportResult:
    output_dir: Path
    sample_count: int
    copied_bytes: int
    linked_image_bytes: int
    manifest_sha256: str


def _safe_source_file(root: Path, relative_path: str) -> Path:
    relative = PurePosixPath(relative_path.replace("\\", "/"))
    if relative.is_absolute() or any(part in {"", ".", ".."} or ":" in part for part in relative.parts):
        raise DatasetContractError("unsafe relative image path")
    current = root
    for part in relative.parts:
        current = current / part
        if current.is_symlink() or (hasattr(current, "is_junction") and current.is_junction()):
            raise DatasetContractError("symlinked source images cannot be exported")
    path = current.resolve(strict=True)
    try:
        path.relative_to(root)
    except ValueError as exc:
        raise DatasetContractError("source image escaped its root") from exc
    if not path.is_file() or path.suffix.lower() not in _IMAGE_SUFFIXES:
        raise DatasetContractError("source image is missing or unsupported")
    return path


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def estimate_yolo_export_bytes(
    records: list[SampleRecord] | tuple[SampleRecord, ...],
    taxonomy: Taxonomy,
    image_root: Path,
    *,
    hardlink_images: bool = False,
) -> int:
    """Conservative disk estimate for a new copied-image or hardlink export."""
    if not records or not taxonomy.canonical_classes:
        raise DatasetContractError("records and a nonempty taxonomy are required")
    audit = audit_dataset(records, taxonomy)
    if len(audit.accepted) != len(records):
        raise DatasetContractError("estimate requires records that pass dataset audit")
    if image_root.is_symlink() or (hasattr(image_root, "is_junction") and image_root.is_junction()):
        raise DatasetContractError("raw image root cannot be a symlink or junction")
    root = image_root.resolve(strict=True)
    class_ids = taxonomy.class_ids
    estimate = 4096 + len(json.dumps(taxonomy.to_dict(), ensure_ascii=False).encode("utf-8"))
    for record in records:
        if record.split not in {"train", "val", "test"}:
            raise DatasetContractError(f"unsupported split: {record.split}")
        source = _safe_source_file(root, record.relative_image_path)
        if _sha256(source) != record.sha256:
            raise DatasetContractError(f"sample {record.sample_id} image hash changed after audit")
        label_chars = 0
        for annotation in record.annotations:
            if annotation.canonical_food_id not in class_ids or not annotation.reviewed or annotation.provenance != "source_bbox":
                raise DatasetContractError(f"sample {record.sample_id} contains unsafe detector labels")
            class_id = class_ids[annotation.canonical_food_id]
            cx, cy, width, height = annotation.bbox.to_yolo(record.width, record.height)
            label_chars += len(f"{class_id} {cx:.12f} {cy:.12f} {width:.12f} {height:.12f}\n")
        estimate += (0 if hardlink_images else source.stat().st_size) + label_chars + 4096
    return estimate


def export_yolo(
    records: list[SampleRecord] | tuple[SampleRecord, ...],
    taxonomy: Taxonomy,
    image_root: Path,
    output_dir: Path,
    *,
    disk_budget_bytes: int,
    copy_images: bool,
    hardlink_images: bool = False,
) -> ExportResult:
    """Write a deterministic, new YOLO export; never writes into the raw image root."""
    if copy_images == hardlink_images:
        raise DatasetContractError("select exactly one image materialization mode: copy or hardlink")
    if disk_budget_bytes <= 0:
        raise DatasetContractError("a positive disk budget is required")
    if not records:
        raise DatasetContractError("no audited records were supplied")
    if not taxonomy.canonical_classes:
        raise DatasetContractError("taxonomy has no canonical classes")
    if image_root.is_symlink() or (hasattr(image_root, "is_junction") and image_root.is_junction()):
        raise DatasetContractError("raw image root cannot be a symlink or junction")
    root = image_root.resolve(strict=True)
    parent = output_dir.parent.resolve(strict=True)
    if hardlink_images and os.stat(root).st_dev != os.stat(parent).st_dev:
        raise DatasetContractError("hardlink export requires raw images and output on the same filesystem")
    target = parent / output_dir.name
    if target.exists():
        raise DatasetContractError("output directory already exists")
    try:
        target.relative_to(root)
    except ValueError:
        pass
    else:
        raise DatasetContractError("output must be outside the raw image root")

    audit = audit_dataset(records, taxonomy)
    if len(audit.accepted) != len(records):
        raise DatasetContractError("export requires records that pass taxonomy, completeness, and split audit")
    class_ids = taxonomy.class_ids
    prepared: list[tuple[SampleRecord, Path, str, str, str]] = []
    seen_names: set[str] = set()
    for record in sorted(records, key=lambda item: (item.source, item.sample_id)):
        if record.annotation_completeness != "complete" or (not record.annotations and not record.verified_negative):
            raise DatasetContractError(f"sample {record.sample_id} is not complete detector supervision")
        source_path = _safe_source_file(root, record.relative_image_path)
        if _sha256(source_path) != record.sha256:
            raise DatasetContractError(f"sample {record.sample_id} image hash changed after audit")
        try:
            with Image.open(source_path) as image:
                image.verify()
            with Image.open(source_path) as image:
                if image.size != (record.width, record.height):
                    raise DatasetContractError(f"sample {record.sample_id} image dimensions changed")
        except (OSError, UnidentifiedImageError) as exc:
            raise DatasetContractError(f"sample {record.sample_id} image no longer decodes") from exc
        stem = hashlib.sha256(f"{record.source}\0{record.sample_id}".encode("utf-8")).hexdigest()[:20]
        if stem in seen_names:
            raise DatasetContractError("sample IDs collide in deterministic output names")
        seen_names.add(stem)
        if record.split not in {"train", "val", "test"}:
            raise DatasetContractError(f"unsupported split: {record.split}")
        if any(annotation.canonical_food_id not in class_ids or not annotation.reviewed or annotation.provenance != "source_bbox" for annotation in record.annotations):
            raise DatasetContractError(f"sample {record.sample_id} contains unsafe detector labels")
        label_lines = []
        for annotation in record.annotations:
            class_id = class_ids[annotation.canonical_food_id]
            cx, cy, width, height = annotation.bbox.to_yolo(record.width, record.height)
            label_lines.append(f"{class_id} {cx:.12f} {cy:.12f} {width:.12f} {height:.12f}")
        label_text = "\n".join(label_lines) + ("\n" if label_lines else "")
        prepared.append((record, source_path, stem, source_path.suffix.lower(), label_text))

    manifest_lines = []
    for record, _source, stem, suffix, _labels in prepared:
        manifest_lines.append(
            json.dumps(
                {
                    "source": record.source,
                    "source_version": record.source_version,
                    "sample_id": record.sample_id,
                    "source_relative_image_path": record.relative_image_path,
                    "source_split": record.source_split or record.split,
                    "group_id": record.group_id,
                    "annotation_completeness": record.annotation_completeness,
                    "verified_negative": record.verified_negative,
                    "annotations_reviewed": all(annotation.reviewed for annotation in record.annotations),
                    "annotation_provenance": sorted({annotation.provenance for annotation in record.annotations}),
                    "image": (Path("images") / record.split / f"{stem}{suffix}").as_posix(),
                    "image_materialization": "hardlink" if hardlink_images else "copy",
                    "split": record.split,
                    "sha256": record.sha256,
                    "taxonomy_version": taxonomy.version,
                    "label_file": (Path("labels") / record.split / f"{stem}.txt").as_posix(),
                    "annotation_sha256": hashlib.sha256(_labels.encode("utf-8")).hexdigest(),
                },
                sort_keys=True,
                separators=(",", ":"),
            )
        )
    manifest_text = "\n".join(manifest_lines) + "\n"
    yolo_names = ", ".join(json.dumps(taxonomy.canonical_classes[name], ensure_ascii=False) for name, _ in sorted(class_ids.items(), key=lambda item: item[1]))
    yaml_lines = [f"path: {json.dumps(str(target), ensure_ascii=False)}"]
    for split in ("train", "val", "test"):
        if any(record.split == split for record, *_ in prepared):
            yaml_lines.append(f"{split}: images/{split}")
    yaml_lines.extend([f"nc: {len(class_ids)}", f"names: [{yolo_names}]"])
    yaml_text = "\n".join(yaml_lines) + "\n"
    taxonomy_text = json.dumps(taxonomy.to_dict(), ensure_ascii=False, sort_keys=True, indent=2) + "\n"
    estimated_bytes = 4096 + len(manifest_text.encode("utf-8")) + len(yaml_text.encode("utf-8")) + len(taxonomy_text.encode("utf-8"))
    estimated_bytes += sum(
        (0 if hardlink_images else source.stat().st_size) + len(labels.encode("utf-8")) + 4096
        for _, source, _, _, labels in prepared
    )
    if estimated_bytes > disk_budget_bytes:
        raise DatasetContractError(f"disk budget too small: need approximately {estimated_bytes} bytes")
    if shutil.disk_usage(parent).free < estimated_bytes:
        raise DatasetContractError(f"insufficient free disk space: need approximately {estimated_bytes} bytes")

    for split in sorted({record.split for record, *_ in prepared}):
        (target / "images" / split).mkdir(parents=True, exist_ok=True)
        (target / "labels" / split).mkdir(parents=True, exist_ok=True)
    copied_bytes = 0
    linked_image_bytes = 0
    for record, source_path, stem, suffix, label_text in prepared:
        image_target = target / "images" / record.split / f"{stem}{suffix}"
        if hardlink_images:
            os.link(source_path, image_target)
            linked_image_bytes += source_path.stat().st_size
        else:
            shutil.copyfile(source_path, image_target)
            copied_bytes += source_path.stat().st_size
        (target / "labels" / record.split / f"{stem}.txt").write_text(label_text, encoding="utf-8", newline="\n")
    (target / "manifest.jsonl").write_text(manifest_text, encoding="utf-8")
    (target / "data.yaml").write_text(yaml_text, encoding="utf-8")
    (target / "taxonomy.json").write_text(taxonomy_text, encoding="utf-8")
    return ExportResult(
        output_dir=target,
        sample_count=len(prepared),
        copied_bytes=copied_bytes,
        linked_image_bytes=linked_image_bytes,
        manifest_sha256=hashlib.sha256(manifest_text.encode("utf-8")).hexdigest(),
    )
