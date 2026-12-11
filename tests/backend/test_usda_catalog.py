from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from backend.api.app import create_app
from backend.api.fixture_runner import create_fixture_app
from backend.meals.contracts import DomainValidationError, IdempotencyConflict, NutritionRecord
from backend.meals.service import MealService
from backend.nutrition.records import nutrient_totals
from backend.nutrition.usda_catalog import (
    USDA_CATALOG_VERSION,
    install_usda_catalog,
    load_usda_catalog,
    usda_nutrition_records,
)


UTC = timezone.utc


def _fixture_weight(sequence: int, mass_g: float, at: datetime) -> dict[str, object]:
    return {
        "schema_version": 1,
        "device_id": "fixture-scale",
        "boot_id": "fixture-scale-boot",
        "sequence": sequence,
        "device_monotonic_ms": sequence * 500,
        "host_received_at": at.isoformat().replace("+00:00", "Z"),
        "raw_counts": round(mass_g * 100),
        "filtered_counts": mass_g * 100,
        "calibrated_grams": mass_g,
        "stability_state": "stable",
        "calibration_status": "valid",
        "calibration_version": "fixture-cal-v1",
        "tare_status": "tared",
        "status": "ok",
        "error": None,
    }


def _fixture_frame(
    sequence: int,
    at: datetime,
    food_id: str | None = None,
) -> dict[str, object]:
    boot_id = "fixture-camera-boot"
    frame_id = f"{boot_id}:{sequence}"
    detections = []
    if food_id is not None:
        detections.append(
            {
                "canonical_food_id": food_id,
                "bbox_xyxy": [20, 20, 80, 80],
                "score": 0.99,
                "frame_id": frame_id,
                "captured_at": at.isoformat().replace("+00:00", "Z"),
            }
        )
    return {
        "camera_id": "fixture-camera",
        "boot_id": boot_id,
        "sequence": sequence,
        "frame_id": frame_id,
        "captured_at": at.isoformat().replace("+00:00", "Z"),
        "width": 200,
        "height": 200,
        "quality_status": "accepted",
        "detections": detections,
    }


def _fixture_observation(
    *,
    event_id: str,
    revision: int,
    first_weight_sequence: int,
    first_frame_sequence: int,
    before_mass_g: float,
    after_mass_g: float,
    food_id: str,
    base: datetime,
) -> dict[str, object]:
    return {
        "event_id": event_id,
        "idempotency_key": f"key-{event_id}",
        "device_id": "fixture-scale",
        "expected_revision": revision,
        "before_weight": _fixture_weight(first_weight_sequence, before_mass_g, base),
        "capture_weights": [
            _fixture_weight(
                first_weight_sequence + 1,
                after_mass_g,
                base + timedelta(milliseconds=200),
            ),
            _fixture_weight(
                first_weight_sequence + 2,
                after_mass_g,
                base + timedelta(milliseconds=400),
            ),
        ],
        "after_weight": _fixture_weight(
            first_weight_sequence + 3,
            after_mass_g,
            base + timedelta(milliseconds=600),
        ),
        "before_frames": [
            _fixture_frame(first_frame_sequence, base + timedelta(milliseconds=50)),
            _fixture_frame(first_frame_sequence + 1, base + timedelta(milliseconds=100)),
        ],
        "after_frames": [
            _fixture_frame(
                first_frame_sequence + 2,
                base + timedelta(milliseconds=450),
                food_id,
            ),
            _fixture_frame(
                first_frame_sequence + 3,
                base + timedelta(milliseconds=500),
                food_id,
            ),
        ],
    }


def test_usda_catalog_loads_exact_provenance_and_keeps_ambiguous_foods_unmapped():
    package = load_usda_catalog()
    records = {record.food_id: record for record in usda_nutrition_records()}

    assert package["source"]["release"] == "SR Legacy CSV, April 2018"
    assert package["source"]["archive_sha256"] == (
        "b80817294b8850530aaedf2e515c02593b1824f763a0ff356e5c2081643e6fd0"
    )
    assert len(records) == 12
    assert records["apple_raw"].source_record_id == "FDC:171688"
    assert records["apple_raw"].nutrients_per_100g["energy_kcal"] == Decimal("52")
    assert records["egg_boiled"].nutrients_per_100g["fiber_g"] == Decimal("0")
    assert records["orange_raw"].nutrients_per_100g["sodium_mg"] == Decimal("0")
    assert {entry["canonical_food_id"] for entry in package["unmapped_foods"]} == {
        "apple",
        "chicken_cooked",
        "potato_fried",
        "nuts_mixed",
        "chocolate_dark",
        "biscuit_plain",
        "chips_potato",
    }


