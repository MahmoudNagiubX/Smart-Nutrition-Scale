from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
from unittest.mock import patch


WORKSPACE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WORKSPACE))
PYTHON = WORKSPACE / "venv" / "Scripts" / "python.exe"


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _write_state(path: Path, state: dict[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f"{path.name}.{os.getpid()}.{time.time_ns()}.tmp")
    temporary.write_text(json.dumps(state, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    last_error: OSError | None = None
    for attempt in range(12):
        try:
            os.replace(temporary, path)
            return
        except PermissionError as exc:
            last_error = exc
            time.sleep(0.05 * (attempt + 1))
    temporary.unlink(missing_ok=True)
    if last_error is not None:
        raise last_error


def _checkpoint_summary(path: Path, expected_names: list[str]) -> dict[str, object]:
    import torch

    checkpoint = torch.load(path, map_location="cpu", weights_only=False)
    if not isinstance(checkpoint, dict):
        raise ValueError(f"checkpoint is not a mapping: {path}")
    model = checkpoint.get("ema") or checkpoint.get("model")
    if model is None:
        raise ValueError(f"checkpoint has no EMA/model weights: {path}")
    raw_names = getattr(model, "names", None)
    if isinstance(raw_names, dict):
        names = [str(raw_names[index] if index in raw_names else raw_names[str(index)]) for index in range(len(raw_names))]
    elif isinstance(raw_names, (list, tuple)):
        names = [str(name) for name in raw_names]
    else:
        raise ValueError(f"checkpoint has no ordered class map: {path}")
    parameter_count = sum(parameter.numel() for parameter in model.parameters())
    if names != expected_names or len(names) != 83 or parameter_count != 10_012_106:
        raise ValueError(f"checkpoint architecture or class mapping differs from pinned YOLO26s-83: {path}")
    return {
        "path": str(path.resolve(strict=True)),
        "sha256": _sha256(path),
        "size_bytes": path.stat().st_size,
        "epoch_index": int(checkpoint.get("epoch", -1)),
        "fitness": float(checkpoint.get("best_fitness", float("nan"))),
        "parameter_count": parameter_count,
        "class_count": len(names),
        "ema_present": checkpoint.get("ema") is not None,
        "optimizer_state_entries": len((checkpoint.get("optimizer") or {}).get("state", {})),
    }


def _call(command: list[str], log_path: Path, env: dict[str, str]) -> None:
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("w", encoding="utf-8", newline="\n") as log:
        completed = subprocess.run(
            command,
            cwd=WORKSPACE,
            env=env,
            stdout=log,
            stderr=subprocess.STDOUT,
            check=False,
        )
    if completed.returncode != 0:
        excerpt = log_path.read_text(encoding="utf-8", errors="replace")[-8000:]
        raise RuntimeError(f"command failed with exit code {completed.returncode}; log={log_path}\n{excerpt}")


def _metric_key(summary: dict[str, object]) -> tuple[float, float, float, float, float]:
    metrics = summary["inference_metrics_from_prediction_records"]
    micro = summary["global_operating_point"]["micro"]
    macro = summary["global_operating_point"]["macro_over_classes_with_ground_truth"]
    return (
        float(metrics["map50_95"]),
        float(metrics["map50"]),
        float(macro["f1"]),
        float(micro["recall"]),
        float(micro["precision"]),
    )


def _read_pinned_data_yaml(path: Path) -> dict[str, object]:
    """Read the project's restricted, JSON-compatible data.yaml without adding PyYAML."""
    values: dict[str, object] = {}
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        key, separator, raw = stripped.partition(":")
        if not separator or key in values or key not in {"path", "train", "val", "test", "nc", "names"}:
            raise ValueError(f"pinned data YAML contains an unsupported or duplicate key at line {line_number}")
        if key == "path":
            values[key] = json.loads(raw.strip())
        elif key == "nc":
            values[key] = int(raw.strip())
        elif key == "names":
            values[key] = json.loads(raw.strip())
        else:
            values[key] = raw.strip().strip("\"'")
    return values


def _read_validation_class_names(base: dict[str, object]) -> list[str]:
    document = _read_pinned_data_yaml(Path(str(base["data_yaml"])))
    names = document.get("names")
    if isinstance(names, dict):
        return [str(names[index] if index in names else names[str(index)]) for index in range(len(names))]
    if isinstance(names, list):
        return [str(name) for name in names]
    raise ValueError("pinned data YAML lacks an ordered class map")


def _verify_pipeline_compatibility(
    base: dict[str, object],
    checkpoint: dict[str, object],
    candidate_path: Path,
    settings: dict[str, object],
) -> dict[str, object]:
    from computer_vision.detection.yolo_adapter import LocalYoloDetector
    from computer_vision.preprocessing.decode import FramePacket
    from computer_vision.preprocessing.pipeline import FreshnessGuard, ProcessingConfig, process_frame

    dataset_yaml = _read_pinned_data_yaml(Path(str(base["data_yaml"])))
    dataset_root = Path(str(dataset_yaml["path"])).resolve(strict=True)
    taxonomy = json.loads(Path(str(base["taxonomy_path"])).read_text(encoding="utf-8"))
    classes = taxonomy.get("canonical_classes")
    if not isinstance(classes, list) or len(classes) != 83:
        raise ValueError("pipeline compatibility check requires the pinned 83-class taxonomy")
    class_map = {index: str(item["food_id"]) for index, item in enumerate(classes)}
    class_names = {index: str(item["display_name"]) for index, item in enumerate(classes)}
    raw_thresholds = candidate_path.read_text(encoding="utf-8")
    frozen_candidate = json.loads(raw_thresholds)
    per_class_thresholds = (
        {int(class_id): float(value) for class_id, value in frozen_candidate["class_specific_thresholds_candidate_only"].items()}
        if frozen_candidate.get("class_specific_thresholds_beneficial_on_selection_validation") is True
        else None
    )
    detector = LocalYoloDetector(
        Path(str(checkpoint["path"])),
        class_map,
        class_names=class_names,
        taxonomy_version=str(base["taxonomy_version"]),
        checkpoint_sha256=str(checkpoint["sha256"]),
        trusted_checkpoint=True,
        confidence_threshold=float(frozen_candidate["confidence_threshold"]),
        image_size=int(frozen_candidate["image_size"]),
        nms=settings.get("nms"),
        iou_threshold=float(settings["iou"]),
        augment=bool(settings["augment"]),
        agnostic_nms=bool(settings["agnostic_nms"]),
        max_det=int(settings["max_det"]),
        class_confidence_thresholds=per_class_thresholds,
        expected_ultralytics_version=str(base["expected_ultralytics_version"]),
    )

    manifest = Path(str(base["manifest_path"])).resolve(strict=True)
    selected: tuple[dict[str, object], Path, bytes] | None = None
    rejected: list[dict[str, str]] = []
    for line in manifest.read_text(encoding="utf-8").splitlines():
        record = json.loads(line)
        if record.get("split") != "val":
            continue
        image_path = dataset_root / str(record["image"])
        if not image_path.is_file():
            continue
        payload = image_path.read_bytes()
        if not payload or len(payload) > 4_000_000:
            rejected.append({"sample_id": str(record.get("sample_id")), "reason": "outside default processing payload limit"})
            continue
        received_ns = time.monotonic_ns()
        packet = FramePacket(
            frame_id=f"evaluation-{record['sample_id']}",
            device_id="selection-validation",
            session_id="post-training-pipeline-check",
            event_id=f"evaluation-event-{record['sample_id']}",
            sequence=1,
            captured_at=datetime.now(timezone.utc),
            received_monotonic_ns=received_ns,
            encoding="jpeg",
            payload=payload,
            expected_width=None,
            expected_height=None,
        )
        processed = process_frame(packet, ProcessingConfig(), FreshnessGuard(), received_ns)
        if not processed.valid:
            rejected.append({"sample_id": str(record.get("sample_id")), "reason": str(processed.reason)})
            continue
        selected = record, image_path, payload
        break
    if selected is None:
        raise ValueError(f"no selection-validation sample passed the production preprocessing pipeline: {rejected[:10]}")

    record, image_path, payload = selected
    received_ns = time.monotonic_ns()
    packet = FramePacket(
        frame_id=f"evaluation-{record['sample_id']}",
        device_id="selection-validation",
        session_id="post-training-pipeline-check",
        event_id=f"evaluation-event-{record['sample_id']}",
        sequence=1,
        captured_at=datetime.now(timezone.utc),
        received_monotonic_ns=received_ns,
        encoding="jpeg",
        payload=payload,
        expected_width=None,
        expected_height=None,
    )
    processed = process_frame(packet, ProcessingConfig(), FreshnessGuard(), received_ns)
    if not processed.valid:
        raise ValueError(f"selected validation image failed preprocessing: {processed.reason}")

    def deny_network(*_args: object, **_kwargs: object) -> None:
        raise OSError("network access is blocked by the pipeline compatibility check")

    offline_environment = {
        "HF_HUB_OFFLINE": "1",
        "TRANSFORMERS_OFFLINE": "1",
        "YOLO_OFFLINE": "1",
        "ULTRALYTICS_OFFLINE": "true",
        "YOLO_AUTOINSTALL": "false",
        "WANDB_DISABLED": "true",
        "DO_NOT_TRACK": "1",
    }
    started = time.perf_counter()
    with (
        patch.dict(os.environ, offline_environment),
        patch.object(socket.socket, "connect", side_effect=deny_network),
        patch.object(socket.socket, "connect_ex", side_effect=deny_network),
        patch.object(socket.socket, "sendto", side_effect=deny_network),
        patch.object(socket, "create_connection", side_effect=deny_network),
    ):
        detections = detector.detect(processed)
    elapsed_ms = (time.perf_counter() - started) * 1000
    if any(item.canonical_food_id not in class_map for item in detections):
        raise ValueError("SmartNutri detector adapter returned an unmapped canonical food ID")
    return {
        "status": "PASSED",
        "sample_id": record["sample_id"],
        "sample_image_sha256": _sha256(image_path),
        "checkpoint_sha256": checkpoint["sha256"],
        "taxonomy_version": base["taxonomy_version"],
        "inference_settings": frozen_candidate["inference_settings"],
        "confidence_threshold": frozen_candidate["confidence_threshold"],
        "class_specific_thresholds_enabled": per_class_thresholds is not None,
        "preprocessing_profile": processed.profile,
        "detection_count": len(detections),
        "detections": [
            {
                "canonical_food_id": item.canonical_food_id,
                "bbox_xyxy": list(item.bbox_xyxy),
                "score": item.score,
            }
            for item in detections
        ],
        "host_elapsed_ms": elapsed_ms,
        "scope": "single existing selection-validation image through SmartNutri preprocessing and detector adapter; not an accuracy estimate",
    }


def run(args: argparse.Namespace) -> dict[str, object]:
    base_path = args.base_config.resolve(strict=True)
    base = json.loads(base_path.read_text(encoding="utf-8"))
    stage1_run = args.stage1_run.resolve(strict=True)
    continuation_state = json.loads(args.continuation_state.read_text(encoding="utf-8"))
    output_root = args.output_root.resolve()
    prior_heldout_runs = [
        path
        for root in output_root.parent.glob("myfoodrepo-evaluation-*")
        for path in (root / "experiments").glob("heldout-final-*")
    ]
    if prior_heldout_runs:
        raise RuntimeError(
            "an untouched held-out evaluation has already started; refusing a second pass: "
            + str(prior_heldout_runs[0])
        )
    output_root.mkdir(parents=True, exist_ok=False)
    for folder in ("configs", "logs", "experiments"):
        (output_root / folder).mkdir()
    status_path = args.status_path.resolve()
    status: dict[str, object] = {
        "status": "PREPARING_CANDIDATES",
        "written_at": datetime.now().astimezone().isoformat(),
        "output_root": str(output_root),
        "continuation_status": continuation_state.get("status"),
        "stage1_run": str(stage1_run),
        "candidates": [],
        "evaluation_runs": [],
        "held_out_evaluation": "NOT_RUN",
    }
    _write_state(status_path, status)
    expected_names = _read_validation_class_names(base)

    source_candidates = [
        (
            "starting-best-epoch19",
            args.starting_backup.resolve(strict=True) / "best.pt",
            "best checkpoint saved before the active 60-epoch continuation",
        ),
        ("stage1-best", stage1_run / "weights" / "best.pt", "best checkpoint from the completed 60-epoch stage"),
    ]
    stage2_run = args.stage2_run.resolve()
    if (stage2_run / "weights" / "best.pt").is_file():
        source_candidates.append(("stage2-best", stage2_run / "weights" / "best.pt", "best checkpoint from separate low-rate refinement"))

    candidates: list[dict[str, object]] = []
    candidate_errors: list[dict[str, str]] = []
    for candidate_id, checkpoint_path, description in source_candidates:
        try:
            checkpoint = _checkpoint_summary(checkpoint_path, expected_names)
            candidate = {"candidate_id": candidate_id, "description": description, **checkpoint}
            candidates.append(candidate)
        except (OSError, ValueError, TypeError, RuntimeError) as exc:
            candidate_errors.append({"candidate_id": candidate_id, "error": f"{type(exc).__name__}: {exc}"})
    if len(candidates) < 2 or not any(candidate["candidate_id"] == "stage1-best" for candidate in candidates):
        raise ValueError(f"fewer than two valid checkpoint candidates remain: {candidate_errors}")
    status["candidates"] = candidates
    status["candidate_errors"] = candidate_errors
    status["status"] = "RUNNING_SELECTION_VALIDATION"
    _write_state(status_path, status)

    data_yaml = Path(str(base["data_yaml"])).resolve(strict=True)
    manifest = Path(str(base["manifest_path"])).resolve(strict=True)
    manifest_hash = str(base["manifest_sha256"])
    python = str(PYTHON)
    run_env = os.environ.copy()
    run_env["SMARTNUTRI_ALLOW_EVALUATION"] = "1"
    run_env["YOLO_OFFLINE"] = "1"
    run_env["ULTRALYTICS_OFFLINE"] = "true"
    run_env["HF_HUB_OFFLINE"] = "1"
    run_env["TRANSFORMERS_OFFLINE"] = "1"

    completed_runs: list[dict[str, object]] = []

    def evaluate_setting(
        candidate: dict[str, object],
        *,
        image_size: int,
        nms: bool,
        nms_iou: float,
        augment: bool = False,
        agnostic_nms: bool = False,
        max_det: int = 300,
        split: str = "val",
        fixed_candidate: Path | None = None,
        run_label: str,
    ) -> dict[str, object]:
        experiment = output_root / "experiments" / run_label
        if experiment.exists():
            existing_summary = experiment / "evaluation-summary.json"
            existing_analysis = experiment / "analysis" / "analysis-summary.json"
            if existing_summary.is_file() and existing_analysis.is_file():
                return json.loads(existing_analysis.read_text(encoding="utf-8"))
            raise FileExistsError(f"incomplete evaluation output already exists; preserving it: {experiment}")
        experiment.parent.mkdir(parents=True, exist_ok=True)
        model_config = dict(base)
        model_config.update(
            {
                "checkpoint_path": str(candidate["path"]),
                "checkpoint_sha256": str(candidate["sha256"]),
                "image_size": image_size,
                "batch": 1,
                "output_dir": str(experiment),
                "verify_image_hashes": True,
            }
        )
        condition_name = "held_out" if split == "test" else "selection_validation"
        document = {
            "model": model_config,
            "split": split,
            "confidence_threshold": 0.001,
            "iou_threshold": nms_iou,
            "conditions": [
                {
                    "name": condition_name,
                    "data_yaml": str(data_yaml),
                    "manifest_path": str(manifest),
                    "manifest_sha256": manifest_hash,
                }
            ],
            "nms": nms,
            "augment": augment,
            "plots": True,
            "max_det": max_det,
            "agnostic_nms": agnostic_nms,
        }
        config_path = output_root / "configs" / f"{run_label}.json"
        config_path.write_text(json.dumps(document, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        run_record: dict[str, object] = {
            "run_label": run_label,
            "candidate_id": candidate["candidate_id"],
            "checkpoint_sha256": candidate["sha256"],
            "split": split,
            "image_size": image_size,
            "nms_mode": "one-to-many-with-NMS" if nms else "one-to-one-end-to-end",
            "nms_iou": nms_iou,
            "augment": augment,
            "agnostic_nms": agnostic_nms,
            "max_det": max_det,
            "inference_batch": 1,
            "status": "RUNNING",
            "experiment_dir": str(experiment),
        }
        completed_runs.append(run_record)
        status["current_run"] = run_record
        status["evaluation_runs"] = completed_runs
        status["status"] = "RUNNING_HELD_OUT_EVALUATION" if split == "test" else "RUNNING_SELECTION_VALIDATION"
        _write_state(status_path, status)
        command = [python, "-B", "-m", "training.evaluate", "--config", str(config_path), "--run"]
        _call(command, output_root / "logs" / f"{run_label}-evaluation.log", run_env)
        eval_summary_path = experiment / "evaluation-summary.json"
        eval_summary = json.loads(eval_summary_path.read_text(encoding="utf-8"))
        analysis_dir = experiment / "analysis"
        analysis_command = [
            python,
            "-B",
            "-m",
            "training.evaluation_analysis",
            "--validation-summary",
            str(eval_summary_path),
            "--condition",
            condition_name,
            "--output-dir",
            str(analysis_dir),
            "--iou",
            "0.5",
        ]
        if split == "test":
            if fixed_candidate is None:
                raise ValueError("held-out evaluation must be locked to the selection-validation inference candidate")
            analysis_command.extend(["--fixed-inference-candidate", str(fixed_candidate)])
        _call(analysis_command, output_root / "logs" / f"{run_label}-analysis.log", run_env)
        analysis = json.loads((analysis_dir / "analysis-summary.json").read_text(encoding="utf-8"))
        run_record.update(
            {
                "status": "COMPLETED",
                "evaluation_summary": str(eval_summary_path),
                "analysis_summary": str(analysis_dir / "analysis-summary.json"),
                "inference_candidate": str(analysis_dir / "inference-candidate.json"),
                "offline_map50": analysis["inference_metrics_from_prediction_records"]["map50"],
                "offline_map50_95": analysis["inference_metrics_from_prediction_records"]["map50_95"],
                "operating_precision": analysis["global_operating_point"]["micro"]["precision"],
                "operating_recall": analysis["global_operating_point"]["micro"]["recall"],
                "mean_latency_ms_per_image": eval_summary["conditions"][0]["prediction_pass_timing"]["host_wall_ms_per_image"],
                "peak_cuda_allocated_bytes": eval_summary["gpu"]["peak_cuda_allocated_bytes"],
                "peak_cuda_reserved_bytes": eval_summary["gpu"]["peak_cuda_reserved_bytes"],
            }
        )
        status["evaluation_runs"] = completed_runs
        _write_state(status_path, status)
        return analysis

    def try_setting(*setting_args: object, **setting_kwargs: object) -> dict[str, object] | None:
        try:
            return evaluate_setting(*setting_args, **setting_kwargs)  # type: ignore[arg-type]
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError, KeyError, TypeError) as exc:
            active = completed_runs[-1] if completed_runs else {}
            if active.get("status") == "RUNNING":
                active["status"] = "FAILED"
                active["error"] = f"{type(exc).__name__}: {exc}"
                active["log_dir"] = str(output_root / "logs")
            status["evaluation_runs"] = completed_runs
            status.setdefault("failed_runs", []).append(active)
            _write_state(status_path, status)
            return None

    primary: list[dict[str, object]] = []
    for candidate in candidates:
        for nms in (False, True):
            label = f"{candidate['candidate_id']}-640-{'nms' if nms else 'e2e'}-iou70"
            analysis = try_setting(
                candidate,
                image_size=640,
                nms=nms,
                nms_iou=0.7,
                run_label=label,
            )
            if analysis is not None:
                primary.append({"candidate": candidate, "nms": nms, "iou": 0.7, "augment": False, "agnostic_nms": False, "max_det": 300, "analysis": analysis, "run_label": label})
    if not primary:
        raise RuntimeError("all 640-pixel checkpoint/head-mode selection evaluations failed")
    winner = max(primary, key=lambda item: _metric_key(item["analysis"]))
    selected_checkpoint = winner["candidate"]
    status["provisional_640_winner"] = {
        "candidate_id": selected_checkpoint["candidate_id"],
        "run_label": winner["run_label"],
        "metrics": _metric_key(winner["analysis"]),
    }
    status["status"] = "OPTIMIZING_INFERENCE"
    _write_state(status_path, status)

    nms_grid: list[dict[str, object]] = []
    for nms_iou in (0.5, 0.6, 0.8):
        label = f"selected-{selected_checkpoint['candidate_id']}-640-nms-iou{int(nms_iou * 100):02d}"
        analysis = try_setting(selected_checkpoint, image_size=640, nms=True, nms_iou=nms_iou, run_label=label)
        if analysis is not None:
            nms_grid.append({"candidate": selected_checkpoint, "nms": True, "iou": nms_iou, "augment": False, "agnostic_nms": False, "max_det": 300, "analysis": analysis, "run_label": label})
    nms_grid.extend(
        item for item in primary
        if item["candidate"]["candidate_id"] == selected_checkpoint["candidate_id"] and item["nms"] is True
    )
    nms_best = max(nms_grid, key=lambda item: _metric_key(item["analysis"])) if nms_grid else None
    inference_candidates = list(primary) + nms_grid
    if nms_best is not None:
        label = f"selected-{selected_checkpoint['candidate_id']}-640-nms-iou{int(float(nms_best['iou']) * 100):02d}-agnostic"
        analysis = try_setting(
            selected_checkpoint,
            image_size=640,
            nms=True,
            nms_iou=float(nms_best["iou"]),
            agnostic_nms=True,
            run_label=label,
        )
        if analysis is not None:
            agnostic = {"candidate": selected_checkpoint, "nms": True, "iou": float(nms_best["iou"]), "augment": False, "agnostic_nms": True, "max_det": 300, "analysis": analysis, "run_label": label}
            inference_candidates.append(agnostic)
            if _metric_key(analysis) > _metric_key(nms_best["analysis"]):
                nms_best = agnostic
        label = f"selected-{selected_checkpoint['candidate_id']}-640-nms-iou{int(float(nms_best['iou']) * 100):02d}-tta"
        tta = try_setting(
            selected_checkpoint,
            image_size=640,
            nms=True,
            nms_iou=float(nms_best["iou"]),
            augment=True,
            agnostic_nms=bool(nms_best["agnostic_nms"]),
            run_label=label,
        )
        if tta is not None:
            tta_candidate = {"candidate": selected_checkpoint, "nms": True, "iou": float(nms_best["iou"]), "augment": True, "agnostic_nms": bool(nms_best["agnostic_nms"]), "max_det": 300, "analysis": tta, "run_label": label}
            inference_candidates.append(tta_candidate)

    max_det_candidate = max(inference_candidates, key=lambda item: _metric_key(item["analysis"]))
    label = f"selected-{selected_checkpoint['candidate_id']}-640-maxdet100"
    analysis = try_setting(
        selected_checkpoint,
        image_size=640,
        nms=bool(max_det_candidate["nms"]),
        nms_iou=float(max_det_candidate["iou"]),
        augment=bool(max_det_candidate["augment"]),
        agnostic_nms=bool(max_det_candidate["agnostic_nms"]),
        max_det=100,
        run_label=label,
    )
    if analysis is not None:
        inference_candidates.append({"candidate": selected_checkpoint, "nms": bool(max_det_candidate["nms"]), "iou": float(max_det_candidate["iou"]), "augment": bool(max_det_candidate["augment"]), "agnostic_nms": bool(max_det_candidate["agnostic_nms"]), "max_det": 100, "analysis": analysis, "run_label": label})

    preliminary_final = max(inference_candidates, key=lambda item: _metric_key(item["analysis"]))
    resolution_results = [preliminary_final]
    for size in (768, 800, 960):
        label = f"selected-{selected_checkpoint['candidate_id']}-{size}-{'nms' if preliminary_final['nms'] else 'e2e'}-{'tta' if preliminary_final['augment'] else 'plain'}"
        analysis = try_setting(
            selected_checkpoint,
            image_size=size,
            nms=bool(preliminary_final["nms"]),
            nms_iou=float(preliminary_final["iou"]),
            augment=bool(preliminary_final["augment"]),
            agnostic_nms=bool(preliminary_final["agnostic_nms"]),
            max_det=int(preliminary_final["max_det"]),
            run_label=label,
        )
        if analysis is not None:
            resolution_results.append({**preliminary_final, "analysis": analysis, "run_label": label, "image_size": size})
    final_setting = max(resolution_results, key=lambda item: _metric_key(item["analysis"]))
    selection_analysis = final_setting["analysis"]
    validation_candidate_path = output_root / "experiments" / str(final_setting["run_label"]) / "analysis" / "inference-candidate.json"
    if not validation_candidate_path.is_file():
        raise RuntimeError("selected validation inference candidate file is missing")
    selected_checkpoint = final_setting["candidate"]
    status["selected_validation_candidate"] = {
        "candidate_id": selected_checkpoint["candidate_id"],
        "checkpoint_path": selected_checkpoint["path"],
        "checkpoint_sha256": selected_checkpoint["sha256"],
        "run_label": final_setting["run_label"],
        "image_size": final_setting.get("image_size", 640),
        "nms": final_setting["nms"],
        "nms_iou": final_setting["iou"],
        "augment": final_setting["augment"],
        "agnostic_nms": final_setting["agnostic_nms"],
        "max_det": final_setting["max_det"],
        "threshold": selection_analysis["recommended_global_confidence_threshold"],
        "threshold_policy": selection_analysis["operating_point_rule"],
        "metrics": _metric_key(selection_analysis),
    }
    status["selection_validation_metrics"] = {
        "inference_metrics": selection_analysis["inference_metrics_from_prediction_records"],
        "operating_point": selection_analysis["global_operating_point"],
        "threshold_tradeoffs": selection_analysis["threshold_tradeoffs"],
        "class_specific_thresholds": selection_analysis["class_specific_regularized_thresholds"],
    }
    status["status"] = "RUNNING_PIPELINE_COMPATIBILITY_CHECK"
    _write_state(status_path, status)
    try:
        pipeline_compatibility = _verify_pipeline_compatibility(
            base,
            selected_checkpoint,
            validation_candidate_path,
            final_setting,
        )
        status["pipeline_compatibility"] = pipeline_compatibility
    except Exception as exc:
        status["pipeline_compatibility"] = {"status": "FAILED", "error": f"{type(exc).__name__}: {exc}"}
        status["status"] = "FAILED_PIPELINE_COMPATIBILITY_CHECK"
        _write_state(status_path, status)
        raise
    status["status"] = "RUNNING_FINAL_HELD_OUT_EVALUATION"
    _write_state(status_path, status)
    heldout_label = f"heldout-final-{selected_checkpoint['candidate_id']}-{int(final_setting.get('image_size', 640))}"
    heldout = try_setting(
        selected_checkpoint,
        image_size=int(final_setting.get("image_size", 640)),
        nms=bool(final_setting["nms"]),
        nms_iou=float(final_setting["iou"]),
        augment=bool(final_setting["augment"]),
        agnostic_nms=bool(final_setting["agnostic_nms"]),
        max_det=int(final_setting["max_det"]),
        split="test",
        fixed_candidate=validation_candidate_path,
        run_label=heldout_label,
    )
    if heldout is None:
        status["held_out_evaluation"] = "FAILED"
        status["status"] = "COMPLETED_WITH_HELD_OUT_FAILURE"
    else:
        heldout_dir = output_root / "experiments" / heldout_label
        status["held_out_evaluation"] = {
            "status": "COMPLETED_ONCE_AT_FROZEN_VALIDATION_THRESHOLDS",
            "split": "test",
            "sample_count": 484,
            "missing_supported_classes": ["chicken", "cucumber_pickled_ch", "juice_orange", "mayonnaise"],
            "analysis_summary": str(heldout_dir / "analysis" / "analysis-summary.json"),
            "inference_metrics": heldout["inference_metrics_from_prediction_records"],
            "operating_point": heldout["global_operating_point"],
            "threshold_policy": heldout["operating_point_rule"],
        }
        status["status"] = "COMPLETED"
    final_report = {
        "status": status["status"],
        "created_at": datetime.now().astimezone().isoformat(),
        "stage1_completed_epochs": json.loads((stage1_run / "training-progress.json").read_text(encoding="utf-8")).get("completed_epochs"),
        "continuation_status": continuation_state.get("status"),
        "candidate_checkpoints": candidates,
        "candidate_errors": candidate_errors,
        "selection_validation_runs": completed_runs,
        "selected_validation_candidate": status.get("selected_validation_candidate"),
        "selection_validation_metrics": status.get("selection_validation_metrics"),
        "pipeline_compatibility": status.get("pipeline_compatibility"),
        "held_out_evaluation": status.get("held_out_evaluation"),
        "limits": [
            "held-out images were not used to choose checkpoint, inference mode, resolution, or thresholds",
            "four supported classes have no held-out ground truth and have no independent held-out estimate",
            "unsupported-food, empty-plate, and non-food rejection are not measured because no separately verified labeled negative evaluation manifest is available",
            "no camera-specific or physical SmartNutri reliability claim is made",
        ],
    }
    (output_root / "final-evaluation-report.json").write_text(json.dumps(final_report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    _write_state(status_path, status)
    return final_report


def main() -> int:
    parser = argparse.ArgumentParser(description="Sequential local validation optimization and one frozen held-out evaluation")
    parser.add_argument("--base-config", type=Path, default=WORKSPACE / "training/configs/myfoodrepo-v24-training.json")
    parser.add_argument("--stage1-run", type=Path, default=WORKSPACE / "runs/food-detection/baseline-v24")
    parser.add_argument("--stage2-run", type=Path, default=WORKSPACE / "runs/food-detection/myfoodrepo-v24-refinement")
    parser.add_argument("--starting-backup", type=Path, default=WORKSPACE / ".cache/training-recovery/baseline-v24-reboot-recovery-20261212-113421")
    parser.add_argument("--continuation-state", type=Path, default=WORKSPACE / ".cache/training-recovery/refinement-continuation-status.json")
    parser.add_argument("--status-path", type=Path, default=WORKSPACE / ".cache/training-recovery/posttrain-evaluation-status.json")
    parser.add_argument("--output-root", type=Path, default=WORKSPACE / "runs/food-detection/myfoodrepo-evaluation-20261212")
    args = parser.parse_args()
    try:
        result = run(args)
        print(json.dumps({"status": result["status"], "report": str(args.output_root / "final-evaluation-report.json")}, sort_keys=True))
        return 0 if result["status"] == "COMPLETED" else 2
    except (OSError, ValueError, RuntimeError, TypeError, KeyError, json.JSONDecodeError, subprocess.SubprocessError) as exc:
        print(f"post-training evaluation failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
