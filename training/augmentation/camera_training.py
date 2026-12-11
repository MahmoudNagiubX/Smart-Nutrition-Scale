from __future__ import annotations

from dataclasses import dataclass, field
import json
from pathlib import Path
from typing import Any

import numpy as np

from .corruptions import CORRUPTION_OPERATIONS, corrupt_image


CAMERA_AUGMENTATION_VERSION = "smartnutri-camera-mild-v1"


@dataclass(slots=True)
class CameraPhotometricAugmentation:
    """Apply rare, mild camera blur/noise while leaving boxes unchanged."""

    seed: int
    blur_probability: float = 0.05
    noise_probability: float = 0.05
    _rng: np.random.Generator = field(init=False, repr=False)

    def __post_init__(self) -> None:
        if isinstance(self.seed, bool) or not isinstance(self.seed, int) or self.seed < 0:
            raise ValueError("camera augmentation seed must be a nonnegative integer")
        if any(not 0.0 <= probability <= 1.0 for probability in (self.blur_probability, self.noise_probability)):
            raise ValueError("camera augmentation probabilities must be in [0, 1]")
        self._rng = np.random.default_rng(self.seed)

    def __call__(self, labels: dict[str, Any]) -> dict[str, Any]:
        image = labels.get("img")
        if not isinstance(image, np.ndarray) or image.dtype != np.uint8 or image.ndim != 3 or image.shape[2] != 3:
            raise ValueError("YOLO training augmentation expects a uint8 BGR image")

        if self._rng.random() < self.blur_probability:
            operation = str(self._rng.choice(("gaussian_blur", "motion_blur")))
        elif self._rng.random() < self.noise_probability:
            operation = "gaussian_noise"
        else:
            return labels

        result = corrupt_image(
            image,
            operation,
            severity=1,
            seed=int(self._rng.integers(0, np.iinfo(np.int32).max)),
        )
        labels["img"] = result.image
        return labels

    def metadata(self) -> dict[str, object]:
        return {
            "version": CAMERA_AUGMENTATION_VERSION,
            "operations": list(CORRUPTION_OPERATIONS),
            "training_operations": {
                "gaussian_blur_or_motion_blur": {"probability": self.blur_probability, "severity": 1},
                "gaussian_noise": {"probability": self.noise_probability, "severity": 1},
            },
            "maximum_clean_probability_before_standard_yolo_augmentations": round(
                (1.0 - self.blur_probability) * (1.0 - self.noise_probability), 6
            ),
            "seed": self.seed,
        }


def install_camera_photometric_augmentation(trainer: object) -> None:
    """Insert the transform into the train pipeline before HSV and save its settings."""
    train_loader = getattr(trainer, "train_loader", None)
    dataset = getattr(train_loader, "dataset", None)
    pipeline = getattr(getattr(dataset, "transforms", None), "transforms", None)
    if not isinstance(pipeline, list):
        raise RuntimeError("YOLO training transform pipeline is unavailable")
    if any(isinstance(transform, CameraPhotometricAugmentation) for transform in pipeline):
        raise RuntimeError("camera augmentation was already installed")
    hsv_index = next((index for index, transform in enumerate(pipeline) if type(transform).__name__ == "RandomHSV"), None)
    if hsv_index is None:
        raise RuntimeError("YOLO RandomHSV stage is unavailable for camera augmentation insertion")

    args = getattr(trainer, "args", None)
    seed = getattr(args, "seed", 17)
    augmentation = CameraPhotometricAugmentation(seed=int(seed))
    pipeline.insert(hsv_index, augmentation)

    save_dir = Path(getattr(trainer, "save_dir"))
    save_dir.mkdir(parents=True, exist_ok=True)
    (save_dir / "camera_augmentation.json").write_text(
        json.dumps(augmentation.metadata(), sort_keys=True, indent=2) + "\n",
        encoding="utf-8",
    )
