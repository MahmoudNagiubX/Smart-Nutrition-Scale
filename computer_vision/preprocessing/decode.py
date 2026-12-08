from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from io import BytesIO
from typing import Literal

import cv2
import numpy as np
from PIL import Image, UnidentifiedImageError


class FrameDecodeError(ValueError):
    """A frame cannot be decoded safely under the configured limits."""


@dataclass(frozen=True, slots=True)
class FramePacket:
    frame_id: str
    device_id: str
    session_id: str
    event_id: str
    sequence: int
    captured_at: datetime
    received_monotonic_ns: int
    encoding: Literal["jpeg", "png", "rgb24", "bgr24", "rgb565_le", "rgb565_be"]
    payload: bytes
    expected_width: int | None
    expected_height: int | None

    def __post_init__(self) -> None:
        if not all((self.frame_id, self.device_id, self.session_id, self.event_id)):
            raise ValueError("frame, device, session, and event IDs are required")
        if isinstance(self.sequence, bool) or not isinstance(self.sequence, int) or self.sequence < 0:
            raise ValueError("sequence must be a nonnegative integer")
        if isinstance(self.received_monotonic_ns, bool) or not isinstance(self.received_monotonic_ns, int) or self.received_monotonic_ns < 0:
            raise ValueError("receiver monotonic timestamp must be a nonnegative integer")
        if not isinstance(self.captured_at, datetime) or self.captured_at.tzinfo is None or self.captured_at.utcoffset() is None:
            raise ValueError("capture timestamp must include a timezone")
        if self.encoding not in {"jpeg", "png", "rgb24", "bgr24", "rgb565_le", "rgb565_be"}:
            raise ValueError("unsupported frame encoding")
        if not isinstance(self.payload, bytes):
            raise ValueError("frame payload must be immutable bytes")
        for dimension in (self.expected_width, self.expected_height):
            if dimension is not None and (isinstance(dimension, bool) or not isinstance(dimension, int) or dimension <= 0):
                raise ValueError("expected dimensions must be positive integers when supplied")


@dataclass(frozen=True, slots=True)
class FrameLimits:
    max_payload_bytes: int = 4 * 1024 * 1024
    max_width: int = 4096
    max_height: int = 4096
    max_pixels: int = 16_777_216

    def __post_init__(self) -> None:
        values = (self.max_payload_bytes, self.max_width, self.max_height, self.max_pixels)
        if any(isinstance(value, bool) or not isinstance(value, int) or value <= 0 for value in values):
            raise ValueError("frame limits must be positive")


@dataclass(frozen=True, slots=True)
class DecodedFrame:
    image_bgr: np.ndarray
    width: int
    height: int
    encoding: str


def _validate_dimensions(width: int, height: int, limits: FrameLimits) -> None:
    if width <= 0 or height <= 0 or width > limits.max_width or height > limits.max_height or width * height > limits.max_pixels:
        raise FrameDecodeError("decoded dimensions exceed configured limits")


def _decode_compressed(packet: FramePacket, limits: FrameLimits) -> np.ndarray:
    expected_format = "JPEG" if packet.encoding == "jpeg" else "PNG"
    try:
        with Image.open(BytesIO(packet.payload)) as header:
            width, height = header.size
            if header.format != expected_format:
                raise FrameDecodeError(f"payload is not {expected_format}")
    except FrameDecodeError:
        raise
    except (OSError, ValueError, UnidentifiedImageError, Image.DecompressionBombError) as exc:
        raise FrameDecodeError(f"corrupt {expected_format} payload") from exc
    _validate_dimensions(width, height, limits)
    if packet.expected_width is not None and packet.expected_width != width:
        raise FrameDecodeError("compressed image width does not match expected dimension")
    if packet.expected_height is not None and packet.expected_height != height:
        raise FrameDecodeError("compressed image height does not match expected dimension")
    decoded = cv2.imdecode(np.frombuffer(packet.payload, dtype=np.uint8), cv2.IMREAD_COLOR)
    if decoded is None or decoded.ndim != 3 or decoded.shape[2] != 3 or decoded.dtype != np.uint8:
        raise FrameDecodeError(f"corrupt {expected_format} payload")
    return decoded


def _decode_rgb24(packet: FramePacket, limits: FrameLimits, *, is_rgb: bool) -> np.ndarray:
    width, height = packet.expected_width, packet.expected_height
    if width is None or height is None:
        raise FrameDecodeError(f"{packet.encoding} requires explicit dimensions")
    _validate_dimensions(width, height, limits)
    expected_bytes = width * height * 3
    if len(packet.payload) != expected_bytes:
        raise FrameDecodeError(f"{packet.encoding} payload length does not match dimensions")
    pixels = np.frombuffer(packet.payload, dtype=np.uint8).reshape(height, width, 3)
    if is_rgb:
        return cv2.cvtColor(pixels, cv2.COLOR_RGB2BGR)
    return np.ascontiguousarray(pixels)


def _decode_rgb565(packet: FramePacket, limits: FrameLimits) -> np.ndarray:
    width, height = packet.expected_width, packet.expected_height
    if width is None or height is None:
        raise FrameDecodeError("RGB565 requires explicit dimensions")
    _validate_dimensions(width, height, limits)
    expected_bytes = width * height * 2
    if len(packet.payload) != expected_bytes:
        raise FrameDecodeError("RGB565 payload length does not match dimensions")
    dtype = np.dtype("<u2" if packet.encoding == "rgb565_le" else ">u2")
    words = np.frombuffer(packet.payload, dtype=dtype).reshape(height, width).astype(np.uint16)
    red5 = (words >> 11) & 0x1F
    green6 = (words >> 5) & 0x3F
    blue5 = words & 0x1F
    red = ((red5 * 255 + 15) // 31).astype(np.uint8)
    green = ((green6 * 255 + 31) // 63).astype(np.uint8)
    blue = ((blue5 * 255 + 15) // 31).astype(np.uint8)
    return np.ascontiguousarray(np.stack((blue, green, red), axis=-1))


def decode_frame(packet: FramePacket, limits: FrameLimits | None = None) -> DecodedFrame:
    limits = limits or FrameLimits()
    if len(packet.payload) == 0:
        raise FrameDecodeError("empty frame payload")
    if len(packet.payload) > limits.max_payload_bytes:
        raise FrameDecodeError("frame payload exceeds configured byte limit")
    if packet.encoding in {"jpeg", "png"}:
        image = _decode_compressed(packet, limits)
    elif packet.encoding == "rgb24":
        image = _decode_rgb24(packet, limits, is_rgb=True)
    elif packet.encoding == "bgr24":
        image = _decode_rgb24(packet, limits, is_rgb=False)
    else:
        image = _decode_rgb565(packet, limits)
    height, width = image.shape[:2]
    _validate_dimensions(width, height, limits)
    return DecodedFrame(np.ascontiguousarray(image.copy()), width, height, packet.encoding)
