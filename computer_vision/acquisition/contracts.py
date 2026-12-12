"""Strict, transport-independent acquisition observation validation."""

from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass
from datetime import datetime
from io import BytesIO
from typing import Any

from PIL import Image, UnidentifiedImageError


MAX_FRAME_BYTES = 6 * 1024 * 1024
MAX_WIDTH = 1600
MAX_HEIGHT = 1200
MAX_ID_LENGTH = 96
MAX_ERROR_LENGTH = 160
_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,95}$")


class ObservationValidationError(ValueError):
    """Raised when an observation violates the versioned host contract."""


class DeviceReportedError(RuntimeError):
    """Raised when the device reports an acquisition failure."""


@dataclass(frozen=True)
class WeightObservation:
    schema_version: int
    device_id: str
    boot_id: str
    sequence: int
    device_monotonic_ms: int
    host_received_at: datetime
    raw_counts: int
    filtered_counts: float | None
    calibrated_grams: float | None
    stability_state: str
    calibration_status: str
    calibration_version: str | None
    tare_status: str
    status: str
    error: dict[str, str] | None


@dataclass(frozen=True)
class FrameObservation:
    schema_version: int
    device_id: str
    boot_id: str
    sequence: int
    capture_id: str
    request_id: str
    device_monotonic_ms: int
    host_received_at: datetime
    width: int
    height: int
    encoding: str
    byte_length: int
    payload: bytes
    status: str
    error: dict[str, str] | None


def _reject_constant(value: str) -> None:
    raise ObservationValidationError(f"non-finite JSON number is not allowed: {value}")


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ObservationValidationError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def _parse_object(raw: str | bytes) -> dict[str, Any]:
    if isinstance(raw, bytes):
        if len(raw) > 32 * 1024:
            raise ObservationValidationError("metadata exceeds 32 KiB")
        try:
            raw = raw.decode("utf-8", errors="strict")
        except UnicodeDecodeError as exc:
            raise ObservationValidationError("metadata is not UTF-8") from exc
    elif not isinstance(raw, str) or len(raw.encode("utf-8")) > 32 * 1024:
        raise ObservationValidationError("metadata must be a string no larger than 32 KiB")
    try:
        value = json.loads(raw, object_pairs_hook=_unique_object, parse_constant=_reject_constant)
    except ObservationValidationError:
        raise
    except (RecursionError, UnicodeError, TypeError, ValueError) as exc:
        raise ObservationValidationError("malformed JSON metadata") from exc
    if not isinstance(value, dict):
        raise ObservationValidationError("metadata must be a JSON object")
    return value


def _required(data: dict[str, Any], name: str) -> Any:
    if name not in data:
        raise ObservationValidationError(f"missing required field: {name}")
    return data[name]


def _exact_keys(data: dict[str, Any], expected: set[str]) -> None:
    actual = set(data)
    if actual != expected:
        missing = sorted(expected - actual)
        extra = sorted(actual - expected)
        raise ObservationValidationError(f"schema fields differ; missing={missing}, extra={extra}")


def _identifier(value: Any, name: str) -> str:
    if not isinstance(value, str) or len(value) > MAX_ID_LENGTH or not _ID_PATTERN.fullmatch(value):
        raise ObservationValidationError(f"{name} must be a bounded identifier")
    return value