def test_usda_catalog_import_is_idempotent_and_exposes_versioned_source_details(tmp_path):
    service = MealService(tmp_path / "nutrition-fixture.sqlite3", source_mode="fixture")
    try:
        assert install_usda_catalog(
            service,
            taxonomy_version="fixture-usda-catalog-v1",
            source_mode="fixture",
        ) == 12
        assert install_usda_catalog(
            service,
            taxonomy_version="fixture-usda-catalog-v1",
            source_mode="fixture",
        ) == 12

        apple = service.catalog(query="apple_raw")[0]
        assert apple["source"] == "USDA FoodData Central"
        assert apple["source_record_id"] == "FDC:171688"
        assert apple["source_description"].startswith("Apples, raw, with skin")
        assert apple["preparation"] == "Raw apple with skin"
        assert apple["edible_portion_assumption"] == "Weigh edible flesh with skin; exclude core and stem."
        assert apple["mapping_status"] == "provisional"
        assert apple["nutrients_per_100g"]["energy_kcal"] == Decimal("52")
        assert service.catalog(query="chicken_cooked") == ()

        original = next(record for record in usda_nutrition_records() if record.food_id == "apple_raw")
        changed = replace(
            original,
            nutrients_per_100g={**original.nutrients_per_100g, "energy_kcal": Decimal("53")},
        )
        with pytest.raises(IdempotencyConflict):
            service.import_nutrition_record(changed, evidence_verified=True)
    finally:
        service._store.connection.close()


def test_provisional_usda_mapping_cannot_initialize_production_taxonomy(tmp_path):
    service = MealService(tmp_path / "nutrition-production.sqlite3", source_mode="production")
    try:
        with pytest.raises(DomainValidationError, match="provisional"):
            install_usda_catalog(
                service,
                taxonomy_version="production-usda-catalog-v1",
                source_mode="production",
            )
        assert service.catalog() == ()
    finally:
        service._store.connection.close()


def test_fixture_api_returns_sourced_usda_description_and_preparation(tmp_path):
    app = create_app(
        tmp_path / "usda-fixture-api.sqlite3",
        source_mode="fixture",
        allow_insecure_test_transport=True,
    )
    install_usda_catalog(
        app.state.meals,
        taxonomy_version="fixture-usda-catalog-v1",
        source_mode="fixture",
    )
    with TestClient(app) as client:
        registered = client.post(
            "/api/v1/auth/register",
            json={"email": "usda@example.com", "password": "nutrition test password 42"},
        )
        assert registered.status_code == 202
        login = client.post(
            "/api/v1/auth/login",
            json={"email": "usda@example.com", "password": "nutrition test password 42"},
        )
        assert login.status_code == 200
        result = client.get(
            "/api/v1/catalog?query=apple_raw",
            headers={"Authorization": f"Bearer {login.json()['access_token']}"},
        )

    assert result.status_code == 200
    item = result.json()[0]
    assert item["source_record_id"] == "FDC:171688"
    assert item["source_description"].startswith("Apples, raw, with skin")
    assert item["preparation"] == "Raw apple with skin"
    assert item["mapping_status"] == "provisional"
    assert item["nutrients_per_100g"]["energy_kcal"] == 52.0


def test_fixture_runner_starts_with_an_isolated_source_catalog(tmp_path):
    app = create_fixture_app(tmp_path / "smartnutri-fixture-runner.sqlite3")

    assert app.state.source_mode == "fixture"
    assert app.state.allow_insecure_test_transport is True
    assert {item["food_id"] for item in app.state.meals.catalog()} >= {
        "apple_raw",
        "strawberry_raw",
    }
    with TestClient(app) as client:
        health = client.get("/api/v1/health")

    assert health.status_code == 200
    assert health.json()["mode"] == "fixture"
    assert health.json()["detector"] == "not_configured"


