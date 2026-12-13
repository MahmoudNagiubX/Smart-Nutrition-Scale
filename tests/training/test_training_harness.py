from __future__ import annotations

from datetime import datetime, timezone
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
import socket
from pathlib import Path
from importlib import metadata
import threading
import time
from types import SimpleNamespace

import cv2
import numpy as np
import pytest
import torch

from training import config as config_module
from training.augmentation import benchmark as benchmark_module
from computer_vision.detection.contracts import ModelUnavailableError
from computer_vision.detection.yolo_adapter import LocalYoloDetector
from computer_vision.preprocessing.pipeline import FrameTransform, ProcessingResult
from training.augmentation.benchmark import CorruptionVariant, generate_corruption_benchmark
from training.config import (
    ConfigurationError,
    EvaluationCondition,
    EvaluationConfig,
    TrainingConfig,
    validate_evaluation_config,
    validate_training_config,
)
from training.evaluate import summarize_validation_result
from training.augmentation.corruptions import corrupt_image
import training.evaluation_analysis as evaluation_analysis_module
from training.augmentation.camera_training import (
    CameraPhotometricAugmentation,
    install_camera_photometric_augmentation,
)
from training.class_weights import inverse_sqrt_class_weights, install_training_class_weights
import training.train as train_module
import training.evaluate as evaluate_module


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def create_taxonomy(path: Path) -> str:
    value = {
        "version": "fixture-taxonomy-v1",
        "status": "ready",
        "canonical_classes": [{"food_id": "apple", "display_name": "Apple"}],
        "source_mappings": [{"source": "fixture", "source_class_id": 1, "canonical_food_id": "apple"}],
    }
    path.write_text(json.dumps(value), encoding="utf-8")
    return sha256(path)


def write_manifest(root: Path, *, split: str, sample_id: str, image_bytes: bytes, label_text: str) -> tuple[Path, str]:
    image_path = root / "images" / split / f"{sample_id}.jpg"
    label_path = root / "labels" / split / f"{sample_id}.txt"
    image_path.parent.mkdir(parents=True, exist_ok=True)
    label_path.parent.mkdir(parents=True, exist_ok=True)
    image_path.write_bytes(image_bytes)
    label_path.write_text(label_text, encoding="utf-8")
    row = {
        "source": "fixture",
        "source_version": "1",
        "sample_id": sample_id,
        "source_relative_image_path": f"{sample_id}.jpg",
        "source_split": split,
        "group_id": None,
        "annotation_completeness": "complete",
        "verified_negative": False,
        "annotations_reviewed": True,
        "annotation_provenance": ["source_bbox"],
        "image": image_path.relative_to(root).as_posix(),
        "split": split,
        "sha256": hashlib.sha256(image_bytes).hexdigest(),
        "taxonomy_version": "fixture-taxonomy-v1",
        "label_file": label_path.relative_to(root).as_posix(),
        "annotation_sha256": sha256(label_path),
    }
    manifest_path = root / "manifest.jsonl"
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    with manifest_path.open("a", encoding="utf-8", newline="\n") as stream:
        stream.write(json.dumps(row, sort_keys=True, separators=(",", ":")) + "\n")
    return manifest_path, sha256(manifest_path)


def make_training_assets(tmp_path: Path) -> tuple[TrainingConfig, dict[str, Path]]:
    dataset_root = tmp_path / "dataset"
    dataset_root.mkdir()
    taxonomy_path = tmp_path / "taxonomy.json"
    taxonomy_digest = create_taxonomy(taxonomy_path)
    labels = "0 0.5 0.5 0.25 0.25\n"
    manifest_path, _ = write_manifest(dataset_root, split="train", sample_id="train-1", image_bytes=b"fixture-train", label_text=labels)
    write_manifest(dataset_root, split="val", sample_id="val-1", image_bytes=b"fixture-val", label_text=labels)
    manifest_digest = sha256(manifest_path)
    data_yaml = dataset_root / "data.yaml"
    data_yaml.write_text(f"path: {json.dumps(str(dataset_root))}\ntrain: images/train\nval: images/val\nnc: 1\nnames: [\"Apple\"]\n", encoding="utf-8")
    checkpoint = tmp_path / "yolo26s.pt"
    checkpoint.write_bytes(b"trusted fixture checkpoint placeholder")
    output_parent = tmp_path / "runs"
    output_parent.mkdir()
    config = TrainingConfig(
        model_family="yolo26s",
        checkpoint_path=checkpoint,
        checkpoint_sha256=sha256(checkpoint),
        trusted_checkpoint=True,
        data_yaml=data_yaml,
        data_yaml_sha256=sha256(data_yaml),
        manifest_path=manifest_path,
        manifest_sha256=manifest_digest,
        taxonomy_path=taxonomy_path,
        taxonomy_sha256=taxonomy_digest,
        taxonomy_version="fixture-taxonomy-v1",
        output_dir=output_parent / "train-1",
        disk_budget_bytes=10_000,
        seed=17,
        image_size=640,
        epochs=10,
        patience=3,
        batch="auto",
        amp=True,
        dataset_rights_reviewed=True,
        model_rights_reviewed=True,
        accelerator_smoke_verified=True,
        verify_image_hashes=True,
        expected_ultralytics_version="8.4.230",
    )
    return config, {"dataset": dataset_root, "taxonomy": taxonomy_path, "checkpoint": checkpoint, "output_parent": output_parent}


def test_training_dry_run_validates_local_inputs_without_ultralytics_import(tmp_path: Path) -> None:
    config, _ = make_training_assets(tmp_path)
    plan = validate_training_config(config)
    assert plan.manifest_sha256 == config.manifest_sha256
    assert plan.taxonomy_version == "fixture-taxonomy-v1"
    assert plan.sample_count == 2
    assert isinstance(plan.run_gates, tuple)
    assert not config.output_dir.exists()
    assert plan.ultralytics_version == "8.4.230"
    assert not any("ultralytics is not installed" in gate for gate in plan.run_gates)
    assert not any("does not match expected" in gate for gate in plan.run_gates)


