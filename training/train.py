from __future__ import annotations

import argparse
import csv
from datetime import datetime
import importlib
import json
import os
from pathlib import Path
import socket
import sys
import time
import traceback
from typing import Any, Callable
from unittest.mock import patch

from training.augmentation.camera_training import install_camera_photometric_augmentation
from training.class_weights import install_training_class_weights
from training.config import (
    ConfigurationError,
    TrainingConfig,
    TrainingPlan,
    _no_reparse_points,
    validate_training_config,
)


_OFFLINE_ENV = {
    "HF_HUB_OFFLINE": "1",
    "TRANSFORMERS_OFFLINE": "1",
    "YOLO_OFFLINE": "1",
    "ULTRALYTICS_OFFLINE": "true",
    "YOLO_AUTOINSTALL": "false",
    "WANDB_DISABLED": "true",
    "DO_NOT_TRACK": "1",
}


def _deny_network(*_args: object, **_kwargs: object) -> None:
    raise OSError("network access is blocked by the local training harness")


def _hold_system_awake() -> Callable[[], None]:
    """Prevent Windows from entering idle sleep during a training process."""
    if os.name != "nt":
        return lambda: None

    import ctypes

    set_execution_state = ctypes.WinDLL("kernel32", use_last_error=True).SetThreadExecutionState
    set_execution_state.argtypes = [ctypes.c_uint]
    set_execution_state.restype = ctypes.c_uint
    continuous = 0x80000000
    system_required = 0x00000001
    if not set_execution_state(continuous | system_required):
        error_code = ctypes.get_last_error()
        raise OSError(error_code, "SetThreadExecutionState failed; refusing an unprotected training run")

    print("Windows system-sleep request active for training", flush=True)

    def release() -> None:
        if not set_execution_state(continuous):
            error_code = ctypes.get_last_error()
            print(f"warning: could not release Windows sleep request: WinError {error_code}", file=sys.stderr, flush=True)
        else:
            print("Windows system-sleep request released", flush=True)

    return release


def _atomic_json(path: Path, value: dict[str, object]) -> None:
    temporary = path.with_name(f"{path.name}.{os.getpid()}.{time.time_ns()}.tmp")
    try:
        temporary.write_text(json.dumps(value, sort_keys=True, indent=2, default=str) + "\n", encoding="utf-8")
        for attempt in range(20):
            try:
                os.replace(temporary, path)
                return
            except PermissionError:
                if attempt == 19:
                    raise
                time.sleep(0.01)
    finally:
        try:
            temporary.unlink(missing_ok=True)
        except OSError:
            pass


def _write_progress(path: Path, value: dict[str, object], warning_state: dict[str, Any]) -> None:
    try:
        _atomic_json(path, value)
    except PermissionError as exc:
        now = time.perf_counter()
        previous_warning = float(warning_state.get("last_progress_warning", 0.0))
        if now - previous_warning >= 60:
            print(
                f"progress update skipped after transient file-lock retries: {type(exc).__name__}: {exc}",
                file=sys.stderr,
                flush=True,
            )
            warning_state["last_progress_warning"] = now


def _history_summary(output_dir: Path, completed_epochs: int) -> tuple[float, list[float]]:
    path = output_dir / "results.csv"
    if not path.is_file():
        return 0.0, []
    try:
        with path.open("r", encoding="utf-8", newline="") as stream:
            rows = list(csv.DictReader(stream))[:completed_epochs]
    except (OSError, csv.Error):
        return 0.0, []
    durations: list[float] = []
    previous = 0.0
    for row in rows:
        try:
            elapsed = float(row["time"])
        except (KeyError, TypeError, ValueError):
            continue
        if elapsed >= previous:
            durations.append(elapsed - previous)
            previous = elapsed
    return previous, durations


def _best_metric_row(output_dir: Path) -> dict[str, object] | None:
    path = output_dir / "results.csv"
    if not path.is_file():
        return None
    try:
        with path.open("r", encoding="utf-8", newline="") as stream:
            rows = list(csv.DictReader(stream))
    except (OSError, csv.Error):
        return None
    if not rows:
        return None
    def score(row: dict[str, str]) -> float:
        try:
            return float(row.get("metrics/mAP50-95(B)", "nan"))
        except (TypeError, ValueError):
            return float("nan")
    finite = [row for row in rows if score(row) == score(row)]
    if not finite:
        return None
    row = max(finite, key=score)
    keys = (
        "epoch",
        "metrics/precision(B)",
        "metrics/recall(B)",
        "metrics/mAP50(B)",
        "metrics/mAP50-95(B)",
    )
    return {key: row.get(key) for key in keys}


