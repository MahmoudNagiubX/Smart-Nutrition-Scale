from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import cv2
import numpy as np

import pytest

from backend.acquisition.scan_pipeline import MealScanPipeline, ScanPipelineError, WeightStabilityWindow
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


def _fixture_pipeline(*args, **kwargs) -> MealScanPipeline:
    kwargs.setdefault("stability_window_seconds", 0.0)
    return MealScanPipeline(*args, **kwargs)


def test_weight_stability_window_requires_seven_continuous_seconds() -> None:
    window = WeightStabilityWindow(tolerance_g=2.0, window_seconds=7.0)
    stable = False
    for index in range(71):
        grams = 25.0 if index % 2 == 0 else 26.9
        stable = window.observe(_weight(index + 1, grams, _BASE), index * 100_000_000)
        if index < 70:
            assert not stable
    assert stable
    assert window.first is not None and window.last is not None
    assert window.last.sequence == 71


def test_weight_stability_window_restarts_on_range_gap_or_unstable_sample() -> None:
    window = WeightStabilityWindow(tolerance_g=2.0, window_seconds=7.0)
    window.observe(_weight(1, 10.0, _BASE), 0)
    window.observe(_weight(2, 10.0, _BASE), 100_000_000)
    assert not window.observe(_weight(3, 12.1, _BASE), 200_000_000)
    assert window.started_ns == 200_000_000

    # The next sample is beyond the freshness gap, so the continuous timer restarts.
    assert not window.observe(_weight(4, 12.1, _BASE), 1_100_000_001)
    assert window.started_ns == 1_100_000_001
    assert not window.observe(replace(_weight(5, 12.1, _BASE), stability_state="warming"), 1_200_000_000)
    assert window.started_ns is None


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
        clock, ((2, 0.0), (3, 90.0), (4, 0.1), (5, -0.2), (6, 50.0), (7, 50.0), (8, 50.0), (9, 50.0))
    )
    camera = FakeFrameSource(clock, "session-1")
    pipeline = _fixture_pipeline(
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


def test_exact_five_gram_signed_change_is_not_filtered_as_noise(tmp_path) -> None:
    clock = SharedClock()
    service = _ready_fixture_service(tmp_path)
    scale = FakeScaleSource(clock, ((2, 0.0), (3, 5.0), (4, 5.0), (5, 5.0), (6, 5.0)))
    camera = FakeFrameSource(clock, "session-1", count=9)
    pipeline = _fixture_pipeline(
        scale,
        camera,
        BrightFoodDetector(),
        service,
        source_mode="fixture",
        max_source_reads=8,
        monotonic_ns=clock.monotonic_ns,
    )
    try:
        pipeline.start("owner-1", "session-1")
        result = pipeline.process_next_change(hand_clear_confirmed=lambda: True)
        assert result is not None
        assert result.net_mass_g == Decimal("5.000")
    finally:
        pipeline.close()
        service.close()


def test_rearm_uses_new_weight_and_frames_for_second_portion(tmp_path):
    clock = SharedClock()
    service = _ready_fixture_service(tmp_path)
    scale = FakeScaleSource(clock, ((2, 0), (3, 50), (4, 50), (5, 50), (6, 50),
                                    (7, 90), (8, 90), (9, 90), (10, 90)))
    camera = FakeFrameSource(clock, "session-1", count=15)
    pipeline = _fixture_pipeline(scale, camera, BrightFoodDetector(), service,
                                source_mode="fixture", monotonic_ns=clock.monotonic_ns)
    try:
        pipeline.start("owner-1", "session-1")
        for mass in (50, 90):
            result = pipeline.process_next_change(hand_clear_confirmed=lambda: True)
            assert result.attributed_mass_g == {"strawberry_raw": Decimal(mass)}
            assert pipeline.health.active
        assert camera.index == 15
    finally:
        pipeline.close()
        service.close()


def test_capture_keeps_expected_revision_of_its_reference(tmp_path, monkeypatch):
    clock = SharedClock()
    service = _ready_fixture_service(tmp_path)
    scale = FakeScaleSource(clock, ((2, 0), (3, 50), (4, 50), (5, 50), (6, 50)))
    camera = FakeFrameSource(clock, "session-1")
    pipeline = _fixture_pipeline(scale, camera, BrightFoodDetector(), service,
                                source_mode="fixture", monotonic_ns=clock.monotonic_ns)
    try:
        baseline = pipeline.start("owner-1", "session-1")
        original_snapshot = service.snapshot

        def concurrent_snapshot(*args):
            return replace(original_snapshot(*args), revision=baseline.revision + 1)

        monkeypatch.setattr(service, "snapshot", concurrent_snapshot)
        result = pipeline.process_next_change(hand_clear_confirmed=lambda: True)
        assert result.revision == baseline.revision + 1
        assert result.net_mass_g == Decimal(50)
    finally:
        pipeline.close()
        service.close()


def test_wrong_starting_mass_never_opens_camera(tmp_path) -> None:
    clock = SharedClock()
    service = _ready_fixture_service(tmp_path)
    scale = FakeScaleSource(clock, ((2, 10.0),))

    class UnusedCamera(FakeFrameSource):
        def open(self):
            pytest.fail("unexpected camera open")

    pipeline = _fixture_pipeline(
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
    pipeline = _fixture_pipeline(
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
    pipeline = _fixture_pipeline(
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
    pipeline = _fixture_pipeline(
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
    pipeline = _fixture_pipeline(
        scale,
        camera,
        BrightFoodDetector(),
        service,
        source_mode="fixture",
        max_source_reads=8,
        monotonic_ns=clock.monotonic_ns,
    )
    pipeline.start("owner-1", "session-1")
    with pytest.raises(ScanPipelineError, match="load changed during image inference"):
        pipeline.process_next_change(hand_clear_confirmed=lambda: True)
    assert not pipeline.health.active
    assert service.snapshot("owner-1", "session-1").net_mass_g == Decimal("0.000")
    service.close()


def test_authenticated_live_session_tare_load_settle_capture_and_nutrition(tmp_path):
    import time
    from fastapi.testclient import TestClient
    from backend.api.app import create_app
    from backend.acquisition.live import LiveHardware
    from backend.nutrition.usda_catalog import usda_nutrition_records

    clock = SharedClock()
    clock.monotonic_ns = time.monotonic_ns
    events = []

    class Camera(FakeFrameSource):
        def open(self):
            events.append("open")
            super().open()

        def close(self):
            events.append("close")
            super().close()

    class Scale(FakeScaleSource):
        def tare_empty(self, *, ensure_active):
            ensure_active()
            events.append("tare")
            return _weight(1, 0, clock.advance_at())

        def read(self):
            if self.index >= len(self.values):
                time.sleep(.02)
                return _weight(1000 + len(events), 50, clock.advance_at())
            sample = super().read()
            events.append(sample.sequence)
            return replace(sample, stability_state="warming") if sample.sequence == 3 else sample

    hardware = LiveHardware(
        "scale-1", "test-taxonomy", lambda: Scale(clock, ((2, 0), (3, 12), (4, 50), (5, 50), (6, 50), (7, 50))),
        lambda sid: Camera(clock, sid), BrightFoodDetector(),
    )
    app = create_app(
        tmp_path / "test-live.sqlite3",
        hardware=hardware,
        allow_insecure_test_transport=True,
        live_scan_options={"stability_window_seconds": 0.0, "stabilization_timeout_seconds": 1.0},
    )
    with TestClient(app) as client:
        credentials = {"email": "test@example.com", "password": "correct horse battery staple"}
        client.post("/api/v1/auth/register", json=credentials)
        token = client.post("/api/v1/auth/login", json=credentials).json()["access_token"]
        headers = {"Authorization": "Bearer " + token}
        app.state.meals.register_taxonomy("test-taxonomy", ("strawberry_raw",), source_mode="production",
                                          reviewed_by="test", reviewed_at=_BASE)
        from types import SimpleNamespace
        from backend.api.live_runner import catalog_coverage
        model = SimpleNamespace(taxonomy_version="test-taxonomy", class_map={0: "unknown"})
        with pytest.raises(ValueError, match="reviewed production taxonomy"):
            catalog_coverage(app.state.meals.database_path, model)
        model.class_map = {0: "strawberry_raw"}
        assert catalog_coverage(app.state.meals.database_path, model) == ["strawberry_raw"]
        record = next(r for r in usda_nutrition_records() if r.food_id == "strawberry_raw")
        app.state.meals.import_nutrition_record(record, evidence_verified=True)
        assert catalog_coverage(app.state.meals.database_path, model) == []
        assert client.post("/api/v1/devices", headers=headers, json={"device_id": "other"}).status_code == 422
        assert client.post("/api/v1/devices", headers=headers, json={"device_id": "scale-1"}).is_success
        url = "/api/v1/scan/live"
        assert client.post(url, json={"action": "start"}).status_code == 401
        assert client.post(url, headers=headers, json={"action": "start", "weight": 1}).status_code == 422
        sid = client.post(url, headers=headers, json={"action": "start"}).json()["session"]["session_id"]

        def send(action):
            result = client.post(url, headers=headers, json={"session_id": sid, "action": action})
            assert result.is_success, result.text
            return result.json()

        assert not events
        send("tare_empty")
        for _ in range(80):
            state = send("poll")
            if state["phase"] == "confirm":
                break
            time.sleep(.02)
        assert state["phase"] == "confirm", (state, events)
        assert events[:8] == ["tare", 2, "open", "close", 3, "open", 4, 5]
        assert state["session"]["tare_acknowledged"]
        assert client.post(url, headers=headers, json={"action": "tare_empty", "session_id": sid}).status_code == 409
        send("hands_clear")
        for _ in range(80):
            state = send("poll")
            if state["session"]["net_mass_g"]:
                break
            time.sleep(.02)
        send("stop")
        assert state["session"]["attributed_mass_g"] == {"strawberry_raw": 50}, (state, events)
        assert state["session"]["nutrient_totals"]["energy_kcal"] == 16
    assert events[-1] == "close"
