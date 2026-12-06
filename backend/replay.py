"""Deterministic recorded-event replay for the fixture-only meal service."""

from __future__ import annotations

import argparse
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import json
from tempfile import TemporaryDirectory

from backend.meals.contracts import DetectionFrame, MealObservation, NutritionRecord
from backend.meals.service import MealService
from computer_vision.acquisition.contracts import WeightObservation
from computer_vision.detection.contracts import Detection


_UTC = timezone.utc
_BASE = datetime(2026, 12, 6, 10, 0, tzinfo=_UTC)


def _weight(sequence: int, grams: float, captured_at: datetime) -> WeightObservation:
    return WeightObservation(
        schema_version=1,
        device_id="fixture-scale",
        boot_id="fixture-scale-boot",
        sequence=sequence,
        device_monotonic_ms=sequence * 500,
        host_received_at=captured_at,
        raw_counts=int(grams * 100),
        filtered_counts=grams * 100,
        calibrated_grams=grams,
        stability_state="stable",
        calibration_status="valid",
        calibration_version="fixture-cal-v1",
        tare_status="tared",
        status="ok",
        error=None,
    )


def _frames(start_sequence: int, foods, captured_at: datetime) -> tuple[DetectionFrame, ...]:
    result = []
    for offset in range(2):
        sequence = start_sequence + offset
        at = captured_at + timedelta(milliseconds=offset * 100)
        frame_id = f"fixture-camera-boot:{sequence}"
        detections = tuple(
            Detection(
                canonical_food_id=food_id,
                bbox_xyxy=box,
                score=0.95,
                frame_id=frame_id,
                captured_at=at,
            )
            for food_id, box in foods
        )
        result.append(
            DetectionFrame(
                camera_id="fixture-camera",
                boot_id="fixture-camera-boot",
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
    return tuple(result)


def _observation(
    event_id: str,
    *,
    expected_revision: int,
    before_mass_g: float,
    after_mass_g: float,
    weight_sequence: int,
    camera_sequence: int,
    started_at: datetime,
    before_foods,
    after_foods,
) -> MealObservation:
    before_weight = _weight(weight_sequence, before_mass_g, started_at)
    before_frames = _frames(camera_sequence, before_foods, started_at + timedelta(milliseconds=100))
    capture_weights = (
        _weight(weight_sequence + 1, after_mass_g, started_at + timedelta(seconds=1)),
        _weight(weight_sequence + 2, after_mass_g, started_at + timedelta(seconds=2)),
    )
    after_frames = _frames(
        camera_sequence + 2,
        after_foods,
        started_at + timedelta(seconds=3),
    )
    after_weight = _weight(weight_sequence + 3, after_mass_g, started_at + timedelta(seconds=5))
    return MealObservation(
        event_id=event_id,
        idempotency_key=event_id,
        user_id="fixture-user",
        device_id="fixture-scale",
        session_id="fixture-session",
        expected_revision=expected_revision,
        source_mode="fixture",
        before_weight=before_weight,
        capture_weights=capture_weights,
        after_weight=after_weight,
        before_frames=before_frames,
        after_frames=after_frames,
    )


def _register_nutrition(service: MealService) -> None:
    service.import_nutrition_record(
        NutritionRecord(
            food_id="strawberry_raw",
            version="fixture-v1",
            source="fixture",
            source_record_id="fixture:strawberry",
            nutrients_per_100g={
                "energy_kcal": Decimal("32"),
                "protein_g": Decimal("0.67"),
                "carbohydrate_g": Decimal("7.68"),
                "fat_g": Decimal("0.30"),
            },
            verified=True,
        ),
        evidence_verified=True,
    )
    service.import_nutrition_record(
        NutritionRecord(
            food_id="chocolate",
            version="fixture-v1",
            source="fixture",
            source_record_id="fixture:chocolate",
            nutrients_per_100g={
                "energy_kcal": Decimal("535"),
                "protein_g": Decimal("7.65"),
                "carbohydrate_g": Decimal("59.4"),
                "fat_g": Decimal("29.7"),
            },
            verified=True,
        ),
        evidence_verified=True,
    )


def _decimal(value: Decimal | None):
    return None if value is None else format(value, "f")


def run_scenario(scenario: str) -> dict[str, object]:
    with TemporaryDirectory(prefix="smartnutri-replay-") as temporary:
        service = MealService(
            f"{temporary}/replay.sqlite3",
            source_mode="fixture",
        )
        try:
            service.register_user("fixture-user")
            service.register_device("fixture-user", "fixture-scale")
            service.register_taxonomy(
                "fixture-taxonomy-v1",
                ("strawberry_raw", "chocolate"),
                source_mode="fixture",
            )
            service.start_session(
                "fixture-user",
                "fixture-scale",
                "fixture-session",
                source_mode="fixture",
                idempotency_key="start-fixture-session",
                started_at=_BASE,
                taxonomy_version="fixture-taxonomy-v1",
            )
            service.acknowledge_tare(
                "fixture-user",
                "fixture-session",
                event_id="fixture-tare",
                idempotency_key="fixture-tare",
                expected_revision=1,
                weight=_weight(1, 0, _BASE + timedelta(seconds=1)),
                empty_plate_verified=True,
                tare_acknowledged=True,
            )
            if scenario == "mixed-additions":
                _register_nutrition(service)
                first = _observation(
                    "fixture-strawberry-100g",
                    expected_revision=2,
                    before_mass_g=0,
                    after_mass_g=100,
                    weight_sequence=2,
                    camera_sequence=1,
                    started_at=_BASE + timedelta(seconds=2),
                    before_foods=(),
                    after_foods=(("strawberry_raw", (20, 20, 80, 80)),),
                )
                service.apply_observation(first)
                second = _observation(
                    "fixture-chocolate-50g",
                    expected_revision=3,
                    before_mass_g=100,
                    after_mass_g=150,
                    weight_sequence=6,
                    camera_sequence=5,
                    started_at=_BASE + timedelta(seconds=8),
                    before_foods=(("strawberry_raw", (20, 20, 80, 80)),),
                    after_foods=(
                        ("strawberry_raw", (20, 20, 80, 80)),
                        ("chocolate", (110, 20, 170, 80)),
                    ),
                )
                snapshot = service.apply_observation(second)
                meal = service.save_meal(
                    "fixture-user",
                    "fixture-session",
                    save_id="fixture-meal",
                    idempotency_key="fixture-save",
                    expected_revision=snapshot.revision,
                    saved_at=_BASE + timedelta(minutes=1),
                    timezone_name="UTC",
                )
                totals = service.daily_totals("fixture-user", date(2026, 12, 6), "UTC")
                saved = {
                    "meal_id": meal.meal_id,
                    "net_mass_g": _decimal(meal.net_mass_g),
                    "energy_kcal": _decimal(meal.nutrient_totals["energy_kcal"]),
                    "nutrition_complete": meal.nutrition_complete,
                }
                daily = {
                    "meal_count": totals.meal_count,
                    "net_mass_g": _decimal(totals.net_mass_g),
                    "energy_kcal": _decimal(totals.nutrient_totals["energy_kcal"]),
                    "nutrition_complete": totals.nutrition_complete,
                }
            else:
                observation = _observation(
                    "fixture-ambiguous-50g",
                    expected_revision=2,
                    before_mass_g=0,
                    after_mass_g=50,
                    weight_sequence=2,
                    camera_sequence=1,
                    started_at=_BASE + timedelta(seconds=2),
                    before_foods=(),
                    after_foods=(
                        ("strawberry_raw", (20, 20, 80, 80)),
                        ("chocolate", (110, 20, 170, 80)),
                    ),
                )
                snapshot = service.apply_observation(observation)
                saved = None
                daily = None
            return {
                "scenario": scenario,
                "mode": "fixture",
                "session": {
                    "session_id": snapshot.session_id,
                    "revision": snapshot.revision,
                    "status": snapshot.status,
                    "net_mass_g": _decimal(snapshot.net_mass_g),
                    "attributed_mass_g": {
                        key: _decimal(value) for key, value in snapshot.attributed_mass_g.items()
                    },
                    "unresolved_mass_g": _decimal(snapshot.unresolved_mass_g),
                },
                "events": [
                    {
                        "event_id": item.event_id,
                        "kind": item.kind,
                        "status": item.status,
                        "food_id": item.food_id,
                        "delta_mass_g": _decimal(item.delta_mass_g),
                        "revision": item.revision,
                        "resolves_event_id": item.resolves_event_id,
                    }
                    for item in service.event_history("fixture-user", "fixture-session")
                ],
                "saved_meal": saved,
                "daily_totals": daily,
                "evidence_level": "fixture-only; no dataset, detector, or hardware was used",
            }
        finally:
            service.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--scenario",
        required=True,
        choices=("mixed-additions", "ambiguous"),
        help="fixture-only deterministic event sequence",
    )
    args = parser.parse_args(argv)
    print(json.dumps(run_scenario(args.scenario), indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
