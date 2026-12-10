from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
import time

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


class FakeVideoCapture:
    def __init__(
        self,
        device_index: int,
        backend: int,
        *,
        opens: bool = True,
        read_delay: float = 0.001,
        fail_after: int | None = None,
        invalid_frame: bool = False,
        actual_size: tuple[int, int] = (64, 48),
    ) -> None:
        self.device_index = device_index
        self.backend = backend
        self.opens = opens
        self.read_delay = read_delay
        self.fail_after = fail_after
        self.invalid_frame = invalid_frame
        self.actual_size = actual_size
        self.read_count = 0
        self.released = False
        self.properties: dict[int, float] = {
            cv2.CAP_PROP_FRAME_WIDTH: float(actual_size[0]),
            cv2.CAP_PROP_FRAME_HEIGHT: float(actual_size[1]),
            cv2.CAP_PROP_FPS: 30.0,
            cv2.CAP_PROP_FOURCC: float(cv2.VideoWriter_fourcc(*"MJPG")),
        }

    def isOpened(self) -> bool:
        return self.opens

    def set(self, property_id: int, value: float) -> bool:
        return True

    def get(self, property_id: int) -> float:
        return self.properties.get(property_id, 0.0)

    def read(self) -> tuple[bool, np.ndarray | None]:
        time.sleep(self.read_delay)
        self.read_count += 1
        if self.released or (self.fail_after is not None and self.read_count > self.fail_after):
            return False, None
        if self.invalid_frame:
            return True, np.zeros((48, 64), dtype=np.uint8)
        return True, textured_frame()

    def release(self) -> None:
        self.released = True


class ReusedBufferVideoCapture(FakeVideoCapture):
    def __init__(self, device_index: int, backend: int) -> None:
        super().__init__(device_index, backend, read_delay=0.002)
        self.buffer = np.zeros((48, 64, 3), dtype=np.uint8)

    def read(self) -> tuple[bool, np.ndarray | None]:
        time.sleep(self.read_delay)
        self.read_count += 1
        if self.released:
            return False, None
        self.buffer.fill(min(self.read_count, 240))
        return True, self.buffer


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


