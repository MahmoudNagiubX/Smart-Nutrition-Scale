"""Sequence demo checkpoint comparison, conditional pilot, and independent evaluation."""
import argparse
import csv
import json
from datetime import datetime
import os
from pathlib import Path
import subprocess
import sys

from training.demo_recovery import validation_key, write


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def workflow(backup, output, dataset, completed_pilot=None):
    output.mkdir(parents=True, exist_ok=False)
    candidates = []

    def run(module, *args):
        command = [sys.executable, "-B", "-u", "-m", module, *map(str, args)]
        print(subprocess.list2cmdline(command), flush=True)
        subprocess.run(command, check=True)

    def evaluate(checkpoint, tag, mode, size=640, taxonomy=None):
        destination = output / tag
        args = ["--pilot-taxonomy", taxonomy] if taxonomy else []
        run("training.demo_recovery", "--checkpoint", checkpoint, "--output", destination,
            "--device", "0", "--mode", mode, "--size", size, "--skip-frequencies", *args)
        for report in sorted(destination.glob("*/metrics.json")):
            candidates.append((read(report), report.parent / "inference.json"))

    baseline = backup / "baseline-v24" / "best.pt"
    refinement = Path("runs/food-detection/myfoodrepo-v24-refinement/weights/best.pt")
    evaluate(baseline, "a-baseline-one", "one")
    evaluate(baseline, "a-baseline-many", "many")
    # The stopped broad refinement never matched the original checkpoint.
    # Keep that comparison optional when a completed specialist is available.
    for mode in (() if completed_pilot else ("many", "one")):
        try:
            evaluate(refinement, f"a-refinement-{mode}", mode)
        except subprocess.CalledProcessError as error:
            print(f"Refinement {mode} evaluation failed ({error.returncode}); baseline comparison remains available",
                  flush=True)
    def candidate_key(item):
        metrics, _ = item
        hit, useful, score = validation_key(metrics)
        scope_size = len(metrics["configuration"]["selected_ids"]) if hit else 0
        return hit, useful, scope_size, score

    best, profile = max(candidates, key=candidate_key)
    winner = read(profile)
    try:
        evaluate(Path(winner["checkpoint"]), "a-best-768", winner["mode"], 768)
    except subprocess.CalledProcessError as error:
        print(f"768-pixel comparison failed ({error.returncode}); using successful comparisons", flush=True)
    best, profile = max(candidates, key=candidate_key)
    # Reserve eight hours before the earliest possible Monday submission time.
    pilot_cutoff = datetime(2026, 12, 13, 12).astimezone()
    pilot_status = "unneeded; Experiment A met both targets"
    if completed_pilot:
        before_pilot = max(candidates, key=candidate_key)[0]
        start = len(candidates)
        for mode in ("one", "many"):
            evaluate(completed_pilot / "weights" / "best.pt", f"b-{mode}", mode,
                     taxonomy=dataset / "taxonomy.json")
        pilot_winner = read(max(candidates[start:], key=candidate_key)[1])
        try:
            evaluate(completed_pilot / "weights" / "best.pt", "b-best-768",
                     pilot_winner["mode"], 768, taxonomy=dataset / "taxonomy.json")
        except subprocess.CalledProcessError as error:
            print(f"768-pixel specialist comparison failed ({error.returncode})", flush=True)
        pilot_status = "completed dedicated five-epoch run"
        pilot_best = max(candidates[start:], key=lambda item: validation_key(item[0]))[0]["micro"]
        baseline = before_pilot["micro"]
        with (completed_pilot / "results.csv").open(newline="", encoding="utf-8") as stream:
            history = list(csv.DictReader(stream))
        fitness = [float(row["metrics/mAP50-95(B)"]) for row in history]
        improving = len(fitness) >= 5 and max(fitness[-2:]) >= max(fitness[:-2]) + .003
        if (improving and pilot_best["precision"] >= .80 and
            pilot_best["recall"] >= baseline["recall"] + .03 and
            datetime.now().astimezone() < pilot_cutoff):
            try:
                extension = output / "b-refinement"
                run("training.demo_pilot", "--dataset", dataset, "--checkpoint",
                    completed_pilot / "weights" / "best.pt", "--output", extension,
                    "--epochs", "5", "--refine")
                for mode in ("one", "many"):
                    evaluate(extension / "weights" / "best.pt", f"b-refined-{mode}", mode,
                             taxonomy=dataset / "taxonomy.json")
                pilot_status += " and separate five-epoch low-rate refinement"
            except subprocess.CalledProcessError as error:
                pilot_status += f"; extension failed ({error.returncode})"
    elif not validation_key(best)[0]:
        if datetime.now().astimezone() >= pilot_cutoff:
            pilot_status = "skipped to preserve the submission buffer"
        elif not (dataset / "taxonomy.json").is_file():
            pilot_status = "prepared dataset unavailable"
        else:
            try:
                pilot = output / "b-pilot"
                if os.name == "nt":
                    monitor = Path("scripts/watch-myfoodrepo-training.ps1").resolve()
                    monitor_config = output / "pilot-monitor.json"
                    write(monitor_config, {"epochs": 5, "batch": 15, "patience": 5})
                    subprocess.Popen([
                        "powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(monitor),
                        "-RunDir", str(pilot.resolve()), "-ConfigPath", str(monitor_config.resolve()),
                        "-StageName", "Specialized 20-food pilot", "-CumulativeBudget", "5",
                    ], creationflags=subprocess.CREATE_NEW_CONSOLE)
                run("training.demo_pilot", "--dataset", dataset, "--checkpoint",
                    read(profile)["checkpoint"], "--output", pilot, "--epochs", "5")
                for mode in ("one", "many"):
                    evaluate(pilot / "weights" / "best.pt", f"b-{mode}", mode,
                             taxonomy=dataset / "taxonomy.json")
                pilot_status = "completed"
            except subprocess.CalledProcessError as error:
                pilot_status = f"failed with subprocess exit {error.returncode}"
    best, profile = max(candidates, key=candidate_key)
    chosen = read(profile)
    chosen["selection_report"] = str(profile.with_name("metrics.json").resolve())
    chosen["met_validation_targets"] = validation_key(best)[0]
    chosen["pilot_status"] = pilot_status
    for label, report_path in (
        ("classifier", Path("runs/food-detection/demo-c-efficientnet/classifier-report.json")),
        ("hybrid", Path("runs/food-detection/demo-d-hybrid/classifier-report.json")),
    ):
        chosen[f"{label}_validation_report"] = str(report_path.resolve()) if report_path.is_file() else None
    chosen["deployment_task"] = "multi-object detection"
    write(output / "selected-inference.json", chosen)
    write(output / "comparison.json", [
        {"profile": str(path), "deployment": metrics["micro"], "ap": metrics["ap"],
         "image_coverage": metrics["image_coverage"]} for metrics, path in candidates
    ])
    print(f"Frozen demo checkpoint {chosen['checkpoint']} with validation metrics {best['micro']}",
          flush=True)
    options = ["--pilot-taxonomy", dataset / "taxonomy.json"] if chosen["model_ids"] is not None else []
    run("training.demo_recovery", "--checkpoint", chosen["checkpoint"], "--output", output / "held-out",
        "--device", chosen["device"], "--mode", chosen["mode"], "--size", chosen["size"],
        "--frozen", output / "selected-inference.json", *options)
    run("training.demo_pipeline_check", "--profile", output / "selected-inference.json",
        "--output", output / "pipeline-check.json")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--backup", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--pilot-dataset", type=Path, required=True)
    parser.add_argument("--completed-pilot", type=Path)
    args = parser.parse_args()
    workflow(args.backup, args.output, args.pilot_dataset, args.completed_pilot)
