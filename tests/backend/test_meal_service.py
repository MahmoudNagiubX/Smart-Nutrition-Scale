from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import importlib
import importlib.util
import sqlite3
from types import SimpleNamespace

import pytest

from computer_vision.acquisition.contracts import WeightObservation
from computer_vision.detection.contracts import Detection


UTC = timezone.utc
BASE = datetime(2026, 12, 6, 10, 0, tzinfo=UTC)


@pytest.fixture
def system(tmp_path):
    try:
        service_module = importlib.import_module("backend.meals.service")
        contract_module = importlib.import_module("backend.meals.contracts")
    except ModuleNotFoundError as exc:
        pytest.skip(f"service implementation is not present yet: {exc}")

    service = service_module.MealService(
        tmp_path / "fixture-meals.sqlite3", source_mode="fixture"
    )
    service.register_user("owner-1")
    service.register_device("owner-1", "scale-1")
    service.register_taxonomy(
        "fixture-taxonomy-v1",
        ("strawberry_raw", "chocolate", "banana"),
        source_mode="fixture",
    )
    service.start_session(
        "owner-1",
        "scale-1",
        "session-1",
        source_mode="fixture",
        idempotency_key="start-1",
        started_at=BASE,
        taxonomy_version="fixture-taxonomy-v1",
    )
    service.acknowledge_tare(
        "owner-1",
        "session-1",
        event_id="tare-1",
        idempotency_key="tare-1",
        expected_revision=1,
        weight=_weight("scale-1", 1, 0, BASE + timedelta(seconds=1)),
        empty_plate_verified=True,
        tare_acknowledged=True,
    )
    rig = FixtureRig(service, contract_module)
    yield SimpleNamespace(service=service, rig=rig, contracts=contract_module, db_path=service.database_path)
    service.close()


def test_meal_service_module_is_implemented():
    try:
        spec = importlib.util.find_spec("backend.meals.service")
    except ModuleNotFoundError:
        spec = None
    assert spec is not None, "the phase requires an executable meal and SQLite service"


