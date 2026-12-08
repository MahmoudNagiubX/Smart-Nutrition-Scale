from __future__ import annotations

from collections import OrderedDict
from dataclasses import asdict, dataclass, field, replace
from datetime import datetime
import hashlib
import json
import math
import threading
import time

import cv2
import numpy as np

from .decode import DecodedFrame, FrameDecodeError, FrameLimits, FramePacket, decode_frame


@dataclass(frozen=True, slots=True)
class ROI:
    """Normalized crop rectangle in the original frame, with x/y/width/height in [0, 1]."""

    x: float
    y: float
    width: float
    height: float

    def __post_init__(self) -> None:
        values = (self.x, self.y, self.width, self.height)
        if any(isinstance(value, bool) or not isinstance(value, (int, float)) for value in values):
            raise ValueError("ROI values must be numeric")
        if any(not math.isfinite(value) for value in values):
            raise ValueError("ROI values must be finite")
        if self.width <= 0 or self.height <= 0:
            raise ValueError("ROI must have positive width and height")

    def to_pixels(self, frame_width: int, frame_height: int) -> tuple[int, int, int, int]:
        if self.x < 0 or self.y < 0 or self.x + self.width > 1 or self.y + self.height > 1:
            raise ValueError("ROI must fit inside normalized frame bounds")
        x0 = max(0, min(frame_width - 1, math.floor(self.x * frame_width)))
        y0 = max(0, min(frame_height - 1, math.floor(self.y * frame_height)))
        x1 = max(x0 + 1, min(frame_width, math.ceil((self.x + self.width) * frame_width)))
        y1 = max(y0 + 1, min(frame_height, math.ceil((self.y + self.height) * frame_height)))
        return x0, y0, x1, y1


@dataclass(frozen=True, slots=True)
class QualityMetrics:
    luminance_mean: float
    luminance_std: float
    luminance_histogram_16: tuple[int, ...]
    laplacian_variance: float
    dark_fraction: float
    clipped_fraction: float
    noise_sigma_proxy: float
    roi_bounds: tuple[int, int, int, int] | None


@dataclass(frozen=True, slots=True)
class ProcessingConfig:
    frame_limits: FrameLimits = field(default_factory=FrameLimits)
    max_frame_age_ns: int = 2_000_000_000
    roi: ROI | None = None
    invalid_mean_threshold: float = 2.0
    invalid_std_threshold: float = 1.5
    max_clipped_fraction: float = 0.995
    low_light_mean_threshold: float = 70.0
    low_light_dark_fraction_threshold: float = 0.35
    noisy_sigma_threshold: float = 18.0
    blur_laplacian_variance_threshold: float = 40.0
    low_light_gamma: float = 0.68
    unsharp_amount: float = 0.25

    def __post_init__(self) -> None:
        if isinstance(self.max_frame_age_ns, bool) or not isinstance(self.max_frame_age_ns, int) or self.max_frame_age_ns <= 0:
            raise ValueError("maximum frame age must be positive")
        numeric_thresholds = (
            self.invalid_mean_threshold,
            self.invalid_std_threshold,
            self.max_clipped_fraction,
            self.low_light_mean_threshold,
            self.low_light_dark_fraction_threshold,
            self.noisy_sigma_threshold,
            self.blur_laplacian_variance_threshold,
            self.low_light_gamma,
            self.unsharp_amount,
        )
        if any(isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) for value in numeric_thresholds):
            raise ValueError("quality thresholds must be finite numeric values")
        fractions = (self.max_clipped_fraction, self.low_light_dark_fraction_threshold)
        if any(not 0 <= value <= 1 for value in fractions):
            raise ValueError("fraction thresholds must be in [0, 1]")
        if not 0 < self.low_light_gamma <= 1 or not 0 <= self.unsharp_amount <= 1:
            raise ValueError("enhancement strength is outside its bounded range")
        if min(
            self.invalid_mean_threshold,
            self.invalid_std_threshold,
            self.low_light_mean_threshold,
            self.noisy_sigma_threshold,
            self.blur_laplacian_variance_threshold,
        ) < 0:
            raise ValueError("quality thresholds cannot be negative")


@dataclass(frozen=True, slots=True)
class FrameTransform:
    source_width: int
    source_height: int
    crop_x: int
    crop_y: int
    output_width: int
    output_height: int

    def to_source_bbox(self, bbox_xyxy: tuple[float, float, float, float]) -> tuple[float, float, float, float]:
        x0, y0, x1, y1 = bbox_xyxy
        if any(isinstance(value, bool) or not isinstance(value, (int, float)) for value in bbox_xyxy):
            raise ValueError("detection box coordinates must be numeric")
        if not all(math.isfinite(float(value)) for value in bbox_xyxy) or x1 <= x0 or y1 <= y0:
            raise ValueError("detection box must be finite with positive area")
        x0 = min(max(x0, 0.0), float(self.output_width)) + self.crop_x
        x1 = min(max(x1, 0.0), float(self.output_width)) + self.crop_x
        y0 = min(max(y0, 0.0), float(self.output_height)) + self.crop_y
        y1 = min(max(y1, 0.0), float(self.output_height)) + self.crop_y
        if x1 <= x0 or y1 <= y0:
            raise ValueError("detection box does not overlap the processed frame")
        return x0, y0, x1, y1