def _integer(value: Any, name: str, minimum: int, maximum: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not minimum <= value <= maximum:
        raise ObservationValidationError(f"{name} must be an integer in [{minimum}, {maximum}]")
    return value


def _timestamp(value: Any) -> datetime:
    if not isinstance(value, str) or len(value) > 40:
        raise ObservationValidationError("host_received_at must be a bounded ISO timestamp")
    try:
        result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ObservationValidationError("host_received_at is not a valid ISO timestamp") from exc
    if result.tzinfo is None or result.utcoffset() is None:
        raise ObservationValidationError("host_received_at must include a timezone")
    return result


def _error_field(value: Any) -> dict[str, str] | None:
    if value is None:
        return None
    if not isinstance(value, dict) or set(value) != {"code", "message"}:
        raise ObservationValidationError("error must be null or contain exactly code and message")
    code, message = value["code"], value["message"]
    if not isinstance(code, str) or not 1 <= len(code) <= MAX_ERROR_LENGTH:
        raise ObservationValidationError("error.code must be a bounded non-empty string")
    if not isinstance(message, str) or not 1 <= len(message) <= MAX_ERROR_LENGTH:
        raise ObservationValidationError("error.message must be a bounded non-empty string")
    if any(ord(char) < 32 or ord(char) == 127 for char in code + message):
        raise ObservationValidationError("error fields must not contain control characters")
    return {"code": code, "message": message}


def _status(data: dict[str, Any]) -> dict[str, str] | None:
    status = _required(data, "status")
    error = _error_field(_required(data, "error"))
    if status == "error":
        _integer(_required(data, "schema_version"), "schema_version", 1, 1)
        if error is None:
            raise ObservationValidationError("error status requires an error object")
        raise DeviceReportedError(f"{error['code']}: {error['message']}")
    if status != "ok" or error is not None:
        raise ObservationValidationError("successful observation must have status='ok' and error=null")
    return None


def _common(data: dict[str, Any]) -> tuple[int, str, str, int, int, datetime]:
    version = _integer(_required(data, "schema_version"), "schema_version", 1, 1)
    device_id = _identifier(_required(data, "device_id"), "device_id")
    boot_id = _identifier(_required(data, "boot_id"), "boot_id")
    sequence = _integer(_required(data, "sequence"), "sequence", 0, 2**63 - 1)
    monotonic_ms = _integer(
        _required(data, "device_monotonic_ms"), "device_monotonic_ms", 0, 2**63 - 1
    )
    host_timestamp = _timestamp(_required(data, "host_received_at"))
    return version, device_id, boot_id, sequence, monotonic_ms, host_timestamp


def parse_weight_json(
    raw: str | bytes, *, host_received_at: datetime | None = None
) -> WeightObservation:
    data = _parse_object(raw)
    if host_received_at is not None:
        if not isinstance(host_received_at, datetime) or host_received_at.tzinfo is None or host_received_at.utcoffset() is None:
            raise ObservationValidationError("host receipt timestamp must be timezone-aware")
        if "host_received_at" in data:
            raise ObservationValidationError("device payload must not supply the host receipt timestamp")
        data["host_received_at"] = host_received_at.isoformat()
    _status(data)
    _exact_keys(
        data,
        {
            "schema_version", "device_id", "boot_id", "sequence", "device_monotonic_ms",
            "host_received_at", "raw_counts", "filtered_counts", "calibrated_grams", "stability_state",
            "calibration_status", "calibration_version", "tare_status", "status", "error",
        },
    )
    common = _common(data)
    raw_counts = _integer(_required(data, "raw_counts"), "raw_counts", -8_388_608, 8_388_607)
    filtered_value = _required(data, "filtered_counts")
    if filtered_value is None:
        filtered_counts = None
    elif isinstance(filtered_value, bool) or not isinstance(filtered_value, (int, float)):
        raise ObservationValidationError("filtered_counts must be a finite number or null")
    else:
        if not -8_388_608 <= filtered_value <= 8_388_607:
            raise ObservationValidationError("filtered_counts outside HX711 range")
        filtered_counts = float(filtered_value)
    grams_value = _required(data, "calibrated_grams")
    if grams_value is None:
        grams = None
    elif isinstance(grams_value, bool) or not isinstance(grams_value, (int, float)):
        raise ObservationValidationError("calibrated_grams must be a finite number or null")
    else:
        try:
            grams = float(grams_value)
        except OverflowError as exc:
            raise ObservationValidationError("calibrated_grams out of range") from exc
        if not math.isfinite(grams):
            raise ObservationValidationError("calibrated_grams must be finite")

    stability = _required(data, "stability_state")
    if not isinstance(stability, str) or stability not in {"stable", "unstable", "unknown", "warming", "stale"}:
        raise ObservationValidationError("unknown stability_state")
    calibration_status = _required(data, "calibration_status")
    calibration_version_value = _required(data, "calibration_version")
    if not isinstance(calibration_status, str) or calibration_status not in {"valid", "missing", "invalid"}:
        raise ObservationValidationError("unknown calibration_status")
    if calibration_status == "valid":
        calibration_version = _identifier(calibration_version_value, "calibration_version")
        if grams is None:
            raise ObservationValidationError("valid calibration requires calibrated_grams")
    else:
        if grams is not None or calibration_version_value is not None:
            raise ObservationValidationError("missing or invalid calibration must not report grams/version")
        calibration_version = None
    tare_status = _required(data, "tare_status")
    if not isinstance(tare_status, str) or tare_status not in {"tared", "not_tared", "unknown"}:
        raise ObservationValidationError("unknown tare_status")
    if calibration_status != "valid" and (tare_status == "tared" or stability == "stable"):
        raise ObservationValidationError("stable or tared weights require valid calibration")
    return WeightObservation(
        schema_version=common[0],
        device_id=common[1],
        boot_id=common[2],
        sequence=common[3],
        device_monotonic_ms=common[4],
        host_received_at=common[5],
        raw_counts=raw_counts,
        filtered_counts=filtered_counts,
        calibrated_grams=grams,
        stability_state=stability,
        calibration_status=calibration_status,
        calibration_version=calibration_version,
        tare_status=tare_status,
        status="ok",
        error=None,
    )


def parse_frame_json(
    raw: str | bytes, payload: bytes, *, expected_request_id: str | None
) -> FrameObservation:
    data = _parse_object(raw)
    _status(data)
    _exact_keys(
        data,
        {
            "schema_version", "device_id", "boot_id", "sequence", "capture_id", "request_id",
            "device_monotonic_ms", "host_received_at", "width", "height", "encoding",
            "byte_length", "status", "error",
        },
    )
    common = _common(data)
    if not isinstance(payload, bytes):
        raise ObservationValidationError("frame payload must be bytes")
    if not 1 <= len(payload) <= MAX_FRAME_BYTES:
        raise ObservationValidationError("frame payload is empty or exceeds the byte limit")
    capture_id = _identifier(_required(data, "capture_id"), "capture_id")
    expected_capture_id = f"{common[2]}:{common[3]}"
    if capture_id != expected_capture_id:
        raise ObservationValidationError("capture_id must equal boot_id:sequence")
    request_id = _identifier(_required(data, "request_id"), "request_id")
    if expected_request_id is None or request_id != _identifier(expected_request_id, "expected_request_id"):
        raise ObservationValidationError("frame does not match the outstanding request")
    width = _integer(_required(data, "width"), "width", 1, MAX_WIDTH)
    height = _integer(_required(data, "height"), "height", 1, MAX_HEIGHT)
    encoding = _required(data, "encoding")
    if encoding != "jpeg":
        raise ObservationValidationError("only jpeg frame encoding is supported")
    byte_length = _integer(_required(data, "byte_length"), "byte_length", 1, MAX_FRAME_BYTES)
    if byte_length != len(payload):
        raise ObservationValidationError("byte_length does not match payload length")
    try:
        with Image.open(BytesIO(payload)) as image:
            if image.format != "JPEG" or image.size != (width, height):
                raise ObservationValidationError("JPEG encoding or decoded dimensions do not match metadata")
            if image.width > MAX_WIDTH or image.height > MAX_HEIGHT:
                raise ObservationValidationError("decoded dimensions exceed the sensor bound")
            image.verify()
        with Image.open(BytesIO(payload)) as image:
            image.load()
    except ObservationValidationError:
        raise
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError) as exc:
        raise ObservationValidationError("payload is not a complete, decodable JPEG") from exc
    return FrameObservation(
        schema_version=common[0],
        device_id=common[1],
        boot_id=common[2],
        sequence=common[3],
        capture_id=capture_id,
        request_id=request_id,
        device_monotonic_ms=common[4],
        host_received_at=common[5],
        width=width,
        height=height,
        encoding=encoding,
        byte_length=byte_length,
        payload=payload,
        status="ok",
        error=None,
    )


