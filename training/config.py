from __future__ import annotations

from dataclasses import asdict, dataclass, fields
import hashlib
import importlib.metadata
import json
import math
import os
from pathlib import Path, PurePosixPath
import re
import shutil
from typing import Any

from training.dataset_preparation.contracts import DatasetContractError
from training.dataset_preparation.taxonomy import Taxonomy


class ConfigurationError(ValueError):
    """Training or evaluation configuration cannot be validated locally."""


def _file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _no_reparse_points(path: Path) -> None:
    absolute = path.absolute()
    current = Path(absolute.anchor)
    for part in absolute.parts[1:]:
        current = current / part
        if current.is_symlink() or (hasattr(current, "is_junction") and current.is_junction()):
            raise ConfigurationError(f"symlink or junction is not allowed: {current}")


def _local_file(value: Path, label: str, suffix: str | None = None) -> Path:
    path = Path(value)
    if not path.is_absolute():
        raise ConfigurationError(f"{label} must be an absolute local path")
    try:
        _no_reparse_points(path)
        resolved = path.resolve(strict=True)
    except OSError as exc:
        raise ConfigurationError(f"{label} does not exist locally: {path}") from exc
    if not resolved.is_file() or (suffix is not None and resolved.suffix.lower() != suffix):
        raise ConfigurationError(f"{label} must be an existing {suffix or 'regular'} file")
    return resolved


def _output_path(value: Path, dataset_root: Path, *, allow_existing: bool = False) -> tuple[Path, int]:
    path = Path(value)
    if not path.is_absolute():
        raise ConfigurationError("output_dir must be an absolute local path")
    if path.is_symlink() or (hasattr(path, "is_junction") and path.is_junction()):
        raise ConfigurationError("output_dir cannot be a symlink or junction")
    if path.exists():
        if not allow_existing:
            raise ConfigurationError("output_dir must be a new path that does not already exist")
        _no_reparse_points(path)
        try:
            target = path.resolve(strict=True)
        except OSError as exc:
            raise ConfigurationError("existing output_dir cannot be resolved") from exc
        if not target.is_dir():
            raise ConfigurationError("existing output_dir must be a directory for resume")
        parent = target.parent
    else:
        try:
            _no_reparse_points(path.parent)
            parent = path.parent.resolve(strict=True)
        except OSError as exc:
            raise ConfigurationError("output_dir parent must already exist") from exc
        target = parent / path.name
    try:
        target.relative_to(dataset_root)
    except ValueError:
        pass
    else:
        raise ConfigurationError("output_dir must be outside the dataset directory")
    return target, shutil.disk_usage(parent).free


def _safe_manifest_asset(root: Path, relative_value: object, label: str) -> Path:
    if not isinstance(relative_value, str) or not relative_value:
        raise ConfigurationError(f"manifest {label} path is missing")
    relative = PurePosixPath(relative_value.replace("\\", "/"))
    if relative.is_absolute() or any(part in {"", ".", ".."} or ":" in part for part in relative.parts):
        raise ConfigurationError(f"manifest {label} path must be a safe relative path")
    current = root
    for part in relative.parts:
        current = current / part
        if current.is_symlink() or (hasattr(current, "is_junction") and current.is_junction()):
            raise ConfigurationError(f"manifest {label} cannot follow symlinks or junctions")
    try:
        result = current.resolve(strict=True)
        result.relative_to(root)
    except (OSError, ValueError) as exc:
        raise ConfigurationError(f"manifest {label} file is missing or escapes its root") from exc
    if not result.is_file() or result.stat().st_size <= 0 and label == "image":
        raise ConfigurationError(f"manifest {label} is not a nonempty local file")
    return result


