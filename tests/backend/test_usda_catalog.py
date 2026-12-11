from __future__ import annotations

from dataclasses import replace
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from backend.api.app import create_app
from backend.meals.contracts import DomainValidationError, IdempotencyConflict, NutritionRecord
from backend.meals.service import MealService
from backend.nutrition.records import nutrient_totals
from backend.nutrition.usda_catalog import (
    install_usda_catalog,
    load_usda_catalog,
    usda_nutrition_records,
)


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


def test_nutrition_arithmetic_uses_per_100_grams_without_rounding_the_source():
    totals = nutrient_totals(
        {"energy_kcal": Decimal("52")},
        mass_mg=150_000,
    )
    assert totals["energy_kcal"] == Decimal("78.000")
    assert totals["protein_g"] is None
