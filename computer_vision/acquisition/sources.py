"""Explicit, offline-first frame and scale source interfaces."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
import re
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
    """Optional USB source. Construction is inert; only ``open`` touches a camera."""

    def __init__(
        self,
        device_index: int,
        *,
        session_id: str,
        backend: int | None = None,
        requested_size: tuple[int, int] | None = None,
        jpeg_quality: int = 95,
        limits: FrameLimits | None = None,
        clock: Callable[[], datetime] = _utc_now,
        monotonic_ns: Callable[[], int] = time.monotonic_ns,
    ) -> None:
        if isinstance(device_index, bool) or not isinstance(device_index, int) or device_index < 0:
            raise ValueError("device_index must be an explicit nonnegative integer")
        _validate_source_id(session_id)
        if requested_size is not None:
            if len(requested_size) != 2 or any(
                isinstance(value, bool) or not isinstance(value, int) or value <= 0
                for value in requested_size
            ):
                raise ValueError("requested camera dimensions must be positive integers")
        if backend is not None and (isinstance(backend, bool) or not isinstance(backend, int)):
            raise ValueError("camera backend must be an OpenCV backend integer")
        if isinstance(jpeg_quality, bool) or not isinstance(jpeg_quality, int) or not 1 <= jpeg_quality <= 100:
            raise ValueError("jpeg_quality must be an integer in [1, 100]")
        self.source_id = f"usb-camera-{device_index}"
        self._device_index = device_index
        self._session_id = session_id
        self._backend = backend
        self._requested_size = requested_size
        self._jpeg_quality = jpeg_quality
        self._limits = limits or FrameLimits()
        self._clock = clock
        self._monotonic_ns = monotonic_ns
        self._capture: cv2.VideoCapture | None = None
        self._state: SourceState = "closed"
        self._last_sequence: int | None = None
        self._error_code: str | None = None

    def open(self) -> None:
        if self._capture is not None:
            raise SourceError("source_already_open", "USB camera source is already open")
        capture = (
            cv2.VideoCapture(self._device_index)
            if self._backend is None
            else cv2.VideoCapture(self._device_index, self._backend)
        )
        if not capture.isOpened():
            capture.release()
            self._state = "error"
            self._error_code = "camera_open_failed"
            raise SourceError(self._error_code, "the explicitly configured camera could not be opened", recoverable=True)
        if self._requested_size is not None:
            width, height = self._requested_size
            capture.set(cv2.CAP_PROP_FRAME_WIDTH, width)
            capture.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
        self._capture = capture
        self._state = "ready"
        self._last_sequence = None
        self._error_code = None

    def read(self) -> FramePacket:
        if self._capture is None or self._state != "ready":
            raise SourceError("source_not_ready", "USB camera source is not open")
        ok, image = self._capture.read()
        if not ok or image is None:
            self._state = "error"
            self._error_code = "camera_frame_unavailable"
            raise SourceError(self._error_code, "the configured camera did not return a frame", recoverable=True)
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
        sequence = 0 if self._last_sequence is None else self._last_sequence + 1
        packet = FramePacket(
            frame_id=f"{self.source_id}-{sequence:06d}",
            device_id=self.source_id,
            session_id=self._session_id,
            event_id=f"{self._session_id}-{sequence:06d}",
            sequence=sequence,
            captured_at=self._clock(),
            received_monotonic_ns=self._monotonic_ns(),
            encoding="jpeg",
            payload=payload,
            expected_width=width,
            expected_height=height,
        )
        self._last_sequence = sequence
        return packet

    def close(self) -> None:
        if self._capture is not None:
            self._capture.release()
            self._capture = None
        self._state = "closed"
        self._last_sequence = None
        self._error_code = None

    def health(self) -> SourceHealth:
        return SourceHealth(self.source_id, self._state, self._last_sequence, self._error_code)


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
