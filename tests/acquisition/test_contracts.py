import json
from dataclasses import replace
from io import BytesIO

import pytest
from PIL import Image

from computer_vision.acquisition.contracts import (
    MAX_FRAME_BYTES,
    DeviceReportedError,
    ObservationValidationError,
    SequenceGuard,
    parse_frame_json,
    parse_weight_json,
)


def weight_message(**overrides: object) -> dict[str, object]:
    message: dict[str, object] = {
        "schema_version": 1,
        "device_id": "scale-test",
        "boot_id": "boot-a",
        "sequence": 1,
        "device_monotonic_ms": 100,
        "host_received_at": "2026-12-06T16:00:00Z",
        "raw_counts": -12,
        "filtered_counts": -12.0,
        "calibrated_grams": -0.25,
        "stability_state": "unstable",
        "calibration_status": "valid",
        "calibration_version": "cal-1",
        "tare_status": "not_tared",
        "status": "ok",
        "error": None,
    }
    message.update(overrides)
    return message


def frame_message(payload: bytes, **overrides: object) -> dict[str, object]:
    message: dict[str, object] = {
        "schema_version": 1,
        "device_id": "camera-test",
        "boot_id": "boot-a",
        "sequence": 1,
        "capture_id": "boot-a:1",
        "request_id": "request-1",
        "device_monotonic_ms": 200,
        "host_received_at": "2026-12-06T16:00:01Z",
        "width": 16,
        "height": 12,
        "encoding": "jpeg",
        "byte_length": len(payload),
        "status": "ok",
        "error": None,
    }
    message.update(overrides)
    return message


def jpeg_bytes(size: tuple[int, int] = (16, 12)) -> bytes:
    image = Image.new("RGB", size, color=(30, 120, 220))
    output = BytesIO()
    image.save(output, format="JPEG", quality=90)
    return output.getvalue()


def test_weight_contract_preserves_signed_readings_and_missing_calibration() -> None:
    signed = parse_weight_json(json.dumps(weight_message()))
    assert signed.raw_counts == -12
    assert signed.calibrated_grams == -0.25

    uncalibrated = parse_weight_json(
        json.dumps(
            weight_message(
                calibrated_grams=None,
                calibration_status="missing",
                calibration_version=None,
            )
        )
    )
    assert uncalibrated.raw_counts == -12
    assert uncalibrated.calibrated_grams is None


def test_weight_contract_rejects_invalid_calibration_and_error_success() -> None:
    with pytest.raises(ObservationValidationError):
        parse_weight_json(
            json.dumps(weight_message(calibrated_grams=0.0, calibration_status="missing"))
        )
    with pytest.raises(DeviceReportedError):
        parse_weight_json(
            json.dumps(
                weight_message(
                    status="error",
                    error={"code": "hx711_timeout", "message": "sample unavailable"},
                )
            )
        )


@pytest.mark.parametrize("bad_json", ["{", "[]", "NaN"])
def test_weight_parser_rejects_malformed_json(bad_json: str) -> None:
    with pytest.raises(ObservationValidationError):
        parse_weight_json(bad_json)


def test_weight_parser_rejects_nonfinite_and_wrong_json_types() -> None:
    with pytest.raises(ObservationValidationError):
        parse_weight_json(json.dumps(weight_message(calibrated_grams=float("nan"))))
    with pytest.raises(ObservationValidationError):
        parse_weight_json(json.dumps(weight_message(calibrated_grams=float("inf"))))
    with pytest.raises(ObservationValidationError):
        parse_weight_json(json.dumps(weight_message(sequence=True)))
    with pytest.raises(ObservationValidationError):
        parse_weight_json(json.dumps(weight_message(raw_counts=8_388_608)))
    with pytest.raises(ObservationValidationError):
        parse_weight_json(json.dumps(weight_message(filtered_counts=8_388_608.0)))
    with pytest.raises(ObservationValidationError):
        parse_weight_json(json.dumps(weight_message(stability_state=[])))


def test_weight_parser_rejects_duplicate_keys_and_unknown_schema_fields() -> None:
    with pytest.raises(ObservationValidationError):
        parse_weight_json('{"schema_version":1,"schema_version":1}')
    with pytest.raises(ObservationValidationError):
        parse_weight_json(json.dumps(weight_message(unreviewed_extension=True)))
    with pytest.raises(ObservationValidationError):
        parse_weight_json(json.dumps(weight_message(host_received_at="2026-12-06T16:00:00")))


def test_frame_parser_validates_jpeg_and_request_correlation() -> None:
    payload = jpeg_bytes()
    parsed = parse_frame_json(
        json.dumps(frame_message(payload)), payload, expected_request_id="request-1"
    )
    assert parsed.payload == payload
    assert (parsed.width, parsed.height) == (16, 12)

    with pytest.raises(ObservationValidationError):
        parse_frame_json(
            json.dumps(frame_message(payload)), payload, expected_request_id="newer-request"
        )


