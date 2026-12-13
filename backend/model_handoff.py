"""Validate an owner-pinned, immutable inference handoff without loading weights."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime
import hashlib
import importlib.metadata
import json
import math
import platform
from pathlib import Path
import re
import stat
from typing import Mapping


_SCHEMA_VERSION = 1
_MAX_MANIFEST_BYTES = 512 * 1024
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_IDENTIFIER = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,95}$")
_MODEL_ID = re.compile(r"^[a-z0-9][a-z0-9._-]{0,95}$")
_VERIFIED_MANIFEST_SEAL = object()
_ASSISTED_DEMO_PROFILE = Path("computer_vision/detection/food_demo_model.json")
_ASSISTED_DEMO_PROFILE_SHA256 = "e790ef5d55f49878c1ba075643f07a985c69b62b63a398d4d48b1f73fe0d8e13"
_ASSISTED_DEMO_CHECKPOINT_SHA256 = "9540319da1e8085eca66eb5e7c66b460fc9986f718e88c955d39f485739e8a71"
_ASSISTED_DEMO_NUTRITION_SHA256 = "972e67b8230f8b9db7d48b883ad96418ef9daa284f9b5f6ad1be7b418b968bc7"
_OIV7_ASSISTED_PROFILE = Path("computer_vision/detection/oiv7_food_demo_model.json")
_OIV7_ASSISTED_PROFILE_SHA256 = "af78a0fd9ee54004f2b67af2643f63e5bff2b5cef6fa7bb76fff9fc1e84987d3"
_OIV7_ASSISTED_CHECKPOINT_SHA256 = "21ffa3718c577ac23e708e4c0544c49a20682efa03914d5f816166b54e8fd3fe"
_OIV7_ASSISTED_NUTRITION_SHA256 = "972e67b8230f8b9db7d48b883ad96418ef9daa284f9b5f6ad1be7b418b968bc7"
_ASSISTED_DEMO_SELECTED_IDS = (1, 5, 53, 75, 27, 19, 60, 64, 30, 12, 81, 63, 23, 0)


class ModelManifestError(ValueError):
    """A published model handoff is absent, untrusted, or incompatible."""


@dataclass(frozen=True, slots=True)
class ModelClass:
    class_id: int
    class_name: str
    canonical_food_id: str


@dataclass(frozen=True, slots=True)
class PublishedModelManifest:
    manifest_path: Path
    manifest_sha256: str
    model_id: str
    architecture: str
    checkpoint_path: Path
    checkpoint_sha256: str
    runtime_compatibility: tuple[tuple[str, str], ...]
    taxonomy_version: str
    taxonomy_sha256: str
    classes: tuple[ModelClass, ...]
    input_size: int
    preprocessing_profile: str
    preprocessing_config_sha256: str
    confidence_threshold: float
    training_data_manifest_sha256: str
    evaluation_report_sha256: str
    published_at: datetime
    _verification_seal: object = field(repr=False, compare=False)

    @property
    def class_map(self) -> dict[int, str]:
        return {item.class_id: item.canonical_food_id for item in self.classes}

    @property
    def class_names(self) -> dict[int, str]:
        return {item.class_id: item.class_name for item in self.classes}

    @property
    def expected_ultralytics_version(self) -> str:
        return dict(self.runtime_compatibility)["ultralytics"]


def load_published_model_manifest(
    manifest_path: str | Path,
    *,
    trusted_root: str | Path,
    expected_manifest_sha256: str,
    expected_taxonomy_sha256: str,
    installed_runtime: Mapping[str, str] | None = None,
) -> PublishedModelManifest:
    """Verify local publication metadata and weights; never deserialize them.

    The manifest and taxonomy digests are configuration pins supplied by the
    application owner. Paths from API requests are never accepted here.
    """
    expected_manifest_sha256 = _digest(expected_manifest_sha256, "manifest SHA-256 pin")
    expected_taxonomy_sha256 = _digest(expected_taxonomy_sha256, "taxonomy SHA-256 pin")
    root = _resolve_no_links(Path(trusted_root), "trusted model root")
    if not root.is_dir():
        raise ModelManifestError("trusted model root must be a directory")
    manifest_file = _path_under_root(Path(manifest_path), root, "manifest")
    try:
        metadata = manifest_file.stat()
        if metadata.st_size <= 0 or metadata.st_size > _MAX_MANIFEST_BYTES:
            raise ModelManifestError("manifest file size is outside its supported limit")
        raw = manifest_file.read_bytes()
    except OSError as exc:
        raise ModelManifestError("published model manifest cannot be read") from exc
    manifest_digest = _sha256(raw)
    if manifest_digest != expected_manifest_sha256:
        raise ModelManifestError("manifest SHA-256 does not match the owner pin")
    value = _decode_manifest(raw)
    parsed = _parse_manifest(
        value,
        manifest_file,
        manifest_digest,
        root,
        expected_taxonomy_sha256,
    )
    expected_runtime = dict(
        _installed_runtime_versions() if installed_runtime is None else installed_runtime
    )
    if set(expected_runtime) != {"python", "ultralytics", "torch"}:
        raise ModelManifestError("installed runtime must identify Python, Ultralytics, and PyTorch")
    if dict(parsed.runtime_compatibility) != expected_runtime:
        raise ModelManifestError("manifest runtime compatibility does not match installed packages")
    checkpoint_digest = _hash_read_only_snapshot(parsed.checkpoint_path)
    if checkpoint_digest != parsed.checkpoint_sha256:
        raise ModelManifestError("checkpoint SHA-256 does not match the published manifest")
    return parsed


def build_local_yolo_detector(
    manifest: PublishedModelManifest,
    *,
    checkpoint_load_approved: bool,
    scan_session_active: bool,
):
    """Load the pinned adapter at an explicitly approved idle boundary.

    The current CV adapter loads lazily. This application-owned seam eagerly
    calls its loader so deserialization completes before a scan can open. A
    manifest alone never grants checkpoint approval.
    """
    if (
        not isinstance(manifest, PublishedModelManifest)
        or manifest._verification_seal is not _VERIFIED_MANIFEST_SEAL
    ):
        raise ModelManifestError("a validated published model manifest is required")
    if checkpoint_load_approved is not True:
        raise ModelManifestError("explicit checkpoint approval is required before detector construction")
    if scan_session_active is not False:
        raise ModelManifestError("checkpoint loading is allowed only while no scan session is active")
    from computer_vision.detection.yolo_adapter import LocalYoloDetector

    detector = LocalYoloDetector(
        manifest.checkpoint_path,
        manifest.class_map,
        class_names=manifest.class_names,
        taxonomy_version=manifest.taxonomy_version,
        checkpoint_sha256=manifest.checkpoint_sha256,
        trusted_checkpoint=True,
        confidence_threshold=manifest.confidence_threshold,
        image_size=manifest.input_size,
        expected_ultralytics_version=manifest.expected_ultralytics_version,
    )
    detector._load_model()
    return detector


def build_approved_assisted_demo_detector(
    *,
    checkpoint_load_approved: bool,
    scan_session_active: bool,
    project_root: str | Path | None = None,
):
    """Load only the owner-approved, local fixed-14 assisted demo profile.

    This path deliberately does not create a published or production-qualified
    model handoff. The caller must explicitly approve loading before any scan,
    and the immutable profile pins both its evaluation evidence and checkpoint.
    """
    if checkpoint_load_approved is not True:
        raise ModelManifestError("explicit assisted-demo checkpoint approval is required")
    if scan_session_active is not False:
        raise ModelManifestError("assisted-demo checkpoint loading is allowed only before a scan session")

    root = Path(project_root).resolve(strict=True) if project_root is not None else Path(__file__).resolve().parents[1]
    profile_path = _path_under_root(root / _ASSISTED_DEMO_PROFILE, root, "assisted-demo profile")
    try:
        raw = profile_path.read_bytes()
    except OSError as exc:
        raise ModelManifestError("assisted-demo profile cannot be read") from exc
    if len(raw) > _MAX_MANIFEST_BYTES or _sha256(raw) != _ASSISTED_DEMO_PROFILE_SHA256:
        raise ModelManifestError("assisted-demo profile does not match the approved immutable version")
    profile = _decode_manifest(raw)

    handoff = profile.get("handoff")
    if (
        profile.get("schema_version") != 1
        or profile.get("status") != "approved_demo_fallback"
        or not isinstance(handoff, dict)
        or handoff.get("version") != "smartnutri-yolo26s-fixed14-assisted-2026-12-13-v2"
        or handoff.get("production_qualified") is not False
        or handoff.get("checkpoint_load_requires_explicit_runtime_approval") is not True
        or handoff.get("checkpoint_distribution") != "local-only; do not commit or publish weights"
    ):
        raise ModelManifestError("profile is not the approved local assisted-demo handoff")

    model = profile.get("model")
    taxonomy = profile.get("taxonomy")
    inference = profile.get("inference")
    input_profile = profile.get("input")
    evaluation = profile.get("evaluation")
    license_review = profile.get("license_review")
    nutrition = profile.get("nutrition_catalog")
    if not all(isinstance(item, dict) for item in (model, taxonomy, inference, input_profile, evaluation, license_review, nutrition)):
        raise ModelManifestError("assisted-demo profile is missing versioned model metadata")
    if (
        model.get("family") != "YOLO26s"
        or model.get("task") != "detect"
        or model.get("checkpoint_sha256") != _ASSISTED_DEMO_CHECKPOINT_SHA256
        or taxonomy.get("version") != "myfoodrepo-v2.1-83-supported-r1"
        or inference.get("selected_class_ids") != list(_ASSISTED_DEMO_SELECTED_IDS)
        or inference.get("mode") != "many"
        or inference.get("image_size") != 640
        or inference.get("confidence") != 0.2922089695930481
        or input_profile.get("size") != 640
        or evaluation.get("status") != "held-out evaluation completed; validation targets not met"
        or license_review.get("checkpoint_redistribution") != "unresolved; weights remain local-only"
        or nutrition.get("mapping_status") != "reviewed_preparation_defaults"
        or nutrition.get("production_records_available") != 14
        or nutrition.get("selected_class_count") != 14
        or nutrition.get("candidate_records_awaiting_preparation_confirmation") != 0
        or nutrition.get("classes_without_a_qualified_record") != 0
        or nutrition.get("catalog_version") != "usda-sr-legacy-2018-04-fixed14-defaults-v1"
        or nutrition.get("catalog_sha256") != _ASSISTED_DEMO_NUTRITION_SHA256
    ):
        raise ModelManifestError("assisted-demo profile settings or scope changed")

    nutrition_path = _path_under_root(
        root / "backend/nutrition/data/fixed14_usda_2018_04.json", root, "fixed-14 USDA catalog"
    )
    try:
        nutrition_digest = _sha256(nutrition_path.read_bytes())
    except OSError as exc:
        raise ModelManifestError("fixed-14 USDA nutrition catalog cannot be read") from exc
    if nutrition_digest != _ASSISTED_DEMO_NUTRITION_SHA256:
        raise ModelManifestError("fixed-14 USDA catalog does not match the approved assisted-demo profile")

    runtime = handoff.get("runtime_compatibility")
    if not isinstance(runtime, dict) or runtime != _installed_runtime_versions():
        raise ModelManifestError("assisted-demo runtime does not match the verified local packages")

    report_path = _path_under_root(root / str(evaluation.get("report_path", "")), root, "held-out evaluation report")
    try:
        report_digest = _sha256(report_path.read_bytes())
    except OSError as exc:
        raise ModelManifestError("held-out evaluation report cannot be read") from exc
    if report_digest != evaluation.get("report_sha256"):
        raise ModelManifestError("held-out evaluation report does not match the assisted-demo profile")
    micro = evaluation.get("micro")
    if not isinstance(micro, dict) or micro != {
        "precision": 0.8,
        "recall": 0.38461538461538464,
        "true_positives": 60,
        "false_positives": 15,
        "false_negatives": 96,
    }:
        raise ModelManifestError("assisted-demo held-out metrics do not match the approved report")

    from computer_vision.preprocessing.pipeline import ProcessingConfig

    processing_json = json.dumps(asdict(ProcessingConfig()), sort_keys=True, separators=(",", ":"), allow_nan=False)
    processing_sha256 = _sha256(processing_json.encode("utf-8"))
    if input_profile.get("preprocessing_config_sha256") != processing_sha256:
        raise ModelManifestError("assisted-demo preprocessing differs from the verified live camera pipeline")

    from computer_vision.detection.demo_profile import load_food_demo_detector

    detector = load_food_demo_detector(profile_path, project_root=root)
    detector._load_model()
    return detector


def build_approved_oiv7_demo_runtime(
    *,
    checkpoint_load_approved: bool,
    scan_session_active: bool,
    project_root: str | Path | None = None,
):
    """Build the selected, explicitly approved OIV7 detector and its matching camera ROI."""
    if checkpoint_load_approved is not True:
        raise ModelManifestError("explicit OIV7 assisted-demo checkpoint approval is required")
    if scan_session_active is not False:
        raise ModelManifestError("OIV7 checkpoint loading is allowed only before a scan session")

    root = Path(project_root).resolve(strict=True) if project_root is not None else Path(__file__).resolve().parents[1]
    profile_path = _path_under_root(root / _OIV7_ASSISTED_PROFILE, root, "OIV7 assisted-demo profile")
    try:
        raw = profile_path.read_bytes()
    except OSError as exc:
        raise ModelManifestError("OIV7 assisted-demo profile cannot be read") from exc
    if _sha256(raw) != _OIV7_ASSISTED_PROFILE_SHA256:
        raise ModelManifestError("OIV7 assisted-demo profile does not match the owner-pinned configuration")
    try:
        profile = _decode_manifest(raw)
    except ModelManifestError:
        raise
    if not isinstance(profile, dict) or profile.get("status") != "selected_for_assisted_demo":
        raise ModelManifestError("OIV7 model has not passed the required physical selection checks")

    model = profile.get("model")
    nutrition = profile.get("nutrition_catalog")
    runtime = profile.get("runtime_compatibility")
    if not isinstance(model, dict) or not isinstance(nutrition, dict) or not isinstance(runtime, dict):
        raise ModelManifestError("OIV7 profile is missing model, nutrition, or runtime metadata")
    if (
        model.get("family") != "YOLOv8m"
        or model.get("dataset") != "Open Images V7"
        or model.get("task") != "detect"
        or model.get("class_count") != 601
        or model.get("checkpoint_bytes") != 52732835
        or model.get("checkpoint_sha256") != _OIV7_ASSISTED_CHECKPOINT_SHA256
        or model.get("license") != "AGPL-3.0"
        or model.get("weights_distribution") != "local-only; do not commit or publish"
        or runtime != _installed_runtime_versions()
        or nutrition.get("sha256") != _OIV7_ASSISTED_NUTRITION_SHA256
    ):
        raise ModelManifestError("OIV7 model, runtime, or nutrition pins changed")

    nutrition_path = _path_under_root(
        root / "backend/nutrition/data/fixed14_usda_2018_04.json", root, "fixed-14 USDA catalog"
    )
    try:
        if _sha256(nutrition_path.read_bytes()) != _OIV7_ASSISTED_NUTRITION_SHA256:
            raise ModelManifestError("fixed-14 USDA catalog does not match the OIV7 profile")
    except OSError as exc:
        raise ModelManifestError("fixed-14 USDA catalog cannot be read") from exc

    from backend.nutrition.fixed14_catalog import load_fixed14_catalog
    from computer_vision.detection.oiv7_profile import load_oiv7_demo_detector, oiv7_processing_config

    reviewed_food_ids = {item["food_id"] for item in load_fixed14_catalog()["foods"]}
    profile_food_ids = {row["food_id"] for row in profile.get("classes", []) if isinstance(row, dict)}
    if not profile_food_ids or not profile_food_ids.issubset(reviewed_food_ids):
        raise ModelManifestError("OIV7 food classes do not all have reviewed nutrition records")

    detector = load_oiv7_demo_detector(profile_path, project_root=root)
    processing = oiv7_processing_config(profile_path, project_root=root)
    processing_json = json.dumps(asdict(processing), sort_keys=True, separators=(",", ":"), allow_nan=False)
    input_profile = profile.get("input")
    if not isinstance(input_profile, dict) or _sha256(processing_json.encode("utf-8")) != input_profile.get("preprocessing_config_sha256"):
        raise ModelManifestError("OIV7 surface ROI differs from its pinned preprocessing configuration")

    detector._load_model()
    return detector, processing


def _parse_manifest(
    value: object,
    manifest_file: Path,
    manifest_digest: str,
    root: Path,
    expected_taxonomy_sha256: str,
) -> PublishedModelManifest:
    top = {
        "schema_version",
        "model_id",
        "architecture",
        "checkpoint_path",
        "checkpoint_sha256",
        "runtime_compatibility",
        "taxonomy",
        "input",
        "thresholds",
        "training_data_manifest_sha256",
        "evaluation",
        "publication",
    }
    data = _object(value, top, "manifest")
    if type(data["schema_version"]) is not int or data["schema_version"] != _SCHEMA_VERSION:
        raise ModelManifestError("unsupported model manifest schema version")
    model_id = _identifier(data["model_id"], "model_id", _MODEL_ID)
    architecture = _identifier(data["architecture"], "architecture", _MODEL_ID)
    if not architecture.casefold().startswith("yolo"):
        raise ModelManifestError("manifest architecture is not supported")

    checkpoint_path = _path_under_root(
        Path(_string(data["checkpoint_path"], "checkpoint_path")),
        root,
        "checkpoint",
    )
    if checkpoint_path.suffix.casefold() != ".pt":
        raise ModelManifestError("checkpoint must be a local .pt snapshot")
    if checkpoint_path.name.casefold() in {"best.pt", "last.pt"}:
        raise ModelManifestError("checkpoint must use an immutable snapshot filename, not best.pt or last.pt")
    checkpoint_sha256 = _digest(data["checkpoint_sha256"], "checkpoint SHA-256")
    expected_snapshot_name = f"snapshot-{checkpoint_sha256}.pt"
    if checkpoint_path.name.casefold() != expected_snapshot_name.casefold():
        raise ModelManifestError("checkpoint filename must be content-addressed by its SHA-256")

    runtime_data = _object(
        data["runtime_compatibility"],
        {"python", "ultralytics", "torch"},
        "runtime compatibility",
    )
    runtime = tuple(
        (name, _string(runtime_data[name], f"runtime compatibility {name}"))
        for name in ("python", "ultralytics", "torch")
    )

    taxonomy_data = _object(
        data["taxonomy"], {"version", "sha256", "classes"}, "taxonomy"
    )
    taxonomy_version = _identifier(taxonomy_data["version"], "taxonomy version", _IDENTIFIER)
    taxonomy_sha256 = _digest(taxonomy_data["sha256"], "taxonomy SHA-256")
    if taxonomy_sha256 != expected_taxonomy_sha256:
        raise ModelManifestError("taxonomy SHA-256 does not match the owner pin")
    classes = _parse_classes(taxonomy_data["classes"])

    input_data = _object(
        data["input"],
        {"size", "preprocessing_profile", "preprocessing_config_sha256"},
        "input profile",
    )
    input_size = input_data["size"]
    if type(input_size) is not int or not 32 <= input_size <= 2048 or input_size % 32:
        raise ModelManifestError("input size must be divisible by 32 and within [32, 2048]")
    preprocessing_profile = _identifier(
        input_data["preprocessing_profile"], "preprocessing profile", _IDENTIFIER
    )
    preprocessing_config_sha256 = _digest(
        input_data["preprocessing_config_sha256"], "preprocessing configuration SHA-256"
    )

    thresholds = _object(
        data["thresholds"], {"confidence", "unknown_rejection"}, "thresholds"
    )
    confidence = _finite_number(thresholds["confidence"], "confidence threshold")
    if not 0 <= confidence <= 1:
        raise ModelManifestError("confidence threshold must be in [0, 1]")
    unknown = _object(
        thresholds["unknown_rejection"],
        {"policy", "minimum_confidence"},
        "unknown rejection policy",
    )
    if unknown["policy"] != "unassigned_below_minimum_confidence":
        raise ModelManifestError("unknown rejection policy is not supported")
    if (
        _finite_number(unknown["minimum_confidence"], "unknown minimum confidence")
        != confidence
    ):
        raise ModelManifestError("unknown rejection threshold must match detector confidence")

    training_data_sha256 = _digest(
        data["training_data_manifest_sha256"], "training data manifest SHA-256"
    )
    evaluation = _object(data["evaluation"], {"status", "report_sha256"}, "evaluation")
    if evaluation["status"] != "passed":
        raise ModelManifestError("model evaluation has not passed publication gates")
    evaluation_sha256 = _digest(evaluation["report_sha256"], "evaluation report SHA-256")
    publication = _object(
        data["publication"],
        {"status", "immutable_snapshot", "published_at"},
        "publication marker",
    )
    if publication["status"] != "published" or publication["immutable_snapshot"] is not True:
        raise ModelManifestError("manifest is not a published immutable snapshot")
    published_at = _timestamp(publication["published_at"])

    return PublishedModelManifest(
        manifest_path=manifest_file,
        manifest_sha256=manifest_digest,
        model_id=model_id,
        architecture=architecture,
        checkpoint_path=checkpoint_path,
        checkpoint_sha256=checkpoint_sha256,
        runtime_compatibility=runtime,
        taxonomy_version=taxonomy_version,
        taxonomy_sha256=taxonomy_sha256,
        classes=classes,
        input_size=input_size,
        preprocessing_profile=preprocessing_profile,
        preprocessing_config_sha256=preprocessing_config_sha256,
        confidence_threshold=confidence,
        training_data_manifest_sha256=training_data_sha256,
        evaluation_report_sha256=evaluation_sha256,
        published_at=published_at,
        _verification_seal=_VERIFIED_MANIFEST_SEAL,
    )


def _parse_classes(value: object) -> tuple[ModelClass, ...]:
    if not isinstance(value, list) or not 1 <= len(value) <= 1024:
        raise ModelManifestError("taxonomy classes must be a nonempty ordered list of at most 1024 entries")
    classes: list[ModelClass] = []
    for item in value:
        data = _object(item, {"class_id", "class_name", "canonical_food_id"}, "taxonomy class")
        class_id = data["class_id"]
        if type(class_id) is not int or class_id < 0:
            raise ModelManifestError("taxonomy class IDs must be nonnegative integers")
        class_name = _string(data["class_name"], "taxonomy class name").strip()
        if (
            not class_name
            or len(class_name) > 128
            or any(ord(char) < 32 or ord(char) == 127 for char in class_name)
        ):
            raise ModelManifestError("taxonomy class names must be printable text up to 128 characters")
        food_id = _identifier(data["canonical_food_id"], "canonical food ID", _IDENTIFIER)
        classes.append(ModelClass(class_id, class_name, food_id))
    if [item.class_id for item in classes] != list(range(len(classes))):
        raise ModelManifestError("taxonomy class IDs must be ordered and contiguous from zero")
    if len({item.class_name for item in classes}) != len(classes):
        raise ModelManifestError("taxonomy display names must be unique")
    return tuple(classes)


def _installed_runtime_versions() -> dict[str, str]:
    versions = {"python": platform.python_version()}
    for package in ("ultralytics", "torch"):
        try:
            versions[package] = importlib.metadata.version(package)
        except importlib.metadata.PackageNotFoundError as exc:
            raise ModelManifestError(f"required local runtime package is missing: {package}") from exc
    return versions


def _decode_manifest(raw: bytes) -> dict[str, object]:
    def unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
        result: dict[str, object] = {}
        for key, value in pairs:
            if key in result:
                raise ModelManifestError("manifest contains a duplicate JSON key")
            result[key] = value
        return result

    def reject_constant(value: str) -> None:
        raise ModelManifestError(f"manifest contains invalid numeric constant: {value}")

    try:
        value = json.loads(
            raw.decode("utf-8"),
            object_pairs_hook=unique_object,
            parse_constant=reject_constant,
        )
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ModelManifestError("manifest is not valid UTF-8 JSON") from exc
    if not isinstance(value, dict):
        raise ModelManifestError("manifest root must be an object")
    return value


def _object(value: object, required: set[str], label: str) -> dict[str, object]:
    if not isinstance(value, dict) or set(value) != required:
        raise ModelManifestError(f"{label} fields do not match the supported manifest schema")
    return value


def _resolve_no_links(path: Path, label: str) -> Path:
    if not path.is_absolute():
        raise ModelManifestError(f"{label} must be an absolute local path")
    if ".." in path.parts:
        raise ModelManifestError(f"{label} cannot contain parent-directory traversal")
    current = Path(path.anchor)
    for part in path.parts[1:]:
        current = current / part
        is_junction = getattr(current, "is_junction", lambda: False)()
        if current.is_symlink() or is_junction:
            raise ModelManifestError(f"{label} cannot traverse a symlink or junction")
    try:
        return path.resolve(strict=True)
    except OSError as exc:
        raise ModelManifestError(f"{label} does not exist") from exc


def _path_under_root(path: Path, root: Path, label: str) -> Path:
    resolved = _resolve_no_links(path, label)
    try:
        resolved.relative_to(root)
    except ValueError as exc:
        raise ModelManifestError(f"{label} must remain inside the trusted model root") from exc
    return resolved


def _hash_read_only_snapshot(path: Path) -> str:
    try:
        before = path.stat()
        if not path.is_file() or before.st_size <= 0:
            raise ModelManifestError("checkpoint must be a nonempty regular file")
        if before.st_mode & stat.S_IWRITE:
            raise ModelManifestError("checkpoint snapshot must be read-only before validation")
        digest = hashlib.sha256()
        with path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
        after = path.stat()
    except OSError as exc:
        raise ModelManifestError("checkpoint snapshot cannot be read") from exc
    if (before.st_size, before.st_mtime_ns, before.st_ctime_ns) != (
        after.st_size,
        after.st_mtime_ns,
        after.st_ctime_ns,
    ):
        raise ModelManifestError("checkpoint changed while its digest was being verified")
    return digest.hexdigest()


def _digest(value: object, label: str) -> str:
    if not isinstance(value, str) or not _SHA256.fullmatch(value.casefold()):
        raise ModelManifestError(f"{label} must be a 64-character SHA-256 hex digest")
    return value.casefold()


def _identifier(value: object, label: str, pattern: re.Pattern[str]) -> str:
    text = _string(value, label)
    if not pattern.fullmatch(text):
        raise ModelManifestError(f"{label} is not a supported identifier")
    return text


def _string(value: object, label: str) -> str:
    if not isinstance(value, str) or not value:
        raise ModelManifestError(f"{label} must be nonempty text")
    return value


def _finite_number(value: object, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ModelManifestError(f"{label} must be a finite number")
    try:
        numeric = float(value)
    except OverflowError as exc:
        raise ModelManifestError(f"{label} must be a finite number") from exc
    if not math.isfinite(numeric):
        raise ModelManifestError(f"{label} must be a finite number")
    return numeric


def _timestamp(value: object) -> datetime:
    text = _string(value, "published_at")
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ModelManifestError("published_at must be a timezone-aware ISO timestamp") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ModelManifestError("published_at must be a timezone-aware ISO timestamp")
    return parsed


def _sha256(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


__all__ = [
    "ModelClass",
    "ModelManifestError",
    "PublishedModelManifest",
    "build_local_yolo_detector",
    "load_published_model_manifest",
]
