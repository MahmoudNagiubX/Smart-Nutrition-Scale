from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import cv2
import numpy as np

import pytest

from backend.acquisition.scan_pipeline import MealScanPipeline, ScanPipelineError
from backend.api.models import FrameInput
from backend.meals.contracts import DetectionFrame, NutritionRecord
from backend.meals.service import MealService
from computer_vision.acquisition.contracts import WeightObservation
from computer_vision.preprocessing.decode import FramePacket
from computer_vision.preprocessing.pipeline import ProcessingConfig
from computer_vision.detection.contracts import Detection


_UTC = timezone.utc
_BASE = datetime(2026, 12, 10, 12, 0, tzinfo=_UTC)


class SharedClock:
    def __init__(self) -> None:
        self._at = _BASE
        self._monotonic = 1_000_000_000

    def advance_at(self) -> datetime:
        self._at += timedelta(milliseconds=100)
        return self._at

    def monotonic_ns(self) -> int:
        self._monotonic += 100_000_000
        return self._monotonic


def _weight(sequence: int, grams: float, at: datetime) -> WeightObservation:
    return WeightObservation(
        schema_version=1,
        device_id="scale-1",
        boot_id="scale-boot-1",
        sequence=sequence,
        device_monotonic_ms=sequence * 100,
        host_received_at=at,
        raw_counts=int(grams * 100),
        filtered_counts=float(grams * 100),
        calibrated_grams=grams,
        stability_state="stable",
        calibration_status="valid",
        calibration_version="fixture-cal-v1",
        tare_status="tared",
        status="ok",
        error=None,
    )


class FakeScaleSource:
    def __init__(self, clock: SharedClock, values: tuple[tuple[int, float], ...]) -> None:
        self.clock = clock
        self.values = values
        self.index = 0
        self.is_open = False

    def open(self) -> None:
        self.is_open = True

    def read(self) -> WeightObservation:
        if not self.is_open:
            raise RuntimeError("scale source is closed")
        sequence, grams = self.values[self.index]
        self.index += 1
        return _weight(sequence, grams, self.clock.advance_at())

    def close(self) -> None:
        self.is_open = False

    def health(self):
        return None


class FakeFrameSource:
    source_id = "fixture-camera"

    def __init__(self, clock: SharedClock, session_id: str, *, count: int = 12) -> None:
        self.clock = clock
        self.session_id = session_id
        self.count = count
        self.index = 0
        self.is_open = False

    def open(self) -> None:
        self.is_open = True

    def read(self) -> FramePacket:
        if not self.is_open or self.index >= self.count:
            raise RuntimeError("fixture camera is closed or exhausted")
        height, width = 48, 64
        y, x = np.indices((height, width))
        base = 70 if self.index < 3 else 170
        image = ((x * 11 + y * 7) % 40 + base).astype(np.uint8)
        bgr = cv2.cvtColor(image, cv2.COLOR_GRAY2BGR)
        ok, encoded = cv2.imencode(".jpg", bgr, [cv2.IMWRITE_JPEG_QUALITY, 96])
        assert ok
        sequence = self.index
        self.index += 1
        return FramePacket(
            frame_id=f"fixture-camera-{sequence:06d}",
            device_id=self.source_id,
            session_id=self.session_id,
            event_id=f"{self.session_id}-{sequence}",
            sequence=sequence,
            captured_at=self.clock.advance_at(),
            received_monotonic_ns=self.clock.monotonic_ns(),
            encoding="jpeg",
            payload=encoded.tobytes(),
            expected_width=width,
            expected_height=height,
        )

    def close(self) -> None:
        self.is_open = False

    def health(self):
        return None


class BrightFoodDetector:
    def detect(self, processed_frame):
        if float(processed_frame.image_bgr.mean()) < 140:
            return ()
        return (
            Detection(
                canonical_food_id="strawberry_raw",
                bbox_xyxy=(8.0, 8.0, 38.0, 38.0),
                score=0.95,
                frame_id=processed_frame.frame_id,
                captured_at=processed_frame.captured_at,
            ),
        )