@dataclass(frozen=True, slots=True)
class ProcessingResult:
    valid: bool
    reason: str | None
    profile: str
    image_bgr: np.ndarray | None
    before: QualityMetrics | None
    after: QualityMetrics | None
    transform: FrameTransform | None
    frame_id: str
    event_id: str
    captured_at: datetime
    config_sha256: str
    duration_ms: float


class FreshnessGuard:
    """Bounded duplicate/sequence state scoped to a device stream session."""

    def __init__(self, *, max_streams: int = 64, max_seen_frames: int = 4096) -> None:
        if max_streams <= 0 or max_seen_frames <= 0:
            raise ValueError("freshness-state bounds must be positive")
        self._max_streams = max_streams
        self._max_seen_frames = max_seen_frames
        self._last_sequence: OrderedDict[tuple[str, str], int] = OrderedDict()
        self._seen_frames: OrderedDict[tuple[str, str, str], None] = OrderedDict()
        self._lock = threading.Lock()

    def accept(self, packet: FramePacket, receiver_now_monotonic_ns: int, max_age_ns: int) -> str | None:
        if isinstance(receiver_now_monotonic_ns, bool) or not isinstance(receiver_now_monotonic_ns, int) or receiver_now_monotonic_ns < 0:
            return "invalid_receiver_timestamp"
        if receiver_now_monotonic_ns < packet.received_monotonic_ns:
            return "receiver_timestamp_in_future"
        if receiver_now_monotonic_ns - packet.received_monotonic_ns > max_age_ns:
            return "stale_frame"
        stream = (packet.device_id, packet.session_id)
        frame_key = (packet.device_id, packet.session_id, packet.frame_id)
        with self._lock:
            if frame_key in self._seen_frames:
                self._seen_frames.move_to_end(frame_key)
                return "duplicate_frame"
            previous_sequence = self._last_sequence.get(stream)
            if previous_sequence is not None and packet.sequence <= previous_sequence:
                return "out_of_order_sequence"
            self._last_sequence[stream] = packet.sequence
            self._last_sequence.move_to_end(stream)
            self._seen_frames[frame_key] = None
            self._seen_frames.move_to_end(frame_key)
            while len(self._last_sequence) > self._max_streams:
                evicted_stream, _ = self._last_sequence.popitem(last=False)
                for old_key in tuple(self._seen_frames):
                    if old_key[:2] == evicted_stream:
                        self._seen_frames.pop(old_key, None)
            while len(self._seen_frames) > self._max_seen_frames:
                self._seen_frames.popitem(last=False)
        return None