def test_usb_camera_source_uses_only_selected_index_and_reports_negotiated_mode(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captures: list[FakeVideoCapture] = []

    def create_capture(device_index: int, backend: int) -> FakeVideoCapture:
        capture = FakeVideoCapture(device_index, backend)
        captures.append(capture)
        return capture

    monkeypatch.setattr("computer_vision.acquisition.sources.cv2.VideoCapture", create_capture)
    source = OpenCVCameraSource(
        3,
        session_id="usb-session",
        backend="msmf",
        requested_size=(1920, 1080),
        warmup_frames=2,
    )
    assert source.health().state == "closed"
    assert captures == []

    source.open()
    packet = source.read()
    mode = source.diagnostics()
    source.close()

    assert len(captures) == 1
    assert (captures[0].device_index, captures[0].backend) == (3, cv2.CAP_MSMF)
    assert captures[0].released
    assert packet.encoding == "jpeg"
    assert packet.expected_width == 64 and packet.expected_height == 48
    assert packet.sequence >= 0
    assert mode["requested"] == {"width": 1920, "height": 1080, "fps": 30.0, "fourcc": "MJPG"}
    assert mode["actual"] == {"width": 64, "height": 48, "fps": 30.0, "fourcc": "MJPG"}
    assert mode["timestamp_origin"].startswith("host receipt")
    assert mode["frames_dropped_stale"] >= 0


def test_usb_camera_source_reports_missing_camera_without_fallback(monkeypatch: pytest.MonkeyPatch) -> None:
    captures: list[FakeVideoCapture] = []

    def create_capture(device_index: int, backend: int) -> FakeVideoCapture:
        capture = FakeVideoCapture(device_index, backend, opens=False)
        captures.append(capture)
        return capture

    monkeypatch.setattr("computer_vision.acquisition.sources.cv2.VideoCapture", create_capture)
    source = OpenCVCameraSource(5, session_id="missing-camera", backend="dshow", warmup_frames=0)
    with pytest.raises(SourceError) as error:
        source.open()
    assert error.value.code == "camera_open_failed"
    assert len(captures) == 1
    assert captures[0].device_index == 5
    assert captures[0].released


def test_usb_camera_source_queue_discards_stale_frames(monkeypatch: pytest.MonkeyPatch) -> None:
    captures: list[FakeVideoCapture] = []

    def create_capture(device_index: int, backend: int) -> FakeVideoCapture:
        capture = FakeVideoCapture(device_index, backend, read_delay=0.002)
        captures.append(capture)
        return capture

    monkeypatch.setattr("computer_vision.acquisition.sources.cv2.VideoCapture", create_capture)
    source = OpenCVCameraSource(1, session_id="fresh-camera", warmup_frames=0, read_timeout_seconds=1)
    source.open()
    time.sleep(0.04)
    packet = source.read()
    diagnostics = source.diagnostics()
    dropped = diagnostics["frames_dropped_stale"]
    source.close()

    assert packet.sequence > 0
    assert dropped > 0
    assert isinstance(diagnostics["effective_fps_host_measured"], float)
    assert diagnostics["effective_fps_host_measured"] > 0
    assert captures[0].released


def test_usb_camera_source_copies_driver_buffer_before_it_is_reused(monkeypatch: pytest.MonkeyPatch) -> None:
    captures: list[ReusedBufferVideoCapture] = []

    def create_capture(device_index: int, backend: int) -> ReusedBufferVideoCapture:
        capture = ReusedBufferVideoCapture(device_index, backend)
        captures.append(capture)
        return capture

    monkeypatch.setattr("computer_vision.acquisition.sources.cv2.VideoCapture", create_capture)
    source = OpenCVCameraSource(1, session_id="camera-buffer-lifetime", warmup_frames=0)
    source.open()
    time.sleep(0.03)
    packet = source.read()
    pixel = decode_frame(packet).image_bgr[0, 0]
    source.close()

    assert tuple(pixel) == (packet.sequence + 1,) * 3
    assert captures[0].released


def test_usb_camera_source_read_wait_is_bounded(monkeypatch: pytest.MonkeyPatch) -> None:
    captures: list[FakeVideoCapture] = []

    def create_capture(device_index: int, backend: int) -> FakeVideoCapture:
        capture = FakeVideoCapture(device_index, backend, read_delay=0.15)
        captures.append(capture)
        return capture

    monkeypatch.setattr("computer_vision.acquisition.sources.cv2.VideoCapture", create_capture)
    source = OpenCVCameraSource(
        4,
        session_id="camera-read-timeout",
        warmup_frames=0,
        read_timeout_seconds=0.05,
        shutdown_timeout_seconds=0.5,
    )
    source.open()
    started = time.monotonic()
    with pytest.raises(SourceError) as error:
        source.read()
    elapsed = time.monotonic() - started
    source.close()

    assert error.value.code == "camera_read_timeout"
    assert elapsed < 0.12
    assert captures[0].released


def test_usb_camera_source_detects_disconnect_and_invalid_frames(monkeypatch: pytest.MonkeyPatch) -> None:
    captures: list[FakeVideoCapture] = []

    def create_capture(device_index: int, backend: int) -> FakeVideoCapture:
        capture = FakeVideoCapture(device_index, backend, fail_after=1)
        captures.append(capture)
        return capture

    monkeypatch.setattr("computer_vision.acquisition.sources.cv2.VideoCapture", create_capture)
    disconnected = OpenCVCameraSource(2, session_id="camera-disconnect", warmup_frames=0)
    disconnected.open()
    for _ in range(50):
        if disconnected.health().state == "error":
            break
        time.sleep(0.002)
    with pytest.raises(SourceError) as disconnect_error:
        disconnected.read()
    assert disconnect_error.value.code == "camera_frame_unavailable"
    disconnected.close()
    assert captures[0].released

    def invalid_capture(device_index: int, backend: int) -> FakeVideoCapture:
        capture = FakeVideoCapture(device_index, backend, invalid_frame=True)
        captures.append(capture)
        return capture

    monkeypatch.setattr("computer_vision.acquisition.sources.cv2.VideoCapture", invalid_capture)
    invalid = OpenCVCameraSource(2, session_id="camera-invalid", warmup_frames=0)
    invalid.open()
    with pytest.raises(SourceError) as invalid_error:
        invalid.read()
    assert invalid_error.value.code == "camera_frame_format_invalid"
    invalid.close()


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