def test_frame_fixture_preserves_known_rgb_channel_order() -> None:
    expected_rgb = (220, 45, 15)
    image = Image.new("RGB", (16, 12), color=expected_rgb)
    encoded = BytesIO()
    image.save(encoded, format="JPEG", quality=100, subsampling=0)
    payload = encoded.getvalue()
    parsed = parse_frame_json(
        json.dumps(frame_message(payload)), payload, expected_request_id="request-1"
    )
    with Image.open(BytesIO(parsed.payload)) as decoded:
        actual_rgb = decoded.convert("RGB").getpixel((8, 6))
    assert all(abs(actual - expected) <= 4 for actual, expected in zip(actual_rgb, expected_rgb))


def test_frame_parser_rejects_corrupt_truncated_oversized_and_mismatched_jpeg() -> None:
    valid = jpeg_bytes()
    with pytest.raises(ObservationValidationError):
        parse_frame_json(
            json.dumps(frame_message(b"not a jpeg")), b"not a jpeg", expected_request_id="request-1"
        )

    truncated = valid[: len(valid) // 2]
    with pytest.raises(ObservationValidationError):
        parse_frame_json(
            json.dumps(frame_message(truncated)), truncated, expected_request_id="request-1"
        )

    oversized = bytes(MAX_FRAME_BYTES + 1)
    with pytest.raises(ObservationValidationError):
        parse_frame_json(
            json.dumps(frame_message(oversized)), oversized, expected_request_id="request-1"
        )

    with pytest.raises(ObservationValidationError):
        parse_frame_json(
            json.dumps(frame_message(valid, width=17)), valid, expected_request_id="request-1"
        )


def test_frame_parser_rejects_mismatched_id_unknown_schema_and_error_status() -> None:
    payload = jpeg_bytes()
    with pytest.raises(ObservationValidationError):
        parse_frame_json(
            json.dumps(frame_message(payload, capture_id="boot-a:1", sequence=2)),
            payload,
            expected_request_id="request-1",
        )
    with pytest.raises(ObservationValidationError):
        parse_frame_json(
            json.dumps(frame_message(payload, schema_version=2)),
            payload,
            expected_request_id="request-1",
        )
    with pytest.raises(DeviceReportedError):
        parse_frame_json(
            json.dumps(
                frame_message(
                    payload,
                    status="error",
                    error={"code": "capture_timeout", "message": "no fresh frame"},
                )
            ),
            payload,
            expected_request_id="request-1",
        )
    with pytest.raises(DeviceReportedError):
        parse_frame_json(
            json.dumps({"schema_version": 1, "status": "error", "error": {"code": "camera_timeout", "message": "not ready"}}),
            b"",
            expected_request_id="request-1",
        )


def test_sequence_guard_rejects_duplicate_stale_and_retired_boot_observations() -> None:
    guard = SequenceGuard()
    first = parse_weight_json(json.dumps(weight_message()))
    guard.accept(first)

    with pytest.raises(ObservationValidationError):
        guard.accept(first)
    with pytest.raises(ObservationValidationError):
        guard.accept(replace(first, sequence=2, device_monotonic_ms=99))

    second_boot = parse_weight_json(
        json.dumps(weight_message(boot_id="boot-b", sequence=0, device_monotonic_ms=1))
    )
    guard.accept(second_boot)
    with pytest.raises(ObservationValidationError):
        guard.accept(replace(first, sequence=3, device_monotonic_ms=101))


def test_sequence_guard_rejects_duplicate_frame_capture_id() -> None:
    payload = jpeg_bytes()
    frame = parse_frame_json(
        json.dumps(frame_message(payload)), payload, expected_request_id="request-1"
    )
    guard = SequenceGuard()
    guard.accept(frame)
    with pytest.raises(ObservationValidationError):
        guard.accept(frame)

    duplicate_request = parse_frame_json(
        json.dumps(frame_message(frame.payload, sequence=2, capture_id="boot-a:2")),
        frame.payload,
        expected_request_id="request-1",
    )
    with pytest.raises(ObservationValidationError):
        guard.accept(duplicate_request)


def test_sequence_guard_requires_strict_monotonic_time_and_bounds_retired_boots() -> None:
    guard = SequenceGuard(max_retired_boots=1)
    first = parse_weight_json(json.dumps(weight_message()))
    guard.accept(first)
    with pytest.raises(ObservationValidationError):
        guard.accept(replace(first, sequence=2, device_monotonic_ms=100))
    second_boot = parse_weight_json(
        json.dumps(weight_message(boot_id="boot-b", sequence=0, device_monotonic_ms=0))
    )
    guard.accept(second_boot)
    third_boot = parse_weight_json(
        json.dumps(weight_message(boot_id="boot-c", sequence=0, device_monotonic_ms=0))
    )
    with pytest.raises(ObservationValidationError):
        guard.accept(third_boot)


def test_sequence_guard_bounds_number_of_tracked_devices() -> None:
    guard = SequenceGuard(max_devices=1)
    guard.accept(parse_weight_json(json.dumps(weight_message(device_id="scale-a"))))
    with pytest.raises(ObservationValidationError):
        guard.accept(parse_weight_json(json.dumps(weight_message(device_id="scale-b"))))
