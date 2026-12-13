from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import stat

import pytest

from backend.model_handoff import (
    ModelManifestError,
    _ASSISTED_DEMO_PROFILE,
    _ASSISTED_DEMO_PROFILE_SHA256,
    build_approved_assisted_demo_detector,
    build_local_yolo_detector,
    load_published_model_manifest,
)


RUNTIME = {
    "python": "3.12.10",
    "ultralytics": "8.4.230",
    "torch": "2.11.0+cu128",
}
TAXONOMY_SHA256 = "a" * 64


def _sha256(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _write_manifest(root: Path, *, overrides: dict | None = None) -> tuple[Path, str]:
    model_dir = root / "food-model-1"
    model_dir.mkdir(parents=True, exist_ok=True)
    checkpoint_bytes = b"test-only immutable checkpoint bytes"
    checkpoint_digest = _sha256(checkpoint_bytes)
    checkpoint = model_dir / f"snapshot-{checkpoint_digest}.pt"
    if checkpoint.exists():
        os.chmod(checkpoint, stat.S_IREAD | stat.S_IWRITE)
    checkpoint.write_bytes(checkpoint_bytes)
    os.chmod(checkpoint, stat.S_IREAD)
    value = {
        "schema_version": 1,
        "model_id": "food-model-1",
        "architecture": "yolo26s",
        "checkpoint_path": str(checkpoint.resolve()),
        "checkpoint_sha256": checkpoint_digest,
        "runtime_compatibility": dict(RUNTIME),
        "taxonomy": {
            "version": "reviewed-food-taxonomy-v1",
            "sha256": TAXONOMY_SHA256,
            "classes": [
                {"class_id": 0, "class_name": "Apple", "canonical_food_id": "apple"},
                {"class_id": 1, "class_name": "Banana", "canonical_food_id": "banana"},
            ],
        },
        "input": {
            "size": 640,
            "preprocessing_profile": "bounded-adaptive-v1",
            "preprocessing_config_sha256": "b" * 64,
        },
        "thresholds": {
            "confidence": 0.35,
            "unknown_rejection": {
                "policy": "unassigned_below_minimum_confidence",
                "minimum_confidence": 0.35,
            },
        },
        "training_data_manifest_sha256": "c" * 64,
        "evaluation": {"status": "passed", "report_sha256": "d" * 64},
        "publication": {
            "status": "published",
            "immutable_snapshot": True,
            "published_at": "2026-12-11T10:00:00Z",
        },
    }
    if overrides:
        value.update(overrides)
    manifest = model_dir / "manifest.json"
    manifest.write_text(json.dumps(value, sort_keys=True), encoding="utf-8")
    raw = manifest.read_bytes()
    return manifest, _sha256(raw)


def _load(root: Path, manifest: Path, digest: str, *, taxonomy_sha256: str = TAXONOMY_SHA256):
    return load_published_model_manifest(
        manifest,
        trusted_root=root,
        expected_manifest_sha256=digest,
        expected_taxonomy_sha256=taxonomy_sha256,
        installed_runtime=RUNTIME,
    )


def test_manifest_verifies_pinned_read_only_artifact_without_loading_it(tmp_path):
    manifest_path, manifest_digest = _write_manifest(tmp_path)

    manifest = _load(tmp_path, manifest_path, manifest_digest)

    assert manifest.model_id == "food-model-1"
    assert manifest.architecture == "yolo26s"
    assert manifest.taxonomy_version == "reviewed-food-taxonomy-v1"
    assert manifest.class_map == {0: "apple", 1: "banana"}
    assert manifest.class_names == {0: "Apple", 1: "Banana"}
    assert manifest.input_size == 640
    assert manifest.checkpoint_path.is_file()


def test_manifest_requires_owner_pinned_digest_and_taxonomy(tmp_path):
    manifest_path, _digest = _write_manifest(tmp_path)

    with pytest.raises(ModelManifestError, match="does not match the owner pin"):
        load_published_model_manifest(
            manifest_path,
            trusted_root=tmp_path,
            expected_manifest_sha256="0" * 64,
            expected_taxonomy_sha256=TAXONOMY_SHA256,
            installed_runtime=RUNTIME,
        )

    with pytest.raises(ModelManifestError, match="taxonomy SHA-256"):
        _load(tmp_path, manifest_path, _digest, taxonomy_sha256="e" * 64)

    with pytest.raises(ModelManifestError, match="installed runtime"):
        load_published_model_manifest(
            manifest_path,
            trusted_root=tmp_path,
            expected_manifest_sha256=_digest,
            expected_taxonomy_sha256=TAXONOMY_SHA256,
            installed_runtime={},
        )


def test_manifest_rejects_parent_traversal_path(tmp_path):
    manifest_path, digest = _write_manifest(tmp_path)
    traversing_path = manifest_path.parent / ".." / manifest_path.name

    with pytest.raises(ModelManifestError, match="parent-directory traversal"):
        _load(tmp_path, traversing_path, digest)


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"schema_version": 2}, "schema version"),
        ({"architecture": "unknown-format"}, "architecture"),
        ({"evaluation": {"status": "pending", "report_sha256": "d" * 64}}, "evaluation"),
        (
            {"publication": {"status": "draft", "immutable_snapshot": True, "published_at": "2026-12-11T10:00:00Z"}},
            "published immutable",
        ),
        (
            {"runtime_compatibility": {**RUNTIME, "torch": "0.0.0"}},
            "runtime compatibility",
        ),
        (
            {
                "taxonomy": {
                    "version": "reviewed-food-taxonomy-v1",
                    "sha256": TAXONOMY_SHA256,
                    "classes": [
                        {"class_id": 1, "class_name": "Apple", "canonical_food_id": "apple"},
                        {"class_id": 0, "class_name": "Banana", "canonical_food_id": "banana"},
                    ],
                }
            },
            "ordered and contiguous",
        ),
        ({"input": {"size": 641, "preprocessing_profile": "bounded-adaptive-v1", "preprocessing_config_sha256": "b" * 64}}, "input size"),
    ],
)
def test_manifest_rejects_incompatible_handoff(tmp_path, overrides, message):
    manifest_path, digest = _write_manifest(tmp_path, overrides=overrides)

    with pytest.raises(ModelManifestError, match=message):
        _load(tmp_path, manifest_path, digest)


