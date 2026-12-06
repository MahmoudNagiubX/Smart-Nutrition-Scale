from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json

import cv2
import numpy as np


CORRUPTION_OPERATIONS = (
    "resize_loss",
    "gaussian_blur",
    "motion_blur",
    "gaussian_noise",
    "rgb565",
    "jpeg",
    "exposure",
    "gamma",
    "color_shift",
    "shadow",
    "vignette",
)


@dataclass(frozen=True, slots=True)
class CorruptionResult:
    image: np.ndarray
    operation: str
    severity: int
    seed: int
    config_sha256: str


def _quantize_channel(channel: np.ndarray, bits: int) -> np.ndarray:
    maximum = (1 << bits) - 1
    quantized = (channel.astype(np.uint16) * maximum + 127) // 255
    return ((quantized * 255 + maximum // 2) // maximum).astype(np.uint8)


def _apply(image: np.ndarray, operation: str, severity: int, seed: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    height, width = image.shape[:2]
    if operation == "resize_loss":
        scale = max(0.25, 1.0 - 0.15 * severity)
        small = cv2.resize(image, (max(1, round(width * scale)), max(1, round(height * scale))), interpolation=cv2.INTER_AREA)
        return cv2.resize(small, (width, height), interpolation=cv2.INTER_LINEAR)
    if operation == "gaussian_blur":
        kernel = 3 + 2 * severity
        return cv2.GaussianBlur(image, (kernel, kernel), sigmaX=0.4 + severity * 0.4)
    if operation == "motion_blur":
        length = 3 + 2 * severity
        kernel = np.zeros((length, length), dtype=np.float32)
        cv2.line(kernel, (0, length // 2), (length - 1, length // 2), 1.0, thickness=1)
        kernel /= kernel.sum()
        return cv2.filter2D(image, -1, kernel)
    if operation == "gaussian_noise":
        sigma = 5.0 + severity * 5.0
        noise = rng.normal(0.0, sigma, image.shape).astype(np.float32)
        return np.clip(image.astype(np.float32) + noise, 0, 255).astype(np.uint8)
    if operation == "rgb565":
        b, g, r = cv2.split(image)
        return cv2.merge((_quantize_channel(b, 5), _quantize_channel(g, 6), _quantize_channel(r, 5)))
    if operation == "jpeg":
        quality = max(20, 95 - 15 * severity)
        ok, encoded = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, quality])
        if not ok:
            raise ValueError("OpenCV could not encode JPEG corruption")
        decoded = cv2.imdecode(encoded, cv2.IMREAD_COLOR)
        if decoded is None:
            raise ValueError("OpenCV could not decode its JPEG corruption output")
        return decoded
    if operation == "exposure":
        gain = 1.0 + 0.12 * severity
        bias = 2.0 * severity
        return np.clip(image.astype(np.float32) * gain + bias, 0, 255).astype(np.uint8)
    if operation == "gamma":
        gamma = 1.0 + 0.18 * severity
        values = np.arange(256, dtype=np.float32) / 255.0
        lut = np.clip(np.round(np.power(values, gamma) * 255.0), 0, 255).astype(np.uint8)
        return cv2.LUT(image, lut)
    if operation == "color_shift":
        gains = np.array((1.0 + 0.06 * severity, 1.0 - 0.035 * severity, 1.0 + 0.02 * severity), dtype=np.float32)
        return np.clip(image.astype(np.float32) * gains.reshape(1, 1, 3), 0, 255).astype(np.uint8)
    y, x = np.indices((height, width), dtype=np.float32)
    if operation == "shadow":
        center_x = float(rng.uniform(0.2, 0.8)) * width
        center_y = float(rng.uniform(0.2, 0.8)) * height
        radius_x = max(1.0, width * (0.2 + 0.07 * severity))
        radius_y = max(1.0, height * (0.2 + 0.07 * severity))
        ellipse = ((x - center_x) / radius_x) ** 2 + ((y - center_y) / radius_y) ** 2
        mask = np.clip(1.0 - 0.55 * np.exp(-0.5 * ellipse), 0.35, 1.0)
        return np.clip(image.astype(np.float32) * mask[..., None], 0, 255).astype(np.uint8)
    if operation == "vignette":
        center_x, center_y = (width - 1) / 2, (height - 1) / 2
        distance = np.sqrt(((x - center_x) / max(width / 2, 1)) ** 2 + ((y - center_y) / max(height / 2, 1)) ** 2)
        mask = np.clip(1.0 - (0.08 + 0.075 * severity) * distance**2, 0.3, 1.0)
        return np.clip(image.astype(np.float32) * mask[..., None], 0, 255).astype(np.uint8)
    raise ValueError(f"unknown corruption operation: {operation}")


def corrupt_image(image_bgr: np.ndarray, operation: str, *, severity: int, seed: int) -> CorruptionResult:
    if not isinstance(image_bgr, np.ndarray) or image_bgr.dtype != np.uint8 or image_bgr.ndim != 3 or image_bgr.shape[2] != 3:
        raise ValueError("corruption input must be a uint8 BGR image")
    if operation not in CORRUPTION_OPERATIONS:
        raise ValueError(f"unknown corruption operation: {operation}")
    if isinstance(severity, bool) or not isinstance(severity, int) or not 1 <= severity <= 5:
        raise ValueError("severity must be an integer from 1 through 5")
    if isinstance(seed, bool) or not isinstance(seed, int) or seed < 0:
        raise ValueError("seed must be a nonnegative integer")
    original_shape = image_bgr.shape
    result = np.ascontiguousarray(_apply(image_bgr, operation, severity, seed))
    if result.shape != original_shape or result.dtype != np.uint8:
        raise RuntimeError("corruption must preserve BGR uint8 shape and annotation coordinates")
    descriptor = {
        "algorithm_version": "opencv-numpy-corruptions-v1",
        "operation": operation,
        "severity": severity,
        "seed": seed,
        "opencv_version": cv2.__version__,
        "numpy_version": np.__version__,
    }
    config_sha256 = hashlib.sha256(json.dumps(descriptor, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()
    return CorruptionResult(result, operation, severity, seed, config_sha256)
