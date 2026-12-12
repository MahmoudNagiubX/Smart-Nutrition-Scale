"""Freeze the best single-food validation policy and evaluate it once on test."""
import json
import os
from pathlib import Path
import subprocess
import sys

from computer_vision.detection.yolo_adapter import _sha256


def main():
    root = Path("runs/food-detection")
    runs = [root / "demo-c-final-calibration", root / "demo-c-final-adaptation",
            root / "demo-c-explicit-unknown"]
    candidates = []
    for run in runs:
        report_path = run / "classifier-report.json"
        if not report_path.is_file():
            continue
        report = json.loads(report_path.read_text(encoding="utf-8"))
        known = report["val-full"]
        false_accept = report["val-unsupported"]["false_acceptance"]
        key = (known["top1_accuracy"] >= .85 and known["macro_precision"] >= .8,
               known["coverage"] >= .75, -false_accept, known["micro_precision"] or 0)
        candidates.append((key, run, report))
    if not candidates:
        raise RuntimeError("No completed calibrated classifier is available")
    _, run, report = max(candidates, key=lambda row: row[0])
    head = run / "classifier-head.pt"
    selection = root / "demo-classifier-selected.json"
    with selection.open("x", encoding="utf-8") as stream:
        report.setdefault("class_confidence_thresholds",
                          {food: report["confidence_threshold"] for food in report["taxonomy"]})
        report.update(head_sha256=_sha256(head), selected_run=str(run.resolve()))
        json.dump(report, stream, indent=2)
    weights = Path(os.environ["USERPROFILE"]) / ".cache/torch/hub/checkpoints/efficientnet_b2_rwightman-c35c1473.pth"
    subprocess.run([sys.executable, "-B", "-m", "training.demo_classifier", "--weights", str(weights),
                    "--output", str(root / "demo-classifier-held-out"), "--existing-head", str(head),
                    "--frozen-policy", str(selection)], check=True)


if __name__ == "__main__":
    main()