def _ready_fixture_service(tmp_path) -> MealService:
    service = MealService(tmp_path / "scan-pipeline.sqlite3", source_mode="fixture")
    service.register_user("owner-1")
    service.register_device("owner-1", "scale-1")
    service.register_taxonomy(
        "fixture-taxonomy-v1", ("strawberry_raw",), source_mode="fixture"
    )
    service.import_nutrition_record(
        NutritionRecord(
            "strawberry_raw",
            "fixture-nutrition-v1",
            "fixture",
            "fixture:strawberry",
            {"energy_kcal": Decimal("32")},
            True,
        ),
        evidence_verified=True,
    )
    service.start_session(
        "owner-1",
        "scale-1",
        "session-1",
        source_mode="fixture",
        idempotency_key="start-1",
        started_at=_BASE - timedelta(seconds=10),
        taxonomy_version="fixture-taxonomy-v1",
    )
    service.acknowledge_tare(
        "owner-1",
        "session-1",
        event_id="tare-1",
        idempotency_key="tare-1",
        expected_revision=1,
        weight=_weight(1, 0.0, _BASE - timedelta(seconds=9)),
        empty_plate_verified=True,
        tare_acknowledged=True,
    )
    return service


def test_scan_pipeline_processes_real_fixture_frames_into_meal_domain(tmp_path) -> None:
    clock = SharedClock()
    service = _ready_fixture_service(tmp_path)

    class BackloggedScale(FakeScaleSource):
        def read(self):
            reading = super().read()
            return replace(reading, stability_state="stale") if reading.sequence == 3 else reading

    scale = BackloggedScale(
        clock, ((2, 0.0), (3, 90.0), (4, 0.1), (5, -0.2), (6, 50.0), (7, 50.0), (8, 50.0))
    )
    camera = FakeFrameSource(clock, "session-1")
    pipeline = MealScanPipeline(
        scale,
        camera,
        BrightFoodDetector(),
        service,
        processing=ProcessingConfig(),
        source_mode="fixture",
        burst_frames=3,
        max_source_reads=12,
        monotonic_ns=clock.monotonic_ns,
    )
    assert not scale.is_open and not camera.is_open

    pipeline.start("owner-1", "session-1")
    result = pipeline.process_next_change(hand_clear_confirmed=lambda: True)

    assert result is not None
    assert result.status == "ready"
    assert result.net_mass_g == Decimal("50.000")
    assert result.attributed_mass_g == {"strawberry_raw": Decimal("50.000")}
    assert pipeline.health.active
    assert camera.index == 9

    saved = service.save_meal(
        "owner-1",
        "session-1",
        save_id="meal-1",
        idempotency_key="save-1",
        expected_revision=result.revision,
        saved_at=_BASE + timedelta(seconds=5),
        timezone_name="UTC",
    )
    assert saved.nutrient_totals["energy_kcal"] == Decimal("16.000")
    pipeline.close()
    assert not pipeline.health.active
    service.close()


def test_wrong_starting_mass_never_opens_camera(tmp_path) -> None:
    clock = SharedClock()
    service = _ready_fixture_service(tmp_path)
    scale = FakeScaleSource(clock, ((2, 10.0),))

    class UnusedCamera(FakeFrameSource):
        def open(self):
            pytest.fail("unexpected camera open")

    pipeline = MealScanPipeline(
        scale, UnusedCamera(clock, "session-1"), BrightFoodDetector(), service,
        processing=ProcessingConfig(), source_mode="fixture", monotonic_ns=clock.monotonic_ns,
    )
    try:
        with pytest.raises(ScanPipelineError, match="stored meal mass"):
            pipeline.start("owner-1", "session-1")
        assert not scale.is_open
    finally:
        pipeline.close()
        service.close()


@pytest.mark.parametrize("field", ["device_id", "calibration_version"])
def test_scan_rejects_changed_scale_before_post_event_capture(tmp_path, field) -> None:
    clock = SharedClock()
    service = _ready_fixture_service(tmp_path)

    class ChangedScale(FakeScaleSource):
        def read(self):
            reading = super().read()
            return replace(reading, **{field: "changed"}) if self.index > 1 else reading

    scale = ChangedScale(clock, ((2, 0.0), (3, 50.0)))
    camera = FakeFrameSource(clock, "session-1")
    pipeline = MealScanPipeline(
        scale, camera, BrightFoodDetector(), service, processing=ProcessingConfig(),
        source_mode="fixture", burst_frames=3, monotonic_ns=clock.monotonic_ns,
    )
    try:
        pipeline.start("owner-1", "session-1")
        with pytest.raises(ScanPipelineError, match="identity or calibration"):
            pipeline.process_next_change(hand_clear_confirmed=lambda: True)
        assert camera.index == 3
        assert not camera.is_open and not scale.is_open
    finally:
        pipeline.close()
        service.close()