class SequenceGuard:
    """Reject duplicate, stale and replayed observations per device.

    Boot changes are accepted as reset boundaries. Retired boot IDs are retained
    up to a fixed bound; after that, callers must explicitly reset the guard.
    """

    def __init__(
        self, *, max_retired_boots: int = 64, max_devices: int = 16, max_completed_requests: int = 1024
    ) -> None:
        if isinstance(max_retired_boots, bool) or not isinstance(max_retired_boots, int) or max_retired_boots < 1:
            raise ValueError("max_retired_boots must be a positive integer")
        if isinstance(max_devices, bool) or not isinstance(max_devices, int) or max_devices < 1:
            raise ValueError("max_devices must be a positive integer")
        if isinstance(max_completed_requests, bool) or not isinstance(max_completed_requests, int) or max_completed_requests < 1:
            raise ValueError("max_completed_requests must be a positive integer")
        self._max_retired_boots = max_retired_boots
        self._max_devices = max_devices
        self._max_completed_requests = max_completed_requests
        self._current: dict[str, tuple[str, int, int]] = {}
        self._retired: dict[str, set[str]] = {}
        self._completed_requests: dict[str, set[str]] = {}

    def accept(self, observation: WeightObservation | FrameObservation) -> None:
        device_id = observation.device_id
        boot_id = observation.boot_id
        retired = self._retired.setdefault(device_id, set())
        completed = self._completed_requests.setdefault(device_id, set())
        request_id = observation.request_id if isinstance(observation, FrameObservation) else None
        if request_id is not None and request_id in completed:
            raise ObservationValidationError("frame request_id has already produced a response")
        if request_id is not None and len(completed) >= self._max_completed_requests:
            raise ObservationValidationError("completed request history is full; explicitly reset the guard")
        if boot_id in retired:
            raise ObservationValidationError("observation boot_id was already retired")
        current = self._current.get(device_id)
        if current is None:
            if len(self._current) >= self._max_devices:
                self._retired.pop(device_id, None)
                self._completed_requests.pop(device_id, None)
                raise ObservationValidationError("device tracking limit reached; explicitly reset a session")
            self._current[device_id] = (boot_id, observation.sequence, observation.device_monotonic_ms)
            if request_id is not None:
                completed.add(request_id)
            return
        old_boot, old_sequence, old_time = current
        if boot_id != old_boot:
            if len(retired) >= self._max_retired_boots:
                raise ObservationValidationError("retired boot history is full; explicitly reset the guard")
            retired.add(old_boot)
            self._current[device_id] = (boot_id, observation.sequence, observation.device_monotonic_ms)
            if request_id is not None:
                completed.add(request_id)
            return
        if observation.sequence <= old_sequence:
            raise ObservationValidationError("duplicate or stale sequence")
        if observation.device_monotonic_ms <= old_time:
            raise ObservationValidationError("device monotonic timestamp did not advance")
        self._current[device_id] = (boot_id, observation.sequence, observation.device_monotonic_ms)
        if request_id is not None:
            completed.add(request_id)

    def reset(self, device_id: str | None = None) -> None:
        """Clear replay state after an explicitly controlled host-session reset."""
        if device_id is None:
            self._current.clear()
            self._retired.clear()
            self._completed_requests.clear()
        else:
            self._current.pop(device_id, None)
            self._retired.pop(device_id, None)
            self._completed_requests.pop(device_id, None)
