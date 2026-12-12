from __future__ import annotations

from datetime import datetime, timezone
import json
from types import SimpleNamespace

import pytest

from computer_vision.acquisition.serial_scale import UsbSerialScaleSource
from computer_vision.acquisition.sources import SourceError


_RECEIVED_AT = datetime(2026, 12, 10, 12, 30, tzinfo=timezone.utc)


def firmware_message(**overrides: object) -> bytes:
    payload: dict[str, object] = {
        "schema_version": 1,
        "device_id": "scale-generic-conditional",
        "boot_id": "0123456789abcdef",
        "sequence": 1,
        "device_monotonic_ms": 100,
        "raw_counts": -42,
        "filtered_counts": None,
        "calibrated_grams": None,
        "stability_state": "unknown",
        "calibration_status": "missing",
        "calibration_version": None,
        "tare_status": "not_tared",
        "status": "ok",
        "error": None,
    }
    payload.update(overrides)
    return json.dumps(payload, separators=(",", ":")).encode("utf-8")


class FakeSerialTransport:
    def __init__(self, port: str, baud_rate: int, lines: list[bytes]) -> None:
        self.port = port
        self.baud_rate = baud_rate
        self.lines = list(lines)
        self.opened = False
        self.closed = False

    def open(self) -> None:
        self.opened = True

    def read_line(self, timeout_seconds: float, max_bytes: int) -> bytes:
        if not self.lines:
            raise TimeoutError
        return self.lines.pop(0)

    def close(self) -> None:
        self.closed = True


def source_for(lines: list[bytes], *, max_line_bytes: int = 2048) -> tuple[UsbSerialScaleSource, FakeSerialTransport]:
    created: list[FakeSerialTransport] = []

    def factory(port: str, baud_rate: int) -> FakeSerialTransport:
        transport = FakeSerialTransport(port, baud_rate, lines)
        created.append(transport)
        return transport

    source = UsbSerialScaleSource(
        "COM5",
        expected_device_id="scale-generic-conditional",
        transport_factory=factory,
        clock=lambda: _RECEIVED_AT,
        max_line_bytes=max_line_bytes,
    )
    # Construction must not open a COM port.
    assert not created
    source.open()
    return source, created[0]


def test_delayed_serial_backlog_is_stale_until_caught_up(monkeypatch) -> None:
    ticks = iter([0, 600_000_000, 610_000_000, 1_500_000_000])
    monkeypatch.setattr("computer_vision.acquisition.serial_scale.time",
                        SimpleNamespace(monotonic_ns=lambda: next(ticks)))
    source, _ = source_for([
        firmware_message(),
        firmware_message(sequence=2, device_monotonic_ms=200),
        firmware_message(sequence=3, device_monotonic_ms=700),
        firmware_message(boot_id="next-boot"),
    ])
    assert source.read().stability_state == "unknown"
    assert source.read().stability_state == "stale"
    assert source.read().stability_state == "unknown"
    assert source.read().stability_state == "unknown"


def test_serial_source_requires_explicit_port_and_open() -> None:
    with pytest.raises(ValueError, match="explicit Windows COM port"):
        UsbSerialScaleSource("COM0", expected_device_id="scale-generic-conditional")
    source = UsbSerialScaleSource("COM5", expected_device_id="scale-generic-conditional")
    assert source.health().state == "closed"
    with pytest.raises(SourceError, match="not open"):
        source.read()


def test_serial_source_assigns_host_time_and_preserves_uncalibrated_signed_reading() -> None:
    source, transport = source_for([firmware_message()])
    observation = source.read()
    assert transport.opened
    assert transport.port == "COM5"
    assert transport.baud_rate == 115200
    assert observation.host_received_at == _RECEIVED_AT
    assert observation.raw_counts == -42
    assert observation.calibrated_grams is None
    assert observation.stability_state == "unknown"
    assert observation.calibration_status == "missing"


def test_serial_source_rejects_payload_host_timestamp_and_wrong_device() -> None:
    spoofed = firmware_message(host_received_at="2000-01-01T00:00:00Z")
    source, _ = source_for([spoofed])
    with pytest.raises(SourceError, match="failed contract"):
        source.read()

    source, _ = source_for([firmware_message(device_id="another-scale")])
    with pytest.raises(SourceError, match="failed contract"):
        source.read()


def test_serial_source_rejects_duplicate_or_out_of_order_device_sequence() -> None:
    line = firmware_message()
    source, _ = source_for([line, line])
    assert source.read().sequence == 1
    with pytest.raises(SourceError, match="failed contract"):
        source.read()
    assert source.health().state == "error"
    assert source.health().error_code == "serial_observation_invalid"


def test_serial_source_rejects_oversized_lines_and_closes_explicitly() -> None:
    source, transport = source_for([firmware_message()], max_line_bytes=64)
    with pytest.raises(SourceError, match="failed contract"):
        source.read()
    source.close()
    assert transport.closed
    assert source.health().state == "closed"


@pytest.mark.parametrize("line", [
    firmware_message(stability_state="stable"),
    firmware_message(tare_status="tared"),
    firmware_message(filtered_counts=10**400),
    firmware_message(calibrated_grams=10**400),
    b"[" * 1100,
])
def test_invalid_scale_input_fails_closed(line: bytes) -> None:
    source, _ = source_for([line])
    with pytest.raises(SourceError, match="failed contract"):
        source.read()
    assert source.health().state == "error"