def _config_hash(config: ProcessingConfig) -> str:
    encoded = json.dumps(asdict(config), sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def measure_quality(image_bgr: np.ndarray, roi_bounds: tuple[int, int, int, int] | None = None) -> QualityMetrics:
    if not isinstance(image_bgr, np.ndarray) or image_bgr.dtype != np.uint8 or image_bgr.ndim != 3 or image_bgr.shape[2] != 3:
        raise ValueError("quality assessment requires a uint8 BGR image")
    if roi_bounds is None:
        selected = image_bgr
    else:
        x0, y0, x1, y1 = roi_bounds
        if x0 < 0 or y0 < 0 or x1 > image_bgr.shape[1] or y1 > image_bgr.shape[0] or x1 <= x0 or y1 <= y0:
            raise ValueError("ROI bounds are invalid for image")
        selected = image_bgr[y0:y1, x0:x1]
    gray = cv2.cvtColor(selected, cv2.COLOR_BGR2GRAY)
    gray_float = gray.astype(np.float32)
    laplacian = cv2.Laplacian(gray, cv2.CV_64F)
    high_pass = gray_float - cv2.GaussianBlur(gray_float, (3, 3), 0)
    median = float(np.median(high_pass))
    noise_proxy = float(np.median(np.abs(high_pass - median)) / 0.6745)
    return QualityMetrics(
        luminance_mean=float(gray_float.mean()),
        luminance_std=float(gray_float.std()),
        luminance_histogram_16=tuple(
            int(count) for count in np.bincount(gray.reshape(-1) // 16, minlength=16)
        ),
        laplacian_variance=float(laplacian.var()),
        dark_fraction=float(np.mean(gray < 40)),
        clipped_fraction=float(np.mean(gray > 250)),
        noise_sigma_proxy=noise_proxy,
        roi_bounds=roi_bounds,
    )


def _quality_rejection(metrics: QualityMetrics, config: ProcessingConfig) -> str | None:
    if metrics.luminance_mean <= config.invalid_mean_threshold:
        return "near_black_frame"
    if metrics.clipped_fraction >= config.max_clipped_fraction:
        return "severely_clipped_frame"
    if metrics.luminance_std <= config.invalid_std_threshold:
        return "low_contrast_frame"
    return None


def _choose_profile(metrics: QualityMetrics, config: ProcessingConfig) -> str:
    if _quality_rejection(metrics, config):
        return "invalid"
    if metrics.luminance_mean < config.low_light_mean_threshold or metrics.dark_fraction >= config.low_light_dark_fraction_threshold:
        return "low_light"
    if metrics.noise_sigma_proxy >= config.noisy_sigma_threshold:
        return "noisy"
    if metrics.laplacian_variance < config.blur_laplacian_variance_threshold:
        return "mild_blur"
    return "standard"


def _gamma_lut(gamma: float) -> np.ndarray:
    values = np.arange(256, dtype=np.float32) / 255.0
    return np.clip(np.round(np.power(values, gamma) * 255.0), 0, 255).astype(np.uint8)


def enhance_frame(image_bgr: np.ndarray, profile: str, config: ProcessingConfig) -> np.ndarray:
    if profile == "standard":
        return image_bgr.copy()
    if profile == "low_light":
        gamma_adjusted = cv2.LUT(image_bgr, _gamma_lut(config.low_light_gamma))
        ycrcb = cv2.cvtColor(gamma_adjusted, cv2.COLOR_BGR2YCrCb)
        y_channel, cr, cb = cv2.split(ycrcb)
        clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
        y_channel = clahe.apply(y_channel)
        return cv2.cvtColor(cv2.merge((y_channel, cr, cb)), cv2.COLOR_YCrCb2BGR)
    if profile == "noisy":
        return cv2.medianBlur(image_bgr, 3)
    if profile == "mild_blur":
        softened = cv2.GaussianBlur(image_bgr, (3, 3), 0)
        return cv2.addWeighted(image_bgr, 1.0 + config.unsharp_amount, softened, -config.unsharp_amount, 0)
    raise ValueError(f"unsupported enhancement profile: {profile}")


def process_frame(
    packet: FramePacket,
    config: ProcessingConfig,
    freshness_guard: FreshnessGuard,
    receiver_now_monotonic_ns: int,
) -> ProcessingResult:
    started_ns = time.perf_counter_ns()
    config_hash = _config_hash(config)

    def rejected(reason: str, before: QualityMetrics | None = None, after: QualityMetrics | None = None) -> ProcessingResult:
        return ProcessingResult(
            valid=False,
            reason=reason,
            profile="invalid",
            image_bgr=None,
            before=before,
            after=after,
            transform=None,
            frame_id=packet.frame_id,
            event_id=packet.event_id,
            captured_at=packet.captured_at,
            config_sha256=config_hash,
            duration_ms=(time.perf_counter_ns() - started_ns) / 1_000_000,
        )

    freshness_reason = freshness_guard.accept(packet, receiver_now_monotonic_ns, config.max_frame_age_ns)
    if freshness_reason:
        return rejected(freshness_reason)
    try:
        decoded: DecodedFrame = decode_frame(packet, config.frame_limits)
    except FrameDecodeError as exc:
        return rejected(str(exc))

    if config.roi is None:
        x0, y0, x1, y1 = 0, 0, decoded.width, decoded.height
    else:
        try:
            x0, y0, x1, y1 = config.roi.to_pixels(decoded.width, decoded.height)
        except (ValueError, OverflowError):
            return rejected("invalid_roi")
    crop = np.ascontiguousarray(decoded.image_bgr[y0:y1, x0:x1].copy())
    bounds = (x0, y0, x1, y1) if config.roi is not None else None
    try:
        before = measure_quality(crop)
        if bounds is not None:
            before = replace(before, roi_bounds=bounds)
    except ValueError:
        return rejected("invalid_quality_input")
    if _quality_rejection(before, config):
        return rejected(_quality_rejection(before, config) or "invalid_frame", before)
    profile = _choose_profile(before, config)
    processed = enhance_frame(crop, profile, config)
    after = measure_quality(processed)
    if bounds is not None:
        after = replace(after, roi_bounds=bounds)
    if _quality_rejection(after, config):
        return rejected("enhancement_quality_rejected", before, after)
    processed = np.ascontiguousarray(processed)
    processed.setflags(write=False)
    transform = FrameTransform(decoded.width, decoded.height, x0, y0, x1 - x0, y1 - y0)
    return ProcessingResult(
        valid=True,
        reason=None,
        profile=profile,
        image_bgr=processed,
        before=before,
        after=after,
        transform=transform,
        frame_id=packet.frame_id,
        event_id=packet.event_id,
        captured_at=packet.captured_at,
        config_sha256=config_hash,
        duration_ms=(time.perf_counter_ns() - started_ns) / 1_000_000,
    )