def test_manifest_rejects_mutable_checkpoint_alias(tmp_path):
    model_dir = tmp_path / "food-model-1"
    model_dir.mkdir()
    checkpoint_bytes = b"test-only checkpoint"
    checkpoint = model_dir / "best.pt"
    checkpoint.write_bytes(checkpoint_bytes)
    os.chmod(checkpoint, stat.S_IREAD)
    manifest_path, digest = _write_manifest(
        tmp_path,
        overrides={
            "checkpoint_path": str(checkpoint.resolve()),
            "checkpoint_sha256": _sha256(checkpoint_bytes),
        },
    )

    with pytest.raises(ModelManifestError, match="immutable snapshot filename"):
        _load(tmp_path, manifest_path, digest)


def test_detector_construction_requires_a_separate_checkpoint_approval(
    tmp_path, monkeypatch
):
    manifest_path, digest = _write_manifest(tmp_path)
    manifest = _load(tmp_path, manifest_path, digest)

    with pytest.raises(ModelManifestError, match="explicit checkpoint approval"):
        build_local_yolo_detector(
            manifest,
            checkpoint_load_approved=False,
            scan_session_active=False,
        )

    import computer_vision.detection.yolo_adapter as yolo_adapter

    class FakeDetector:
        def __init__(self, *args, **kwargs):
            self.args = args
            self.kwargs = kwargs
            self.loaded = False

        def _load_model(self):
            self.loaded = True

    monkeypatch.setattr(yolo_adapter, "LocalYoloDetector", FakeDetector)
    with pytest.raises(ModelManifestError, match="no scan session is active"):
        build_local_yolo_detector(
            manifest,
            checkpoint_load_approved=True,
            scan_session_active=True,
        )
    detector = build_local_yolo_detector(
        manifest,
        checkpoint_load_approved=True,
        scan_session_active=False,
    )
    assert detector.loaded is True
    assert detector.kwargs["trusted_checkpoint"] is True
    assert detector.kwargs["expected_ultralytics_version"] == RUNTIME["ultralytics"]