def _weight(device_id: str, sequence: int, grams: float, at: datetime) -> WeightObservation:
    return WeightObservation(
        schema_version=1,
        device_id=device_id,
        boot_id="scale-boot-1",
        sequence=sequence,
        device_monotonic_ms=sequence * 500,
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


class FixtureRig:
    def __init__(self, service, contracts) -> None:
        self.service = service
        self.contracts = contracts
        self.weight_sequence = 1
        self.camera_sequence = 0
        self.mass_g = 0.0
        self.clock = BASE + timedelta(seconds=2)

    def _frames(self, boxes, *, count: int, start_at: datetime):
        frames = []
        for offset in range(count):
            self.camera_sequence += 1
            sequence = self.camera_sequence
            at = start_at + timedelta(milliseconds=offset * 100)
            frame_id = f"camera-boot-1:{sequence}"
            detections = tuple(
                Detection(
                    canonical_food_id=food_id,
                    bbox_xyxy=bbox,
                    score=0.95,
                    frame_id=frame_id,
                    captured_at=at,
                )
                for food_id, bbox in boxes
            )
            frames.append(
                self.contracts.DetectionFrame(
                    camera_id="camera-1",
                    boot_id="camera-boot-1",
                    sequence=sequence,
                    frame_id=frame_id,
                    captured_at=at,
                    width=200,
                    height=200,
                    quality_status="accepted",
                    source_mode="fixture",
                    detections=detections,
                )
            )
        return tuple(frames)

    def observation(
        self,
        event_id: str,
        after_mass_g: float,
        *,
        before_boxes=(),
        after_boxes=(),
        capture_values=None,
    ):
        start = self.clock
        self.weight_sequence += 1
        before = _weight("scale-1", self.weight_sequence, self.mass_g, start)
        before_frames = self._frames(
            before_boxes, count=2, start_at=start + timedelta(milliseconds=100)
        )
        values = capture_values or (after_mass_g, after_mass_g)
        capture_weights = []
        for offset, value in enumerate(values, start=1):
            self.weight_sequence += 1
            capture_weights.append(
                _weight(
                    "scale-1",
                    self.weight_sequence,
                    value,
                    start + timedelta(seconds=offset),
                )
            )
        after_frames = self._frames(
            after_boxes,
            count=2,
            start_at=start + timedelta(seconds=3),
        )
        self.weight_sequence += 1
        after = _weight(
            "scale-1",
            self.weight_sequence,
            after_mass_g,
            start + timedelta(seconds=5),
        )
        observation = self.contracts.MealObservation(
            event_id=event_id,
            idempotency_key=event_id,
            user_id="owner-1",
            device_id="scale-1",
            session_id="session-1",
            expected_revision=self.service.snapshot("owner-1", "session-1").revision,
            source_mode="fixture",
            before_weight=before,
            capture_weights=tuple(capture_weights),
            after_weight=after,
            before_frames=before_frames,
            after_frames=after_frames,
        )
        return observation

    def apply(self, event_id: str, after_mass_g: float, **kwargs):
        observation = self.observation(event_id, after_mass_g, **kwargs)
        snapshot = self.service.apply_observation(observation)
        self.mass_g = after_mass_g
        self.clock = observation.after_weight.host_received_at + timedelta(seconds=1)
        return observation, snapshot


def _register_illustrative_nutrition(service, contracts) -> None:
    service.import_nutrition_record(
        contracts.NutritionRecord(
            food_id="strawberry_raw",
            version="fixture-v1",
            source="fixture",
            source_record_id="fixture:strawberry",
            nutrients_per_100g={
                "energy_kcal": Decimal("32"),
                "protein_g": Decimal("0.67"),
                "carbohydrate_g": Decimal("7.68"),
                "fat_g": Decimal("0.30"),
                "fiber_g": None,
                "sugar_g": None,
                "sodium_mg": None,
            },
            verified=True,
        ),
        evidence_verified=True,
    )
    service.import_nutrition_record(
        contracts.NutritionRecord(
            food_id="chocolate",
            version="fixture-v1",
            source="fixture",
            source_record_id="fixture:chocolate",
            nutrients_per_100g={
                "energy_kcal": Decimal("535"),
                "protein_g": Decimal("7.65"),
                "carbohydrate_g": Decimal("59.4"),
                "fat_g": Decimal("29.7"),
                "fiber_g": None,
                "sugar_g": None,
                "sodium_mg": None,
            },
            verified=True,
        ),
        evidence_verified=True,
    )


def test_tare_requires_verified_empty_plate_acknowledgement_and_stable_zero(system):
    service = system.service
    service.start_session(
        "owner-1",
        "scale-1",
        "session-loaded-plate",
        source_mode="fixture",
        idempotency_key="start-loaded-plate",
        started_at=BASE,
        taxonomy_version="fixture-taxonomy-v1",
    )
    with pytest.raises(system.contracts.DomainValidationError):
        service.acknowledge_tare(
            "owner-1",
            "session-loaded-plate",
            event_id="tare-loaded",
            idempotency_key="tare-loaded",
            expected_revision=1,
            weight=_weight("scale-1", 1, 8, BASE + timedelta(seconds=1)),
            empty_plate_verified=True,
            tare_acknowledged=True,
        )
    assert service.snapshot("owner-1", "session-loaded-plate").revision == 1


def test_start_and_acknowledged_tare_establish_ready_session(system):
    snapshot = system.service.snapshot("owner-1", "session-1")
    assert snapshot.status == "ready"
    assert snapshot.tare_acknowledged is True
    assert snapshot.revision == 2
    assert snapshot.net_mass_g == Decimal("0.000")


def test_idempotency_key_cannot_be_reused_for_another_command_in_the_session(system):
    service = system.service
    service.start_session(
        "owner-1",
        "scale-1",
        "session-key-scope",
        source_mode="fixture",
        idempotency_key="shared-session-key",
        started_at=BASE,
        taxonomy_version="fixture-taxonomy-v1",
    )
    with pytest.raises(system.contracts.IdempotencyConflict):
        service.acknowledge_tare(
            "owner-1",
            "session-key-scope",
            event_id="tare-key-scope",
            idempotency_key="shared-session-key",
            expected_revision=1,
            weight=_weight("scale-1", 1, 0, BASE + timedelta(seconds=1)),
            empty_plate_verified=True,
            tare_acknowledged=True,
        )


def test_strawberry_then_chocolate_uses_measured_mass_and_preserves_nutrient_provenance(system):
    _register_illustrative_nutrition(system.service, system.contracts)
    rig = system.rig
    berry = [("strawberry_raw", (20, 20, 80, 80))]
    cocoa = [("chocolate", (110, 20, 170, 80))]
    _, first = rig.apply("event-strawberry", 100, before_boxes=(), after_boxes=berry)
    _, second = rig.apply(
        "event-chocolate",
        150,
        before_boxes=berry,
        after_boxes=berry + cocoa,
    )
    assert second.attributed_mass_g == {
        "strawberry_raw": Decimal("100.000"),
        "chocolate": Decimal("50.000"),
    }
    assert second.unresolved_mass_g == Decimal("0.000")
    assert second.revision == first.revision + 1

    meal = system.service.save_meal(
        "owner-1",
        "session-1",
        save_id="meal-1",
        idempotency_key="save-1",
        expected_revision=second.revision,
        saved_at=BASE + timedelta(hours=1),
        timezone_name="+00:00",
    )
    assert meal.nutrient_totals["energy_kcal"] == Decimal("299.500")
    assert meal.nutrient_totals["fiber_g"] is None
    assert meal.nutrition_complete is False
    assert meal.ingredients["strawberry_raw"].source_record_id == "fixture:strawberry"


def test_saved_meal_with_tolerated_unresolved_mass_is_marked_incomplete(system):
    service, contracts = system.service, system.contracts
    service.import_nutrition_record(
        contracts.NutritionRecord(
            food_id="strawberry_raw",
            version="complete-v1",
            source="fixture",
            source_record_id="fixture:complete-strawberry",
            nutrients_per_100g={key: Decimal("1") for key in contracts.NUTRIENT_KEYS},
            verified=True,
        ),
        evidence_verified=True,
    )
    rig = system.rig
    berry = [("strawberry_raw", (20, 20, 80, 80))]
    rig.apply("event-known-100g", 100, after_boxes=berry)
    _, pending = rig.apply(
        "event-small-ambiguous",
        100.2,
        before_boxes=berry,
        after_boxes=berry
        + [
            ("chocolate", (100, 20, 160, 80)),
            ("banana", (20, 100, 80, 160)),
        ],
    )
    assert pending.unresolved_mass_g == Decimal("0.200")
    meal = service.save_meal(
        "owner-1",
        "session-1",
        save_id="meal-small-unresolved",
        idempotency_key="save-small-unresolved",
        expected_revision=pending.revision,
        saved_at=BASE + timedelta(hours=2),
        timezone_name="UTC",
    )
    totals = service.daily_totals("owner-1", date(2026, 12, 6), "UTC")
    assert meal.nutrition_complete is False
    assert totals.nutrition_complete is False


def test_active_session_snapshot_includes_verified_nutrition_and_null_coverage(system):
    _register_illustrative_nutrition(system.service, system.contracts)
    _, snapshot = system.rig.apply(
        "event-live-nutrition",
        25,
        after_boxes=[("strawberry_raw", (20, 20, 80, 80))],
    )

    ingredient = snapshot.ingredients["strawberry_raw"]
    assert ingredient.mass_g == Decimal("25.000")
    assert ingredient.nutrition_version == "fixture-v1"
    assert ingredient.source_record_id == "fixture:strawberry"
    assert ingredient.nutrients_total["energy_kcal"] == Decimal("8.000")
    assert ingredient.nutrients_total["fiber_g"] is None
    assert snapshot.nutrient_totals["energy_kcal"] == Decimal("8.000")
    assert snapshot.nutrient_totals["fiber_g"] is None
    assert snapshot.nutrient_coverage_g["energy_kcal"] == Decimal("25.000")
    assert snapshot.nutrient_coverage_g["fiber_g"] == Decimal("0.000")
    assert snapshot.nutrition_complete is False


def test_reimporting_an_older_nutrition_version_does_not_revert_the_current_record(system):
    _register_illustrative_nutrition(system.service, system.contracts)
    system.service.import_nutrition_record(
        system.contracts.NutritionRecord(
            food_id="strawberry_raw",
            version="fixture-v2",
            source="fixture",
            source_record_id="fixture:strawberry-v2",
            nutrients_per_100g={"energy_kcal": Decimal("40")},
            verified=True,
        ),
        evidence_verified=True,
    )
    system.service.import_nutrition_record(
        system.contracts.NutritionRecord(
            food_id="strawberry_raw",
            version="fixture-v1",
            source="fixture",
            source_record_id="fixture:strawberry",
            nutrients_per_100g={
                "energy_kcal": Decimal("32"),
                "protein_g": Decimal("0.67"),
                "carbohydrate_g": Decimal("7.68"),
                "fat_g": Decimal("0.30"),
                "fiber_g": None,
                "sugar_g": None,
                "sodium_mg": None,
            },
            verified=True,
        ),
        evidence_verified=True,
    )
    system.rig.apply(
        "event-nutrition-version", 25, after_boxes=[("strawberry_raw", (20, 20, 80, 80))]
    )
    current = system.service.snapshot("owner-1", "session-1")
    saved = system.service.save_meal(
        "owner-1",
        "session-1",
        save_id="meal-versioned",
        idempotency_key="save-versioned",
        expected_revision=current.revision,
        saved_at=BASE + timedelta(hours=7),
        timezone_name="+00:00",
    )
    ingredient = saved.ingredients["strawberry_raw"]
    assert ingredient.nutrition_version == "fixture-v2"
    assert saved.nutrient_totals["energy_kcal"] == Decimal("10.000")


def test_repeat_of_only_class_is_attributed_even_when_box_count_does_not_change(system):
    rig = system.rig
    berries = [("strawberry_raw", (20, 20, 80, 80))]
    rig.apply("event-strawberry-1", 100, before_boxes=(), after_boxes=berries)
    _, snapshot = rig.apply(
        "event-strawberry-2", 120, before_boxes=berries, after_boxes=berries
    )
    assert snapshot.attributed_mass_g["strawberry_raw"] == Decimal("120.000")
    assert snapshot.unresolved_mass_g == Decimal("0.000")


def test_same_class_new_spatial_track_aggregates_and_multi_class_addition_stays_unresolved(system):
    rig = system.rig
    berry = [("strawberry_raw", (20, 20, 80, 80))]
    rig.apply("event-strawberry-1", 40, before_boxes=(), after_boxes=berry)
    two_berries = berry + [("strawberry_raw", (100, 20, 160, 80))]
    _, repeated = rig.apply(
        "event-strawberry-2", 70, before_boxes=berry, after_boxes=two_berries
    )
    assert repeated.attributed_mass_g["strawberry_raw"] == Decimal("70.000")

    _, ambiguous = rig.apply(
        "event-simultaneous",
        110,
        before_boxes=two_berries,
        after_boxes=two_berries
        + [("chocolate", (20, 100, 80, 160)), ("banana", (110, 100, 170, 160))],
    )
    assert ambiguous.status == "review_required"
    assert ambiguous.unresolved_mass_g == Decimal("40.000")
    assert sum(ambiguous.attributed_mass_g.values()) + ambiguous.unresolved_mass_g == ambiguous.net_mass_g


def test_unrecognized_food_keeps_signed_mass_unresolved_until_explicit_resolution(system):
    rig = system.rig
    _, pending = rig.apply(
        "event-unknown",
        25,
        before_boxes=(),
        after_boxes=[("unregistered_food", (20, 20, 80, 80))],
    )
    assert pending.status == "review_required"
    assert pending.unresolved_mass_g == Decimal("25.000")
    with pytest.raises(system.contracts.DomainValidationError):
        system.service.resolve_event(
            "owner-1",
            "session-1",
            "event-unknown",
            "unregistered_food",
            resolution_id="resolution-unknown",
            idempotency_key="resolution-unknown",
            expected_revision=pending.revision,
            resolved_at=rig.clock,
        )
    resolved = system.service.resolve_event(
        "owner-1",
        "session-1",
        "event-unknown",
        "strawberry_raw",
        resolution_id="resolution-1",
        idempotency_key="resolution-1",
        expected_revision=pending.revision,
        resolved_at=rig.clock,
    )
    assert resolved.unresolved_mass_g == Decimal("0.000")
    assert resolved.attributed_mass_g["strawberry_raw"] == Decimal("25.000")


def test_partial_event_resolution_preserves_residual_and_conserves_mass(system):
    rig = system.rig
    _, pending = rig.apply(
        "event-partial-review",
        20,
        before_boxes=(),
        after_boxes=[("unregistered_food", (20, 20, 80, 80))],
    )

    partial = rig.service.resolve_event(
        "owner-1",
        "session-1",
        "event-partial-review",
        "strawberry_raw",
        resolution_id="resolution-partial-1",
        idempotency_key="resolution-partial-key-1",
        expected_revision=pending.revision,
        resolved_at=rig.clock,
        assigned_mass_g=8,
    )
    assert partial.status == "review_required"
    assert partial.net_mass_g == Decimal("20.000")
    assert partial.unresolved_mass_g == Decimal("12.000")
    assert partial.attributed_mass_g == {"strawberry_raw": Decimal("8.000")}
    assert sum(partial.attributed_mass_g.values()) + partial.unresolved_mass_g == partial.net_mass_g
    history = rig.service.event_history("owner-1", "session-1")
    original = next(event for event in history if event.event_id == "event-partial-review")
    allocation = next(event for event in history if event.event_id == "resolution-partial-1")
    assert original.status == "unresolved"
    assert original.delta_mass_g == Decimal("12.000")
    assert allocation.food_id == "strawberry_raw"
    assert allocation.delta_mass_g == Decimal("8.000")
    assert allocation.resolves_event_id == "event-partial-review"

    completed = rig.service.resolve_event(
        "owner-1",
        "session-1",
        "event-partial-review",
        "banana",
        resolution_id="resolution-partial-2",
        idempotency_key="resolution-partial-key-2",
        expected_revision=partial.revision,
        resolved_at=rig.clock,
        assigned_mass_g=12,
    )
    assert completed.status == "ready"
    assert completed.unresolved_mass_g == Decimal("0.000")
    assert completed.attributed_mass_g == {
        "banana": Decimal("12.000"),
        "strawberry_raw": Decimal("8.000"),
    }
    assert sum(completed.attributed_mass_g.values()) == completed.net_mass_g


def test_partial_resolution_rejects_wrong_sign_and_excess_mass(system):
    rig = system.rig
    _, pending = rig.apply(
        "event-partial-invalid",
        20,
        before_boxes=(),
        after_boxes=[("unregistered_food", (20, 20, 80, 80))],
    )
    for assigned_mass_g in (-1, 21, 0):
        with pytest.raises(system.contracts.DomainValidationError):
            rig.service.resolve_event(
                "owner-1",
                "session-1",
                "event-partial-invalid",
                "strawberry_raw",
                resolution_id=f"resolution-invalid-{assigned_mass_g}",
                idempotency_key=f"resolution-invalid-key-{assigned_mass_g}",
                expected_revision=pending.revision,
                resolved_at=rig.clock,
                assigned_mass_g=assigned_mass_g,
            )


def test_partial_signed_removal_resolution_preserves_nonnegative_food_mass(system):
    rig = system.rig
    berry = [("strawberry_raw", (20, 20, 80, 80))]
    rig.apply("event-before-partial-removal", 30, after_boxes=berry)
    mixed = berry + [("chocolate", (110, 20, 170, 80))]
    rig.apply("event-add-chocolate-before-removal", 50, before_boxes=berry, after_boxes=mixed)
    _, pending = rig.apply(
        "event-partial-removal",
        40,
        before_boxes=mixed,
        after_boxes=mixed,
    )
    assert pending.unresolved_mass_g == Decimal("-10.000")

    partial = rig.service.resolve_event(
        "owner-1",
        "session-1",
        "event-partial-removal",
        "strawberry_raw",
        resolution_id="resolution-removal-4",
        idempotency_key="resolution-removal-key-4",
        expected_revision=pending.revision,
        resolved_at=rig.clock,
        assigned_mass_g=-4,
    )
    assert partial.status == "review_required"
    assert partial.net_mass_g == Decimal("40.000")
    assert partial.unresolved_mass_g == Decimal("-6.000")
    assert partial.attributed_mass_g["strawberry_raw"] == Decimal("26.000")
    assert partial.attributed_mass_g["chocolate"] == Decimal("20.000")
    assert sum(partial.attributed_mass_g.values()) + partial.unresolved_mass_g == partial.net_mass_g

    completed = rig.service.resolve_event(
        "owner-1",
        "session-1",
        "event-partial-removal",
        "chocolate",
        resolution_id="resolution-removal-6",
        idempotency_key="resolution-removal-key-6",
        expected_revision=partial.revision,
        resolved_at=rig.clock,
        assigned_mass_g=-6,
    )
    assert completed.status == "ready"
    assert completed.unresolved_mass_g == Decimal("0.000")
    assert completed.attributed_mass_g["strawberry_raw"] == Decimal("26.000")
    assert completed.attributed_mass_g["chocolate"] == Decimal("14.000")


def test_removal_is_signed_and_underflow_is_retained_as_unresolved(system):
    rig = system.rig
    berry = [("strawberry_raw", (20, 20, 80, 80))]
    rig.apply("event-strawberry", 30, before_boxes=(), after_boxes=berry)
    two_foods = berry + [("chocolate", (110, 20, 170, 80))]
    _, unresolved = rig.apply(
        "event-simultaneous",
        100,
        before_boxes=berry,
        after_boxes=two_foods + [("banana", (20, 100, 80, 160))],
    )
    assert unresolved.unresolved_mass_g == Decimal("70.000")
    rig.service.resolve_event(
        "owner-1",
        "session-1",
        "event-simultaneous",
        "banana",
        resolution_id="resolution-underflow-setup",
        idempotency_key="resolution-underflow-setup",
        expected_revision=unresolved.revision,
        resolved_at=rig.clock,
    )
    _, removal = rig.apply(
        "event-removal-underflow",
        50,
        before_boxes=two_foods + [("banana", (20, 100, 80, 160))],
        after_boxes=[("chocolate", (110, 20, 170, 80)), ("banana", (20, 100, 80, 160))],
    )
    assert removal.attributed_mass_g["strawberry_raw"] == Decimal("30.000")
    assert removal.unresolved_mass_g == Decimal("-50.000")
    assert removal.net_mass_g == Decimal("50.000")
    assert all(value >= 0 for value in removal.attributed_mass_g.values())


def test_unambiguous_removal_reduces_only_that_food(system):
    rig = system.rig
    berry = [("strawberry_raw", (20, 20, 80, 80))]
    cocoa = [("chocolate", (110, 20, 170, 80))]
    rig.apply("event-strawberry", 100, before_boxes=(), after_boxes=berry)
    rig.apply("event-chocolate", 150, before_boxes=berry, after_boxes=berry + cocoa)
    _, removed = rig.apply(
        "event-remove-chocolate", 130, before_boxes=berry + cocoa, after_boxes=berry
    )
    assert removed.attributed_mass_g["strawberry_raw"] == Decimal("100.000")
    assert removed.attributed_mass_g["chocolate"] == Decimal("30.000")
    assert removed.unresolved_mass_g == Decimal("0.000")


def test_zero_mass_movement_does_not_create_an_ingredient(system):
    rig = system.rig
    first = [("strawberry_raw", (20, 20, 80, 80))]
    moved = [("strawberry_raw", (30, 20, 90, 80))]
    _, added = rig.apply("event-strawberry", 60, before_boxes=(), after_boxes=first)
    _, moved_snapshot = rig.apply(
        "event-move", 60, before_boxes=first, after_boxes=moved
    )
    assert moved_snapshot.revision == added.revision
    assert moved_snapshot.attributed_mass_g == added.attributed_mass_g
    assert moved_snapshot.unresolved_mass_g == Decimal("0.000")


def test_mass_drift_during_capture_is_rejected_without_advancing_state(system):
    rig = system.rig
    observation = rig.observation(
        "event-unstable",
        100,
        before_boxes=(),
        after_boxes=[("strawberry_raw", (20, 20, 80, 80))],
        capture_values=(100, 104),
    )
    before = system.service.snapshot("owner-1", "session-1")
    with pytest.raises(system.contracts.DomainValidationError):
        system.service.apply_observation(observation)
    after = system.service.snapshot("owner-1", "session-1")
    assert after.revision == before.revision
    assert after.net_mass_g == before.net_mass_g


def test_duplicate_event_is_idempotent_and_conflicting_replay_is_rejected(system):
    rig = system.rig
    observation = rig.observation(
        "event-idempotent",
        12,
        after_boxes=[("strawberry_raw", (20, 20, 80, 80))],
    )
    first = system.service.apply_observation(observation)
    replay = system.service.apply_observation(observation)
    assert replay.revision == first.revision
    assert replay.net_mass_g == Decimal("12.000")
    with pytest.raises(system.contracts.IdempotencyConflict):
        system.service.apply_observation(
            replace(observation, after_weight=_weight("scale-1", observation.after_weight.sequence, 15, observation.after_weight.host_received_at))
        )


def test_stale_or_reused_frames_are_rejected(system):
    rig = system.rig
    observation, _ = rig.apply(
        "event-first", 10, after_boxes=[("strawberry_raw", (20, 20, 80, 80))]
    )
    stale = replace(
        rig.observation("event-stale", 20, before_boxes=[("strawberry_raw", (20, 20, 80, 80))], after_boxes=[("strawberry_raw", (20, 20, 80, 80))]),
        before_frames=observation.after_frames,
    )
    with pytest.raises(system.contracts.DomainValidationError):
        system.service.apply_observation(stale)


def test_failed_transaction_does_not_leave_partial_event_or_mass(system):
    rig = system.rig
    observation = rig.observation(
        "event-rollback", 15, after_boxes=[("strawberry_raw", (20, 20, 80, 80))]
    )
    connection = system.service._store._connection
    connection.execute(
        "CREATE TRIGGER fail_fixture_frame BEFORE INSERT ON event_frames "
        "BEGIN SELECT RAISE(ABORT, 'fixture rollback probe'); END"
    )
    before = system.service.snapshot("owner-1", "session-1")
    with pytest.raises(sqlite3.DatabaseError):
        system.service.apply_observation(observation)
    after = system.service.snapshot("owner-1", "session-1")
    assert after.revision == before.revision
    assert after.net_mass_g == Decimal("0.000")
    assert all(event.event_id != "event-rollback" for event in system.service.event_history("owner-1", "session-1"))


def test_restart_recovers_snapshot_and_saved_only_daily_totals(system):
    _register_illustrative_nutrition(system.service, system.contracts)
    berries = [("strawberry_raw", (20, 20, 80, 80))]
    _, current = system.rig.apply("event-unsaved", 100, after_boxes=berries)
    unsaved = system.service.daily_totals("owner-1", date(2026, 12, 6), "+00:00")
    assert unsaved.meal_count == 0

    system.service.close()
    service_type = importlib.import_module("backend.meals.service").MealService
    restarted = service_type(system.db_path, source_mode="fixture")
    try:
        recovered = restarted.snapshot("owner-1", "session-1")
        assert recovered.revision == current.revision
        assert recovered.net_mass_g == Decimal("100.000")
        meal = restarted.save_meal(
            "owner-1",
            "session-1",
            save_id="meal-recovered",
            idempotency_key="save-recovered",
            expected_revision=recovered.revision,
            saved_at=BASE + timedelta(hours=2),
            timezone_name="+00:00",
        )
        assert meal.net_mass_g == Decimal("100.000")
        totals = restarted.daily_totals("owner-1", date(2026, 12, 6), "+00:00")
        assert totals.meal_count == 1
        assert totals.nutrient_totals["energy_kcal"] == Decimal("32.000")
    finally:
        restarted.close()


def test_concurrent_duplicate_save_produces_one_saved_meal(system):
    _register_illustrative_nutrition(system.service, system.contracts)
    _, snapshot = system.rig.apply(
        "event-for-save", 25, after_boxes=[("strawberry_raw", (20, 20, 80, 80))]
    )
    arguments = dict(
        user_id="owner-1",
        session_id="session-1",
        save_id="meal-concurrent",
        idempotency_key="save-concurrent",
        expected_revision=snapshot.revision,
        saved_at=BASE + timedelta(hours=3),
        timezone_name="+00:00",
    )
    service_type = importlib.import_module("backend.meals.service").MealService
    second_service = service_type(system.db_path, source_mode="fixture")
    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            meals = list(pool.map(lambda svc: svc.save_meal(**arguments), (system.service, second_service)))
        assert meals[0].meal_id == meals[1].meal_id == "meal-concurrent"
        assert system.service.daily_totals("owner-1", date(2026, 12, 6), "+00:00").meal_count == 1
    finally:
        second_service.close()


def test_failed_save_rolls_back_and_same_request_can_be_retried(system):
    _register_illustrative_nutrition(system.service, system.contracts)
    _, snapshot = system.rig.apply(
        "event-save-retry", 25, after_boxes=[("strawberry_raw", (20, 20, 80, 80))]
    )
    arguments = dict(
        user_id="owner-1",
        session_id="session-1",
        save_id="meal-save-retry",
        idempotency_key="save-retry",
        expected_revision=snapshot.revision,
        saved_at=BASE + timedelta(hours=3, minutes=30),
        timezone_name="+00:00",
    )
    connection = system.service._store._connection
    connection.execute(
        "CREATE TRIGGER fail_fixture_save BEFORE INSERT ON meal_ingredients "
        "BEGIN SELECT RAISE(ABORT, 'fixture save rollback probe'); END"
    )
    with pytest.raises(sqlite3.DatabaseError):
        system.service.save_meal(**arguments)
    assert system.service.snapshot("owner-1", "session-1").status == "ready"
    connection.execute("DROP TRIGGER fail_fixture_save")
    saved = system.service.save_meal(**arguments)
    assert saved.meal_id == "meal-save-retry"
    assert saved.net_mass_g == Decimal("25.000")
    assert system.service.daily_totals("owner-1", date(2026, 12, 6), "+00:00").meal_count == 1


def test_local_day_totals_respect_timezone_offset_and_owner_scope(system):
    _register_illustrative_nutrition(system.service, system.contracts)
    _, snapshot = system.rig.apply(
        "event-boundary", 50, after_boxes=[("strawberry_raw", (20, 20, 80, 80))]
    )
    system.service.save_meal(
        "owner-1",
        "session-1",
        save_id="meal-boundary",
        idempotency_key="save-boundary",
        expected_revision=snapshot.revision,
        saved_at=datetime(2026, 12, 6, 22, 30, tzinfo=UTC),
        timezone_name="+02:00",
    )
    assert system.service.daily_totals("owner-1", date(2026, 12, 7), "+02:00").meal_count == 1
    assert system.service.daily_totals("owner-1", date(2026, 12, 6), "+02:00").meal_count == 0
    with pytest.raises(system.contracts.OwnershipError):
        system.service.snapshot("other-user", "session-1")


def test_observation_from_another_device_is_rejected(system):
    system.service.register_device("owner-1", "scale-2")
    observation = system.rig.observation(
        "event-wrong-device", 10, after_boxes=[("strawberry_raw", (20, 20, 80, 80))]
    )
    observation = replace(observation, device_id="scale-2")
    with pytest.raises(system.contracts.OwnershipError):
        system.service.apply_observation(observation)


def test_plate_removal_invalidates_the_old_session_baseline(system):
    service = system.service
    invalidate = getattr(service, "invalidate_session", None)
    assert callable(invalidate), "plate removal must explicitly invalidate the session baseline"
    closed = invalidate(
        "owner-1",
        "session-1",
        event_id="plate-removed",
        idempotency_key="plate-removed",
        expected_revision=2,
        reason="plate_removed",
        occurred_at=BASE + timedelta(minutes=1),
    )
    assert closed.status == "closed"
    assert closed.tare_acknowledged is False
    stale = system.rig.observation(
        "event-after-plate-removal",
        10,
        after_boxes=[("strawberry_raw", (20, 20, 80, 80))],
    )
    with pytest.raises(system.contracts.MealServiceError):
        service.apply_observation(stale)


def test_edit_recomputes_saved_nutrients_and_delete_removes_meal_from_totals(system):
    _register_illustrative_nutrition(system.service, system.contracts)
    rig = system.rig
    berry = [("strawberry_raw", (20, 20, 80, 80))]
    cocoa = [("chocolate", (110, 20, 170, 80))]
    rig.apply("event-edit-berry", 100, after_boxes=berry)
    _, current = rig.apply("event-edit-cocoa", 150, before_boxes=berry, after_boxes=berry + cocoa)
    meal = system.service.save_meal(
        "owner-1",
        "session-1",
        save_id="meal-edit",
        idempotency_key="save-edit",
        expected_revision=current.revision,
        saved_at=BASE + timedelta(hours=4),
        timezone_name="+00:00",
    )
    edited = system.service.edit_meal(
        "owner-1",
        meal.meal_id,
        {"strawberry_raw": Decimal("90"), "chocolate": Decimal("60")},
        correction_id="correction-1",
        idempotency_key="edit-1",
        expected_revision=meal.revision,
        edited_at=BASE + timedelta(hours=5),
    )
    assert edited.nutrient_totals["energy_kcal"] == Decimal("349.800")
    assert edited.revision == meal.revision + 1
    system.service.delete_meal(
        "owner-1",
        meal.meal_id,
        deletion_id="delete-1",
        idempotency_key="delete-1",
        expected_revision=edited.revision,
        deleted_at=BASE + timedelta(hours=6),
    )
    assert system.service.daily_totals("owner-1", date(2026, 12, 6), "+00:00").meal_count == 0


def test_fixture_database_cannot_be_opened_as_production_and_production_needs_reviewed_taxonomy(system, tmp_path):
    service_type = importlib.import_module("backend.meals.service").MealService
    with pytest.raises(system.contracts.DatabaseModeError):
        service_type(system.db_path, source_mode="production")

    production = service_type(tmp_path / "production.sqlite3", source_mode="production")
    try:
        production.register_user("owner-prod")
        production.register_device("owner-prod", "scale-prod")
        with pytest.raises(system.contracts.DomainValidationError):
            production.start_session(
                "owner-prod",
                "scale-prod",
                "prod-session",
                source_mode="production",
                idempotency_key="prod-start",
                started_at=BASE,
                taxonomy_version=None,
            )
    finally:
        production.close()

def test_unverified_nutrition_provenance_is_rejected_in_production(system, tmp_path):
    service_type = importlib.import_module("backend.meals.service").MealService
    production = service_type(tmp_path / "nutrition-production.sqlite3", source_mode="production")
    try:
        with pytest.raises(system.contracts.DomainValidationError):
            production.import_nutrition_record(
                system.contracts.NutritionRecord(
                    food_id="strawberry_raw",
                    version="unknown",
                    source="unknown",
                    source_record_id=None,
                    nutrients_per_100g={"energy_kcal": Decimal("32")},
                    verified=False,
                ),
                evidence_verified=False,
            )
    finally:
        production.close()
