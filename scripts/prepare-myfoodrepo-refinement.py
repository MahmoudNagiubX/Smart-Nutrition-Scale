from __future__ import annotations

import argparse
import csv
from datetime import datetime
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import statistics
import sys
from typing import Any


WORKSPACE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WORKSPACE))


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _read_rows(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    if not rows:
        raise ValueError("stage 1 results.csv has no validation rows")
    for expected, row in enumerate(rows, start=1):
        if int(row.get("epoch", "-1")) != expected:
            raise ValueError("stage 1 results.csv is not a contiguous completed-epoch history")
        for key in ("metrics/mAP50-95(B)", "metrics/mAP50(B)", "metrics/precision(B)", "metrics/recall(B)", "val/box_loss", "val/cls_loss"):
            value = float(row[key])
            if not math.isfinite(value):
                raise ValueError(f"stage 1 results.csv contains non-finite {key}")
    return rows


def _metric_summary(rows: list[dict[str, str]], lookback: int = 10) -> dict[str, object]:
    best = max(rows, key=lambda row: float(row["metrics/mAP50-95(B)"]))
    recent = rows[-min(lookback, len(rows)) :]
    x_values = list(range(len(recent)))
    y_values = [float(row["metrics/mAP50-95(B)"]) for row in recent]
    x_mean, y_mean = statistics.mean(x_values), statistics.mean(y_values)
    denominator = sum((x - x_mean) ** 2 for x in x_values)
    slope = sum((x - x_mean) * (y - y_mean) for x, y in zip(x_values, y_values)) / denominator if denominator else 0.0
    delta = y_values[-1] - y_values[0]
    return {
        "history_rows": len(rows),
        "best_epoch": int(best["epoch"]),
        "best_precision": float(best["metrics/precision(B)"]),
        "best_recall": float(best["metrics/recall(B)"]),
        "best_map50": float(best["metrics/mAP50(B)"]),
        "best_map50_95": float(best["metrics/mAP50-95(B)"]),
        "latest_epoch": int(rows[-1]["epoch"]),
        "latest_precision": float(rows[-1]["metrics/precision(B)"]),
        "latest_recall": float(rows[-1]["metrics/recall(B)"]),
        "latest_map50": float(rows[-1]["metrics/mAP50(B)"]),
        "latest_map50_95": float(rows[-1]["metrics/mAP50-95(B)"]),
        "latest_train_box_loss": float(rows[-1]["train/box_loss"]),
        "latest_train_cls_loss": float(rows[-1]["train/cls_loss"]),
        "latest_train_l1_loss": float(rows[-1]["train/l1_loss"]),
        "latest_val_box_loss": float(rows[-1]["val/box_loss"]),
        "latest_val_cls_loss": float(rows[-1]["val/cls_loss"]),
        "latest_val_l1_loss": float(rows[-1]["val/l1_loss"]),
        "latest_lr_pg0": float(rows[-1]["lr/pg0"]),
        "latest_lr_pg1": float(rows[-1]["lr/pg1"]),
        "recent_window_epochs": len(recent),
        "recent_map50_95_delta": delta,
        "recent_map50_95_slope_per_epoch": slope,
        "recent_val_box_loss_start": float(recent[0]["val/box_loss"]),
        "recent_val_box_loss_end": float(recent[-1]["val/box_loss"]),
        "recent_val_cls_loss_start": float(recent[0]["val/cls_loss"]),
        "recent_val_cls_loss_end": float(recent[-1]["val/cls_loss"]),
    }


def _checkpoint_summary(path: Path, expected_classes: list[str]) -> dict[str, object]:
    import torch

    checkpoint = torch.load(path, map_location="cpu", weights_only=False)
    if not isinstance(checkpoint, dict):
        raise ValueError(f"checkpoint is not a mapping: {path}")
    ema = checkpoint.get("ema")
    model = ema if ema is not None else checkpoint.get("model")
    if model is None:
        raise ValueError(f"checkpoint has neither EMA nor model weights: {path}")
    raw_names = getattr(model, "names", None)
    if isinstance(raw_names, dict):
        names = [str(raw_names[index] if index in raw_names else raw_names[str(index)]) for index in range(len(raw_names))]
    elif isinstance(raw_names, (list, tuple)):
        names = [str(name) for name in raw_names]
    else:
        raise ValueError(f"checkpoint class names are absent: {path}")
    if names != expected_classes:
        raise ValueError(f"checkpoint class map differs from the prepared 83-class dataset: {path}")
    optimizer = checkpoint.get("optimizer")
    optimizer_states = len(optimizer.get("state", {})) if isinstance(optimizer, dict) else 0
    scaler_present = checkpoint.get("scaler") is not None
    if ema is None or optimizer_states == 0 or not scaler_present:
        raise ValueError(f"checkpoint is missing EMA, optimizer, or AMP scaler state: {path}")
    train_args = checkpoint.get("train_args") or checkpoint.get("args") or {}
    return {
        "path": str(path),
        "size_bytes": path.stat().st_size,
        "sha256": _sha256(path),
        "epoch_index": int(checkpoint.get("epoch", -1)),
        "best_fitness": float(checkpoint.get("best_fitness", float("nan"))),
        "ema_present": True,
        "optimizer_state_entries": optimizer_states,
        "amp_scaler_present": scaler_present,
        "class_count": len(names),
        "parameter_count": sum(parameter.numel() for parameter in model.parameters()),
        "args": {
            key: train_args.get(key)
            for key in ("epochs", "patience", "batch", "imgsz", "optimizer", "lr0", "lrf", "cos_lr", "mosaic", "close_mosaic", "amp")
        },
    }


def _backup_stage1(run_dir: Path, base_config_path: Path) -> Path:
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    target = WORKSPACE / ".cache" / "training-recovery" / f"baseline-v24-final-stage1-{stamp}"
    target.mkdir(parents=True, exist_ok=False)
    paths = [
        run_dir / "weights" / "best.pt",
        run_dir / "weights" / "last.pt",
        run_dir / "results.csv",
        run_dir / "args.yaml",
        run_dir / "training-progress.json",
        run_dir / "camera_augmentation.json",
        run_dir / "class_weights.json",
        base_config_path,
    ]
    manifest: dict[str, object] = {"created_at": datetime.now().astimezone().isoformat(), "files": []}
    copied: list[dict[str, str | int]] = []
    for source in paths:
        if not source.is_file():
            continue
        destination = target / ("config-training.json" if source == base_config_path else source.name)
        shutil.copy2(source, destination)
        source_hash, copied_hash = _sha256(source), _sha256(destination)
        if source_hash != copied_hash:
            raise ValueError(f"stage 1 backup hash mismatch: {source.name}")
        copied.append({"source": str(source), "backup": str(destination), "size_bytes": destination.stat().st_size, "sha256": copied_hash})
    manifest["files"] = copied
    (target / "backup-manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return target


def prepare(args: argparse.Namespace) -> dict[str, object]:
    from training.config import TrainingConfig

    run_dir = args.run_dir.resolve(strict=True)
    base_config_path = args.base_config.resolve(strict=True)
    config_out = args.config_out.resolve()
    stage2_run = args.output_dir.resolve()
    progress_path = run_dir / "training-progress.json"
    progress = json.loads(progress_path.read_text(encoding="utf-8"))
    if progress.get("status") != "COMPLETED":
        return {"decision": "WAIT", "reason": f"stage 1 status is {progress.get('status')!r}; checkpoint selection must wait for completion"}

    base = json.loads(base_config_path.read_text(encoding="utf-8"))
    base_config = TrainingConfig.from_dict(base)
    if base_config.model_family != "yolo26s" or base_config.taxonomy_version != "myfoodrepo-v2.1-83-supported-r1":
        raise ValueError("stage 1 configuration is not the pinned YOLO26s 83-class experiment")
    if int(base_config.epochs) != 60 or int(base_config.batch) != 15 or base_config.image_size != 640 or not base_config.amp:
        raise ValueError("stage 1 training configuration differs from its approved 60/15/640/AMP budget")
    if int(progress.get("target_epochs", -1)) != base_config.epochs or int(progress.get("patience", -1)) != base_config.patience:
        raise ValueError("stage 1 saved progress disagrees with its pinned training configuration")

    rows = _read_rows(run_dir / "results.csv")
    completed = int(progress.get("completed_epochs", 0))
    if completed < 1 or len(rows) != completed or int(rows[-1]["epoch"]) != completed:
        raise ValueError("stage 1 progress and validation history do not agree on completed epochs")
    classes = json.loads(base_config.data_yaml.read_text(encoding="utf-8")) if base_config.data_yaml.suffix.lower() == ".json" else None
    if classes is None:
        import yaml

        classes = yaml.safe_load(base_config.data_yaml.read_text(encoding="utf-8"))
    raw_names = classes.get("names") if isinstance(classes, dict) else None
    if isinstance(raw_names, dict):
        expected_names = [str(raw_names[index] if index in raw_names else raw_names[str(index)]) for index in range(len(raw_names))]
    elif isinstance(raw_names, list):
        expected_names = [str(name) for name in raw_names]
    else:
        raise ValueError("pinned data.yaml has no ordered class name list")
    if len(expected_names) != 83:
        raise ValueError("pinned MyFoodRepo data.yaml no longer has exactly 83 classes")

    best_path, last_path = run_dir / "weights" / "best.pt", run_dir / "weights" / "last.pt"
    best = _checkpoint_summary(best_path, expected_names)
    last = _checkpoint_summary(last_path, expected_names)
    summary = _metric_summary(rows)
    if best["epoch_index"] + 1 != summary["best_epoch"] or last["epoch_index"] + 1 != completed:
        raise ValueError("checkpoint epochs do not match the validated CSV history")
    if abs(float(best["best_fitness"]) - float(summary["best_map50_95"])) > 1e-4:
        raise ValueError("best.pt fitness does not match the maximum validation mAP50-95 row")
    for checkpoint in (best, last):
        if checkpoint["parameter_count"] != 10_012_106 or checkpoint["class_count"] != 83:
            raise ValueError("stage 1 checkpoint architecture differs from the verified YOLO26s 83-class model")
        checkpoint_args = checkpoint["args"]
        expected_args = {
            "epochs": 60,
            "patience": base_config.patience,
            "batch": 15,
            "imgsz": 640,
            "optimizer": "MuSGD",
            "amp": True,
        }
        for key, expected in expected_args.items():
            if checkpoint_args.get(key) != expected:
                raise ValueError(f"{key} in {Path(str(checkpoint['path'])).name} does not match the active run")
    if abs(float(last["best_fitness"]) - float(summary["best_map50_95"])) > 1e-4:
        raise ValueError("last.pt stored best fitness does not match the best selection-validation row")

    backup_dir = _backup_stage1(run_dir, base_config_path)
    remaining_budget = max(args.cumulative_budget - completed, 0)
    stage2_epochs = min(args.max_stage_epochs, remaining_budget)
    trend_ok = (
        float(summary["recent_map50_95_slope_per_epoch"]) > 0.00015
        and float(summary["recent_map50_95_delta"]) >= 0.002
        and float(summary["recent_val_box_loss_end"]) <= float(summary["recent_val_box_loss_start"]) * 1.05
        and float(summary["recent_val_cls_loss_end"]) <= float(summary["recent_val_cls_loss_start"]) * 1.05
    )
    decision = "RUN_REFINEMENT" if stage2_epochs > 0 and trend_ok else "SKIP_PLATEAU_OR_BUDGET"
    report: dict[str, object] = {
        "decision": decision,
        "stage1_run": str(run_dir),
        "stage1_status": progress.get("status"),
        "stage1_completed_epochs": completed,
        "cumulative_epoch_budget": args.cumulative_budget,
        "stage2_epoch_budget": stage2_epochs,
        "trend_rule": "last 10 selection-validation rows: mAP50-95 slope > 0.00015/epoch, gain >= 0.002, and neither validation box nor class loss rises >5%",
        "metrics": summary,
        "best_checkpoint": best,
        "last_checkpoint": last,
        "stage1_backup": str(backup_dir),
        "stage2_optimizer_state": "reset for a separate fine-tuning stage; EMA/model weights initialize from best.pt",
    }
    if decision == "RUN_REFINEMENT":
        if stage2_run.exists():
            raise ValueError(f"stage 2 output directory already exists; refusing to overwrite: {stage2_run}")
        config_out.parent.mkdir(parents=True, exist_ok=True)
        stage2 = dict(base)
        stage2.update(
            {
                "checkpoint_path": str(best_path),
                "checkpoint_sha256": str(best["sha256"]),
                "epochs": stage2_epochs,
                "patience": min(10, stage2_epochs),
                "output_dir": str(stage2_run),
                "training_overrides": {
                    "optimizer": "MuSGD",
                    "lr0": 0.0003,
                    "lrf": 0.5,
                    "cos_lr": True,
                    "warmup_epochs": 1.0,
                    "mosaic": 0.4,
                    "close_mosaic": min(5, stage2_epochs),
                },
            }
        )
        if stage2["taxonomy_sha256"] != base["taxonomy_sha256"] or stage2["manifest_sha256"] != base["manifest_sha256"] or stage2["data_yaml_sha256"] != base["data_yaml_sha256"]:
            raise ValueError("stage 2 attempted to change taxonomy, split manifest, or data YAML")
        config_out.write_text(json.dumps(stage2, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        report["stage2_config"] = str(config_out)
        report["stage2_output_dir"] = str(stage2_run)
        report["training_overrides"] = stage2["training_overrides"]
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify completed stage 1 and prepare one bounded, separate refinement run.")
    parser.add_argument("--base-config", type=Path, default=WORKSPACE / "training/configs/myfoodrepo-v24-training.json")
    parser.add_argument("--run-dir", type=Path, default=WORKSPACE / "runs/food-detection/baseline-v24")
    parser.add_argument("--config-out", type=Path, default=WORKSPACE / ".cache/training-recovery/myfoodrepo-v24-refinement.json")
    parser.add_argument("--output-dir", type=Path, default=WORKSPACE / "runs/food-detection/myfoodrepo-v24-refinement")
    parser.add_argument("--max-stage-epochs", type=int, default=20)
    parser.add_argument("--cumulative-budget", type=int, default=80)
    args = parser.parse_args()
    try:
        if not 1 <= args.max_stage_epochs <= 20 or args.cumulative_budget != 80:
            raise ValueError("stage 2 must be limited to 1-20 epochs within the 80-epoch cumulative budget")
        result = prepare(args)
        print(json.dumps(result, indent=2, sort_keys=True))
        return 0
    except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError) as exc:
        print(json.dumps({"decision": "ABORT", "error": f"{type(exc).__name__}: {exc}"}, sort_keys=True), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
