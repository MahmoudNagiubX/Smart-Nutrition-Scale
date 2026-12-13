from __future__ import annotations

import hashlib
import importlib
from importlib import metadata
import math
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
        device: int | str | None = None,
        nms: bool | None = None,
        iou_threshold: float = 0.7,
        augment: bool = False,
        agnostic_nms: bool = False,
        max_det: int = 300,
        class_confidence_thresholds: dict[int, float] | None = None,
        allowed_class_ids: frozenset[int] | None = None,
        rectangular_inference: bool = True,
        filter_before_nms: bool = False,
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
        if (
            not class_map
            or any(type(class_id) is not int or class_id < 0 for class_id in class_map)
            or any(not isinstance(food_id, str) or not food_id.strip() for food_id in class_map.values())
            or len(set(class_map.values())) != len(class_map)
        ):
            raise ModelUnavailableError("class map must contain unique nonnegative model IDs and food IDs")
        if set(class_names) != set(class_map) or any(not isinstance(name, str) or not name.strip() for name in class_names.values()):
            raise ModelUnavailableError("display-name map must align exactly with mapped model class IDs")
        if not isinstance(confidence_threshold, (int, float)) or isinstance(confidence_threshold, bool) or not math.isfinite(confidence_threshold) or not 0 <= confidence_threshold <= 1 or not 32 <= image_size <= 2048 or image_size % 32:
            raise ModelUnavailableError("confidence or input size is outside its supported range")
        if device is not None and (
            isinstance(device, bool)
            or not isinstance(device, (int, str))
            or (isinstance(device, int) and device < 0)
            or (isinstance(device, str) and not device.strip())
        ):
            raise ModelUnavailableError("inference device must be a nonnegative index or a named device")
        if nms is not None and not isinstance(nms, bool):
            raise ModelUnavailableError("NMS mode must be boolean or unspecified")
        if not isinstance(iou_threshold, (int, float)) or isinstance(iou_threshold, bool) or not math.isfinite(iou_threshold) or not 0 < iou_threshold <= 1:
            raise ModelUnavailableError("IoU threshold must be finite and in (0, 1]")
        if not isinstance(augment, bool) or not isinstance(agnostic_nms, bool):
            raise ModelUnavailableError("augmentation and agnostic NMS settings must be boolean")
        if not isinstance(filter_before_nms, bool) or (filter_before_nms and allowed_class_ids is None):
            raise ModelUnavailableError("pre-NMS class filtering requires an explicit allowed class set")
        if augment and nms is not True:
            raise ModelUnavailableError("test-time augmentation requires one-to-many inference with NMS")
        if isinstance(max_det, bool) or not isinstance(max_det, int) or not 1 <= max_det <= 3000:
            raise ModelUnavailableError("maximum detections must be an integer in [1, 3000]")
        if class_confidence_thresholds is not None:
            if not isinstance(class_confidence_thresholds, dict):
                raise ModelUnavailableError("class confidence thresholds must be a class-ID map")
            for class_id, threshold in class_confidence_thresholds.items():
                if isinstance(class_id, bool) or not isinstance(class_id, int) or class_id not in class_map:
                    raise ModelUnavailableError("class confidence threshold contains an unmapped class ID")
                if isinstance(threshold, bool) or not isinstance(threshold, (int, float)) or not math.isfinite(threshold) or not 0 <= threshold <= 1:
                    raise ModelUnavailableError("class confidence thresholds must be finite and in [0, 1]")
        self.checkpoint_path = resolved
        self.class_map = dict(class_map)
        self.class_names = dict(class_names)
        self.taxonomy_version = taxonomy_version
        self.checkpoint_sha256 = checkpoint_sha256.lower()
        self.trusted_checkpoint = trusted_checkpoint
        self.confidence_threshold = confidence_threshold
        self.image_size = image_size
        self.device = device
        self.nms = nms
        self.iou_threshold = float(iou_threshold)
        self.augment = augment
        self.agnostic_nms = agnostic_nms
        self.max_det = max_det
        self.class_confidence_thresholds = dict(class_confidence_thresholds or {})
        if allowed_class_ids is not None and (
            not allowed_class_ids or not allowed_class_ids.issubset(class_map)
            or any(type(class_id) is not int for class_id in allowed_class_ids)
        ):
            raise ModelUnavailableError("allowed classes must be a nonempty subset of the checkpoint classes")
        self.allowed_class_ids = allowed_class_ids
        self.rectangular_inference = rectangular_inference
        self.filter_before_nms = filter_before_nms
        self.expected_ultralytics_version = expected_ultralytics_version
        self._model: object | None = None
        self._lock = threading.Lock()
        self._inference_lock = threading.Lock()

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
                        if any(normalized_names.get(index) != name for index, name in self.class_names.items()):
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
        confidence_floor = min((self.confidence_threshold, *self.class_confidence_thresholds.values()))
        with self._inference_lock:
            native_model = getattr(model, "model", None)
            previous_end2end: bool | None = None
            change_end2end = self.nms is not None
            try:
                if change_end2end:
                    if native_model is None or not hasattr(native_model, "end2end"):
                        raise ValueError("loaded model cannot select the requested one-to-one or NMS head")
                    previous_end2end = bool(native_model.end2end)
                    native_model.end2end = self.nms is False
                results = model.predict(
                    source=processed_frame.image_bgr.copy(),
                    imgsz=self.image_size,
                    device=self.device,
                    conf=confidence_floor,
                    iou=self.iou_threshold,
                    nms=self.nms,
                    augment=self.augment,
                    max_det=self.max_det,
                    agnostic_nms=self.agnostic_nms,
                    rect=self.rectangular_inference,
                    classes=sorted(self.allowed_class_ids) if self.filter_before_nms else None,
                    verbose=False,
                    stream=False,
                )
            except Exception as exc:
                raise ModelUnavailableError(f"local YOLO inference failed: {type(exc).__name__}") from exc
            finally:
                if change_end2end and previous_end2end is not None:
                    native_model.end2end = previous_end2end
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
                if self.allowed_class_ids is not None and class_index not in self.allowed_class_ids:
                    continue
                food_id = self.class_map.get(class_index)
                if food_id is None:
                    raise ModelUnavailableError(f"model returned unmapped class ID {class_index}")
                threshold = self.class_confidence_thresholds.get(class_index, self.confidence_threshold)
                if float(confidence) < threshold:
                    continue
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
