"""Authenticated, replay-resistant ESP32 telemetry over the private LAN demo."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
import hashlib
import hmac
import json
import re
import secrets
import threading
import time
from typing import Callable
from uuid import uuid4

from computer_vision.acquisition.contracts import (
    DeviceReportedError,
    ObservationValidationError,
    SequenceGuard,
    WeightObservation,
    parse_weight_json,
)
from computer_vision.acquisition.sources import SourceError, SourceHealth


_DEVICE_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,95}$")
_NONCE = re.compile(r"^[0-9a-f]{64}$")
_SIGNATURE = re.compile(r"^[0-9a-f]{64}$")
_REQUEST_ID = re.compile(r"^[0-9a-f]{32}$")
_ACK_RESULT = re.compile(r"^[a-z][a-z0-9_]{0,47}$")
_MAX_TELEMETRY_BYTES = 2048
_CHALLENGE_TTL_SECONDS = 10.0
_DEVICE_STALE_NS = 400_000_000
_LINK_OFFLINE_SECONDS = 0.8
_SCAN_STALE_SECONDS = 0.8


class LanScaleError(RuntimeError):
    """A protocol failure safe to return to the scale without revealing secrets."""

    def __init__(self, code: str, message: str, status_code: int = 409) -> None:
        super().__init__(message)
        self.code = code
        self.status_code = status_code


def decode_device_secret(secret_hex: str) -> bytes:
    if not isinstance(secret_hex, str) or not re.fullmatch(r"[0-9a-fA-F]{64}", secret_hex):
        raise ValueError("scale HMAC secret must be exactly 64 hexadecimal characters")
    return bytes.fromhex(secret_hex)


def telemetry_signature(
    secret: bytes,
    nonce: str,
    device_id: str,
    ack_id: str,
    ack_result: str,
    body: bytes,
) -> str:
    canonical = (
        b"SN-SCALE-V1\nPOST\n/api/v1/scale/telemetry\n"
        + nonce.encode("ascii") + b"\n"
        + device_id.encode("ascii") + b"\n"
        + ack_id.encode("ascii") + b"\n"
        + ack_result.encode("ascii") + b"\n"
        + body
    )
    return hmac.new(secret, canonical, hashlib.sha256).hexdigest()


def response_signature(secret: bytes, request_nonce: str, body: bytes) -> str:
    canonical = (
        b"SN-SCALE-V1\nRESPONSE\n"
        + request_nonce.encode("ascii") + b"\n"
        + body
    )
    return hmac.new(secret, canonical, hashlib.sha256).hexdigest()


@dataclass
class PendingTare:
    request_id: str
    boot_id: str
    after_sequence: int
    calibration_version: str
    created_at: float
    acknowledged: threading.Event = field(default_factory=threading.Event)
    result: str | None = None
    ack_sequence: int | None = None
    error_code: str | None = None


class LanScaleLink:
    """One pinned device, one authenticated telemetry stream, and one tare command."""

    def __init__(
        self,
        device_id: str,
        secret: bytes,
        *,
        paired_check: Callable[[], bool],
        wall_clock: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
        monotonic: Callable[[], float] = time.monotonic,
        monotonic_ns: Callable[[], int] = time.monotonic_ns,
        sequence_guard: SequenceGuard | None = None,
    ) -> None:
        if not isinstance(device_id, str) or not _DEVICE_ID.fullmatch(device_id):
            raise ValueError("device_id must be a bounded identifier")
        if not isinstance(secret, bytes) or len(secret) != 32:
            raise ValueError("device HMAC secret must contain exactly 32 bytes")
        if not callable(paired_check):
            raise TypeError("paired_check must be callable")
        self.device_id = device_id
        self._secret = secret
        self._paired_check = paired_check
        self._wall_clock = wall_clock
        self._monotonic = monotonic
        self._monotonic_ns = monotonic_ns
        self._sequence_guard = sequence_guard or SequenceGuard()
        self._condition = threading.Condition()
        self._nonces: dict[str, float] = {}
        self._latest: WeightObservation | None = None
        self._received_at = 0.0
        self._offset_boot: str | None = None
        self._best_clock_offset_ns = 0
        self._pending_tare: PendingTare | None = None

    def is_paired(self) -> bool:
        try:
            return bool(self._paired_check())
        except Exception:
            return False

    def set_paired_check(self, paired_check: Callable[[], bool]) -> None:
        if not callable(paired_check):
            raise TypeError("paired_check must be callable")
        self._paired_check = paired_check

    def issue_challenge(self, device_id: str) -> str:
        if device_id != self.device_id:
            raise LanScaleError("wrong_device", "Unknown scale device.", 404)
        if not self.is_paired():
            raise LanScaleError("scale_not_paired", "Pair this scale in the app first.", 409)
        nonce = secrets.token_hex(32)
        with self._condition:
            now = self._monotonic()
            self._nonces = {value: expiry for value, expiry in self._nonces.items() if expiry >= now}
            if len(self._nonces) >= 32:
                raise LanScaleError("challenge_busy", "Wait for the current scale challenge to expire.", 429)
            self._nonces[nonce] = now + _CHALLENGE_TTL_SECONDS
        return nonce

    def accept_telemetry(
        self,
        *,
        device_id: str,
        nonce: str,
        signature: str,
        body: bytes,
        ack_id: str = "",
        ack_result: str = "",
    ) -> tuple[bytes, str]:
        if device_id != self.device_id:
            raise LanScaleError("wrong_device", "Unknown scale device.", 404)
        if not self.is_paired():
            raise LanScaleError("scale_not_paired", "Pair this scale in the app first.", 409)
        if not isinstance(body, bytes) or not body or len(body) > _MAX_TELEMETRY_BYTES:
            raise LanScaleError("invalid_telemetry", "Telemetry body is invalid.", 413)
        if not _NONCE.fullmatch(nonce or "") or not _SIGNATURE.fullmatch(signature or ""):
            raise LanScaleError("invalid_authentication", "Scale authentication failed.", 401)
        if ack_id and not _REQUEST_ID.fullmatch(ack_id):
            raise LanScaleError("invalid_acknowledgement", "Scale acknowledgement is invalid.", 400)
        if ack_result and not _ACK_RESULT.fullmatch(ack_result):
            raise LanScaleError("invalid_acknowledgement", "Scale acknowledgement is invalid.", 400)
        if bool(ack_id) != bool(ack_result):
            raise LanScaleError("invalid_acknowledgement", "Scale acknowledgement is incomplete.", 400)
        expected = telemetry_signature(self._secret, nonce, device_id, ack_id, ack_result, body)
        if not hmac.compare_digest(expected, signature):
            raise LanScaleError("invalid_authentication", "Scale authentication failed.", 401)

        with self._condition:
            expiry = self._nonces.get(nonce)
            if expiry is None or self._monotonic() > expiry:
                raise LanScaleError("stale_or_replayed_nonce", "Request a fresh scale challenge.", 409)
            # A valid message consumes its one-use challenge even if its sequence is stale.
            self._nonces.pop(nonce, None)
            try:
                observation = parse_weight_json(body, host_received_at=self._wall_clock())
                if observation.device_id != self.device_id:
                    raise ObservationValidationError("device ID does not match the paired scale")
                self._sequence_guard.accept(observation)
            except (DeviceReportedError, ObservationValidationError, ValueError, TypeError) as exc:
                raise LanScaleError("invalid_telemetry", "Scale telemetry failed validation.", 422) from exc

            offset = self._monotonic_ns() - observation.device_monotonic_ms * 1_000_000
            if self._offset_boot != observation.boot_id:
                self._offset_boot = observation.boot_id
                self._best_clock_offset_ns = offset
            else:
                self._best_clock_offset_ns = min(self._best_clock_offset_ns, offset)
            if offset - self._best_clock_offset_ns > _DEVICE_STALE_NS:
                self._latest = replace(observation, stability_state="stale")
                self._received_at = self._monotonic()
                self._condition.notify_all()
                raise LanScaleError("stale_telemetry", "Scale telemetry arrived too late.", 409)

            pending = self._pending_tare
            if pending is not None and observation.boot_id != pending.boot_id:
                pending.error_code = "scale_rebooted"
                pending.acknowledged.set()
                self._pending_tare = None
                pending = None
            matched_ack = None
            if pending is not None and ack_id == pending.request_id and pending.acknowledged.is_set():
                if pending.error_code is None and pending.result == "tare_pending_zero":
                    matched_ack = pending.request_id
            elif pending is not None and ack_id == pending.request_id:
                if observation.sequence <= pending.after_sequence:
                    pending.error_code = "stale_tare_acknowledgement"
                elif observation.calibration_status != "valid" or observation.calibration_version != pending.calibration_version:
                    pending.error_code = "calibration_changed"
                elif ack_result != "tare_pending_zero":
                    pending.error_code = "tare_refused"
                else:
                    pending.result = ack_result
                    pending.ack_sequence = observation.sequence
                pending.acknowledged.set()
                matched_ack = pending.request_id

            self._latest = observation
            self._received_at = self._monotonic()
            next_nonce = secrets.token_hex(32)
            self._nonces[next_nonce] = self._monotonic() + _CHALLENGE_TTL_SECONDS
            command = None
            pending = self._pending_tare
            if pending is not None and not pending.acknowledged.is_set():
                command = {
                    "name": "TARE EMPTY",
                    "request_id": pending.request_id,
                    "boot_id": pending.boot_id,
                }
            response = (
                '{"next_nonce":"' + next_nonce + '","command":'
                + ("null" if command is None else json.dumps(command, separators=(",", ":")))
                + ',"acknowledged_tare_request_id":'
                + ("null" if matched_ack is None else '"' + matched_ack + '"')
                + "}"
            ).encode("ascii")
            signature_out = response_signature(self._secret, nonce, response)
            self._condition.notify_all()
            return response, signature_out

    def latest(self) -> tuple[WeightObservation | None, float]:
        with self._condition:
            return self._latest, self._received_at

    def wait_latest(
        self,
        after_sequence: int,
        timeout: float,
        *,
        after_boot_id: str | None = None,
    ) -> tuple[WeightObservation | None, float]:
        deadline = self._monotonic() + timeout
        with self._condition:
            self._condition.wait_for(
                lambda: self._latest is not None and (
                    self._latest.sequence > after_sequence
                    or (after_boot_id is not None and self._latest.boot_id != after_boot_id)
                ),
                timeout=max(0.0, deadline - self._monotonic()),
            )
            return self._latest, self._received_at

    def scale_state(self) -> str:
        observation, received_at = self.latest()
        if not self.is_paired() or observation is None or self._monotonic() - received_at > _LINK_OFFLINE_SECONDS:
            return "offline"
        if observation.stability_state == "stale":
            return "offline"
        if observation.calibration_status != "valid":
            return "calibration_required"
        return "ready"

    def begin_tare(self, observation: WeightObservation) -> PendingTare:
        with self._condition:
            if self._pending_tare is not None:
                raise SourceError("tare_in_progress", "An empty-plate tare is already pending")
            if observation.device_id != self.device_id:
                raise SourceError("wrong_device", "Scale identity changed")
            pending = PendingTare(
                request_id=uuid4().hex,
                boot_id=observation.boot_id,
                after_sequence=observation.sequence,
                calibration_version=observation.calibration_version or "",
                created_at=self._monotonic(),
            )
            self._pending_tare = pending
            return pending

    def cancel_tare(self, pending: PendingTare, error_code: str) -> None:
        with self._condition:
            if self._pending_tare is pending:
                pending.error_code = error_code
                pending.acknowledged.set()
                self._pending_tare = None
                self._condition.notify_all()

    def finish_tare(self, pending: PendingTare) -> None:
        with self._condition:
            if self._pending_tare is pending:
                self._pending_tare = None
                self._condition.notify_all()


class LanScaleSource:
    """ScaleSource implementation over the single authenticated LAN device link."""

    def __init__(
        self,
        link: LanScaleLink,
        *,
        monotonic: Callable[[], float] = time.monotonic,
    ) -> None:
        self._link = link
        self._monotonic = monotonic
        self.source_id = f"scale-lan-{link.device_id}"
        self._state = "closed"
        self._error_code: str | None = None
        self._last_sequence: int | None = None
        self._boot_id: str | None = None
        self._closed = threading.Event()

    def open(self) -> None:
        if self._state == "ready":
            raise SourceError("source_already_open", "LAN scale source is already open")
        if not self._link.is_paired():
            self._state = "error"
            self._error_code = "scale_not_paired"
            raise SourceError("scale_not_paired", "Pair this scale in the connected app first")
        observation, received_at = self._link.latest()
        if observation is None or self._monotonic() - received_at > _SCAN_STALE_SECONDS:
            self._state = "error"
            self._error_code = "scale_offline"
            raise SourceError("scale_offline", "The paired scale is not sending fresh LAN readings")
        if observation.stability_state == "stale":
            self._state = "error"
            self._error_code = "stale_telemetry"
            raise SourceError("stale_telemetry", "The scale has not sent a fresh sample")
        if observation.calibration_status != "valid":
            self._state = "error"
            self._error_code = "calibration_required"
            raise SourceError("calibration_required", "Calibrate the scale before starting a scan")
        self._boot_id = observation.boot_id
        self._last_sequence = observation.sequence
        self._state = "ready"
        self._error_code = None
        self._closed.clear()

    def _latest_fresh(self, *, wait_for_next: bool = False) -> WeightObservation:
        if self._state != "ready":
            raise SourceError("source_not_ready", "LAN scale source is not open")
        if wait_for_next and self._last_sequence is not None:
            observation, received_at = self._link.wait_latest(
                self._last_sequence,
                1.0,
                after_boot_id=self._boot_id,
            )
        else:
            observation, received_at = self._link.latest()
        if observation is None or self._monotonic() - received_at > _SCAN_STALE_SECONDS:
            self._error_code = "scale_offline"
            raise SourceError("scale_offline", "LAN scale readings are stale or disconnected", recoverable=True)
        if observation.stability_state == "stale":
            self._error_code = "stale_telemetry"
            raise SourceError("stale_telemetry", "The scale sent a stale sample; wait for fresh readings")
        if observation.boot_id != self._boot_id:
            self._error_code = "scale_rebooted"
            raise SourceError("scale_rebooted", "The scale rebooted; restart the scan and tare again")
        if observation.calibration_status != "valid":
            self._error_code = "calibration_required"
            raise SourceError("calibration_required", "Scale calibration is missing or invalid")
        self._last_sequence = observation.sequence
        self._error_code = None
        return observation

    def read(self) -> WeightObservation:
        return self._latest_fresh(wait_for_next=True)

    def tare_empty(self, *, ensure_active: Callable[[], None] = lambda: None) -> WeightObservation:
        sample = self._latest_fresh(wait_for_next=True)
        if sample.tare_status == "tared":
            raise SourceError("tare_latched", "End the previous scale session before taring again")
        if not (
            sample.stability_state == "stable"
            and sample.calibrated_grams is not None
            and 0 < sample.calibrated_grams < 5000
        ):
            raise SourceError("plate_unstable", "Check the empty plate and calibration")
        pending = self._link.begin_tare(sample)
        deadline = self._monotonic() + 15.0
        try:
            while not pending.acknowledged.wait(0.1):
                ensure_active()
                if self._closed.is_set():
                    raise SourceError("scale_disconnected", "Scale source closed during tare")
                latest, received_at = self._link.latest()
                if (
                    latest is None
                    or self._monotonic() - received_at > _SCAN_STALE_SECONDS
                    or latest.stability_state == "stale"
                ):
                    raise SourceError(
                        "scale_disconnected",
                        "Scale telemetry stopped before the tare acknowledgement",
                    )
                if latest.boot_id != sample.boot_id:
                    raise SourceError("scale_rebooted", "The scale rebooted during tare")
                if latest.calibration_status != "valid" or latest.calibration_version != sample.calibration_version:
                    raise SourceError("calibration_changed", "Scale calibration changed during tare")
                if self._monotonic() >= deadline:
                    raise SourceError("tare_timeout", "The scale did not acknowledge the tare request")
            ensure_active()
            if pending.error_code:
                raise SourceError(pending.error_code, "The scale did not confirm the tare request")
            while self._monotonic() < deadline:
                ensure_active()
                current = self._latest_fresh()
                if current.sequence <= (pending.ack_sequence or pending.after_sequence):
                    time.sleep(0.05)
                    continue
                if (
                    current.boot_id != sample.boot_id
                    or current.calibration_version != sample.calibration_version
                    or current.calibration_status != "valid"
                    or current.tare_status != "tared"
                    or current.stability_state != "stable"
                    or current.calibrated_grams is None
                    or abs(current.calibrated_grams) > 0.5
                ):
                    time.sleep(0.05)
                    continue
                self._link.finish_tare(pending)
                return current
            raise SourceError("tare_failed", "A stable calibrated zero was not verified")
        except Exception as exc:
            code = getattr(exc, "code", "tare_failed")
            self._link.cancel_tare(pending, code)
            raise

    def close(self) -> None:
        self._closed.set()
        self._state = "closed"
        self._error_code = None
        self._last_sequence = None

    def health(self) -> SourceHealth:
        return SourceHealth(self.source_id, self._state, self._last_sequence, self._error_code)


__all__ = [
    "LanScaleError",
    "LanScaleLink",
    "LanScaleSource",
    "PendingTare",
    "decode_device_secret",
    "response_signature",
    "telemetry_signature",
]
