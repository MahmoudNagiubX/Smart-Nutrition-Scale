"""Explicit, offline-first frame and scale source interfaces."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from io import BytesIO
import math
from pathlib import Path
from queue import Empty, Full, Queue
import re
from threading import Event, Lock, Thread
import time
from typing import Callable, Literal, Protocol, Sequence

import cv2
import numpy as np
from PIL import Image, UnidentifiedImageError

from computer_vision.acquisition.contracts import WeightObservation
from computer_vision.preprocessing.decode import FrameLimits, FramePacket


SourceState = Literal["closed", "ready", "ended", "error"]
FrameSourceKind = Literal["file", "usb_webcam", "mobile_upload"]
_SOURCE_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,63}$")
_SUPPORTED_FORMATS = {"JPEG": "jpeg", "PNG": "png"}
_MAX_SOURCE_FRAMES = 4096


class SourceError(RuntimeError):
    """A source could not provide an observation under its bounded contract."""

    def __init__(self, code: str, message: str, *, recoverable: bool = False) -> None:
        super().__init__(message)
        self.code = code
        self.recoverable = recoverable


class SourceExhausted(SourceError):
    """A finite fixture source has no remaining observations."""

    def __init__(self, source_id: str) -> None:
        super().__init__("source_exhausted", f"source {source_id} has no remaining observations")


@dataclass(frozen=True, slots=True)
class SourceHealth:
    source_id: str
    state: SourceState
    last_sequence: int | None = None
    error_code: str | None = None


@dataclass(frozen=True, slots=True)
class FrameSourceConfig:
    """Validated selection contract; mobile upload is an API ingress, not a camera plugin."""

    kind: FrameSourceKind = "file"
    session_id: str = "fixture-session"
    files: tuple[Path, ...] = ()
    device_index: int | None = None

    def __post_init__(self) -> None:
        if self.kind not in {"file", "usb_webcam", "mobile_upload"}:
            raise ValueError("unsupported frame source kind")
        _validate_source_id(self.session_id)
        if any(not isinstance(path, Path) for path in self.files):
            raise TypeError("files must contain pathlib.Path values")
        if self.kind == "file":
            if not 1 <= len(self.files) <= _MAX_SOURCE_FRAMES or self.device_index is not None:
                raise ValueError("file source requires 1..4096 paths and no device index")
        elif self.kind == "usb_webcam":
            if self.files or isinstance(self.device_index, bool) or not isinstance(self.device_index, int) or self.device_index < 0:
                raise ValueError("USB webcam source requires one explicit nonnegative device index and no file paths")
        elif self.files or self.device_index is not None:
            raise ValueError("mobile upload source accepts frames through the authenticated API, not local paths or indices")


class FrameSource(Protocol):
    """A frame source must be explicitly opened and returns validated metadata."""

    def open(self) -> None: ...

    def read(self) -> FramePacket: ...

    def close(self) -> None: ...

    def health(self) -> SourceHealth: ...


class ScaleSource(Protocol):
    """A scale source returns parsed host observations, never inferred grams."""

    def open(self) -> None: ...

    def read(self) -> WeightObservation: ...

    def close(self) -> None: ...

    def health(self) -> SourceHealth: ...


def _validate_source_id(source_id: str) -> None:
    if not isinstance(source_id, str) or not _SOURCE_ID.fullmatch(source_id):
        raise ValueError("source_id must be a bounded identifier")


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class FileFrameSource:
    """Read an explicit finite list of JPEG/PNG fixtures without changing bytes."""

    def __init__(
        self,
        paths: Path | Sequence[Path],
        *,
        source_id: str = "file-fixture",
        session_id: str = "fixture-session",
        limits: FrameLimits | None = None,
        clock: Callable[[], datetime] = _utc_now,
        monotonic_ns: Callable[[], int] = time.monotonic_ns,
    ) -> None:
        _validate_source_id(source_id)
        if not isinstance(session_id, str) or not _SOURCE_ID.fullmatch(session_id):
            raise ValueError("session_id must be a bounded identifier")
        path_list = (paths,) if isinstance(paths, Path) else tuple(paths)
        if not path_list or len(path_list) > _MAX_SOURCE_FRAMES:
            raise ValueError(f"paths must contain between 1 and {_MAX_SOURCE_FRAMES} files")
        if any(not isinstance(path, Path) for path in path_list):
            raise TypeError("paths must be pathlib.Path values")
        self.source_id = source_id
        self._session_id = session_id
        self._paths = path_list
        self._limits = limits or FrameLimits()
        self._clock = clock
        self._monotonic_ns = monotonic_ns
        self._index = 0
        self._state: SourceState = "closed"
        self._last_sequence: int | None = None
        self._error_code: str | None = None

    def open(self) -> None:
        if self._state in {"ready", "ended"}:
            raise SourceError("source_already_open", "frame source is already open")
        for path in self._paths:
            try:
                resolved = path.resolve(strict=True)
                if not resolved.is_file():
                    raise OSError("not a regular file")
                if resolved.stat().st_size > self._limits.max_payload_bytes:
                    raise OSError("file exceeds payload limit")
            except OSError as exc:
                self._state = "error"
                self._error_code = "frame_file_unavailable"
                raise SourceError(self._error_code, "a configured frame file is unavailable or over the size limit") from exc
        self._index = 0
        self._last_sequence = None
        self._error_code = None
        self._state = "ready"

    def read(self) -> FramePacket:
        if self._state == "closed":
            raise SourceError("source_not_open", "open the frame source before reading")
        if self._state == "error":
            raise SourceError(self._error_code or "source_error", "frame source is in an error state")
        if self._index >= len(self._paths):
            self._state = "ended"
            raise SourceExhausted(self.source_id)

        path = self._paths[self._index]
        try:
            payload = path.read_bytes()
            if not payload or len(payload) > self._limits.max_payload_bytes:
                raise ValueError("frame payload is empty or over the configured limit")
            with Image.open(BytesIO(payload)) as image:
                image_format = image.format
                width, height = image.size
            encoding = _SUPPORTED_FORMATS.get(image_format or "")
            if encoding is None:
                raise ValueError("only JPEG and PNG fixture frames are supported")
            if (
                width <= 0 or height <= 0
                or width > self._limits.max_width or height > self._limits.max_height
                or width * height > self._limits.max_pixels
            ):
                raise ValueError("frame dimensions exceed the configured limit")
            with Image.open(BytesIO(payload)) as image:
                image.verify()
            sequence = self._index
            captured_at = self._clock()
            received_ns = self._monotonic_ns()
            packet = FramePacket(
                frame_id=f"{self.source_id}-{sequence:06d}",
                device_id=self.source_id,
                session_id=self._session_id,
                event_id=f"{self._session_id}-{sequence:06d}",
                sequence=sequence,
                captured_at=captured_at,
                received_monotonic_ns=received_ns,
                encoding=encoding,
                payload=payload,
                expected_width=width,
                expected_height=height,
            )
        except (OSError, ValueError, UnidentifiedImageError, Image.DecompressionBombError) as exc:
            self._state = "error"
            self._error_code = "invalid_frame_file"
            raise SourceError(self._error_code, "configured frame file is corrupt or violates its limits") from exc

        self._index += 1
        self._last_sequence = sequence
        self._state = "ended" if self._index == len(self._paths) else "ready"
        return packet

    def close(self) -> None:
        self._state = "closed"
        self._index = 0
        self._last_sequence = None
        self._error_code = None

    def health(self) -> SourceHealth:
        return SourceHealth(self.source_id, self._state, self._last_sequence, self._error_code)


class OpenCVCameraSource:
    """Explicit USB capture with a bounded latest-frame queue.

    ``captured_at`` and ``received_monotonic_ns`` are host receipt timestamps
    assigned when OpenCV returns a frame. OpenCV does not expose a trustworthy
    sensor timestamp for this UVC path.
    """

    def __init__(
        self,
        device_index: int,
        *,
        session_id: str,
        backend: str | int = "dshow",
        requested_size: tuple[int, int] = (1920, 1080),
        requested_fps: float = 30.0,
        fourcc: str = "MJPG",
        warmup_frames: int = 5,
        open_timeout_seconds: float = 10.0,
        read_timeout_seconds: float = 3.0,
        shutdown_timeout_seconds: float = 2.0,
        jpeg_quality: int = 95,
        limits: FrameLimits | None = None,
        clock: Callable[[], datetime] = _utc_now,
        monotonic_ns: Callable[[], int] = time.monotonic_ns,
    ) -> None:
        if isinstance(device_index, bool) or not isinstance(device_index, int) or device_index < 0:
            raise ValueError("device_index must be an explicit nonnegative integer")
        _validate_source_id(session_id)
        if len(requested_size) != 2 or any(
            isinstance(value, bool) or not isinstance(value, int) or value <= 0
            for value in requested_size
        ):
            raise ValueError("requested camera dimensions must be positive integers")
        if isinstance(backend, str):
            normalized_backend = backend.casefold()
            if normalized_backend not in {"dshow", "msmf"}:
                raise ValueError("camera backend must be DirectShow, MSMF, or an OpenCV backend integer")
            backend_value = cv2.CAP_DSHOW if normalized_backend == "dshow" else cv2.CAP_MSMF
            backend_name = normalized_backend
        elif isinstance(backend, int) and not isinstance(backend, bool) and backend >= 0:
            backend_value = backend
            backend_name = str(backend)
        else:
            raise ValueError("camera backend must be DirectShow, MSMF, or an OpenCV backend integer")
        if isinstance(requested_fps, bool) or not isinstance(requested_fps, (int, float)) or not math.isfinite(requested_fps) or not 0 < requested_fps <= 120:
            raise ValueError("requested_fps must be finite and in (0, 120]")
        if not isinstance(fourcc, str) or len(fourcc) != 4 or not fourcc.isascii():
            raise ValueError("fourcc must contain exactly four ASCII characters")
        if isinstance(warmup_frames, bool) or not isinstance(warmup_frames, int) or not 0 <= warmup_frames <= 120:
            raise ValueError("warmup_frames must be an integer in [0, 120]")
        for name, value, maximum in (
            ("open_timeout_seconds", open_timeout_seconds, 60.0),
            ("read_timeout_seconds", read_timeout_seconds, 60.0),
            ("shutdown_timeout_seconds", shutdown_timeout_seconds, 10.0),
        ):
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or not 0.05 <= value <= maximum:
                raise ValueError(f"{name} must be finite and in [0.05, {maximum:g}]")
        if isinstance(jpeg_quality, bool) or not isinstance(jpeg_quality, int) or not 1 <= jpeg_quality <= 100:
            raise ValueError("jpeg_quality must be an integer in [1, 100]")
        self.source_id = f"usb-camera-{device_index}"
        self._device_index = device_index
        self._session_id = session_id
        self._backend = backend_value
        self._backend_name = backend_name
        self._requested_size = requested_size
        self._requested_fps = float(requested_fps)
        self._fourcc = fourcc
        self._warmup_frames = warmup_frames
        self._open_timeout_seconds = float(open_timeout_seconds)
        self._read_timeout_seconds = float(read_timeout_seconds)
        self._shutdown_timeout_seconds = float(shutdown_timeout_seconds)
        self._jpeg_quality = jpeg_quality
        self._limits = limits or FrameLimits()
        requested_width, requested_height = requested_size
        if (
            requested_width > self._limits.max_width
            or requested_height > self._limits.max_height
            or requested_width * requested_height > self._limits.max_pixels
        ):
            raise ValueError("requested camera dimensions exceed configured frame limits")
        self._clock = clock
        self._monotonic_ns = monotonic_ns
        self._frames: Queue[tuple[int, np.ndarray, datetime, int]] = Queue(maxsize=1)
        self._stop = Event()
        self._ready = Event()
        self._next_sequence = 0
        self._worker: Thread | None = None
        self._capture: cv2.VideoCapture | None = None
        self._capture_lock = Lock()
        self._state: SourceState = "closed"
        self._last_sequence: int | None = None
        self._error_code: str | None = None
        self._worker_error: SourceError | None = None
        self._actual_mode: dict[str, float | int | str] | None = None
        self._set_results: dict[str, bool] = {}
        self._frames_captured = 0
        self._frames_dropped = 0
        self._first_frame_received_ns: int | None = None
        self._last_frame_received_ns: int | None = None
        self._warmup_elapsed_ms: float | None = None

    def open(self) -> None:
        if self._worker is not None and self._worker.is_alive():
            raise SourceError("source_already_open", "USB camera source is already open")
        self._frames = Queue(maxsize=1)
        self._stop.clear()
        self._ready.clear()
        self._last_sequence = None
        self._error_code = None
        self._worker_error = None
        self._actual_mode = None
        self._set_results = {}
        self._frames_captured = 0
        self._frames_dropped = 0
        self._first_frame_received_ns = None
        self._last_frame_received_ns = None
        self._warmup_elapsed_ms = None
        self._state = "closed"
        self._worker = Thread(target=self._capture_loop, name=self.source_id, daemon=True)
        self._worker.start()
        if not self._ready.wait(self._open_timeout_seconds):
            self._fail("camera_open_timeout", "the explicitly configured camera did not become ready before timeout")
            self._stop_worker()
            raise SourceError(self._error_code or "camera_open_timeout", "the explicitly configured camera did not become ready before timeout", recoverable=True)
        if self._worker_error is not None:
            self._state = "error"
            self._error_code = self._worker_error.code
            raise self._worker_error
        self._state = "ready"

    def _capture_loop(self) -> None:
        capture: cv2.VideoCapture | None = None
        try:
            capture = cv2.VideoCapture(self._device_index, self._backend)
            with self._capture_lock:
                self._capture = capture
            if self._stop.is_set():
                return
            if not capture.isOpened():
                raise SourceError("camera_open_failed", "the explicitly configured camera could not be opened", recoverable=True)
            width, height = self._requested_size
            requested_fourcc = cv2.VideoWriter_fourcc(*self._fourcc)
            self._set_results = {
                "fourcc": bool(capture.set(cv2.CAP_PROP_FOURCC, requested_fourcc)),
                "width": bool(capture.set(cv2.CAP_PROP_FRAME_WIDTH, width)),
                "height": bool(capture.set(cv2.CAP_PROP_FRAME_HEIGHT, height)),
                "fps": bool(capture.set(cv2.CAP_PROP_FPS, self._requested_fps)),
                "buffer_size": bool(capture.set(cv2.CAP_PROP_BUFFERSIZE, 1)),
            }
            actual_fourcc = int(round(capture.get(cv2.CAP_PROP_FOURCC)))
            actual_width = capture.get(cv2.CAP_PROP_FRAME_WIDTH)
            actual_height = capture.get(cv2.CAP_PROP_FRAME_HEIGHT)
            actual_fps = capture.get(cv2.CAP_PROP_FPS)
            if not all(math.isfinite(value) for value in (actual_width, actual_height, actual_fps)):
                raise SourceError("camera_mode_unavailable", "camera returned non-finite mode properties", recoverable=True)
            self._actual_mode = {
                "width": int(round(actual_width)),
                "height": int(round(actual_height)),
                "fps": float(actual_fps),
                "fourcc": self._fourcc_to_text(actual_fourcc),
            }
            warmup_started = self._monotonic_ns()
            for _ in range(self._warmup_frames):
                if self._stop.is_set():
                    return
                ok, image = capture.read()
                if not ok or image is None:
                    raise SourceError("camera_frame_unavailable", "the camera failed during warm-up", recoverable=True)
            self._warmup_elapsed_ms = max(0.0, (self._monotonic_ns() - warmup_started) / 1_000_000)
            self._state = "ready"
            self._ready.set()
            sequence = self._next_sequence
            while not self._stop.is_set():
                ok, image = capture.read()
                received_ns = self._monotonic_ns()
                received_at = self._clock()
                if not ok or image is None:
                    raise SourceError("camera_frame_unavailable", "the configured camera stopped returning frames", recoverable=True)
                if image.dtype != np.uint8 or image.ndim != 3 or image.shape[2] != 3:
                    raise SourceError("camera_frame_format_invalid", "camera frame must be a three-channel uint8 BGR image")
                height, width = image.shape[:2]
                if (
                    width <= 0 or height <= 0
                    or width > self._limits.max_width or height > self._limits.max_height
                    or width * height > self._limits.max_pixels
                ):
                    raise SourceError("camera_frame_dimensions_invalid", "camera frame dimensions exceed the configured limits")
                frame = (sequence, np.array(image, dtype=np.uint8, copy=True, order="C"), received_at, received_ns)
                sequence += 1
                self._next_sequence = sequence
                self._frames_captured += 1
                if self._first_frame_received_ns is None:
                    self._first_frame_received_ns = received_ns
                self._last_frame_received_ns = received_ns
                try:
                    self._frames.put_nowait(frame)
                except Full:
                    try:
                        self._frames.get_nowait()
                    except Empty:
                        pass
                    self._frames_dropped += 1
                    self._frames.put_nowait(frame)
        except SourceError as exc:
            self._worker_error = exc
            self._error_code = exc.code
            self._state = "error"
            self._ready.set()
        except Exception as exc:
            error = SourceError("camera_capture_failed", "the configured camera capture failed", recoverable=True)
            error.__cause__ = exc
            self._worker_error = error
            self._error_code = error.code
            self._state = "error"
            self._ready.set()
        finally:
            if capture is not None:
                capture.release()
                with self._capture_lock:
                    if self._capture is capture:
                        self._capture = None

    def _fail(self, code: str, message: str) -> None:
        self._error_code = code
        self._state = "error"
        self._worker_error = SourceError(code, message, recoverable=True)

    def _join_worker(self) -> None:
        if self._worker is not None:
            self._worker.join(self._shutdown_timeout_seconds)

    def _stop_worker(self) -> bool:
        self._stop.set()
        self._join_worker()
        if self._worker is not None and self._worker.is_alive():
            with self._capture_lock:
                capture = self._capture
                self._capture = None
            if capture is not None:
                capture.release()
            self._join_worker()
        return self._worker is None or not self._worker.is_alive()

    @staticmethod
    def _fourcc_to_text(value: int) -> str:
        return "".join(chr((value >> (8 * index)) & 0xFF) for index in range(4)).rstrip("\x00")

    def read(self) -> FramePacket:
        if self._worker_error is not None:
            self._state = "error"
            self._error_code = self._worker_error.code
            raise self._worker_error
        if self._state != "ready" or self._worker is None:
            raise SourceError("source_not_ready", "USB camera source is not open")
        try:
            sequence, image, captured_at, received_ns = self._frames.get(timeout=self._read_timeout_seconds)
        except Empty as exc:
            if self._worker_error is not None:
                self._state = "error"
                self._error_code = self._worker_error.code
                raise self._worker_error from exc
            raise SourceError("camera_read_timeout", "no fresh camera frame arrived before timeout", recoverable=True) from exc
        if image.dtype != np.uint8 or image.ndim != 3 or image.shape[2] != 3:
            self._state = "error"
            self._error_code = "camera_frame_format_invalid"
            raise SourceError(self._error_code, "camera frame must be a three-channel uint8 BGR image")
        height, width = image.shape[:2]
        if (
            width <= 0 or height <= 0
            or width > self._limits.max_width or height > self._limits.max_height
            or width * height > self._limits.max_pixels
        ):
            self._state = "error"
            self._error_code = "camera_frame_dimensions_invalid"
            raise SourceError(self._error_code, "camera frame dimensions exceed the configured limits")
        encoded, payload_array = cv2.imencode(
            ".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, self._jpeg_quality]
        )
        if not encoded:
            self._state = "error"
            self._error_code = "camera_frame_encode_failed"
            raise SourceError(self._error_code, "camera frame could not be encoded")
        payload = payload_array.tobytes()
        if len(payload) > self._limits.max_payload_bytes:
            self._state = "error"
            self._error_code = "camera_frame_payload_too_large"
            raise SourceError(self._error_code, "encoded camera frame exceeds the configured payload limit")
        packet = FramePacket(
            frame_id=f"{self.source_id}-{sequence:06d}",
            device_id=self.source_id,
            session_id=self._session_id,
            event_id=f"{self._session_id}-{sequence:06d}",
            sequence=sequence,
            captured_at=captured_at,
            received_monotonic_ns=received_ns,
            encoding="jpeg",
            payload=payload,
            expected_width=width,
            expected_height=height,
        )
        self._last_sequence = sequence
        return packet

    def close(self) -> None:
        if not self._stop_worker():
            self._fail("camera_shutdown_timeout", "camera capture worker did not stop before timeout")
            raise SourceError(self._error_code, "camera capture worker did not stop before timeout", recoverable=True)
        self._worker = None
        self._state = "closed"
        self._last_sequence = None
        self._error_code = None
        self._worker_error = None
        while True:
            try:
                self._frames.get_nowait()
            except Empty:
                break

    def health(self) -> SourceHealth:
        return SourceHealth(self.source_id, self._state, self._last_sequence, self._error_code)

    def diagnostics(self) -> dict[str, object]:
        """Return requested and reported modes plus bounded-queue counters."""
        capture_span_ns = (
            None
            if self._first_frame_received_ns is None or self._last_frame_received_ns is None
            else self._last_frame_received_ns - self._first_frame_received_ns
        )
        capture_fps = (
            None
            if self._frames_captured < 2 or capture_span_ns is None or capture_span_ns <= 0
            else (self._frames_captured - 1) * 1_000_000_000 / capture_span_ns
        )
        return {
            "device_index": self._device_index,
            "backend": self._backend_name,
            "timestamp_origin": "host receipt when OpenCV returned the frame; no sensor timestamp",
            "requested": {
                "width": self._requested_size[0],
                "height": self._requested_size[1],
                "fps": self._requested_fps,
                "fourcc": self._fourcc,
            },
            "actual": self._actual_mode,
            "set_results": dict(self._set_results),
            "warmup_frames_discarded": self._warmup_frames,
            "warmup_elapsed_ms": self._warmup_elapsed_ms,
            "frames_captured": self._frames_captured,
            "frames_dropped_stale": self._frames_dropped,
            "effective_fps_host_measured": capture_fps,
            "read_timeout_seconds": self._read_timeout_seconds,
        }


class FixtureScaleSource:
    """Replay explicitly supplied parsed weight observations in order."""

    def __init__(self, observations: Sequence[WeightObservation], *, source_id: str = "fixture-scale") -> None:
        _validate_source_id(source_id)
        values = tuple(observations)
        if len(values) > 100_000:
            raise ValueError("scale fixture exceeds the bounded observation count")
        if any(not isinstance(value, WeightObservation) for value in values):
            raise TypeError("scale fixtures must be WeightObservation records")
        self.source_id = source_id
        self._observations = values
        self._index = 0
        self._state: SourceState = "closed"
        self._error_code: str | None = None

    def open(self) -> None:
        if self._state in {"ready", "ended"}:
            raise SourceError("source_already_open", "scale source is already open")
        self._index = 0
        self._error_code = None
        self._state = "ready"

    def read(self) -> WeightObservation:
        if self._state == "closed":
            raise SourceError("source_not_open", "open the scale source before reading")
        if self._state == "error":
            raise SourceError(self._error_code or "source_error", "scale source is in an error state")
        if self._index >= len(self._observations):
            self._state = "ended"
            raise SourceExhausted(self.source_id)
        observation = self._observations[self._index]
        self._index += 1
        self._state = "ended" if self._index == len(self._observations) else "ready"
        return observation

    def close(self) -> None:
        self._state = "closed"
        self._index = 0
        self._error_code = None

    def health(self) -> SourceHealth:
        last_sequence = None if self._index == 0 else self._observations[self._index - 1].sequence
        return SourceHealth(self.source_id, self._state, last_sequence, self._error_code)
