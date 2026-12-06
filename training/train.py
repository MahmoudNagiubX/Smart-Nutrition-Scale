from __future__ import annotations

import argparse
import importlib
import json
import os
from pathlib import Path
import sys
from unittest.mock import patch

from training.config import ConfigurationError, TrainingConfig, _no_reparse_points, validate_training_config


_OFFLINE_ENV = {
    "HF_HUB_OFFLINE": "1",
    "TRANSFORMERS_OFFLINE": "1",
    "ULTRALYTICS_OFFLINE": "true",
    "YOLO_AUTOINSTALL": "false",
    "WANDB_DISABLED": "true",
    "DO_NOT_TRACK": "1",
}


def run_training(config: TrainingConfig) -> Path:
    if os.environ.get("SMARTNUTRI_ALLOW_TRAINING") != "1":
        raise ConfigurationError("actual training requires SMARTNUTRI_ALLOW_TRAINING=1")
    plan = validate_training_config(config)
    if plan.run_gates:
        raise ConfigurationError("training is gated: " + "; ".join(plan.run_gates))
    _no_reparse_points(config.output_dir.parent)
    output_dir = config.output_dir.parent.resolve(strict=True) / config.output_dir.name
    if output_dir.exists() or output_dir.is_symlink() or (hasattr(output_dir, "is_junction") and output_dir.is_junction()):
        raise ConfigurationError("training output directory must remain new until execution")
    with patch.dict(os.environ, _OFFLINE_ENV):
        try:
            ultralytics = importlib.import_module("ultralytics")
            model = ultralytics.YOLO(str(config.checkpoint_path))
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
                workers=0,
            )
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
        output = run_training(config)
        print(json.dumps({"training_status": "COMPLETED", "output_dir": str(output)}, sort_keys=True))
        return 0
    except (ConfigurationError, OSError, json.JSONDecodeError, TypeError, ValueError) as exc:
        print(f"training refused: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