def _validate_yolo_labels(path: Path, class_count: int, verified_negative: object) -> None:
    text = path.read_text(encoding="utf-8")
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if not lines:
        if verified_negative is not True:
            raise ConfigurationError(f"empty label file is not explicitly marked as a verified negative: {path.name}")
        return
    if verified_negative is True:
        raise ConfigurationError(f"sample marked as a verified negative has nonempty labels: {path.name}")
    for line in lines:
        values = line.split()
        if len(values) != 5:
            raise ConfigurationError(f"malformed YOLO label row in {path.name}")
        try:
            class_id = int(values[0])
            box = [float(value) for value in values[1:]]
        except ValueError as exc:
            raise ConfigurationError(f"non-numeric YOLO label row in {path.name}") from exc
        if not 0 <= class_id < class_count or not all(math.isfinite(value) for value in box):
            raise ConfigurationError(f"class ID or coordinates are invalid in {path.name}")
        center_x, center_y, width, height = box
        if not (0 <= center_x <= 1 and 0 <= center_y <= 1 and 0 < width <= 1 and 0 < height <= 1):
            raise ConfigurationError(f"normalized box is out of range in {path.name}")
        if center_x - width / 2 < 0 or center_x + width / 2 > 1 or center_y - height / 2 < 0 or center_y + height / 2 > 1:
            raise ConfigurationError(f"normalized box extends outside its image in {path.name}")


def _validate_data_yaml(path: Path, expected_root: Path, taxonomy: Taxonomy, required_splits: set[str]) -> set[str]:
    values: dict[str, str] = {}
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        key, separator, raw_value = stripped.partition(":")
        if not separator or not key or key in values:
            raise ConfigurationError(f"data YAML has malformed or duplicate key at line {line_number}")
        if key not in {"path", "train", "val", "test", "nc", "names"}:
            raise ConfigurationError(f"unsupported data YAML key: {key}")
        values[key] = raw_value.strip()
    declared_splits = {split for split in ("train", "val", "test") if split in values}
    if "path" not in values or not required_splits.issubset(declared_splits):
        raise ConfigurationError("data YAML lacks its local root or required split keys")
    try:
        root_value = json.loads(values["path"])
    except json.JSONDecodeError as exc:
        raise ConfigurationError("data YAML path must be a JSON-quoted absolute local directory") from exc
    if not isinstance(root_value, str) or not Path(root_value).is_absolute():
        raise ConfigurationError("data YAML root must be an absolute local directory")
    try:
        root = Path(root_value).resolve(strict=True)
        expected = expected_root.resolve(strict=True)
    except OSError as exc:
        raise ConfigurationError("data YAML root does not exist locally") from exc
    if root != expected or not root.is_dir():
        raise ConfigurationError("data YAML root does not match the pinned manifest directory")
    for split in declared_splits:
        relative = PurePosixPath(values[split])
        if relative.is_absolute() or relative.as_posix() != f"images/{split}" or any(part in {"", ".", ".."} for part in relative.parts):
            raise ConfigurationError(f"data YAML {split} path must be the local images/{split} directory")
        split_directory = root / "images" / split
        _no_reparse_points(split_directory)
        if not split_directory.is_dir():
            raise ConfigurationError(f"data YAML {split} image directory is missing")
    try:
        class_count = int(values["nc"])
        names = json.loads(values["names"])
    except (KeyError, ValueError, json.JSONDecodeError) as exc:
        raise ConfigurationError("data YAML class count or names are malformed") from exc
    expected_names = [taxonomy.canonical_classes[key] for key in sorted(taxonomy.canonical_classes)]
    if class_count != len(expected_names) or names != expected_names:
        raise ConfigurationError("data YAML class names/order do not match the versioned taxonomy")
    return declared_splits


def _validate_manifest_directories(root: Path, rows: list[dict[str, Any]], splits: set[str]) -> None:
    image_suffixes = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}
    for split in sorted(splits):
        expected_images = {str(row["image"]).replace("\\", "/") for row in rows if row["split"] == split}
        expected_labels = {str(row["label_file"]).replace("\\", "/") for row in rows if row["split"] == split}
        for category, suffixes, expected in (
            ("images", image_suffixes, expected_images),
            ("labels", {".txt"}, expected_labels),
        ):
            base = root / category / split
            _no_reparse_points(base)
            if not base.is_dir():
                raise ConfigurationError(f"missing local {category}/{split} directory")
            actual: set[str] = set()
            for current, directories, filenames in os.walk(base, topdown=True, followlinks=False):
                current_path = Path(current)
                safe_directories = []
                for name in directories:
                    child = current_path / name
                    if child.is_symlink() or (hasattr(child, "is_junction") and child.is_junction()):
                        raise ConfigurationError(f"{category}/{split} contains a symlink or junction")
                    safe_directories.append(name)
                directories[:] = safe_directories
                for name in filenames:
                    file_path = current_path / name
                    if file_path.is_symlink() or (hasattr(file_path, "is_junction") and file_path.is_junction()):
                        raise ConfigurationError(f"{category}/{split} contains a symlinked file")
                    if file_path.suffix.lower() in suffixes:
                        actual.add(file_path.relative_to(root).as_posix())
            if actual != expected:
                missing = sorted(expected - actual)[:3]
                unmanifested = sorted(actual - expected)[:3]
                raise ConfigurationError(
                    f"{category}/{split} files do not match manifest (missing={missing}, unmanifested={unmanifested})"
                )


