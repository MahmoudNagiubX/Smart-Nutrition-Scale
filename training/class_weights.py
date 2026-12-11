from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import torch


def inverse_sqrt_class_weights(counts: np.ndarray, *, maximum: float = 3.0) -> np.ndarray:
    """Return mean-one, capped inverse-square-root weights for observed classes."""
    values = np.asarray(counts, dtype=np.float64)
    if values.ndim != 1 or values.size == 0 or not np.isfinite(values).all() or np.any(values < 0):
        raise ValueError("class counts must be a nonempty vector of finite nonnegative values")
    if isinstance(maximum, bool) or not np.isfinite(maximum) or maximum < 1.0:
        raise ValueError("maximum class weight must be finite and at least 1")
    if np.any(values == 0):
        raise ValueError("every taxonomy class must have positive training support")
    weights = np.sqrt(values.max() / values)
    weights = np.minimum(weights, maximum)
    weights /= weights.mean()
    return weights.astype(np.float32)


def install_training_class_weights(trainer: object) -> None:
    """Attach support-derived class weights before the detector creates its loss."""
    train_loader = getattr(trainer, "train_loader", None)
    dataset = getattr(train_loader, "dataset", None)
    labels = getattr(dataset, "labels", None)
    data = getattr(trainer, "data", None)
    if not isinstance(labels, list) or not isinstance(data, dict) or not isinstance(data.get("names"), dict):
        raise RuntimeError("YOLO training labels or class names are unavailable for class balancing")

    class_ids = sorted(int(key) for key in data["names"])
    if class_ids != list(range(len(class_ids))):
        raise RuntimeError("YOLO taxonomy class IDs are not contiguous")
    counts = np.zeros(len(class_ids), dtype=np.int64)
    for row in labels:
        if not isinstance(row, dict) or "cls" not in row:
            raise RuntimeError("YOLO dataset contains a malformed training label row")
        classes = np.asarray(row["cls"], dtype=np.int64).reshape(-1)
        if classes.size and (classes.min() < 0 or classes.max() >= len(counts)):
            raise RuntimeError("YOLO dataset label class is outside the configured taxonomy")
        counts += np.bincount(classes, minlength=len(counts))
    weights = inverse_sqrt_class_weights(counts)

    model = getattr(trainer, "model", None)
    if model is None:
        raise RuntimeError("YOLO model is unavailable for class balancing")
    model.class_weights = torch.as_tensor(weights, dtype=torch.float32)

    save_dir = Path(getattr(trainer, "save_dir"))
    save_dir.mkdir(parents=True, exist_ok=True)
    names = data["names"]
    report: dict[str, Any] = {
        "algorithm": "capped_inverse_sqrt_instance_frequency_mean_one_v1",
        "cap_before_mean_normalization": 3.0,
        "class_support": {
            str(index): {"name": str(names[index]), "instances": int(counts[index]), "weight": float(weights[index])}
            for index in class_ids
        },
        "frequency_ratio_max_to_min": float(counts.max() / counts.min()),
    }
    (save_dir / "class_weights.json").write_text(
        json.dumps(report, sort_keys=True, indent=2) + "\n",
        encoding="utf-8",
    )
