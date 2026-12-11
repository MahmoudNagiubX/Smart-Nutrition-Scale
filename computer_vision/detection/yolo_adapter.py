from __future__ import annotations

import hashlib
import importlib
from importlib import metadata
import os
from pathlib import Path
import threading
from unittest.mock import patch

import numpy as np

from computer_vision.preprocessing.pipeline import ProcessingResult

from .contracts import Detection, ModelUnavailableError


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


class LocalYoloDetector:
    """Lazy YOLO adapter. It accepts only an existing, hash-pinned local checkpoint."""

    def __init__(
        self,
        checkpoint_path: Path,
        class_map: dict[int, str],
        *,
        class_names: dict[int, str],
        taxonomy_version: str,
        checkpoint_sha256: str,
        trusted_checkpoint: bool,
        confidence_threshold: float = 0.25,
        image_size: int = 640,
        expected_ultralytics_version: str | None = None,
    ) -> None:
        path = Path(checkpoint_path)
        if not path.is_absolute():
            raise ModelUnavailableError("checkpoint must be an absolute local file path")
        current = Path(path.absolute().anchor)
        for part in path.absolute().parts[1:]:
            current = current / part
            if current.is_symlink() or (hasattr(current, "is_junction") and current.is_junction()):
                raise ModelUnavailableError("checkpoint path cannot traverse a symlink or junction")
        try:
            resolved = path.resolve(strict=True)
        except OSError as exc:
            raise ModelUnavailableError(f"local checkpoint does not exist: {path}") from exc
        if not resolved.is_file() or resolved.suffix.lower() != ".pt" or resolved.stat().st_size <= 0:
            raise ModelUnavailableError("checkpoint must be a nonempty local .pt file")
        if not checkpoint_sha256 or _sha256(resolved) != checkpoint_sha256.lower():
            raise ModelUnavailableError("checkpoint SHA-256 does not match the pinned manifest value")
        if not taxonomy_version:
            raise ModelUnavailableError("taxonomy version is required")
        if not class_map or sorted(class_map) != list(range(len(class_map))) or any(not name for name in class_map.values()):
            raise ModelUnavailableError("class map must use contiguous deterministic IDs and nonempty food IDs")
        if set(class_names) != set(class_map) or any(not name for name in class_names.values()):
            raise ModelUnavailableError("display-name map must align exactly with canonical class IDs")
        if not 0 <= confidence_threshold <= 1 or not 32 <= image_size <= 2048 or image_size % 32:
            raise ModelUnavailableError("confidence or input size is outside its supported range")
        self.checkpoint_path = resolved
        self.class_map = dict(class_map)
        self.class_names = dict(class_names)
        self.taxonomy_version = taxonomy_version
        self.checkpoint_sha256 = checkpoint_sha256.lower()
        self.trusted_checkpoint = trusted_checkpoint
        self.confidence_threshold = confidence_threshold
        self.image_size = image_size
        self.expected_ultralytics_version = expected_ultralytics_version
        self._model: object | None = None
        self._lock = threading.Lock()

    def _load_model(self) -> object:
        if not self.trusted_checkpoint:
            raise ModelUnavailableError("checkpoint must be explicitly reviewed as trusted before deserialization")
        if self._model is not None:
            return self._model
        if not self.expected_ultralytics_version:
            raise ModelUnavailableError("an exact local Ultralytics version must be pinned before model loading")
        try:
            installed_version = metadata.version("ultralytics")
        except metadata.PackageNotFoundError as exc:
            raise ModelUnavailableError("Ultralytics is not installed; offline inference is unavailable") from exc
        if self.expected_ultralytics_version and installed_version != self.expected_ultralytics_version:
            raise ModelUnavailableError(
                f"local Ultralytics version {installed_version} does not match expected {self.expected_ultralytics_version}"
            )
        with self._lock:
            if self._model is None:
                offline_env = {
                    "HF_HUB_OFFLINE": "1",
                    "TRANSFORMERS_OFFLINE": "1",
                    "YOLO_OFFLINE": "1",
                    "ULTRALYTICS_OFFLINE": "true",
                    "YOLO_AUTOINSTALL": "false",
                    "WANDB_DISABLED": "true",
                    "DO_NOT_TRACK": "1",
                }
                try:
                    with patch.dict(os.environ, offline_env):
                        ultralytics = importlib.import_module("ultralytics")
                        settings = getattr(ultralytics, "settings", None)
                        if settings is not None:
                            for key in ("sync", "clearml", "comet", "dvc", "mlflow", "raytune", "wandb", "tensorboard"):
                                settings[key] = False
                        model = ultralytics.YOLO(str(self.checkpoint_path))
                        model_names = getattr(model, "names", None)
                        if isinstance(model_names, dict):
                            normalized_names = {int(index): str(name) for index, name in model_names.items()}
                        elif isinstance(model_names, (list, tuple)):
                            normalized_names = {index: str(name) for index, name in enumerate(model_names)}
                        else:
                            normalized_names = {}
                        if normalized_names != self.class_names:
                            raise ValueError("checkpoint class names do not match the versioned taxonomy")
                except Exception as exc:
                    raise ModelUnavailableError(f"local YOLO checkpoint could not be loaded offline: {type(exc).__name__}") from exc
                self._model = model
        return self._model

    @staticmethod
    def _tolist(value: object) -> list[object]:
        if hasattr(value, "detach"):
            value = value.detach()
        if hasattr(value, "cpu"):
            value = value.cpu()
        if hasattr(value, "tolist"):
            value = value.tolist()
        return value

    def detect(self, processed_frame: ProcessingResult) -> tuple[Detection, ...]:
        if not processed_frame.valid or processed_frame.image_bgr is None or processed_frame.transform is None:
            raise ValueError("detector requires a valid processed frame")
        if processed_frame.image_bgr.dtype != np.uint8 or processed_frame.image_bgr.ndim != 3 or processed_frame.image_bgr.shape[2] != 3:
            raise ValueError("detector input must be a uint8 BGR image")
        model = self._load_model()
        try:
            results = model.predict(
                source=processed_frame.image_bgr.copy(),
                imgsz=self.image_size,
                conf=self.confidence_threshold,
                verbose=False,
                stream=False,
            )
        except Exception as exc:
            raise ModelUnavailableError(f"local YOLO inference failed: {type(exc).__name__}") from exc
        detections: list[Detection] = []
        for result in results or ():
            boxes = getattr(result, "boxes", None)
            if boxes is None:
                continue
            xyxy_rows = self._tolist(getattr(boxes, "xyxy", []))
            class_rows = self._tolist(getattr(boxes, "cls", []))
            confidence_rows = self._tolist(getattr(boxes, "conf", []))
            for box, class_value, confidence in zip(xyxy_rows, class_rows, confidence_rows):
                class_index = int(class_value)
                food_id = self.class_map.get(class_index)
                if food_id is None:
                    raise ModelUnavailableError(f"model returned unmapped class ID {class_index}")
                mapped_box = processed_frame.transform.to_source_bbox(tuple(float(value) for value in box))
                detections.append(
                    Detection(
                        canonical_food_id=food_id,
                        bbox_xyxy=mapped_box,
                        score=float(confidence),
                        frame_id=processed_frame.frame_id,
                        captured_at=processed_frame.captured_at,
                    )
                )
        return tuple(detections)