def test_manifest_rejects_checkpoint_outside_trusted_root_and_hash_mismatch(tmp_path):
    outside = tmp_path / "outside.pt"
    outside_bytes = b"outside snapshot"
    outside.write_bytes(outside_bytes)
    os.chmod(outside, stat.S_IREAD)
    root = tmp_path / "trusted-models"
    root.mkdir()
    manifest_path, digest = _write_manifest(
        root,
        overrides={"checkpoint_path": str(outside.resolve())},
    )
    with pytest.raises(ModelManifestError, match="inside the trusted model root"):
        _load(root, manifest_path, digest)

    manifest_path, _digest = _write_manifest(root)
    wrong_digest = "f" * 64
    wrong_checkpoint = root / "food-model-1" / f"snapshot-{wrong_digest}.pt"
    wrong_checkpoint.write_bytes(b"not the declared checkpoint hash")
    os.chmod(wrong_checkpoint, stat.S_IREAD)
    manifest_data = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest_data["checkpoint_path"] = str(wrong_checkpoint.resolve())
    manifest_data["checkpoint_sha256"] = wrong_digest
    raw = json.dumps(manifest_data, sort_keys=True).encode("utf-8")
    manifest_path.write_bytes(raw)
    digest = _sha256(raw)
    with pytest.raises(ModelManifestError, match="checkpoint SHA-256"):
        _load(root, manifest_path, digest)


def test_manifest_rejects_writable_snapshot(tmp_path):
    manifest_path, digest = _write_manifest(tmp_path)
    checkpoint = tmp_path / "food-model-1" / next(
        item.name
        for item in (tmp_path / "food-model-1").iterdir()
        if item.suffix == ".pt"
    )
    os.chmod(checkpoint, stat.S_IREAD | stat.S_IWRITE)

    with pytest.raises(ModelManifestError, match="must be read-only"):
        _load(tmp_path, manifest_path, digest)


def test_assisted_demo_requires_explicit_approval_and_idle_scan() -> None:
    with pytest.raises(ModelManifestError, match="explicit assisted-demo checkpoint approval"):
        build_approved_assisted_demo_detector(
            checkpoint_load_approved=False,
            scan_session_active=False,
        )
    with pytest.raises(ModelManifestError, match="only before a scan session"):
        build_approved_assisted_demo_detector(
            checkpoint_load_approved=True,
            scan_session_active=True,
        )


def test_oiv7_demo_requires_explicit_approval_and_physical_selection() -> None:
    from backend.model_handoff import build_approved_oiv7_demo_runtime

    with pytest.raises(ModelManifestError, match="explicit OIV7 assisted-demo checkpoint approval"):
        build_approved_oiv7_demo_runtime(
            checkpoint_load_approved=False,
            scan_session_active=False,
        )
    with pytest.raises(ModelManifestError, match="only before a scan session"):
        build_approved_oiv7_demo_runtime(
            checkpoint_load_approved=True,
            scan_session_active=True,
        )
    with pytest.raises(ModelManifestError, match="has not passed the required physical selection checks"):
        build_approved_oiv7_demo_runtime(
            checkpoint_load_approved=True,
            scan_session_active=False,
        )


def test_assisted_demo_rejects_a_modified_pinned_profile(tmp_path: Path) -> None:
    repo_root = Path(__file__).resolve().parents[2]
    source = repo_root / _ASSISTED_DEMO_PROFILE
    raw = source.read_bytes()
    assert _sha256(raw) == _ASSISTED_DEMO_PROFILE_SHA256
    profile_path = tmp_path / _ASSISTED_DEMO_PROFILE
    profile_path.parent.mkdir(parents=True)
    profile_path.write_bytes(raw + b"\n")

    with pytest.raises(ModelManifestError, match="approved immutable version"):
        build_approved_assisted_demo_detector(
            checkpoint_load_approved=True,
            scan_session_active=False,
            project_root=tmp_path,
        )