def test_fixture_api_accumulates_repeated_and_distinct_usda_foods_then_saves(tmp_path):
    app = create_app(
        tmp_path / "usda-workflow-fixture.sqlite3",
        source_mode="fixture",
        allow_insecure_test_transport=True,
    )
    install_usda_catalog(
        app.state.meals,
        taxonomy_version=USDA_CATALOG_VERSION,
        source_mode="fixture",
    )
    base = datetime(2026, 12, 11, 10, 0, tzinfo=UTC)
    with TestClient(app) as client:
        assert client.post(
            "/api/v1/auth/register",
            json={"email": "workflow@example.com", "password": "nutrition test password 42"},
        ).status_code == 202
        signed_in = client.post(
            "/api/v1/auth/login",
            json={"email": "workflow@example.com", "password": "nutrition test password 42"},
        )
        headers = {"Authorization": f"Bearer {signed_in.json()['access_token']}"}
        assert client.post(
            "/api/v1/devices",
            headers=headers,
            json={"device_id": "fixture-scale"},
        ).status_code == 200
        started = client.post(
            "/api/v1/sessions",
            headers=headers,
            json={
                "device_id": "fixture-scale",
                "session_id": "usda-workflow-session",
                "taxonomy_version": USDA_CATALOG_VERSION,
                "idempotency_key": "usda-workflow-start",
                "started_at": base.isoformat().replace("+00:00", "Z"),
            },
        )
        assert started.status_code == 200, started.text
        tare = client.post(
            "/api/v1/sessions/usda-workflow-session/tare",
            headers=headers,
            json={
                "event_id": "usda-workflow-tare",
                "idempotency_key": "usda-workflow-tare",
                "expected_revision": 1,
                "weight": _fixture_weight(1, 0, base + timedelta(seconds=1)),
                "empty_plate_verified": True,
                "tare_acknowledged": True,
            },
        )
        assert tare.status_code == 200, tare.text

        scenarios = (
            ("usda-apple-100", 2, 1, 0, 100, "apple_raw", 2),
            ("usda-apple-50", 6, 5, 100, 150, "apple_raw", 3),
            ("usda-strawberry-80", 10, 9, 150, 230, "strawberry_raw", 4),
        )
        latest = tare
        for event_id, weight_seq, frame_seq, before_g, after_g, food_id, revision in scenarios:
            response = client.post(
                "/api/v1/sessions/usda-workflow-session/observations",
                headers=headers,
                json=_fixture_observation(
                    event_id=event_id,
                    revision=revision,
                    first_weight_sequence=weight_seq,
                    first_frame_sequence=frame_seq,
                    before_mass_g=before_g,
                    after_mass_g=after_g,
                    food_id=food_id,
                    base=base + timedelta(seconds=weight_seq),
                ),
            )
            assert response.status_code == 200, response.text
            latest = response

        snapshot = latest.json()
        assert snapshot["source_mode"] == "fixture"
        assert snapshot["net_mass_g"] == 230
        assert snapshot["attributed_mass_g"] == {"apple_raw": 150, "strawberry_raw": 80}
        assert snapshot["ingredients"]["apple_raw"]["source_record_id"] == "FDC:171688"
        assert snapshot["ingredients"]["apple_raw"]["nutrients_total"]["energy_kcal"] == 78
        assert snapshot["ingredients"]["strawberry_raw"]["nutrients_total"]["energy_kcal"] == 25.6
        assert snapshot["nutrient_totals"]["energy_kcal"] == 103.6
        assert snapshot["nutrition_complete"] is True

        save_body = {
            "save_id": "usda-workflow-save",
            "idempotency_key": "usda-workflow-save",
            "expected_revision": snapshot["revision"],
            "saved_at": (base + timedelta(seconds=12)).isoformat().replace("+00:00", "Z"),
            "timezone_name": "Africa/Cairo",
        }
        saved = client.post(
            "/api/v1/sessions/usda-workflow-session/save",
            headers=headers,
            json=save_body,
        )
        repeated_save = client.post(
            "/api/v1/sessions/usda-workflow-session/save",
            headers=headers,
            json=save_body,
        )
        daily = client.get(
            "/api/v1/diary/daily?local_day=2026-12-11&timezone=Africa%2FCairo",
            headers=headers,
        )

    assert saved.status_code == repeated_save.status_code == 200
    assert saved.json()["meal_id"] == repeated_save.json()["meal_id"]
    assert daily.status_code == 200
    assert daily.json()["meal_count"] == 1
    assert daily.json()["nutrient_totals"]["energy_kcal"] == 103.6


def test_nutrition_arithmetic_uses_per_100_grams_without_rounding_the_source():
    totals = nutrient_totals(
        {"energy_kcal": Decimal("52")},
        mass_mg=150_000,
    )
    assert totals["energy_kcal"] == Decimal("78.000")
    assert totals["protein_g"] is None
