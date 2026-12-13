from __future__ import annotations

from datetime import datetime, timezone
import json
import threading
import time

import pytest

from backend.acquisition.lan_scale import (
    LanScaleError,
    LanScaleLink,
    LanScaleSource,
    telemetry_signature,
)
from computer_vision.acquisition.sources import SourceError


DEVICE_ID = "scale-0123456789ab"
SECRET = bytes(range(32))
RECEIVED_AT = datetime(2026, 12, 13, 12, 0, tzinfo=timezone.utc)


def telemetry(
    sequence: int,
    *,
    boot_id: str = "boot-one",
    device_ms: int | None = None,
    grams: float | None = 100.0,
    calibration_status: str = "valid",
    stability: str = "stable",
    calibration_version: str | None = "cal-1",
    tare_status: str = "not_tared",
) -> bytes:
    if calibration_status != "valid":
        grams = None
        calibration_version = None
        stability = "unknown"
        tare_status = "not_tared"
    value = {
        "schema_version": 1,
        "device_id": DEVICE_ID,
        "boot_id": boot_id,
        "sequence": sequence,
        "device_monotonic_ms": sequence * 100 if device_ms is None else device_ms,
        "raw_counts": 39540,
        "filtered_counts": 39540.0,
        "calibrated_grams": grams,
        "stability_state": stability,
        "calibration_status": calibration_status,
        "calibration_version": calibration_version,
        "tare_status": tare_status,
        "status": "ok",
        "error": None,
    }
    return json.dumps(value, separators=(",", ":")).encode("ascii")


def new_link(*, paired=lambda: True, monotonic=lambda: 100.0, monotonic_ns=lambda: 10_000_000_000):
    return LanScaleLink(
        DEVICE_ID,
        SECRET,
        paired_check=paired,
        wall_clock=lambda: RECEIVED_AT,
        monotonic=monotonic,
        monotonic_ns=monotonic_ns,
    )


def send(link: LanScaleLink, body: bytes, *, ack_id="", ack_result=""):
    nonce = link.issue_challenge(DEVICE_ID)
    signature = telemetry_signature(SECRET, nonce, DEVICE_ID, ack_id, ack_result, body)
    response, response_hmac = link.accept_telemetry(
        device_id=DEVICE_ID,
        nonce=nonce,
        signature=signature,
        body=body,
        ack_id=ack_id,
        ack_result=ack_result,
    )
    return json.loads(response), response_hmac


def test_scale_must_be_paired_and_wrong_device_is_rejected():
    link = new_link(paired=lambda: False)
    with pytest.raises(LanScaleError, match="Pair this scale"):
        link.issue_challenge(DEVICE_ID)
    link.set_paired_check(lambda: True)
    with pytest.raises(LanScaleError, match="Unknown scale device"):
        link.issue_challenge("scale-ffffffffffff")


def test_authenticated_telemetry_reports_host_receipt_and_ready_state():
    link = new_link()
    response, signature = send(link, telemetry(1))
    observation, received_at = link.latest()
    assert observation is not None
    assert observation.device_id == DEVICE_ID
    assert observation.calibrated_grams == 100.0
    assert observation.host_received_at == RECEIVED_AT
    assert received_at == 100.0
    assert link.scale_state() == "ready"
    assert len(response["next_nonce"]) == 64
    assert len(signature) == 64


def test_duplicate_sequence_and_replayed_nonce_are_rejected():
    link = new_link()
    body = telemetry(1)
    send(link, body)
    nonce = link.issue_challenge(DEVICE_ID)
    signature = telemetry_signature(SECRET, nonce, DEVICE_ID, "", "", body)
    with pytest.raises(LanScaleError, match="validation"):
        link.accept_telemetry(device_id=DEVICE_ID, nonce=nonce, signature=signature, body=body)
    with pytest.raises(LanScaleError, match="fresh scale challenge"):
        link.accept_telemetry(device_id=DEVICE_ID, nonce=nonce, signature=signature, body=body)


def test_stale_telemetry_is_quarantined_and_cannot_be_read_for_a_scan():
    now_ns = [10_000_000_000]
    link = new_link(monotonic_ns=lambda: now_ns[0])
    send(link, telemetry(1, device_ms=1000))
    now_ns[0] += 900_000_000
    with pytest.raises(LanScaleError, match="arrived too late"):
        send(link, telemetry(2, device_ms=1100))
    assert link.scale_state() == "offline"
    source = LanScaleSource(link, monotonic=lambda: 100.0)
    with pytest.raises(SourceError, match="fresh sample"):
        source.open()


def test_tare_ack_is_request_scoped_and_only_one_matching_ack_is_accepted():
    link = new_link()
    send(link, telemetry(1))
    observation, _ = link.latest()
    pending = link.begin_tare(observation)

    response, _ = send(
        link,
        telemetry(2),
        ack_id="f" * 32,
        ack_result="tare_pending_zero",
    )
    assert not pending.acknowledged.is_set()
    assert response["command"]["request_id"] == pending.request_id

    response, _ = send(
        link,
        telemetry(3, grams=0.2, stability="warming"),
        ack_id=pending.request_id,
        ack_result="tare_pending_zero",
    )
    assert pending.acknowledged.is_set()
    assert pending.result == "tare_pending_zero"
    assert pending.ack_sequence == 3
    assert response["acknowledged_tare_request_id"] == pending.request_id
    assert response["command"] is None
    replay_nonce = link.issue_challenge(DEVICE_ID)
    replay_body = telemetry(3, grams=0.2, stability="warming")
    replay_signature = telemetry_signature(
        SECRET,
        replay_nonce,
        DEVICE_ID,
        pending.request_id,
        "tare_pending_zero",
        replay_body,
    )
    with pytest.raises(LanScaleError, match="validation"):
        link.accept_telemetry(
            device_id=DEVICE_ID,
            nonce=replay_nonce,
            signature=replay_signature,
            body=replay_body,
            ack_id=pending.request_id,
            ack_result="tare_pending_zero",
        )
    assert pending.ack_sequence == 3
    assert pending.error_code is None
    link.finish_tare(pending)


