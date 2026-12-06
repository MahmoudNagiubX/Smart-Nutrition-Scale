from __future__ import annotations

import argparse
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import shutil
import sys

import cv2
import numpy as np
from PIL import Image, UnidentifiedImageError

from training.augmentation.corruptions import CORRUPTION_OPERATIONS, corrupt_image
from training.config import ConfigurationError, _file_sha256, _no_reparse_points, _safe_manifest_asset, _validate_yolo_labels
from training.dataset_preparation.taxonomy import Taxonomy


MAX_BENCHMARK_PIXELS = 16_777_216
MAX_BENCHMARK_IMAGE_BYTES = 64 * 1024 * 1024


@dataclass(frozen=True, slots=True)
class CorruptionVariant:
    name: str
    operation: str
    severity: int


@dataclass(frozen=True, slots=True)
class BenchmarkResult:
    output_dir: Path
    sample_count: int
    variant_names: tuple[str, ...]
    estimated_bytes: int


def _safe_name(value: str) -> bool:
    return bool(re.fullmatch(r"[A-Za-z0-9._-]{1,64}", value))


def generate_corruption_benchmark(
    manifest_path: Path,
    taxonomy_path: Path,
    output_dir: Path,
    variants: list[CorruptionVariant] | tuple[CorruptionVariant, ...],
    *,
    split: str = "val",
    max_samples: int,
    seed: int,
    disk_budget_bytes: int,
) -> BenchmarkResult:
    """Generate bounded, matched image conditions while preserving labels and IDs."""
    if not manifest_path.is_absolute() or not taxonomy_path.is_absolute() or not output_dir.is_absolute():
        raise ConfigurationError("manifest, taxonomy, and output paths must be absolute")
    if split not in {"val", "test"}:
        raise ConfigurationError("corruption benchmark accepts only val or test splits")
    if isinstance(max_samples, bool) or not isinstance(max_samples, int) or not 1 <= max_samples <= 1000:
        raise ConfigurationError("max_samples must be an integer from 1 through 1000")
    if isinstance(seed, bool) or not isinstance(seed, int) or seed < 0:
        raise ConfigurationError("seed must be a nonnegative integer")
    if isinstance(disk_budget_bytes, bool) or not isinstance(disk_budget_bytes, int) or disk_budget_bytes <= 0:
        raise ConfigurationError("disk budget must be a positive byte count")
    if not variants or any(not isinstance(variant, CorruptionVariant) for variant in variants):
        raise ConfigurationError("variants must be CorruptionVariant entries")
    for variant in variants:
        if (
            not isinstance(variant.name, str)
            or not _safe_name(variant.name)
            or not isinstance(variant.operation, str)
            or variant.operation not in CORRUPTION_OPERATIONS
            or isinstance(variant.severity, bool)
            or not isinstance(variant.severity, int)
            or not 1 <= variant.severity <= 5
        ):
            raise ConfigurationError("corruption variant name, operation, or severity is invalid")
    if len({variant.name for variant in variants}) != len(variants):
        raise ConfigurationError("at least one uniquely named corruption variant is required")
    if output_dir.exists() or output_dir.is_symlink() or (hasattr(output_dir, "is_junction") and output_dir.is_junction()):
        raise ConfigurationError("benchmark output must be a new directory")
    _no_reparse_points(manifest_path)
    _no_reparse_points(taxonomy_path)
    _no_reparse_points(output_dir.parent)
    manifest = manifest_path.resolve(strict=True)
    taxonomy_file = taxonomy_path.resolve(strict=True)
    source_root = manifest.parent
    try:
        taxonomy = Taxonomy.from_dict(json.loads(taxonomy_file.read_text(encoding="utf-8")))
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        raise ConfigurationError("taxonomy file is missing or invalid") from exc
    if taxonomy.status != "ready":
        raise ConfigurationError("corruption benchmark requires a reviewed ready taxonomy")
    try:
        rows = [json.loads(line) for line in manifest.read_text(encoding="utf-8").splitlines() if line.strip()]
    except (OSError, json.JSONDecodeError) as exc:
        raise ConfigurationError("manifest is missing or invalid JSONL") from exc
    if not rows or any(not isinstance(row, dict) for row in rows):
        raise ConfigurationError("manifest has no samples or contains non-object rows")
    selected = sorted(
        (row for row in rows if row.get("split") == split),
        key=lambda row: (str(row.get("source", "")), str(row.get("sample_id", ""))),
    )[:max_samples]
    if not selected:
        raise ConfigurationError(f"manifest contains no {split} samples")
    if any(row.get("taxonomy_version") != taxonomy.version for row in selected):
        raise ConfigurationError("manifest taxonomy version does not match taxonomy file")
    output_parent = output_dir.parent.resolve(strict=True)
    target = output_parent / output_dir.name
    try:
        target.relative_to(source_root.resolve())
    except ValueError:
        pass
    else:
        raise ConfigurationError("benchmark output must be outside the source dataset")

    prepared: list[tuple[dict[str, object], Path, Path, int, int, str, str]] = []
    source_keys: set[tuple[str, str]] = set()
    estimated_bytes = 4096 * len(variants)
    for row in selected:
        source, sample_id = row.get("source"), row.get("sample_id")
        if not isinstance(source, str) or not isinstance(sample_id, str) or not source or not sample_id:
            raise ConfigurationError("manifest row requires source and sample ID")
        key = (source, sample_id)
        if key in source_keys:
            raise ConfigurationError("manifest has duplicate source/sample IDs")
        source_keys.add(key)
        image_path = _safe_manifest_asset(source_root, row.get("image"), "image")
        label_path = _safe_manifest_asset(source_root, row.get("label_file"), "label")
        provenance = row.get("annotation_provenance")
        if row.get("annotation_completeness") != "complete" or row.get("annotations_reviewed") is not True:
            raise ConfigurationError(f"annotations are not complete and reviewed for sample {sample_id}")
        if not isinstance(provenance, list) or any(value != "source_bbox" for value in provenance):
            raise ConfigurationError(f"unsupported annotation provenance for sample {sample_id}")
        if not isinstance(row.get("verified_negative"), bool):
            raise ConfigurationError(f"negative-annotation status is missing for sample {sample_id}")
        extension = image_path.suffix.lower()
        if extension not in {".jpg", ".jpeg", ".png", ".bmp", ".webp"}:
            raise ConfigurationError(f"unsupported image extension for sample {sample_id}")
        image_bytes = image_path.stat().st_size
        if image_bytes <= 0 or image_bytes > MAX_BENCHMARK_IMAGE_BYTES:
            raise ConfigurationError(f"image payload exceeds the per-image byte limit for sample {sample_id}")
        label_sha = row.get("annotation_sha256")
        if not isinstance(label_sha, str) or _file_sha256(label_path) != label_sha:
            raise ConfigurationError(f"annotation hash mismatch for sample {sample_id}")
        _validate_yolo_labels(label_path, len(taxonomy.canonical_classes), row.get("verified_negative"))
        image_sha = row.get("sha256")
        if not isinstance(image_sha, str) or _file_sha256(image_path) != image_sha:
            raise ConfigurationError(f"image hash mismatch for sample {sample_id}")
        try:
            with Image.open(image_path) as header:
                width, height = header.size
        except (OSError, UnidentifiedImageError) as exc:
            raise ConfigurationError(f"image header cannot be read for sample {sample_id}") from exc
        if width <= 0 or height <= 0 or width * height > MAX_BENCHMARK_PIXELS:
            raise ConfigurationError(f"image dimensions exceed the benchmark pixel limit for sample {sample_id}")
        encoded = np.frombuffer(image_path.read_bytes(), dtype=np.uint8)
        decoded = cv2.imdecode(encoded, cv2.IMREAD_COLOR)
        if decoded is None or decoded.ndim != 3 or decoded.shape[2] != 3 or decoded.shape[:2] != (height, width):
            raise ConfigurationError(f"image cannot be decoded for sample {sample_id}")
        estimated_bytes += height * width * 4 * len(variants) + label_path.stat().st_size * len(variants) + 512 * len(variants)
        prepared.append((row, image_path, label_path, width, height, image_sha, label_sha))
    if estimated_bytes > disk_budget_bytes:
        raise ConfigurationError(f"disk budget too small: need approximately {estimated_bytes} bytes")
    if shutil.disk_usage(output_parent).free < estimated_bytes:
        raise ConfigurationError(f"insufficient free disk space: need approximately {estimated_bytes} bytes")

    _no_reparse_points(output_parent)
    if target.exists() or target.is_symlink() or (hasattr(target, "is_junction") and target.is_junction()):
        raise ConfigurationError("benchmark output directory must remain new until generation")
    summaries: list[dict[str, object]] = []
    target.mkdir()
    for variant in variants:
        variant_root = target / variant.name
        (variant_root / "images" / split).mkdir(parents=True)
        (variant_root / "labels" / split).mkdir(parents=True)
        manifest_lines: list[str] = []
        for row, image_path, label_path, width, height, image_sha, label_sha in prepared:
            source, sample_id = str(row["source"]), str(row["sample_id"])
            seed_material = f"{seed}\0{source}\0{sample_id}\0{variant.name}".encode("utf-8")
            sample_seed = int.from_bytes(hashlib.sha256(seed_material).digest()[:4], "big")
            source_bytes = image_path.read_bytes()
            if hashlib.sha256(source_bytes).hexdigest() != image_sha:
                raise ConfigurationError(f"image hash changed during benchmark generation for sample {sample_id}")
            decoded = cv2.imdecode(np.frombuffer(source_bytes, dtype=np.uint8), cv2.IMREAD_COLOR)
            if decoded is None or decoded.shape[:2] != (height, width):
                raise ConfigurationError(f"image changed or cannot be decoded during generation for sample {sample_id}")
            corrupted = corrupt_image(decoded, variant.operation, severity=variant.severity, seed=sample_seed)
            extension = image_path.suffix.lower()
            ok, encoded = cv2.imencode(extension, corrupted.image)
            if not ok:
                raise ConfigurationError(f"failed to encode corrupted image for sample {sample_id}")
            stem = hashlib.sha256(f"{source}\0{sample_id}".encode("utf-8")).hexdigest()[:20]
            image_relative = Path("images") / split / f"{stem}{extension}"
            label_relative = Path("labels") / split / f"{stem}.txt"
            out_image = variant_root / image_relative
            out_label = variant_root / label_relative
            encoded_bytes = encoded.tobytes()
            label_bytes = label_path.read_bytes()
            if hashlib.sha256(label_bytes).hexdigest() != label_sha:
                raise ConfigurationError(f"annotation hash changed during benchmark generation for sample {sample_id}")
            out_image.write_bytes(encoded_bytes)
            out_label.write_bytes(label_bytes)
            manifest_lines.append(
                json.dumps(
                    {
                        "source": source,
                        "source_version": row.get("source_version"),
                        "sample_id": sample_id,
                        "source_relative_image_path": row.get("source_relative_image_path"),
                        "source_split": row.get("source_split", split),
                        "group_id": row.get("group_id"),
                        "annotation_completeness": row.get("annotation_completeness"),
                        "verified_negative": row.get("verified_negative", False),
                        "annotations_reviewed": row.get("annotations_reviewed", False),
                        "annotation_provenance": row.get("annotation_provenance", []),
                        "image": image_relative.as_posix(),
                        "split": split,
                        "sha256": hashlib.sha256(encoded_bytes).hexdigest(),
                        "taxonomy_version": taxonomy.version,
                        "label_file": label_relative.as_posix(),
                        "annotation_sha256": row["annotation_sha256"],
                        "corruption": {
                            "operation": variant.operation,
                            "severity": variant.severity,
                            "seed": sample_seed,
                            "config_sha256": corrupted.config_sha256,
                            "source_sha256": image_sha,
                        },
                    },
                    sort_keys=True,
                    separators=(",", ":"),
                )
            )
        variant_manifest = "\n".join(manifest_lines) + "\n"
        (variant_root / "manifest.jsonl").write_text(variant_manifest, encoding="utf-8")
        names = ", ".join(json.dumps(taxonomy.canonical_classes[key], ensure_ascii=False) for key in sorted(taxonomy.canonical_classes))
        yaml_text = f'path: {json.dumps(str(variant_root), ensure_ascii=False)}\n{split}: images/{split}\nnc: {len(taxonomy.canonical_classes)}\nnames: [{names}]\n'
        (variant_root / "data.yaml").write_text(yaml_text, encoding="utf-8")
        (variant_root / "taxonomy.json").write_text(json.dumps(taxonomy.to_dict(), ensure_ascii=False, sort_keys=True, indent=2) + "\n", encoding="utf-8")
        summaries.append(
            {
                "name": variant.name,
                "operation": variant.operation,
                "severity": variant.severity,
                "manifest_sha256": hashlib.sha256(variant_manifest.encode("utf-8")).hexdigest(),
                "sample_count": len(prepared),
            }
        )
    (target / "benchmark.json").write_text(
        json.dumps(
            {
                "algorithm_version": "opencv-numpy-corruptions-v1",
                "seed": seed,
                "source_manifest_sha256": _file_sha256(manifest),
                "taxonomy_version": taxonomy.version,
                "split": split,
                "max_samples": max_samples,
                "actual_sample_count": len(prepared),
                "variants": summaries,
                "disk_budget_bytes": disk_budget_bytes,
                "estimated_bytes": estimated_bytes,
            },
            sort_keys=True,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    return BenchmarkResult(target, len(prepared), tuple(variant.name for variant in variants), estimated_bytes)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate a bounded local matched corruption benchmark")
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--taxonomy", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--variant", action="append", required=True, help="name:operation:severity (repeatable)")
    parser.add_argument("--split", choices=("val", "test"), default="val")
    parser.add_argument("--max-samples", type=int, required=True)
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--disk-budget-bytes", type=int, required=True)
    args = parser.parse_args(argv)
    try:
        variants = []
        for raw in args.variant:
            parts = raw.split(":")
            if len(parts) != 3:
                raise ConfigurationError("each --variant must use name:operation:severity")
            variants.append(CorruptionVariant(parts[0], parts[1], int(parts[2])))
        result = generate_corruption_benchmark(
            args.manifest,
            args.taxonomy,
            args.output,
            variants,
            split=args.split,
            max_samples=args.max_samples,
            seed=args.seed,
            disk_budget_bytes=args.disk_budget_bytes,
        )
        print(json.dumps({"output": str(result.output_dir), "samples": result.sample_count, "variants": result.variant_names, "estimated_bytes": result.estimated_bytes}))
        return 0
    except (ConfigurationError, OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"corruption benchmark refused: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