def _read_manifest(
    path: Path,
    expected_sha256: str,
    taxonomy: Taxonomy,
    *,
    verify_image_hashes: bool = False,
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    if not re.fullmatch(r"[0-9a-f]{64}", expected_sha256):
        raise ConfigurationError("manifest SHA-256 must be 64 lowercase hexadecimal characters")
    if _file_sha256(path) != expected_sha256:
        raise ConfigurationError("manifest SHA-256 does not match the configured identity")
    rows: list[dict[str, Any]] = []
    sample_keys: set[tuple[str, str]] = set()
    splits: dict[str, int] = {}
    for line_number, raw_line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not raw_line.strip():
            continue
        try:
            row = json.loads(raw_line)
        except json.JSONDecodeError as exc:
            raise ConfigurationError(f"manifest line {line_number} is not valid JSON") from exc
        if not isinstance(row, dict):
            raise ConfigurationError(f"manifest line {line_number} must be an object")
        source, sample_id, split = row.get("source"), row.get("sample_id"), row.get("split")
        if not all(isinstance(value, str) and value for value in (source, sample_id, split)):
            raise ConfigurationError(f"manifest line {line_number} lacks source, sample ID, or split")
        if split not in {"train", "val", "test"}:
            raise ConfigurationError(f"manifest line {line_number} uses an unsupported split name")
        key = (source, sample_id)
        if key in sample_keys:
            raise ConfigurationError(f"manifest contains duplicate source sample ID at line {line_number}")
        sample_keys.add(key)
        if row.get("taxonomy_version") != taxonomy.version:
            raise ConfigurationError(f"manifest line {line_number} taxonomy version mismatch")
        if row.get("annotation_completeness") != "complete" or row.get("annotations_reviewed") is not True:
            raise ConfigurationError(f"manifest line {line_number} annotations are not complete and reviewed")
        provenance = row.get("annotation_provenance")
        if not isinstance(provenance, list) or any(value != "source_bbox" for value in provenance):
            raise ConfigurationError(f"manifest line {line_number} contains unsupported annotation provenance")
        if not isinstance(row.get("verified_negative"), bool):
            raise ConfigurationError(f"manifest line {line_number} negative-annotation status must be boolean")
        image_hash = row.get("sha256")
        label_hash = row.get("annotation_sha256")
        if not isinstance(image_hash, str) or not re.fullmatch(r"[0-9a-f]{64}", image_hash):
            raise ConfigurationError(f"manifest line {line_number} image SHA-256 is invalid")
        if not isinstance(label_hash, str) or not re.fullmatch(r"[0-9a-f]{64}", label_hash):
            raise ConfigurationError(f"manifest line {line_number} annotation SHA-256 is invalid")
        image_file = _safe_manifest_asset(path.parent, row.get("image"), "image")
        label_file = _safe_manifest_asset(path.parent, row.get("label_file"), "label")
        image_relative = PurePosixPath(str(row["image"]).replace("\\", "/"))
        label_relative = PurePosixPath(str(row["label_file"]).replace("\\", "/"))
        if image_relative.parts[:2] != ("images", split) or label_relative.parts[:2] != ("labels", split):
            raise ConfigurationError(f"manifest line {line_number} split directories do not match its split value")
        if verify_image_hashes and _file_sha256(image_file) != image_hash:
            raise ConfigurationError(f"manifest line {line_number} image SHA-256 mismatch")
        if _file_sha256(label_file) != label_hash:
            raise ConfigurationError(f"manifest line {line_number} annotation SHA-256 mismatch")
        _validate_yolo_labels(label_file, len(taxonomy.canonical_classes), row.get("verified_negative", False))
        row["_image_path"] = image_file
        row["_label_path"] = label_file
        rows.append(row)
        splits[split] = splits.get(split, 0) + 1
    if not rows:
        raise ConfigurationError("manifest contains no samples")
    return rows, dict(sorted(splits.items()))


def _read_taxonomy(path: Path, expected_sha256: str, expected_version: str) -> Taxonomy:
    if not re.fullmatch(r"[0-9a-f]{64}", expected_sha256):
        raise ConfigurationError("taxonomy SHA-256 must be 64 lowercase hexadecimal characters")
    if _file_sha256(path) != expected_sha256:
        raise ConfigurationError("taxonomy SHA-256 does not match the configured identity")
    try:
        taxonomy = Taxonomy.from_dict(json.loads(path.read_text(encoding="utf-8")))
    except (DatasetContractError, json.JSONDecodeError) as exc:
        raise ConfigurationError(f"taxonomy file is invalid: {exc}") from exc
    if taxonomy.version != expected_version:
        raise ConfigurationError("taxonomy version does not match training configuration")
    return taxonomy


@dataclass
class TrainingConfig:
    model_family: str
    checkpoint_path: Path
    checkpoint_sha256: str
    trusted_checkpoint: bool
    data_yaml: Path
    data_yaml_sha256: str
    manifest_path: Path
    manifest_sha256: str
    taxonomy_path: Path
    taxonomy_sha256: str
    taxonomy_version: str
    output_dir: Path
    disk_budget_bytes: int
    seed: int = 17
    image_size: int = 640
    epochs: int = 100
    patience: int = 20
    batch: int | str = "auto"
    amp: bool = True
    dataset_rights_reviewed: bool = False
    model_rights_reviewed: bool = False
    accelerator_smoke_verified: bool = False
    verify_image_hashes: bool = False
    expected_ultralytics_version: str | None = None
    training_overrides: dict[str, object] | None = None

    def __post_init__(self) -> None:
        if self.model_family != "yolo26s":
            raise ConfigurationError("only the locked YOLO26s model family is supported")
        if not isinstance(self.disk_budget_bytes, int) or isinstance(self.disk_budget_bytes, bool) or self.disk_budget_bytes <= 0:
            raise ConfigurationError("disk budget must be a positive byte count")
        if not isinstance(self.seed, int) or isinstance(self.seed, bool) or self.seed < 0:
            raise ConfigurationError("seed must be a nonnegative integer")
        if not isinstance(self.image_size, int) or self.image_size < 32 or self.image_size > 2048 or self.image_size % 32:
            raise ConfigurationError("image_size must be a multiple of 32 in [32, 2048]")
        if isinstance(self.epochs, bool) or not isinstance(self.epochs, int) or self.epochs < 1 or self.epochs > 100:
            raise ConfigurationError("epochs must be in [1, 100]")
        if isinstance(self.patience, bool) or not isinstance(self.patience, int) or self.patience < 1:
            raise ConfigurationError("patience must be positive")
        if self.batch != "auto" and (not isinstance(self.batch, int) or isinstance(self.batch, bool) or self.batch < 1):
            raise ConfigurationError("batch must be a positive integer or 'auto'")
        for name in ("trusted_checkpoint", "amp", "dataset_rights_reviewed", "model_rights_reviewed", "accelerator_smoke_verified", "verify_image_hashes"):
            if not isinstance(getattr(self, name), bool):
                raise ConfigurationError(f"{name} must be boolean")
        overrides = self.training_overrides
        if overrides is None:
            return
        if not isinstance(overrides, dict):
            raise ConfigurationError("training_overrides must be an object")
        allowed_overrides = {
            "optimizer",
            "lr0",
            "lrf",
            "cos_lr",
            "warmup_epochs",
            "mosaic",
            "close_mosaic",
        }
        unknown_overrides = set(overrides) - allowed_overrides
        if unknown_overrides:
            raise ConfigurationError(f"unsupported training overrides: {sorted(unknown_overrides)}")
        if "optimizer" in overrides and overrides["optimizer"] != "MuSGD":
            raise ConfigurationError("training override optimizer must remain MuSGD")
        for name, lower, upper in (
            ("lr0", 0.00001, 0.01),
            ("lrf", 0.0, 1.0),
            ("warmup_epochs", 0.1, 3.0),
            ("mosaic", 0.0, 1.0),
        ):
            if name not in overrides:
                continue
            value = overrides[name]
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(float(value)):
                raise ConfigurationError(f"training override {name} must be a finite number")
            if not lower <= float(value) <= upper:
                raise ConfigurationError(f"training override {name} must be in [{lower}, {upper}]")
        if "cos_lr" in overrides and not isinstance(overrides["cos_lr"], bool):
            raise ConfigurationError("training override cos_lr must be boolean")
        if "close_mosaic" in overrides:
            value = overrides["close_mosaic"]
            if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 20:
                raise ConfigurationError("training override close_mosaic must be an integer in [0, 20]")

    @classmethod
    def from_dict(cls, value: object) -> "TrainingConfig":
        if not isinstance(value, dict):
            raise ConfigurationError("training config must be a JSON object")
        allowed = {field.name for field in fields(cls)}
        unknown = set(value) - allowed
        if unknown:
            raise ConfigurationError(f"unknown training config fields: {sorted(unknown)}")
        required_paths = ("checkpoint_path", "data_yaml", "manifest_path", "taxonomy_path", "output_dir")
        required_text = ("model_family", "checkpoint_sha256", "data_yaml_sha256", "manifest_sha256", "taxonomy_sha256", "taxonomy_version")
        missing = [name for name in required_paths + required_text + ("trusted_checkpoint", "disk_budget_bytes") if name not in value]
        if missing:
            raise ConfigurationError(f"missing training config fields: {', '.join(missing)}")
        converted = dict(value)
        for name in required_paths:
            if not isinstance(converted[name], str) or not converted[name]:
                raise ConfigurationError(f"{name} must be a nonempty path string")
            converted[name] = Path(converted[name])
        if converted.get("expected_ultralytics_version") is not None and not isinstance(converted["expected_ultralytics_version"], str):
            raise ConfigurationError("expected_ultralytics_version must be a string or null")
        try:
            return cls(**converted)
        except TypeError as exc:
            raise ConfigurationError(f"invalid training config: {exc}") from exc

    def to_dict(self) -> dict[str, object]:
        value = asdict(self)
        for key in ("checkpoint_path", "data_yaml", "manifest_path", "taxonomy_path", "output_dir"):
            value[key] = str(value[key])
        return value


@dataclass(frozen=True)
class TrainingPlan:
    config: TrainingConfig
    checkpoint_sha256: str
    data_yaml_sha256: str
    manifest_sha256: str
    taxonomy_sha256: str
    taxonomy_version: str
    sample_count: int
    split_distribution: dict[str, int]
    image_hashes_verified: bool
    ultralytics_version: str | None
    run_gates: tuple[str, ...]

    @property
    def execution_ready(self) -> bool:
        return not self.run_gates


def validate_training_config(config: TrainingConfig, *, resume: bool = False) -> TrainingPlan:
    checkpoint = _local_file(config.checkpoint_path, "checkpoint", ".pt")
    data_yaml = _local_file(config.data_yaml, "data YAML", ".yaml")
    manifest = _local_file(config.manifest_path, "dataset manifest", ".jsonl")
    taxonomy_file = _local_file(config.taxonomy_path, "taxonomy", ".json")
    for name, expected, path in (
        ("checkpoint", config.checkpoint_sha256, checkpoint),
        ("data YAML", config.data_yaml_sha256, data_yaml),
        ("manifest", config.manifest_sha256, manifest),
        ("taxonomy", config.taxonomy_sha256, taxonomy_file),
    ):
        if not re.fullmatch(r"[0-9a-f]{64}", expected) or _file_sha256(path) != expected:
            raise ConfigurationError(f"{name} SHA-256 does not match its configured identity")
    taxonomy = _read_taxonomy(taxonomy_file, config.taxonomy_sha256, config.taxonomy_version)
    rows, split_distribution = _read_manifest(
        manifest,
        config.manifest_sha256,
        taxonomy,
        verify_image_hashes=config.verify_image_hashes,
    )
    if not split_distribution.get("train") or not split_distribution.get("val"):
        raise ConfigurationError("training manifest must contain nonempty train and val splits")
    declared_splits = _validate_data_yaml(data_yaml, manifest.parent, taxonomy, {"train", "val"})
    if declared_splits != set(split_distribution):
        raise ConfigurationError("data YAML split declarations do not match the pinned manifest")
    _validate_manifest_directories(manifest.parent, rows, declared_splits)
    output_dir, free_bytes = _output_path(config.output_dir, manifest.parent.resolve(), allow_existing=resume)
    if config.disk_budget_bytes > free_bytes:
        raise ConfigurationError(f"disk budget exceeds currently available space ({free_bytes} bytes)")
    try:
        installed_version = importlib.metadata.version("ultralytics")
    except importlib.metadata.PackageNotFoundError:
        installed_version = None
    run_gates: list[str] = []
    if not config.trusted_checkpoint:
        run_gates.append("checkpoint has not been explicitly reviewed as trusted")
    if not config.dataset_rights_reviewed:
        run_gates.append("dataset rights have not been reviewed")
    if not config.model_rights_reviewed:
        run_gates.append("model/code rights have not been reviewed")
    if taxonomy.status != "ready":
        run_gates.append("taxonomy is not marked ready")
    if not config.accelerator_smoke_verified:
        run_gates.append("accelerator smoke test has not been verified")
    if not config.verify_image_hashes:
        run_gates.append("dataset image payload hashes have not been verified")
    if installed_version is None:
        run_gates.append("ultralytics is not installed; no package was imported or fetched")
    if not config.expected_ultralytics_version:
        run_gates.append("an exact Ultralytics version has not been pinned")
    elif installed_version is not None and installed_version != config.expected_ultralytics_version:
        run_gates.append(f"installed Ultralytics {installed_version} does not match expected {config.expected_ultralytics_version}")
    return TrainingPlan(
        config=config,
        checkpoint_sha256=config.checkpoint_sha256,
        data_yaml_sha256=config.data_yaml_sha256,
        manifest_sha256=config.manifest_sha256,
        taxonomy_sha256=config.taxonomy_sha256,
        taxonomy_version=taxonomy.version,
        sample_count=len(rows),
        split_distribution=split_distribution,
        image_hashes_verified=config.verify_image_hashes,
        ultralytics_version=installed_version,
        run_gates=tuple(run_gates),
    )


@dataclass(frozen=True)
class EvaluationCondition:
    name: str
    data_yaml: Path
    manifest_path: Path
    manifest_sha256: str

    @classmethod
    def from_dict(cls, value: object) -> "EvaluationCondition":
        if not isinstance(value, dict):
            raise ConfigurationError("evaluation conditions must be objects")
        unknown = set(value) - {"name", "data_yaml", "manifest_path", "manifest_sha256"}
        if unknown:
            raise ConfigurationError(f"unknown evaluation condition fields: {sorted(unknown)}")
        try:
            name = value["name"]
            data_yaml = value["data_yaml"]
            manifest_path = value["manifest_path"]
            digest = value["manifest_sha256"]
        except KeyError as exc:
            raise ConfigurationError(f"evaluation condition lacks {exc.args[0]}") from exc
        if not isinstance(name, str) or not name or not isinstance(data_yaml, str) or not isinstance(manifest_path, str) or not isinstance(digest, str):
            raise ConfigurationError("evaluation condition fields have invalid types")
        return cls(name, Path(data_yaml), Path(manifest_path), digest)


@dataclass
class EvaluationConfig:
    model: TrainingConfig
    split: str
    confidence_threshold: float
    iou_threshold: float
    conditions: tuple[EvaluationCondition, ...]
    nms: bool | None = None
    augment: bool = False
    plots: bool = False
    max_det: int = 300
    agnostic_nms: bool = False

    @classmethod
    def from_dict(cls, value: object) -> "EvaluationConfig":
        if not isinstance(value, dict):
            raise ConfigurationError("evaluation config must be a JSON object")
        unknown = set(value) - {
            "model",
            "split",
            "confidence_threshold",
            "iou_threshold",
            "conditions",
            "nms",
            "augment",
            "plots",
            "max_det",
            "agnostic_nms",
        }
        if unknown:
            raise ConfigurationError(f"unknown evaluation config fields: {sorted(unknown)}")
        try:
            model = TrainingConfig.from_dict(value["model"])
            split = value["split"]
            confidence = value["confidence_threshold"]
            iou = value["iou_threshold"]
            raw_conditions = value["conditions"]
        except KeyError as exc:
            raise ConfigurationError(f"evaluation config lacks {exc.args[0]}") from exc
        if not isinstance(raw_conditions, list):
            raise ConfigurationError("evaluation conditions must be a list")
        return cls(
            model,
            split,
            confidence,
            iou,
            tuple(EvaluationCondition.from_dict(item) for item in raw_conditions),
            value.get("nms"),
            value.get("augment", False),
            value.get("plots", False),
            value.get("max_det", 300),
            value.get("agnostic_nms", False),
        )


@dataclass(frozen=True)
class EvaluationPlan:
    config: EvaluationConfig
    conditions: tuple[EvaluationCondition, ...]
    matched_sample_count: int
    run_gates: tuple[str, ...]

    @property
    def execution_ready(self) -> bool:
        return not self.run_gates


def validate_evaluation_config(config: EvaluationConfig) -> EvaluationPlan:
    model_plan = validate_training_config(config.model)
    if config.split not in {"val", "test"}:
        raise ConfigurationError("evaluation split must be val or test")
    confidence = config.confidence_threshold
    if isinstance(confidence, bool) or not isinstance(confidence, (int, float)) or not math.isfinite(confidence) or not 0 <= confidence <= 1:
        raise ConfigurationError("confidence_threshold must be finite and in [0, 1]")
    iou = config.iou_threshold
    if isinstance(iou, bool) or not isinstance(iou, (int, float)) or not math.isfinite(iou) or not 0 < iou <= 1:
        raise ConfigurationError("iou_threshold must be finite and in (0, 1]")
    if not config.conditions or len({condition.name for condition in config.conditions}) != len(config.conditions):
        raise ConfigurationError("at least one uniquely named evaluation condition is required")
    if config.nms is not None and not isinstance(config.nms, bool):
        raise ConfigurationError("evaluation nms must be boolean or null")
    if config.augment and config.nms is not True:
        raise ConfigurationError("the installed YOLO26 end-to-end head does not support augment=True; test-time augmentation requires nms=true one-to-many inference")
    for name in ("augment", "plots", "agnostic_nms"):
        if not isinstance(getattr(config, name), bool):
            raise ConfigurationError(f"evaluation {name} must be boolean")
    if isinstance(config.max_det, bool) or not isinstance(config.max_det, int) or not 1 <= config.max_det <= 3000:
        raise ConfigurationError("evaluation max_det must be an integer in [1, 3000]")
    taxonomy_file = _local_file(config.model.taxonomy_path, "taxonomy", ".json")
    taxonomy = _read_taxonomy(taxonomy_file, config.model.taxonomy_sha256, config.model.taxonomy_version)
    try:
        _no_reparse_points(config.model.output_dir.parent)
        output_parent = config.model.output_dir.parent.resolve(strict=True)
        output_target = output_parent / config.model.output_dir.name
    except OSError as exc:
        raise ConfigurationError("evaluation output parent must exist locally") from exc
    reference: dict[tuple[str, str], str] | None = None
    for condition in config.conditions:
        if not re.fullmatch(r"[A-Za-z0-9._-]{1,64}", condition.name):
            raise ConfigurationError("condition names may contain only letters, numbers, dot, underscore, and hyphen")
        data_yaml = _local_file(condition.data_yaml, f"{condition.name} data YAML", ".yaml")
        manifest = _local_file(condition.manifest_path, f"{condition.name} manifest", ".jsonl")
        try:
            output_target.relative_to(manifest.parent.resolve(strict=True))
        except ValueError:
            pass
        else:
            raise ConfigurationError("evaluation output must be outside every evaluation dataset")
        declared_splits = _validate_data_yaml(data_yaml, manifest.parent, taxonomy, {config.split})
        rows, condition_splits = _read_manifest(
            manifest,
            condition.manifest_sha256,
            taxonomy,
            verify_image_hashes=config.model.verify_image_hashes,
        )
        if declared_splits != set(condition_splits):
            raise ConfigurationError(f"{condition.name} data YAML split declarations do not match its manifest")
        _validate_manifest_directories(manifest.parent, rows, declared_splits)
        current = {
            (row["source"], row["sample_id"]): row["annotation_sha256"]
            for row in rows
            if row["split"] == config.split
        }
        if not current:
            raise ConfigurationError(f"{condition.name} manifest has no {config.split} samples")
        if reference is None:
            reference = current
        elif current != reference:
            raise ConfigurationError("matched conditions must contain identical sample IDs and annotation hashes")
    return EvaluationPlan(config, config.conditions, len(reference or {}), model_plan.run_gates)
