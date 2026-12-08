from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import cv2
import numpy as np
import pytest

from computer_vision.acquisition.contracts import WeightObservation
from computer_vision.acquisition.sources import (
    FileFrameSource,
    FrameSourceConfig,
    FixtureScaleSource,
    OpenCVCameraSource,
    SourceError,
    SourceExhausted,
)
from computer_vision.preprocessing.decode import FrameLimits, FramePacket, decode_frame
from computer_vision.preprocessing.pipeline import FreshnessGuard, ProcessingConfig, measure_quality, process_frame


def textured_frame(height: int = 48, width: int = 64) -> np.ndarray:
    y, x = np.indices((height, width))
    gray = ((x * 11 + y * 7) % 180 + 30).astype(np.uint8)
    return cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)


def weight_observation(sequence: int, grams: float) -> WeightObservation:
    return WeightObservation(
        schema_version=1,
        device_id="scale-fixture",
        boot_id="boot-1",
        sequence=sequence,
        device_monotonic_ms=sequence * 100,
        host_received_at=datetime(2026, 12, 8, tzinfo=timezone.utc),
        raw_counts=sequence,
        filtered_counts=float(sequence),
        calibrated_grams=grams,
        stability_state="stable",
        calibration_status="valid",
        calibration_version="fixture-v1",
        tare_status="tared",
        status="ok",
        error=None,
    )


@pytest.mark.parametrize(("suffix", "encoding"), [("jpg", "jpeg"), ("png", "png")])
def test_file_frame_source_preserves_payload_and_decodes_through_common_pipeline(
    tmp_path: Path, suffix: str, encoding: str
) -> None:
    image = textured_frame()
    path = tmp_path / f"fixture.{suffix}"
    assert cv2.imwrite(str(path), image)
    source = FileFrameSource(
        path,
        clock=lambda: datetime(2026, 12, 8, tzinfo=timezone.utc),
        monotonic_ns=lambda: 100,
    )

    assert source.health().state == "closed"
    with pytest.raises(SourceError, match="open"):
        source.read()
    source.open()
    packet = source.read()
    decoded = decode_frame(packet)
    result = process_frame(packet, ProcessingConfig(), FreshnessGuard(), receiver_now_monotonic_ns=100)

    assert packet.encoding == encoding
    assert packet.payload == path.read_bytes()
    assert packet.sequence == 0
    assert packet.expected_width == 64 and packet.expected_height == 48
    assert decoded.image_bgr.shape == image.shape
    assert result.valid
    assert source.health().state == "ended"
    with pytest.raises(SourceExhausted):
        source.read()


def test_file_frame_source_rejects_corrupt_and_over_limit_files(tmp_path: Path) -> None:
    corrupt = tmp_path / "broken.jpg"
    corrupt.write_bytes(b"not an image")
    source = FileFrameSource(corrupt)
    source.open()
    with pytest.raises(SourceError) as error:
        source.read()
    assert error.value.code == "invalid_frame_file"
    assert source.health().state == "error"

    valid = tmp_path / "large.png"
    assert cv2.imwrite(str(valid), textured_frame())
    too_small = FileFrameSource(valid, limits=FrameLimits(max_payload_bytes=1))
    with pytest.raises(SourceError) as limit_error:
        too_small.open()
    assert limit_error.value.code == "frame_file_unavailable"


@pytest.mark.parametrize(
    ("encoding", "payload"),
    [
        ("rgb24", bytes((255, 0, 0))),
        ("bgr24", bytes((0, 0, 255))),
    ],
)
def test_raw_rgb_and_bgr_frames_convert_to_same_bgr_pixel(encoding: str, payload: bytes) -> None:
    packet = FramePacket(
        frame_id="raw-1",
        device_id="raw-fixture",
        session_id="session-1",
        event_id="event-1",
        sequence=0,
        captured_at=datetime(2026, 12, 8, tzinfo=timezone.utc),
        received_monotonic_ns=1,
        encoding=encoding,  # type: ignore[arg-type]
        payload=payload,
        expected_width=1,
        expected_height=1,
    )
    decoded = decode_frame(packet)
    assert tuple(decoded.image_bgr[0, 0]) == (0, 0, 255)


def test_quality_metrics_include_a_bounded_luminance_histogram() -> None:
    image = textured_frame()
    metrics = measure_quality(image)
    assert len(metrics.luminance_histogram_16) == 16
    assert sum(metrics.luminance_histogram_16) == image.shape[0] * image.shape[1]
    assert all(count >= 0 for count in metrics.luminance_histogram_16)


def test_usb_camera_source_is_inert_until_explicit_open(monkeypatch: pytest.MonkeyPatch) -> None:
    def unexpected_open(*args: object, **kwargs: object) -> None:
        raise AssertionError("camera was opened during source construction")

    monkeypatch.setattr("computer_vision.acquisition.sources.cv2.VideoCapture", unexpected_open)
    source = OpenCVCameraSource(0, session_id="usb-session")
    assert source.health().state == "closed"
    source.close()
    assert source.health().state == "closed"


def test_source_config_models_file_usb_and_mobile_ingress(tmp_path: Path) -> None:
    assert FrameSourceConfig(files=(tmp_path / "frame.jpg",)).kind == "file"
    assert FrameSourceConfig(kind="usb_webcam", device_index=2).device_index == 2
    assert FrameSourceConfig(kind="mobile_upload").files == ()
    with pytest.raises(ValueError, match="explicit"):
        FrameSourceConfig(kind="usb_webcam")
    with pytest.raises(ValueError, match="authenticated API"):
        FrameSourceConfig(kind="mobile_upload", files=(tmp_path / "frame.jpg",))


def test_fixture_scale_source_replays_observations_in_order_and_reports_eof() -> None:
    first, second = weight_observation(4, 125.0), weight_observation(5, 170.0)
    source = FixtureScaleSource((first, second))
    with pytest.raises(SourceError, match="open"):
        source.read()
    source.open()
    assert source.read() == first
    assert source.health().last_sequence == 4
    assert source.read() == second
    assert source.health().state == "ended"
    with pytest.raises(SourceExhausted):
        source.read()