def _install_live_progress(model: object, config: TrainingConfig, starting_completed_epochs: int) -> dict[str, Any]:
    output_dir = config.output_dir
    progress_path = output_dir / "training-progress.json"
    prior_elapsed, epoch_durations = _history_summary(output_dir, starting_completed_epochs)
    previous = None
    if progress_path.is_file():
        try:
            previous = json.loads(progress_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            previous = None
    if isinstance(previous, dict) and int(previous.get("completed_epochs", 0) or 0) <= starting_completed_epochs:
        try:
            prior_elapsed = max(prior_elapsed, float(previous.get("elapsed_seconds", 0) or 0))
            previous_average = float(previous.get("average_epoch_seconds", 0) or 0)
            if previous_average > 0 and not epoch_durations:
                epoch_durations = [previous_average] * starting_completed_epochs
        except (TypeError, ValueError):
            pass

    state: dict[str, Any] = {
        "status": "STARTING",
        "target_epochs": config.epochs,
        "completed_epochs": starting_completed_epochs,
        "starting_completed_epochs": starting_completed_epochs,
        "batch_size": config.batch,
        "image_size": config.image_size,
        "patience": config.patience,
        "history_elapsed_seconds": prior_elapsed,
        "epoch_durations": epoch_durations,
        "current_batch": 0,
        "batches_per_epoch": 0,
        "written_at": datetime.now().astimezone().isoformat(),
    }

    def persist(trainer: object, status: str = "RUNNING", error: str | None = None) -> None:
        now = time.perf_counter()
        stage_started = state.get("stage_started")
        stage_elapsed = max(now - float(stage_started), 0.0) if stage_started is not None else 0.0
        total_elapsed = float(state["history_elapsed_seconds"]) + stage_elapsed
        durations = [float(value) for value in state["epoch_durations"] if float(value) > 0]
        average = sum(durations) / len(durations) if durations else 0.0
        current_epoch = int(state.get("current_epoch", starting_completed_epochs + 1))
        completed = max(int(state.get("completed_epochs", starting_completed_epochs)), current_epoch - 1)
        batch_count = int(state.get("current_batch", 0))
        batches = int(state.get("batches_per_epoch", 0))
        fraction = min(max(batch_count / batches, 0.0), 1.0) if batches else 0.0
        effective_completed = min(max(completed + fraction, 0.0), float(config.epochs))
        remaining = max(config.epochs - effective_completed, 0.0) * average if average else None
        actual_batch = getattr(trainer, "batch_size", config.batch)
        document: dict[str, object] = {
            "status": status,
            "written_at": datetime.now().astimezone().isoformat(),
            "target_epochs": config.epochs,
            "completed_epochs": int(state.get("completed_epochs", starting_completed_epochs)),
            "current_epoch": current_epoch,
            "current_batch": batch_count,
            "batches_per_epoch": batches,
            "batch_size": int(actual_batch) if isinstance(actual_batch, (int, float)) else actual_batch,
            "image_size": config.image_size,
            "patience": config.patience,
            "completion_percent": round(100 * effective_completed / config.epochs, 2),
            "elapsed_seconds": round(total_elapsed, 1),
            "estimated_remaining_seconds": round(remaining, 1) if remaining is not None else None,
            "average_epoch_seconds": round(average, 1) if average else None,
            "current_epoch_seconds": round(time.perf_counter() - float(state.get("epoch_started", now)), 1),
            "best_validation_metrics": _best_metric_row(output_dir),
            "history_checkpoint_epoch": starting_completed_epochs,
        }
        if error:
            document["error"] = error
        _write_progress(progress_path, document, state)

    def on_train_start(trainer: object) -> None:
        state["stage_started"] = time.perf_counter()
        state["status"] = "RUNNING"
        persist(trainer)

    def on_train_epoch_start(trainer: object) -> None:
        state["current_epoch"] = int(getattr(trainer, "epoch", starting_completed_epochs)) + 1
        state["current_batch"] = 0
        state["batches_per_epoch"] = len(trainer.train_loader)
        state["epoch_started"] = time.perf_counter()
        state["last_progress_write"] = 0.0
        persist(trainer)

    def on_train_batch_end(trainer: object) -> None:
        state["current_batch"] = int(state.get("current_batch", 0)) + 1
        now = time.perf_counter()
        previous_write = float(state.get("last_progress_write", 0.0))
        if state["current_batch"] % 20 == 0 or now - previous_write >= 10:
            state["last_progress_write"] = now
            persist(trainer)

    def on_fit_epoch_end(trainer: object) -> None:
        now = time.perf_counter()
        started = float(state.get("epoch_started", now))
        duration = max(now - started, 0.0)
        state["completed_epochs"] = int(getattr(trainer, "epoch", starting_completed_epochs)) + 1
        if duration:
            state["epoch_durations"].append(duration)
        state["epoch_started"] = now
        persist(trainer)

    model.add_callback("on_train_start", on_train_start)
    model.add_callback("on_train_epoch_start", on_train_epoch_start)
    model.add_callback("on_train_batch_end", on_train_batch_end)
    model.add_callback("on_fit_epoch_end", on_fit_epoch_end)
    return state


def _training_kwargs(
    config: TrainingConfig,
    output_dir: Path,
    *,
    resume_from: Path | None = None,
) -> dict[str, object]:
    """Build one validated Ultralytics argument set for a run or exact resume."""
    arguments: dict[str, object] = {
        "data": str(config.data_yaml),
        "imgsz": config.image_size,
        "epochs": config.epochs,
        "patience": config.patience,
        "batch": config.batch,
        "seed": config.seed,
        "amp": config.amp,
        "plots": False,
        "project": str(output_dir.parent),
        "name": output_dir.name,
        "exist_ok": False,
        "device": 0,
        "workers": 0,
        "cache": False,
        "degrees": 5.0,
        "translate": 0.1,
        "scale": 0.4,
        "hsv_h": 0.01,
        "hsv_s": 0.4,
        "hsv_v": 0.25,
        "mosaic": 0.8,
        "close_mosaic": 10,
        "mixup": 0.0,
    }
    arguments.update(config.training_overrides or {})
    if resume_from is not None:
        arguments.update(resume=str(resume_from), save_dir=str(output_dir))
    return arguments


def _checkpoint_args(checkpoint: dict[str, Any]) -> tuple[object, dict[str, Any]]:
    ema = checkpoint.get("ema")
    args = getattr(ema, "args", None)
    if isinstance(args, dict):
        values = args
    elif hasattr(args, "__dict__"):
        values = vars(args)
    else:
        raise ConfigurationError("resume checkpoint EMA is missing its saved training arguments")
    return ema, values


def _prepare_resume_checkpoint(config: TrainingConfig, source_value: Path) -> tuple[Path, dict[str, object]]:
    source = Path(source_value)
    if not source.is_absolute():
        raise ConfigurationError("resume checkpoint path must be absolute")
    try:
        _no_reparse_points(source)
        source = source.resolve(strict=True)
        output_dir = config.output_dir.resolve(strict=True)
    except OSError as exc:
        raise ConfigurationError("resume checkpoint or existing run directory is unavailable") from exc
    if not source.is_file() or source.suffix.lower() != ".pt":
        raise ConfigurationError("resume checkpoint must be an existing local .pt file")

    project_root = Path(__file__).resolve().parent.parent
    recovery_root = (project_root / ".cache" / "training-recovery").resolve(strict=True)
    expected_last = (output_dir / "weights" / "last.pt").resolve(strict=False)
    if source != expected_last and not source.is_relative_to(recovery_root):
        raise ConfigurationError("resume must use this run's last.pt or its preserved recovery copy")

    torch = importlib.import_module("torch")
    try:
        checkpoint = torch.load(source, map_location="cpu", weights_only=False)
    except Exception as exc:
        raise ConfigurationError(f"resume checkpoint failed to load: {type(exc).__name__}: {exc}") from exc
    if not isinstance(checkpoint, dict) or not isinstance(checkpoint.get("epoch"), int) or checkpoint["epoch"] < 0:
        raise ConfigurationError("resume checkpoint has no valid completed epoch")
    optimizer = checkpoint.get("optimizer")
    if not isinstance(optimizer, dict) or not optimizer.get("state"):
        raise ConfigurationError("resume checkpoint lacks optimizer state; refusing to restart from model weights only")
    if not isinstance(checkpoint.get("scaler"), dict) or checkpoint.get("ema") is None:
        raise ConfigurationError("resume checkpoint lacks EMA or AMP scaler state")
    train_args = checkpoint.get("train_args")
    if not isinstance(train_args, dict):
        raise ConfigurationError("resume checkpoint lacks saved training arguments")
    ema, ema_args = _checkpoint_args(checkpoint)

    expected_data = config.data_yaml.resolve(strict=True)
    saved_data = Path(str(ema_args.get("data", ""))).resolve(strict=False)
    saved_dir = Path(str(ema_args.get("save_dir", ""))).resolve(strict=False)
    if saved_data != expected_data or saved_dir != output_dir:
        raise ConfigurationError("resume checkpoint data or output directory does not match this run")
    if int(ema_args.get("imgsz", 0)) != config.image_size or str(ema_args.get("task")) != "detect":
        raise ConfigurationError("resume checkpoint image size or task differs from the approved configuration")
    if int(checkpoint["epoch"]) + 1 >= config.epochs:
        raise ConfigurationError("the requested total epoch budget is not beyond the saved checkpoint")

    expected_names: list[str] | None = None
    for line in config.data_yaml.read_text(encoding="utf-8").splitlines():
        key, separator, raw_value = line.partition(":")
        if separator and key.strip() == "names":
            expected_names = json.loads(raw_value.strip())
            break
    model_names = getattr(ema, "names", None)
    if isinstance(model_names, dict):
        model_names = [str(model_names[index]) for index in sorted(model_names, key=lambda value: int(value))]
    elif isinstance(model_names, (tuple, list)):
        model_names = [str(value) for value in model_names]
    if expected_names is None or model_names != expected_names:
        raise ConfigurationError("resume checkpoint class mapping does not match the pinned dataset YAML")

    patched_args = {
        "epochs": config.epochs,
        "batch": config.batch,
        "patience": config.patience,
        "save_dir": str(output_dir),
        "project": str(output_dir.parent),
        "name": output_dir.name,
    }
    for key, value in patched_args.items():
        train_args[key] = value
        if isinstance(getattr(ema, "args", None), dict):
            ema.args[key] = value
        else:
            setattr(ema.args, key, value)

    recovery_dir = project_root / ".cache" / "training-recovery" / "continuations"
    recovery_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    prepared = recovery_dir / f"{output_dir.name}-epoch{checkpoint['epoch'] + 1}-to{config.epochs}-batch{config.batch}-patience{config.patience}-{stamp}.pt"
    temporary = prepared.with_suffix(".tmp")
    torch.save(checkpoint, temporary)
    os.replace(temporary, prepared)
    verified = torch.load(prepared, map_location="cpu", weights_only=False)
    verified_ema, verified_args = _checkpoint_args(verified)
    if (
        verified.get("epoch") != checkpoint.get("epoch")
        or verified_args.get("epochs") != config.epochs
        or verified_args.get("batch") != config.batch
        or verified_args.get("patience") != config.patience
        or len(verified.get("optimizer", {}).get("state", {})) != len(optimizer["state"])
        or verified.get("scaler") != checkpoint.get("scaler")
        or getattr(verified_ema, "names", None) != getattr(ema, "names", None)
    ):
        raise ConfigurationError("prepared resume copy failed state-preservation verification")
    import hashlib
    digest = hashlib.sha256(prepared.read_bytes()).hexdigest()
    info: dict[str, object] = {
        "source": str(source),
        "prepared_checkpoint": str(prepared),
        "saved_epoch_index": int(checkpoint["epoch"]),
        "completed_epochs_in_checkpoint": int(checkpoint["epoch"]) + 1,
        "next_epoch": int(checkpoint["epoch"]) + 2,
        "target_epochs": config.epochs,
        "batch": config.batch,
        "patience": config.patience,
        "optimizer_state_tensors": len(optimizer["state"]),
        "amp_scaler_state_preserved": True,
        "ema_preserved": True,
        "prepared_sha256": digest,
    }
    _atomic_json(prepared.with_suffix(".json"), info)
    return prepared, info


def run_training(
    config: TrainingConfig,
    *,
    plan: TrainingPlan | None = None,
    resume_from: Path | None = None,
) -> Path:
    if os.environ.get("SMARTNUTRI_ALLOW_TRAINING") != "1":
        raise ConfigurationError("actual training requires SMARTNUTRI_ALLOW_TRAINING=1")
    if plan is None:
        plan = validate_training_config(config, resume=resume_from is not None)
    if plan.run_gates:
        raise ConfigurationError("training is gated: " + "; ".join(plan.run_gates))
    _no_reparse_points(config.output_dir.parent)
    output_dir = config.output_dir.parent.resolve(strict=True) / config.output_dir.name
    if resume_from is None:
        if output_dir.exists() or output_dir.is_symlink() or (hasattr(output_dir, "is_junction") and output_dir.is_junction()):
            raise ConfigurationError("training output directory must remain new until execution")
        starting_completed_epochs = 0
        prepared_checkpoint = config.checkpoint_path
        resume_info = None
    else:
        if not output_dir.is_dir():
            raise ConfigurationError("resume output directory does not exist")
        prepared_checkpoint, resume_info = _prepare_resume_checkpoint(config, resume_from)
        starting_completed_epochs = int(resume_info["completed_epochs_in_checkpoint"])
        if starting_completed_epochs > 0:
            # Discard only metric rows beyond the latest checkpoint. The exact original CSV was backed up first.
            history_path = output_dir / "results.csv"
            with history_path.open("r", encoding="utf-8", newline="") as stream:
                reader = csv.reader(stream)
                rows = list(reader)
            if not rows:
                raise ConfigurationError("cannot resume because results.csv has no header")
            completed_rows = rows[1 : 1 + starting_completed_epochs]
            if len(completed_rows) != starting_completed_epochs:
                raise ConfigurationError("results.csv has fewer completed rows than the saved checkpoint")
            for index, row in enumerate(completed_rows, start=1):
                if not row or row[0].strip() != str(index):
                    raise ConfigurationError("results.csv epoch sequence does not match the saved checkpoint")
            if len(rows) - 1 > starting_completed_epochs:
                temporary_history = history_path.with_suffix(".csv.tmp")
                with temporary_history.open("w", encoding="utf-8", newline="") as stream:
                    writer = csv.writer(stream)
                    writer.writerows([rows[0], *completed_rows])
                os.replace(temporary_history, history_path)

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
            if resume_info:
                print(json.dumps({"resume_preflight": "PASS", **resume_info}, sort_keys=True), flush=True)
            model = ultralytics.YOLO(str(prepared_checkpoint))
            model.add_callback("on_train_start", install_camera_photometric_augmentation)
            model.add_callback("on_train_start", install_training_class_weights)
            progress_state = _install_live_progress(model, config, starting_completed_epochs)
            release_awake_request = _hold_system_awake()
            try:
                model.train(
                    **_training_kwargs(
                        config,
                        output_dir,
                        resume_from=prepared_checkpoint if resume_from is not None else None,
                    )
                )
            finally:
                release_awake_request()
            progress_state["status"] = "COMPLETED"
            trainer = getattr(model, "trainer", None)
            trainer_epoch = int(getattr(trainer, "epoch", starting_completed_epochs - 1))
            progress_state["completed_epochs"] = min(config.epochs, max(starting_completed_epochs, trainer_epoch + 1))
            progress_state["target_epochs"] = config.epochs
            _write_progress(output_dir / "training-progress.json", {
                "status": "COMPLETED",
                "target_epochs": config.epochs,
                "completed_epochs": progress_state["completed_epochs"],
                "batch_size": config.batch,
                "image_size": config.image_size,
                "patience": config.patience,
                "written_at": datetime.now().astimezone().isoformat(),
                "best_validation_metrics": _best_metric_row(output_dir),
            }, progress_state)
        except ConfigurationError:
            raise
        except Exception as exc:
            traceback.print_exception(type(exc), exc, exc.__traceback__, file=sys.stderr)
            try:
                if "output_dir" in locals():
                    _atomic_json(output_dir / "training-progress.json", {
                        "status": "FAILED",
                        "target_epochs": config.epochs,
                        "batch_size": config.batch,
                        "patience": config.patience,
                        "written_at": datetime.now().astimezone().isoformat(),
                        "error": f"{type(exc).__name__}: {exc}",
                        "best_validation_metrics": _best_metric_row(output_dir),
                    })
            except OSError:
                pass
            raise ConfigurationError(f"local offline training failed: {type(exc).__name__}: {exc}") from exc
    return output_dir


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Local-only, hash-pinned YOLO26s training harness")
    parser.add_argument("--config", type=Path, required=True, help="local JSON training config")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dry-run", action="store_true", help="validate paths, hashes, taxonomy, storage, and execution gates without importing Ultralytics")
    mode.add_argument("--run", action="store_true", help="run training only when every gate passes and SMARTNUTRI_ALLOW_TRAINING=1")
    parser.add_argument("--resume-from", type=Path, help="resume this existing local YOLO training checkpoint and preserve optimizer state")
    args = parser.parse_args(argv)
    try:
        if args.resume_from is not None and not args.run:
            raise ConfigurationError("--resume-from can only be used with --run")
        document = json.loads(args.config.read_text(encoding="utf-8"))
        config = TrainingConfig.from_dict(document)
        plan = (
            validate_training_config(config)
            if args.resume_from is None
            else validate_training_config(config, resume=True)
        )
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
        if args.resume_from is None:
            output = run_training(config, plan=plan)
        else:
            output = run_training(config, plan=plan, resume_from=args.resume_from)
        print(json.dumps({"training_status": "COMPLETED", "output_dir": str(output)}, sort_keys=True))
        return 0
    except (ConfigurationError, OSError, json.JSONDecodeError, TypeError, ValueError) as exc:
        print(f"training refused: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