def test_timed_out_tare_is_cancelled_and_not_replayed():
    link = new_link()
    send(link, telemetry(1, grams=100.0))
    observation, _ = link.latest()
    pending = link.begin_tare(observation)
    link.cancel_tare(pending, "tare_timeout")

    response, _ = send(link, telemetry(2, grams=100.0))

    assert pending.error_code == "tare_timeout"
    assert pending.acknowledged.is_set()
    assert response["command"] is None


def test_source_tare_returns_only_after_matching_ack_and_stable_zero():
    link = new_link()
    send(link, telemetry(1, grams=100.0))
    source = LanScaleSource(link, monotonic=lambda: 100.0)
    source.open()
    result = []
    errors = []
    tare_thread = threading.Thread(
        target=lambda: _record_result(source.tare_empty, result, errors)
    )
    tare_thread.start()
    send(link, telemetry(2, grams=100.0))
    deadline = time.monotonic() + 0.5
    while link._pending_tare is None and time.monotonic() < deadline:
        time.sleep(0.005)
    assert link._pending_tare is not None
    command_response, _ = send(link, telemetry(3, grams=0.2, stability="warming"))
    request_id = command_response["command"]["request_id"]
    send(
        link,
        telemetry(4, grams=0.2, stability="warming"),
        ack_id=request_id,
        ack_result="tare_pending_zero",
    )
    send(link, telemetry(5, grams=0.0, tare_status="tared"))
    tare_thread.join(timeout=0.5)

    assert not tare_thread.is_alive()
    assert not errors
    assert len(result) == 1
    assert result[0].sequence == 5
    assert result[0].calibrated_grams == 0.0
    assert result[0].tare_status == "tared"


def test_link_offline_state_recovers_after_fresh_post_reconnect_sample():
    now = [10.0]
    link = new_link(monotonic=lambda: now[0], monotonic_ns=lambda: int(now[0] * 1_000_000_000))
    send(link, telemetry(1, device_ms=100))
    assert link.scale_state() == "ready"
    now[0] += 4.0
    assert link.scale_state() == "offline"
    send(link, telemetry(2, device_ms=4100))
    assert link.scale_state() == "ready"


def test_source_read_waits_for_the_next_sequence():
    link = new_link()
    send(link, telemetry(1))
    source = LanScaleSource(link, monotonic=lambda: 100.0)
    source.open()
    result = []

    reader = threading.Thread(target=lambda: result.append(source.read()))
    reader.start()
    time.sleep(0.02)
    send(link, telemetry(2))
    reader.join(timeout=0.5)

    assert not reader.is_alive()
    assert len(result) == 1
    assert result[0].sequence == 2


def test_disconnect_cancels_tare_before_a_later_reconnect_can_receive_it():
    now = [10.0]
    link = new_link(
        monotonic=lambda: now[0],
        monotonic_ns=lambda: int(now[0] * 1_000_000_000),
    )
    send(link, telemetry(1, device_ms=100))
    source = LanScaleSource(link, monotonic=lambda: now[0])
    source.open()
    errors = []
    tare_thread = threading.Thread(
        target=lambda: _record_error(source.tare_empty, errors)
    )
    tare_thread.start()
    send(link, telemetry(2, device_ms=200))

    deadline = time.monotonic() + 0.5
    while link._pending_tare is None and time.monotonic() < deadline:
        time.sleep(0.005)
    assert link._pending_tare is not None
    now[0] += 1.0
    tare_thread.join(timeout=0.5)

    assert not tare_thread.is_alive()
    assert errors and errors[0].code == "scale_disconnected"
    assert link._pending_tare is None
    response, _ = send(link, telemetry(3, device_ms=1200))
    assert response["command"] is None


def test_reboot_fails_pending_tare_and_active_source():
    link = new_link()
    send(link, telemetry(1, boot_id="boot-one"))
    source = LanScaleSource(link, monotonic=lambda: 100.0)
    source.open()
    observation, _ = link.latest()
    pending = link.begin_tare(observation)
    send(link, telemetry(0, boot_id="boot-two", device_ms=10))
    assert pending.acknowledged.is_set()
    assert pending.error_code == "scale_rebooted"
    with pytest.raises(SourceError, match="rebooted"):
        source.read()


def _record_error(operation, errors):
    try:
        operation()
    except SourceError as exc:
        errors.append(exc)


def _record_result(operation, results, errors):
    try:
        results.append(operation())
    except SourceError as exc:
        errors.append(exc)


def test_missing_calibration_stays_unavailable_and_never_becomes_grams():
    link = new_link()
    send(link, telemetry(1, calibration_status="missing"))
    observation, _ = link.latest()
    assert observation.calibrated_grams is None
    assert link.scale_state() == "calibration_required"
    source = LanScaleSource(link, monotonic=lambda: 100.0)
    with pytest.raises(SourceError, match="Calibrate the scale"):
        source.open()
