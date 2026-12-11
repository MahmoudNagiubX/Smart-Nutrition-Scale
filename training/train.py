from __future__ import annotations

import argparse
import importlib
import json
import os
from pathlib import Path
import socket
import sys
from unittest.mock import patch

from training.augmentation.camera_training import install_camera_photometric_augmentation
from training.class_weights import install_training_class_weights
from training.config import ConfigurationError, TrainingConfig, TrainingPlan, _no_reparse_points, validate_training_config


_OFFLINE_ENV = {
    "HF_HUB_OFFLINE": "1",
    "TRANSFORMERS_OFFLINE": "1",
    "YOLO_OFFLINE": "1",
    "ULTRALYTICS_OFFLINE": "true",
    "YOLO_AUTOINSTALL": "false",
    "WANDB_DISABLED": "true",
    "DO_NOT_TRACK": "1",
}


def run_training(config: TrainingConfig, *, plan: TrainingPlan | None = None) -> Path:
    if os.environ.get("SMARTNUTRI_ALLOW_TRAINING") != "1":
        raise ConfigurationError("actual training requires SMARTNUTRI_ALLOW_TRAINING=1")
    if plan is None:
        plan = validate_training_config(config)
    if plan.run_gates:
        raise ConfigurationError("training is gated: " + "; ".join(plan.run_gates))
    _no_reparse_points(config.output_dir.parent)
    output_dir = config.output_dir.parent.resolve(strict=True) / config.output_dir.name
    if output_dir.exists() or output_dir.is_symlink() or (hasattr(output_dir, "is_junction") and output_dir.is_junction()):
        raise ConfigurationError("training output directory must remain new until execution")
    def deny_network(*_args: object, **_kwargs: object) -> None:
        raise OSError("network access is blocked by the local training harness")

    with (
        patch.dict(os.environ, _OFFLINE_ENV),
        patch.object(socket.socket, "connect", side_effect=deny_network),
        patch.object(socket.socket, "connect_ex", side_effect=deny_network),
        patch.object(socket.socket, "sendto", side_effect=deny_network),
        patch.object(socket, "create_connection", side_effect=deny_network),
    ):
        try:
            torch = importlib.import_module("torch")
            if not torch.cuda.is_available():
                raise ConfigurationError("CUDA device 0 is unavailable; refusing a CPU training run")
            device_name = torch.cuda.get_device_name(0)
            if "4050" not in device_name:
                raise ConfigurationError(f"expected the approved RTX 4050, found {device_name}")
            ultralytics = importlib.import_module("ultralytics")
            settings = getattr(ultralytics, "settings", None)
            if settings is not None:
                for key in ("sync", "clearml", "comet", "dvc", "mlflow", "raytune", "wandb", "tensorboard"):
                    settings[key] = False
            model = ultralytics.YOLO(str(config.checkpoint_path))
            model.add_callback("on_train_start", install_camera_photometric_augmentation)
            model.add_callback("on_train_start", install_training_class_weights)
            model.train(
                data=str(config.data_yaml),
                imgsz=config.image_size,
                epochs=config.epochs,
                patience=config.patience,
                batch=config.batch,
                seed=config.seed,
                amp=config.amp,
                plots=False,
                project=str(output_dir.parent),
                name=output_dir.name,
                exist_ok=False,
                device=0,
                workers=0,
                cache=False,
                degrees=5.0,
                translate=0.1,
                scale=0.4,
                hsv_h=0.01,
                hsv_s=0.4,
                hsv_v=0.25,
                mosaic=0.8,
                close_mosaic=10,
                mixup=0.0,
            )
        except ConfigurationError:
            raise
        except Exception as exc:
            raise ConfigurationError(f"local offline training failed: {type(exc).__name__}") from exc
    return output_dir


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Local-only, hash-pinned YOLO26s training harness")
    parser.add_argument("--config", type=Path, required=True, help="local JSON training config")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dry-run", action="store_true", help="validate paths, hashes, taxonomy, storage, and execution gates without importing Ultralytics")
    mode.add_argument("--run", action="store_true", help="run training only when every gate passes and SMARTNUTRI_ALLOW_TRAINING=1")
    args = parser.parse_args(argv)
    try:
        document = json.loads(args.config.read_text(encoding="utf-8"))
        config = TrainingConfig.from_dict(document)
        plan = validate_training_config(config)
        if args.dry_run:
            print(
                json.dumps(
                    {
                        "validation": "PASS",
                        "mode": "DRY_RUN",
                        "model_family": config.model_family,
                        "checkpoint_sha256": plan.checkpoint_sha256,
                        "data_yaml_sha256": plan.data_yaml_sha256,
                        "manifest_sha256": plan.manifest_sha256,
                        "taxonomy_version": plan.taxonomy_version,
                        "sample_count": plan.sample_count,
                        "split_distribution": plan.split_distribution,
                        "image_hashes_verified": plan.image_hashes_verified,
                        "ultralytics_version": plan.ultralytics_version,
                        "execution_ready": plan.execution_ready,
                        "run_gates": plan.run_gates,
                        "output_dir": str(config.output_dir),
                    },
                    sort_keys=True,
                    indent=2,
                )
            )
            return 0
        if os.environ.get("SMARTNUTRI_ALLOW_TRAINING") != "1":
            raise ConfigurationError("actual training requires SMARTNUTRI_ALLOW_TRAINING=1 in addition to all verified gates")
        output = run_training(config, plan=plan)
        print(json.dumps({"training_status": "COMPLETED", "output_dir": str(output)}, sort_keys=True))
        return 0
    except (ConfigurationError, OSError, json.JSONDecodeError, TypeError, ValueError) as exc:
        print(f"training refused: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