def test_detection_frame_accepts_full_hd_aw615_dimensions() -> None:
    frame = DetectionFrame(
        camera_id="aw615-camera",
        boot_id="camera-boot-1",
        sequence=1,
        frame_id="camera-boot-1:1",
        captured_at=_BASE,
        width=1920,
        height=1080,
        quality_status="accepted",
        source_mode="production",
        detections=(),
    )
    assert (frame.width, frame.height) == (1920, 1080)
    api_frame = FrameInput(
        camera_id="aw615-camera",
        boot_id="camera-boot-1",
        sequence=1,
        frame_id="camera-boot-1:1",
        captured_at=_BASE,
        width=1920,
        height=1080,
        quality_status="accepted",
        detections=[],
    )
    assert (api_frame.width, api_frame.height) == (1920, 1080)


def test_scan_pipeline_rejects_raw_scale_values_before_opening_meal_capture(tmp_path) -> None:
    clock = SharedClock()
    service = _ready_fixture_service(tmp_path)

    class RawOnlyScaleSource(FakeScaleSource):
        def read(self) -> WeightObservation:
            reading = super().read()
            return replace(
                reading,
                calibrated_grams=None,
                stability_state="unknown",
                calibration_status="missing",
                calibration_version=None,
                tare_status="not_tared",
            )

    scale = RawOnlyScaleSource(clock, ((2, 0.0),))
    camera = FakeFrameSource(clock, "session-1")
    pipeline = MealScanPipeline(
        scale,
        camera,
        BrightFoodDetector(),
        service,
        source_mode="fixture",
        max_source_reads=4,
        monotonic_ns=clock.monotonic_ns,
    )
    with pytest.raises(ScanPipelineError, match="calibration is missing"):
        pipeline.start("owner-1", "session-1")
    assert not scale.is_open and not camera.is_open
    assert service.snapshot("owner-1", "session-1").net_mass_g == Decimal("0.000")
    service.close()


def test_scan_pipeline_closes_sources_when_hand_clearance_is_not_confirmed(tmp_path) -> None:
    clock = SharedClock()
    service = _ready_fixture_service(tmp_path)
    scale = FakeScaleSource(clock, ((2, 0.0), (3, 50.0), (4, 50.0)))
    camera = FakeFrameSource(clock, "session-1")
    pipeline = MealScanPipeline(
        scale,
        camera,
        BrightFoodDetector(),
        service,
        source_mode="fixture",
        max_source_reads=8,
        monotonic_ns=clock.monotonic_ns,
    )
    pipeline.start("owner-1", "session-1")
    with pytest.raises(ScanPipelineError, match="hand clearance was not confirmed"):
        pipeline.process_next_change(hand_clear_confirmed=lambda: False)
    assert not pipeline.health.active
    assert not scale.is_open and not camera.is_open
    assert service.snapshot("owner-1", "session-1").net_mass_g == Decimal("0.000")
    service.close()


def test_scan_pipeline_rejects_weight_drift_during_capture(tmp_path) -> None:
    clock = SharedClock()
    service = _ready_fixture_service(tmp_path)
    scale = FakeScaleSource(clock, ((2, 0.0), (3, 50.0), (4, 55.0), (5, 55.0)))
    camera = FakeFrameSource(clock, "session-1")
    pipeline = MealScanPipeline(
        scale,
        camera,
        BrightFoodDetector(),
        service,
        source_mode="fixture",
        max_source_reads=8,
        monotonic_ns=clock.monotonic_ns,
    )
    pipeline.start("owner-1", "session-1")
    with pytest.raises(ScanPipelineError, match="not committed"):
        pipeline.process_next_change(hand_clear_confirmed=lambda: True)
    assert not pipeline.health.active
    assert service.snapshot("owner-1", "session-1").net_mass_g == Decimal("0.000")
    service.close()