def test_training_cli_dry_run_never_imports_ultralytics(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    config, _ = make_training_assets(tmp_path)
    config_path = tmp_path / "training.json"
    config_path.write_text(json.dumps(config.to_dict()), encoding="utf-8")
    monkeypatch.setattr(train_module.importlib, "import_module", lambda _name: pytest.fail("dry-run attempted framework import"))
    assert train_module.main(["--config", str(config_path), "--dry-run"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["mode"] == "DRY_RUN"
    assert report["ultralytics_version"] == "8.4.230"
    assert report["execution_ready"] is True


def test_training_cli_reuses_its_validated_plan_for_the_run(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    config, _ = make_training_assets(tmp_path)
    config_path = tmp_path / "training.json"
    config_path.write_text(json.dumps(config.to_dict()), encoding="utf-8")
    plan = SimpleNamespace(run_gates=())
    validations: list[TrainingConfig] = []
    captured: dict[str, object] = {}
    monkeypatch.setenv("SMARTNUTRI_ALLOW_TRAINING", "1")
    monkeypatch.setattr(
        train_module,
        "validate_training_config",
        lambda value: validations.append(value) or plan,
    )
    monkeypatch.setattr(
        train_module,
        "run_training",
        lambda value, *, plan: captured.update(config=value, plan=plan) or value.output_dir,
    )

    assert train_module.main(["--config", str(config_path), "--run"]) == 0
    assert len(validations) == 1
    assert captured == {"config": config, "plan": plan}
    assert json.loads(capsys.readouterr().out)["training_status"] == "COMPLETED"


def test_direct_training_runner_requires_explicit_environment_gate(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    config, _ = make_training_assets(tmp_path)
    monkeypatch.delenv("SMARTNUTRI_ALLOW_TRAINING", raising=False)
    monkeypatch.setattr(train_module.importlib, "import_module", lambda _name: pytest.fail("training imported Ultralytics before permission gate"))
    with pytest.raises(ConfigurationError, match="SMARTNUTRI_ALLOW_TRAINING=1"):
        train_module.run_training(config)


def test_training_run_is_explicitly_cuda0_offline_and_disables_trackers(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    config, _ = make_training_assets(tmp_path)
    monkeypatch.setenv("SMARTNUTRI_ALLOW_TRAINING", "1")
    captured: dict[str, object] = {}

    class FakeModel:
        def __init__(self) -> None:
            self.trainer = SimpleNamespace(epoch=-1)

        def add_callback(self, event: str, callback: object) -> None:
            captured.setdefault("callbacks", []).append((event, callback))  # type: ignore[union-attr]

        def train(self, **kwargs: object) -> None:
            captured["train_kwargs"] = kwargs
            captured["offline"] = os.environ.get("YOLO_OFFLINE")
            Path(str(kwargs["project"]), str(kwargs["name"])).mkdir()
            with socket.socket() as stream:
                with pytest.raises(OSError, match="network access is blocked"):
                    stream.connect(("127.0.0.1", 9))

    ultralytics = SimpleNamespace(
        settings={key: True for key in ("sync", "clearml", "comet", "dvc", "mlflow", "raytune", "wandb", "tensorboard")},
        YOLO=lambda _path: FakeModel(),
    )
    modules = {
        "torch": SimpleNamespace(
            cuda=SimpleNamespace(
                is_available=lambda: True,
                get_device_name=lambda _index: "NVIDIA GeForce RTX 4050 Laptop GPU",
            )
        ),
        "ultralytics": ultralytics,
    }
    monkeypatch.setattr(train_module.importlib, "import_module", modules.__getitem__)

    output = train_module.run_training(config)

    kwargs = captured["train_kwargs"]
    assert output == config.output_dir
    assert kwargs["device"] == 0  # type: ignore[index]
    assert kwargs["workers"] == 0  # type: ignore[index]
    assert kwargs["cache"] is False  # type: ignore[index]
    assert kwargs["degrees"] == 5.0  # type: ignore[index]
    assert kwargs["hsv_h"] == 0.01  # type: ignore[index]
    assert kwargs["mosaic"] == 0.8  # type: ignore[index]
    callbacks = captured["callbacks"]
    assert callbacks[:2] == [
        ("on_train_start", install_camera_photometric_augmentation),
        ("on_train_start", install_training_class_weights),
    ]
    assert [event for event, _ in callbacks] == [
        "on_train_start",
        "on_train_start",
        "on_train_start",
        "on_train_epoch_start",
        "on_train_batch_end",
        "on_fit_epoch_end",
    ]
    assert captured["offline"] == "1"
    assert all(value is False for value in ultralytics.settings.values())


def test_training_overrides_are_validated_and_applied_without_changing_defaults(tmp_path: Path) -> None:
    config, _ = make_training_assets(tmp_path)
    overrides = {
        "optimizer": "MuSGD",
        "lr0": 0.0003,
        "lrf": 0.5,
        "cos_lr": True,
        "warmup_epochs": 1.0,
        "mosaic": 0.4,
        "close_mosaic": 5,
    }
    configured = TrainingConfig(**{**config.__dict__, "training_overrides": overrides})
    kwargs = train_module._training_kwargs(configured, configured.output_dir)
    assert kwargs["optimizer"] == "MuSGD"
    assert kwargs["lr0"] == 0.0003
    assert kwargs["lrf"] == 0.5
    assert kwargs["cos_lr"] is True
    assert kwargs["warmup_epochs"] == 1.0
    assert kwargs["mosaic"] == 0.4
    assert kwargs["close_mosaic"] == 5
    assert kwargs["hsv_s"] == 0.4
    assert kwargs["hsv_v"] == 0.25
    assert kwargs["mixup"] == 0.0
    resume_kwargs = train_module._training_kwargs(
        configured,
        configured.output_dir,
        resume_from=configured.checkpoint_path,
    )
    assert resume_kwargs["resume"] == str(configured.checkpoint_path)
    assert resume_kwargs["save_dir"] == str(configured.output_dir)


@pytest.mark.parametrize(
    "overrides, message",
    [
        ({"optimizer": "auto"}, "must remain MuSGD"),
        ({"lr0": 0.1}, "lr0 must be in"),
        ({"mosaic": True}, "mosaic must be a finite number"),
        ({"cos_lr": 1}, "cos_lr must be boolean"),
        ({"close_mosaic": 21}, "close_mosaic must be an integer"),
        ({"cls": 1.0}, "unsupported training overrides"),
    ],
)
def test_training_overrides_reject_unsupported_or_unsafe_values(
    tmp_path: Path,
    overrides: dict[str, object],
    message: str,
) -> None:
    config, _ = make_training_assets(tmp_path)
    with pytest.raises(ConfigurationError, match=message):
        TrainingConfig(**{**config.__dict__, "training_overrides": overrides})


def test_camera_training_corruption_preserves_box_metadata_and_clean_images() -> None:
    image = np.zeros((20, 24, 3), dtype=np.uint8)
    image[:, 12:] = 255
    instances = object()
    clean_labels = {"img": image, "instances": instances, "cls": np.array([[0]], dtype=np.float32)}
    clean = CameraPhotometricAugmentation(seed=17, blur_probability=0.0, noise_probability=0.0)
    assert clean(clean_labels) is clean_labels
    assert clean_labels["img"] is image

    noisy_labels = {"img": image.copy(), "instances": instances, "cls": np.array([[0]], dtype=np.float32)}
    noisy = CameraPhotometricAugmentation(seed=17, blur_probability=0.0, noise_probability=1.0)
    result = noisy(noisy_labels)
    assert result["instances"] is instances
    assert result["img"].shape == image.shape
    assert result["img"].dtype == np.uint8
    assert not np.array_equal(result["img"], image)
    assert noisy.metadata()["maximum_clean_probability_before_standard_yolo_augmentations"] == 0.0


def test_camera_training_corruption_installs_before_hsv_and_records_settings(tmp_path: Path) -> None:
    class RandomHSV:
        pass

    pipeline: list[object] = [object(), RandomHSV(), object()]
    trainer = SimpleNamespace(
        train_loader=SimpleNamespace(dataset=SimpleNamespace(transforms=SimpleNamespace(transforms=pipeline))),
        args=SimpleNamespace(seed=23),
        save_dir=tmp_path / "run",
    )
    install_camera_photometric_augmentation(trainer)
    assert isinstance(pipeline[1], CameraPhotometricAugmentation)
    assert isinstance(pipeline[2], RandomHSV)
    saved = json.loads((tmp_path / "run" / "camera_augmentation.json").read_text(encoding="utf-8"))
    assert saved["version"] == "smartnutri-camera-mild-v1"
    assert saved["seed"] == 23
    assert saved["maximum_clean_probability_before_standard_yolo_augmentations"] == 0.9025


def test_class_weights_are_mean_one_capped_and_ordered_by_rare_support() -> None:
    weights = inverse_sqrt_class_weights(np.array([100, 25, 1]))
    assert weights.mean() == pytest.approx(1.0)
    assert weights[2] > weights[1] > weights[0]
    assert weights.max() / weights.min() <= 3.0
    with pytest.raises(ValueError, match="positive training support"):
        inverse_sqrt_class_weights(np.array([4, 0, 2]))


def test_training_installs_and_records_support_derived_class_weights(tmp_path: Path) -> None:
    labels = [
        {"cls": np.array([[0], [0], [0]], dtype=np.float32)},
        {"cls": np.array([[0], [1]], dtype=np.float32)},
        {"cls": np.array([[1]], dtype=np.float32)},
    ]
    trainer = SimpleNamespace(
        train_loader=SimpleNamespace(dataset=SimpleNamespace(labels=labels)),
        data={"names": {0: "Apple", 1: "Pear"}},
        model=SimpleNamespace(),
        save_dir=tmp_path / "run",
    )
    install_training_class_weights(trainer)
    assert trainer.model.class_weights.shape == (2,)
    assert trainer.model.class_weights[1] > trainer.model.class_weights[0]
    report = json.loads((tmp_path / "run" / "class_weights.json").read_text(encoding="utf-8"))
    assert report["class_support"]["0"]["instances"] == 4
    assert report["class_support"]["1"]["instances"] == 2


def test_training_config_rejects_hash_mismatch_missing_paths_and_model_names(tmp_path: Path) -> None:
    config, _ = make_training_assets(tmp_path)
    with pytest.raises(ConfigurationError, match="manifest SHA-256"):
        validate_training_config(TrainingConfig(**{**config.__dict__, "manifest_sha256": "0" * 64}))
    with pytest.raises(ConfigurationError, match="checkpoint"):
        validate_training_config(TrainingConfig(**{**config.__dict__, "checkpoint_path": tmp_path / "missing.pt"}))
    with pytest.raises(ConfigurationError, match="absolute"):
        validate_training_config(TrainingConfig(**{**config.__dict__, "checkpoint_path": Path("yolo26s.pt")}))


def test_training_preflight_detects_dataset_image_hash_drift(tmp_path: Path) -> None:
    config, paths = make_training_assets(tmp_path)
    (paths["dataset"] / "images" / "train" / "train-1.jpg").write_bytes(b"changed after export")
    with pytest.raises(ConfigurationError, match="image SHA-256 mismatch"):
        validate_training_config(config)


def test_training_preflight_rejects_nonboolean_negative_metadata(tmp_path: Path) -> None:
    config, paths = make_training_assets(tmp_path)
    manifest = paths["dataset"] / "manifest.jsonl"
    rows = [json.loads(line) for line in manifest.read_text(encoding="utf-8").splitlines()]
    rows[0]["verified_negative"] = 0
    manifest.write_text("\n".join(json.dumps(row, sort_keys=True, separators=(",", ":")) for row in rows) + "\n", encoding="utf-8")
    config.manifest_sha256 = sha256(manifest)
    with pytest.raises(ConfigurationError, match="negative-annotation status must be boolean"):
        validate_training_config(config)


def test_training_preflight_rejects_remote_optional_yaml_split(tmp_path: Path) -> None:
    config, paths = make_training_assets(tmp_path)
    data_yaml = paths["dataset"] / "data.yaml"
    data_yaml.write_text(data_yaml.read_text(encoding="utf-8") + "test: https://example.invalid/data\n", encoding="utf-8")
    config.data_yaml_sha256 = sha256(data_yaml)
    with pytest.raises(ConfigurationError, match="data YAML test path must be the local images/test directory"):
        validate_training_config(config)


def test_training_preflight_rejects_unmanifested_images_and_checks_output_parent(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    config, paths = make_training_assets(tmp_path)
    extra_image = paths["dataset"] / "images" / "train" / "unlisted.jpg"
    extra_image.write_bytes(b"extra")
    with pytest.raises(ConfigurationError, match="unmanifested"):
        validate_training_config(config)

    output_parent = tmp_path / "new-output-parent"
    output_parent.mkdir()
    checked: list[Path] = []
    monkeypatch.setattr(config_module, "_no_reparse_points", lambda path: checked.append(Path(path).absolute()))
    config_module._output_path(output_parent / "new-run", paths["dataset"])
    assert checked == [output_parent.absolute()]


def test_missing_or_untrusted_model_checkpoint_fails_before_framework_loading(tmp_path: Path) -> None:
    with pytest.raises(ModelUnavailableError, match="absolute local"):
        LocalYoloDetector(Path("yolo26s.pt"), {0: "apple"}, class_names={0: "Apple"}, taxonomy_version="v1", checkpoint_sha256="0" * 64, trusted_checkpoint=True, expected_ultralytics_version="8.4.230")
    with pytest.raises(ModelUnavailableError, match="does not exist"):
        LocalYoloDetector((tmp_path / "missing.pt").resolve(), {0: "apple"}, class_names={0: "Apple"}, taxonomy_version="v1", checkpoint_sha256="0" * 64, trusted_checkpoint=True, expected_ultralytics_version="8.4.230")
    checkpoint = tmp_path / "local.pt"
    checkpoint.write_bytes(b"fixture")
    detector = LocalYoloDetector(checkpoint.resolve(), {0: "apple"}, class_names={0: "Apple"}, taxonomy_version="v1", checkpoint_sha256=sha256(checkpoint), trusted_checkpoint=False, expected_ultralytics_version="8.4.230")
    processed = ProcessingResult(
        valid=True,
        reason=None,
        profile="standard",
        image_bgr=np.zeros((8, 8, 3), dtype=np.uint8),
        before=None,
        after=None,
        transform=FrameTransform(8, 8, 0, 0, 8, 8),
        frame_id="f1",
        event_id="e1",
        config_sha256="f" * 64,
        duration_ms=0.0,
        captured_at=datetime(2026, 12, 6, tzinfo=timezone.utc),
    )
    with pytest.raises(ModelUnavailableError, match="trusted"):
        detector.detect(processed)


def test_trusted_detector_reports_missing_runtime_without_network_fallback(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    checkpoint = tmp_path / "local.pt"
    checkpoint.write_bytes(b"fixture")
    detector = LocalYoloDetector(
        checkpoint.resolve(),
        {0: "apple"},
        class_names={0: "Apple"},
        taxonomy_version="v1",
        checkpoint_sha256=sha256(checkpoint),
        trusted_checkpoint=True,
        expected_ultralytics_version="8.4.230",
    )
    processed = ProcessingResult(
        valid=True, reason=None, profile="standard", image_bgr=np.zeros((8, 8, 3), dtype=np.uint8),
        before=None, after=None, transform=FrameTransform(8, 8, 0, 0, 8, 8), frame_id="f1", event_id="e1",
        config_sha256="f" * 64, duration_ms=0.0, captured_at=datetime(2026, 12, 6, tzinfo=timezone.utc),
    )

    def missing_package(_name: str) -> str:
        raise metadata.PackageNotFoundError

    monkeypatch.setattr("computer_vision.detection.yolo_adapter.metadata.version", missing_package)
    with pytest.raises(ModelUnavailableError, match="not installed"):
        detector.detect(processed)


def test_detector_adapter_maps_local_predictions_back_through_roi(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    checkpoint = tmp_path / "local.pt"
    checkpoint.write_bytes(b"fixture")
    predictor_options: dict[str, object] = {}
    predictor_end2end: list[bool] = []
    detector = LocalYoloDetector(
        checkpoint.resolve(),
        {0: "apple", 1: "pear"},
        class_names={0: "Apple", 1: "Pear"},
        taxonomy_version="fixture-taxonomy-v1",
        checkpoint_sha256=sha256(checkpoint),
        trusted_checkpoint=True,
        confidence_threshold=0.25,
        image_size=768,
        nms=True,
        iou_threshold=0.6,
        agnostic_nms=True,
        max_det=100,
        class_confidence_thresholds={0: 0.85, 1: 0.9},
        expected_ultralytics_version="8.4.230",
    )

    class FakeModel:
        names = {0: "Apple", 1: "Pear"}

        def __init__(self) -> None:
            self.model = SimpleNamespace(end2end=True)

        def predict(self, *, source: np.ndarray, **_kwargs: object) -> list[object]:
            predictor_options.update(_kwargs)
            predictor_end2end.append(self.model.end2end)
            assert source.flags.writeable
            source[0, 0] = 255
            boxes = SimpleNamespace(
                xyxy=np.asarray([[1.0, 2.0, 10.0, 8.0], [20.0, 4.0, 30.0, 15.0]], dtype=np.float32),
                cls=np.asarray([0, 1], dtype=np.float32),
                conf=np.asarray([0.9, 0.8], dtype=np.float32),
            )
            return [SimpleNamespace(boxes=boxes)]

    monkeypatch.setattr("computer_vision.detection.yolo_adapter.metadata.version", lambda _name: "8.4.230")
    monkeypatch.setattr("computer_vision.detection.yolo_adapter.importlib.import_module", lambda _name: SimpleNamespace(YOLO=lambda _path: FakeModel()))
    source_image = np.zeros((40, 50, 3), dtype=np.uint8)
    processed = ProcessingResult(
        valid=True, reason=None, profile="standard", image_bgr=source_image,
        before=None, after=None, transform=FrameTransform(100, 80, 10, 20, 50, 40),
        frame_id="frame-7", event_id="event-2", config_sha256="f" * 64, duration_ms=0.0,
        captured_at=datetime(2026, 12, 6, tzinfo=timezone.utc),
    )
    detections = detector.detect(processed)
    assert len(detections) == 1
    assert detections[0].canonical_food_id == "apple"
    assert detections[0].bbox_xyxy == (11.0, 22.0, 20.0, 28.0)
    assert detections[0].score == pytest.approx(0.9)
    assert detections[0].captured_at == processed.captured_at
    assert source_image[0, 0].tolist() == [0, 0, 0]
    assert predictor_options["imgsz"] == 768
    assert predictor_options["conf"] == pytest.approx(0.25)
    assert predictor_options["iou"] == pytest.approx(0.6)
    assert predictor_options["nms"] is True
    assert predictor_options["agnostic_nms"] is True
    assert predictor_options["max_det"] == 100
    assert predictor_end2end == [False]
    assert detector._model.model.end2end is True

    with pytest.raises(ModelUnavailableError, match="test-time augmentation"):
        LocalYoloDetector(
            checkpoint.resolve(),
            {0: "apple"},
            class_names={0: "Apple"},
            taxonomy_version="fixture-taxonomy-v1",
            checkpoint_sha256=sha256(checkpoint),
            trusted_checkpoint=True,
            nms=False,
            augment=True,
            expected_ultralytics_version="8.4.230",
        )


def test_detector_adapter_filters_sparse_open_images_ids_before_nms(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    checkpoint = tmp_path / "oiv7.pt"
    checkpoint.write_bytes(b"fixture")
    predictor_options: dict[str, object] = {}
    detector = LocalYoloDetector(
        checkpoint.resolve(),
        {540: "myfoodrepo-v2.1:tomato"},
        class_names={540: "Tomato"},
        taxonomy_version="myfoodrepo-v2.1-83-supported-r1",
        checkpoint_sha256=sha256(checkpoint),
        trusted_checkpoint=True,
        confidence_threshold=0.25,
        image_size=640,
        device=0,
        nms=None,
        iou_threshold=0.45,
        allowed_class_ids=frozenset({540}),
        rectangular_inference=False,
        filter_before_nms=True,
        expected_ultralytics_version="8.4.230",
    )

    class FakeModel:
        names = {10: "Apple", 210: "Fruit", 540: "Tomato"}

        def __init__(self) -> None:
            self.model = SimpleNamespace()

        def predict(self, *, source: np.ndarray, **kwargs: object) -> list[object]:
            predictor_options.update(kwargs)
            boxes = SimpleNamespace(
                xyxy=np.asarray([[1.0, 2.0, 10.0, 8.0], [12.0, 4.0, 20.0, 14.0]], dtype=np.float32),
                cls=np.asarray([540, 210], dtype=np.float32),
                conf=np.asarray([0.8, 0.99], dtype=np.float32),
            )
            return [SimpleNamespace(boxes=boxes)]

    monkeypatch.setattr("computer_vision.detection.yolo_adapter.metadata.version", lambda _name: "8.4.230")
    monkeypatch.setattr(
        "computer_vision.detection.yolo_adapter.importlib.import_module",
        lambda _name: SimpleNamespace(YOLO=lambda _path: FakeModel()),
    )
    processed = ProcessingResult(
        valid=True,
        reason=None,
        profile="standard",
        image_bgr=np.zeros((40, 50, 3), dtype=np.uint8),
        before=None,
        after=None,
        transform=FrameTransform(100, 80, 10, 20, 50, 40),
        frame_id="oiv7-frame",
        event_id="oiv7-event",
        config_sha256="f" * 64,
        duration_ms=0.0,
        captured_at=datetime(2026, 12, 13, tzinfo=timezone.utc),
    )

    detections = detector.detect(processed)

    assert len(detections) == 1
    assert detections[0].canonical_food_id == "myfoodrepo-v2.1:tomato"
    assert predictor_options["classes"] == [540]
    assert predictor_options["device"] == 0
    assert predictor_options["nms"] is None
    assert predictor_options["iou"] == pytest.approx(0.45)


def test_detector_serializes_concurrent_head_mode_inference(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    checkpoint = tmp_path / "local.pt"
    checkpoint.write_bytes(b"fixture")
    active_calls = 0
    peak_calls = 0
    call_modes: list[bool] = []
    guard = threading.Lock()

    class FakeModel:
        names = {0: "Apple"}

        def __init__(self) -> None:
            self.model = SimpleNamespace(end2end=True)

        def predict(self, **_kwargs: object) -> list[object]:
            nonlocal active_calls, peak_calls
            with guard:
                active_calls += 1
                peak_calls = max(peak_calls, active_calls)
                call_modes.append(self.model.end2end)
            time.sleep(0.03)
            with guard:
                active_calls -= 1
            return []

    monkeypatch.setattr("computer_vision.detection.yolo_adapter.metadata.version", lambda _name: "8.4.230")
    monkeypatch.setattr("computer_vision.detection.yolo_adapter.importlib.import_module", lambda _name: SimpleNamespace(YOLO=lambda _path: FakeModel()))
    detector = LocalYoloDetector(
        checkpoint.resolve(),
        {0: "apple"},
        class_names={0: "Apple"},
        taxonomy_version="fixture-taxonomy-v1",
        checkpoint_sha256=sha256(checkpoint),
        trusted_checkpoint=True,
        nms=True,
        expected_ultralytics_version="8.4.230",
    )
    processed = ProcessingResult(
        valid=True,
        reason=None,
        profile="standard",
        image_bgr=np.zeros((8, 8, 3), dtype=np.uint8),
        before=None,
        after=None,
        transform=FrameTransform(8, 8, 0, 0, 8, 8),
        frame_id="frame-1",
        event_id="event-1",
        config_sha256="f" * 64,
        duration_ms=0.0,
        captured_at=datetime(2026, 12, 6, tzinfo=timezone.utc),
    )

    with ThreadPoolExecutor(max_workers=2) as pool:
        outputs = list(pool.map(detector.detect, (processed, processed)))

    assert outputs == [(), ()]
    assert peak_calls == 1
    assert call_modes == [False, False]
    assert detector._model.model.end2end is True


def test_deterministic_corruptions_preserve_geometry_and_original_pixels() -> None:
    y, x = np.indices((24, 32))
    source = np.stack(((x * 7) % 255, (y * 9) % 255, ((x + y) * 5) % 255), axis=-1).astype(np.uint8)
    baseline = source.copy()
    result_a = corrupt_image(source, "gaussian_noise", severity=3, seed=42)
    result_b = corrupt_image(source, "gaussian_noise", severity=3, seed=42)
    assert result_a.image.shape == source.shape
    assert result_a.image.dtype == np.uint8
    assert np.array_equal(result_a.image, result_b.image)
    assert result_a.config_sha256 == result_b.config_sha256
    assert np.array_equal(source, baseline)
    assert result_a.image is not source


def test_corruption_rejects_unbounded_severity_and_unknown_operation() -> None:
    source = np.zeros((8, 8, 3), dtype=np.uint8)
    with pytest.raises(ValueError, match="severity"):
        corrupt_image(source, "gaussian_noise", severity=9, seed=1)
    with pytest.raises(ValueError, match="operation"):
        corrupt_image(source, "unknown", severity=1, seed=1)


def test_evaluation_requires_identical_sample_ids_and_annotation_hashes(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    training_config, _ = make_training_assets(tmp_path)
    condition_roots = [tmp_path / "clean", tmp_path / "corrupted"]
    condition_values = []
    for name, root, image_bytes in (
        ("clean_standard", condition_roots[0], b"clean-image"),
        ("corrupted_standard", condition_roots[1], b"corrupted-image"),
    ):
        manifest, digest = write_manifest(root, split="test", sample_id="test-1", image_bytes=image_bytes, label_text="0 0.5 0.5 0.25 0.25\n")
        data_yaml = root / "data.yaml"
        data_yaml.write_text(f"path: {json.dumps(str(root))}\ntest: images/test\nnc: 1\nnames: [\"Apple\"]\n", encoding="utf-8")
        condition_values.append({"name": name, "data_yaml": str(data_yaml), "manifest_path": str(manifest), "manifest_sha256": digest})
    evaluation_document = {
        "model": training_config.to_dict(),
        "split": "test",
        "confidence_threshold": 0.25,
        "iou_threshold": 0.5,
        "conditions": condition_values,
        "nms": True,
        "augment": True,
        "plots": True,
        "max_det": 900,
        "agnostic_nms": False,
    }
    config = EvaluationConfig.from_dict(evaluation_document)
    plan = validate_evaluation_config(config)
    assert plan.matched_sample_count == 1
    assert len(plan.conditions) == 2
    assert config.nms is True
    assert config.augment is True
    assert config.plots is True
    assert config.max_det == 900

    unsupported_tta_config = EvaluationConfig(
        training_config,
        "test",
        0.001,
        0.5,
        tuple(EvaluationCondition.from_dict(item) for item in condition_values[:1]),
        nms=False,
        augment=True,
    )
    with pytest.raises(ConfigurationError, match="test-time augmentation requires nms=true"):
        validate_evaluation_config(unsupported_tta_config)

    single_condition_config = EvaluationConfig.from_dict(
        {**evaluation_document, "conditions": condition_values[:1]}
    )
    assert len(validate_evaluation_config(single_condition_config).conditions) == 1
    assert not config.model.output_dir.exists()
    eval_path = tmp_path / "evaluation.json"
    eval_path.write_text(json.dumps(evaluation_document), encoding="utf-8")
    monkeypatch.setattr(evaluate_module.importlib, "import_module", lambda _name: pytest.fail("evaluation dry-run attempted framework import"))
    assert evaluate_module.main(["--config", str(eval_path), "--dry-run"]) == 0
    assert json.loads(capsys.readouterr().out)["matched_sample_count"] == 1

    bad_root = condition_roots[1]
    (bad_root / "labels" / "test" / "test-1.txt").write_text("0 0.4 0.5 0.25 0.25\n", encoding="utf-8")
    # Updating the declared manifest hash keeps file identity valid while changing label provenance.
    rows = [json.loads(line) for line in (bad_root / "manifest.jsonl").read_text(encoding="utf-8").splitlines()]
    rows[0]["annotation_sha256"] = sha256(bad_root / "labels" / "test" / "test-1.txt")
    (bad_root / "manifest.jsonl").write_text(json.dumps(rows[0], sort_keys=True, separators=(",", ":")) + "\n", encoding="utf-8")
    condition_values[1]["manifest_sha256"] = sha256(bad_root / "manifest.jsonl")
    bad_config = EvaluationConfig.from_dict(
        {
            "model": training_config.to_dict(),
            "split": "test",
            "confidence_threshold": 0.25,
            "iou_threshold": 0.5,
            "conditions": condition_values,
        }
    )
    with pytest.raises(ConfigurationError, match="annotation hashes"):
        validate_evaluation_config(bad_config)


def test_evaluation_output_must_be_outside_every_condition_dataset(tmp_path: Path) -> None:
    training_config, _ = make_training_assets(tmp_path)
    condition_roots = [tmp_path / "condition-a", tmp_path / "condition-b"]
    conditions = []
    for name, root in (("condition-a", condition_roots[0]), ("condition-b", condition_roots[1])):
        manifest, digest = write_manifest(root, split="test", sample_id="test-1", image_bytes=b"same", label_text="0 0.5 0.5 0.25 0.25\n")
        data_yaml = root / "data.yaml"
        data_yaml.write_text(f"path: {json.dumps(str(root))}\ntest: images/test\nnc: 1\nnames: [\"Apple\"]\n", encoding="utf-8")
        conditions.append(EvaluationCondition(name, data_yaml, manifest, digest))
    training_config.output_dir = condition_roots[0] / "evaluation-output"
    config = EvaluationConfig(training_config, "test", 0.25, 0.5, tuple(conditions), nms=True)
    with pytest.raises(ConfigurationError, match="outside every evaluation dataset"):
        validate_evaluation_config(config)


def test_evaluation_metric_summary_handles_list_names_and_missing_arrays() -> None:
    valid = SimpleNamespace(
        results_dict={"metrics/mAP50(B)": np.float32(0.75), "invalid": float("nan")},
        names=["Apple", "Pear"],
        box=SimpleNamespace(
            ap_class_index=np.asarray([1]),
            p=np.asarray([0.8]),
            r=np.asarray([0.7]),
            f1=np.asarray([0.7467]),
            ap50=np.asarray([0.72]),
            ap=np.asarray([0.55]),
        ),
        speed={"inference": np.float32(4.2)},
    )
    summary = summarize_validation_result(valid)
    assert summary["metrics"]["metrics/mAP50(B)"] == pytest.approx(0.75)
    assert summary["per_class_metrics"][0]["class_name"] == "Pear"
    assert summary["per_class_metrics_status"]["status"] == "AVAILABLE"

    incomplete = SimpleNamespace(
        results_dict={},
        names={0: "Apple"},
        box=SimpleNamespace(ap_class_index=[0], p=[], r=[], f1=[], ap50=[], ap=[]),
        speed=None,
    )
    missing_summary = summarize_validation_result(incomplete)
    assert missing_summary["per_class_metrics"] == []
    assert missing_summary["per_class_metrics_status"]["status"] == "UNAVAILABLE"
    with pytest.raises(ConfigurationError, match="checkpoint class names"):
        evaluate_module._verify_model_class_names(SimpleNamespace(names={0: "Pear"}), {0: {"food_id": "apple", "display_name": "Apple"}})


def test_tide_inspired_error_categories_separate_class_localization_duplicate_and_background() -> None:
    truth = [{"class_id": 0, "bbox_xyxy": [0.0, 0.0, 100.0, 100.0]}]
    predictions = [
        {"class_id": 0, "bbox_xyxy": [0.0, 0.0, 100.0, 100.0], "score": 0.99},
        {"class_id": 0, "bbox_xyxy": [0.0, 0.0, 100.0, 100.0], "score": 0.95},
        {"class_id": 1, "bbox_xyxy": [0.0, 0.0, 100.0, 100.0], "score": 0.9},
        {"class_id": 0, "bbox_xyxy": [50.0, 0.0, 150.0, 100.0], "score": 0.85},
        {"class_id": 1, "bbox_xyxy": [50.0, 0.0, 150.0, 100.0], "score": 0.8},
        {"class_id": 0, "bbox_xyxy": [200.0, 200.0, 300.0, 300.0], "score": 0.75},
    ]
    result = evaluate_module._error_categories(predictions, truth, 0.001, 0.5)
    assert result["counts"] == {
        "true_positive": 1,
        "class_confusion": 1,
        "localization": 1,
        "combined_classification_localization": 1,
        "duplicate": 1,
        "background_false_positive": 1,
        "missed_ground_truth": 0,
    }


@pytest.mark.parametrize(("nms_value", "expected_end2end"), ((True, False), (False, True)))
def test_evaluation_runner_records_matched_predictions_class_map_and_error_counts(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    nms_value: bool,
    expected_end2end: bool,
) -> None:
    training_config, _ = make_training_assets(tmp_path)
    image = np.zeros((24, 32, 3), dtype=np.uint8)
    ok, encoded = cv2.imencode(".jpg", image)
    assert ok
    conditions = []
    for name in ("clean_standard", "clean_adaptive"):
        root = tmp_path / name
        manifest, digest = write_manifest(
            root,
            split="test",
            sample_id="test-1",
            image_bytes=encoded.tobytes(),
            label_text="0 0.5 0.5 0.25 0.25\n",
        )
        data_yaml = root / "data.yaml"
        data_yaml.write_text(f"path: {json.dumps(str(root))}\ntest: images/test\nnc: 1\nnames: [\"Apple\"]\n", encoding="utf-8")
        conditions.append(EvaluationCondition(name, data_yaml, manifest, digest))
    config = EvaluationConfig(training_config, "test", 0.25, 0.5, tuple(conditions), nms=nms_value)
    monkeypatch.setattr(config_module.importlib.metadata, "version", lambda _name: "8.4.230")
    plan = validate_evaluation_config(config)
    assert plan.execution_ready
    monkeypatch.delenv("SMARTNUTRI_ALLOW_EVALUATION", raising=False)
    with pytest.raises(ConfigurationError, match="SMARTNUTRI_ALLOW_EVALUATION=1"):
        evaluate_module.run_evaluation(plan)
    assert not training_config.output_dir.exists()
    monkeypatch.setenv("SMARTNUTRI_ALLOW_EVALUATION", "1")

    class FakeModel:
        names = {0: "Apple"}

        def __init__(self) -> None:
            self.model = SimpleNamespace(end2end=True)
            self.end2end_seen_by_validator: bool | None = None
            self.end2end_seen_by_predictor: bool | None = None

        def val(self, **_kwargs: object) -> object:
            self.end2end_seen_by_validator = self.model.end2end
            return SimpleNamespace(
                results_dict={"metrics/mAP50(B)": 0.5},
                names=self.names,
                box=SimpleNamespace(
                    ap_class_index=np.asarray([0]), p=np.asarray([0.8]), r=np.asarray([0.7]),
                    f1=np.asarray([0.7467]), ap50=np.asarray([0.72]), ap=np.asarray([0.55]),
                ),
                speed={"inference": 3.5},
            )

        def predict(self, *, source: list[str], **_kwargs: object) -> object:
            self.end2end_seen_by_predictor = self.model.end2end
            for path in source:
                yield SimpleNamespace(
                    path=path,
                    orig_shape=(24, 32),
                    boxes=SimpleNamespace(
                        xyxy=torch.tensor([[12.0, 9.0, 20.0, 15.0]]),
                        cls=torch.tensor([0]),
                        conf=torch.tensor([0.9]),
                    ),
                )

    fake_torch = SimpleNamespace(
        cuda=SimpleNamespace(
            is_available=lambda: True,
            get_device_name=lambda _index: "NVIDIA GeForce RTX 4050 Laptop GPU",
            reset_peak_memory_stats=lambda _index: None,
            max_memory_allocated=lambda _index: 1234,
            max_memory_reserved=lambda _index: 5678,
        )
    )
    fake_model = FakeModel()
    monkeypatch.setattr(
        evaluate_module.importlib,
        "import_module",
        lambda name: fake_torch if name == "torch" else SimpleNamespace(YOLO=lambda _path: fake_model),
    )
    output = evaluate_module.run_evaluation(plan)
    summary = json.loads((output / "evaluation-summary.json").read_text(encoding="utf-8"))
    assert summary["class_map"]["0"]["food_id"] == "apple"
    assert summary["latency_method"]["units"] == "milliseconds per image"
    assert summary["conditions"][0]["metrics"]["metrics/mAP50(B)"] == pytest.approx(0.5)
    assert summary["conditions"][0]["error_categories"]["counts"]["true_positive"] == 1
    assert summary["conditions"][0]["error_categories"]["denominators"] == {"ground_truth": 1, "predictions": 1}
    assert summary["conditions"][0]["known_acceptance"]["denominator"] is None
    assert fake_model.end2end_seen_by_validator is expected_end2end
    assert fake_model.end2end_seen_by_predictor is expected_end2end
    assert fake_model.model.end2end is True
    records = (output / "predictions" / "clean_standard.jsonl").read_text(encoding="utf-8").splitlines()
    prediction_record = json.loads(records[0])
    assert prediction_record["sample_id"] == "test-1"
    assert Path(prediction_record["image_path"]).is_file()
    assert prediction_record["predictions"][0]["canonical_food_id"] == "apple"
    assert prediction_record["error_categories"]["counts"]["true_positive"] == 1


def test_evaluation_analysis_thresholds_confusion_and_artifact_generation(tmp_path: Path) -> None:
    predictions_path = tmp_path / "predictions.jsonl"
    predictions = {
        "source": "MyFoodRepo-v24",
        "sample_id": "plate-1",
        "image_path": str(tmp_path / "plate.jpg"),
        "image_width": 200,
        "image_height": 100,
        "image_context": {
            "annotation_object_count": 2,
            "mean_grayscale_luminance_0_255": 120.0,
            "grayscale_contrast_stddev_0_255": 45.0,
        },
        "ground_truth": [
            {"class_id": 0, "bbox_xyxy": [10.0, 10.0, 60.0, 60.0]},
            {"class_id": 1, "bbox_xyxy": [100.0, 10.0, 150.0, 60.0]},
        ],
        "predictions": [
            {"class_id": 0, "bbox_xyxy": [10.0, 10.0, 60.0, 60.0], "score": 0.95},
            {"class_id": 1, "bbox_xyxy": [100.0, 10.0, 150.0, 60.0], "score": 0.85},
            {"class_id": 0, "bbox_xyxy": [10.0, 10.0, 60.0, 60.0], "score": 0.65},
        ],
    }
    predictions_path.write_text(json.dumps(predictions) + "\n", encoding="utf-8")
    summary_path = tmp_path / "evaluation-summary.json"
    summary_path.write_text(
        json.dumps(
            {
                "split": "val",
                "checkpoint_sha256": "a" * 64,
                "image_size": 640,
                "class_map": {
                    "0": {"food_id": "apple", "display_name": "Apple"},
                    "1": {"food_id": "pear", "display_name": "Pear"},
                },
                "conditions": [
                    {
                        "condition": "e2e_640",
                        "prediction_records": "predictions.jsonl",
                        "per_class_metrics": [
                            {"class_id": 0, "ap50": 0.9, "ap50_95": 0.7},
                            {"class_id": 1, "ap50": 0.8, "ap50_95": 0.6},
                        ],
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    output_dir = tmp_path / "analysis"
    result = evaluation_analysis_module.analyze(
        predictions_path,
        summary_path,
        output_dir,
        condition_name="e2e_640",
        iou_threshold=0.5,
    )
    assert result["recommended_global_confidence_threshold"] == pytest.approx(0.85)
    assert result["global_operating_point"]["micro"]["precision"] == pytest.approx(1.0)
    assert result["global_operating_point"]["micro"]["recall"] == pytest.approx(1.0)
    assert result["inference_metrics_from_prediction_records"]["map50"] == pytest.approx(1.0)
    assert result["inference_metrics_from_prediction_records"]["map50_95"] == pytest.approx(1.0)
    assert result["class_specific_regularized_thresholds"]["status"] == "IN_SAMPLE_VALIDATION_CANDIDATE"
    for artifact in (
        "analysis-summary.json",
        "threshold-curves.csv",
        "per-class-performance.csv",
        "per-class-confidence-thresholds.csv",
        "confusion-matrix-iou50.csv",
        "confusion-matrix-iou50.svg",
        "precision-recall.svg",
        "precision-confidence.svg",
        "recall-confidence.svg",
        "f1-confidence.svg",
        "subgroup-recall.csv",
        "error-categories.json",
        "inference-candidate.json",
    ):
        assert (output_dir / artifact).is_file()

    test_summary_path = tmp_path / "held-out-summary.json"
    held_out_summary = json.loads(summary_path.read_text(encoding="utf-8"))
    held_out_summary["split"] = "test"
    test_summary_path.write_text(json.dumps(held_out_summary), encoding="utf-8")
    with pytest.raises(ValueError, match="frozen on selection validation"):
        evaluation_analysis_module.analyze(
            predictions_path,
            test_summary_path,
            tmp_path / "rejected-test-analysis",
            condition_name="e2e_640",
        )
    held_out_result = evaluation_analysis_module.analyze(
        predictions_path,
        test_summary_path,
        tmp_path / "held-out-analysis",
        condition_name="e2e_640",
        fixed_threshold=0.85,
    )
    assert held_out_result["recommended_global_confidence_threshold"] == pytest.approx(0.85)
    assert held_out_result["threshold_tradeoffs"]["status"] == "NOT_OPTIMIZED_ON_HELD_OUT"
    assert held_out_result["class_specific_regularized_thresholds"]["status"] == "NOT_TUNED_ON_HELD_OUT"


def test_prediction_average_precision_matches_installed_ultralytics_coco_101_point_method() -> None:
    from ultralytics.utils.metrics import compute_ap

    cases = (
        ([0.0, 0.5, 1.0], [1.0, 0.5, 0.4]),
        ([0.0, 1.0], [0.0, 0.5]),
        ([], []),
    )
    for recall, precision in cases:
        expected = float(compute_ap(recall, precision)[0])
        actual = evaluation_analysis_module._average_precision(recall, precision)
        assert actual == pytest.approx(expected, abs=1e-12)


def test_corruption_benchmark_is_bounded_matched_and_repeatable(tmp_path: Path) -> None:
    y, x = np.indices((24, 32))
    image = np.stack(((x * 7) % 255, (y * 9) % 255, ((x + y) * 5) % 255), axis=-1).astype(np.uint8)
    ok, encoded = cv2.imencode(".jpg", image)
    assert ok
    source = tmp_path / "source"
    source.mkdir()
    taxonomy_path = tmp_path / "taxonomy.json"
    create_taxonomy(taxonomy_path)
    manifest, _ = write_manifest(source, split="val", sample_id="val-1", image_bytes=encoded.tobytes(), label_text="0 0.5 0.5 0.25 0.25\n")
    variants = [
        CorruptionVariant("noise-s2", "gaussian_noise", 2),
        CorruptionVariant("rgb565-s2", "rgb565", 2),
    ]
    first = generate_corruption_benchmark(
        manifest,
        taxonomy_path,
        tmp_path / "benchmark-a",
        variants,
        split="val",
        max_samples=1,
        seed=31,
        disk_budget_bytes=1_000_000,
    )
    second = generate_corruption_benchmark(
        manifest,
        taxonomy_path,
        tmp_path / "benchmark-b",
        variants,
        split="val",
        max_samples=1,
        seed=31,
        disk_budget_bytes=1_000_000,
    )
    assert first.sample_count == second.sample_count == 1
    assert (first.output_dir / "noise-s2" / "manifest.jsonl").read_bytes() == (second.output_dir / "noise-s2" / "manifest.jsonl").read_bytes()
    records = [
        json.loads((first.output_dir / variant / "manifest.jsonl").read_text(encoding="utf-8").splitlines()[0])
        for variant in ("noise-s2", "rgb565-s2")
    ]
    repeated_noise = json.loads((second.output_dir / "noise-s2" / "manifest.jsonl").read_text(encoding="utf-8").splitlines()[0])
    assert records[0]["sample_id"] == records[1]["sample_id"] == "val-1"
    assert records[0]["annotation_sha256"] == records[1]["annotation_sha256"]
    assert records[0]["corruption"]["seed"] == repeated_noise["corruption"]["seed"]
    with pytest.raises(ConfigurationError, match="disk budget"):
        generate_corruption_benchmark(
            manifest,
            taxonomy_path,
            tmp_path / "benchmark-too-small",
            variants,
            split="val",
            max_samples=1,
            seed=31,
            disk_budget_bytes=1,
        )


def test_corruption_benchmark_requires_ready_taxonomy(tmp_path: Path) -> None:
    image = np.zeros((12, 16, 3), dtype=np.uint8)
    ok, encoded = cv2.imencode(".jpg", image)
    assert ok
    source = tmp_path / "source"
    source.mkdir()
    taxonomy_path = tmp_path / "taxonomy.json"
    create_taxonomy(taxonomy_path)
    taxonomy = json.loads(taxonomy_path.read_text(encoding="utf-8"))
    taxonomy["status"] = "pending"
    taxonomy_path.write_text(json.dumps(taxonomy), encoding="utf-8")
    manifest, _ = write_manifest(source, split="val", sample_id="val-1", image_bytes=encoded.tobytes(), label_text="0 0.5 0.5 0.25 0.25\n")
    with pytest.raises(ConfigurationError, match="ready taxonomy"):
        generate_corruption_benchmark(
            manifest,
            taxonomy_path,
            tmp_path / "benchmark",
            [CorruptionVariant("noise", "gaussian_noise", 1)],
            max_samples=1,
            seed=1,
            disk_budget_bytes=1_000_000,
        )


def test_corruption_benchmark_rejects_oversized_image_before_output(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    image = np.zeros((5, 5, 3), dtype=np.uint8)
    ok, encoded = cv2.imencode(".jpg", image)
    assert ok
    source = tmp_path / "source"
    source.mkdir()
    taxonomy_path = tmp_path / "taxonomy.json"
    create_taxonomy(taxonomy_path)
    manifest, _ = write_manifest(source, split="val", sample_id="val-1", image_bytes=encoded.tobytes(), label_text="0 0.5 0.5 0.25 0.25\n")
    output = tmp_path / "benchmark"
    monkeypatch.setattr(benchmark_module, "MAX_BENCHMARK_PIXELS", 24)
    with pytest.raises(ConfigurationError, match="pixel limit"):
        generate_corruption_benchmark(
            manifest,
            taxonomy_path,
            output,
            [CorruptionVariant("noise", "gaussian_noise", 1)],
            max_samples=1,
            seed=1,
            disk_budget_bytes=1_000_000,
        )
    assert not output.exists()
