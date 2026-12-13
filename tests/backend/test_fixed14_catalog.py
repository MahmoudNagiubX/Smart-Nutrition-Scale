from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
import json
from pathlib import Path

from fastapi.testclient import TestClient

from backend.api.app import create_app
from backend.meals.service import MealService
from backend.nutrition.fixed14_catalog import (
    fixed14_nutrition_records,
    install_fixed14_usda_catalog,
    load_fixed14_catalog,
)
from backend.nutrition.records import nutrient_totals


def test_fixed14_catalog_has_source_ids_and_visible_preparation_defaults() -> None:
    root = Path(__file__).resolve().parents[2]
    profile = json.loads((root / "computer_vision/detection/food_demo_model.json").read_text(encoding="utf-8"))
    catalog = load_fixed14_catalog()
    assert catalog["source"]["archive_sha256"] == "b80817294b8850530aaedf2e515c02593b1824f763a0ff356e5c2081643e6fd0"
    assert len(catalog["foods"]) == 14
    assert [row["model_class_id"] for row in catalog["foods"]] == profile["inference"]["selected_class_ids"]
    assert [row["food_id"] for row in catalog["foods"]] == [
        profile["classes"][class_id]["food_id"] for class_id in profile["inference"]["selected_class_ids"]
    ]
    assert all(row["fdc_id"] > 0 and row["preparation"] for row in catalog["foods"])
    fries = next(row for row in catalog["foods"] if row["model_class_id"] == 23)
    assert "French fries" in fries["preparation"]
    assert "potato chips" in fries["mapping_note"]


def test_known_mass_nutrition_matches_independent_per_100g_calculation() -> None:
    apple = next(record for record in fixed14_nutrition_records() if record.food_id == "myfoodrepo-v2.1:apple")
    actual = nutrient_totals(apple.nutrients_per_100g, 57_000)
    assert actual == {
        "energy_kcal": Decimal("29.640"),
        "protein_g": Decimal("0.148"),
        "carbohydrate_g": Decimal("7.872"),
        "fat_g": Decimal("0.097"),
        "fiber_g": Decimal("1.368"),
        "sugar_g": Decimal("5.922"),
        "sodium_mg": Decimal("0.570"),
    }


def test_fixed14_import_populates_existing_reviewed_taxonomy_idempotently(tmp_path: Path) -> None:
    database = tmp_path / "smartnutri-production.sqlite3"
    profile = json.loads(
        (Path(__file__).resolve().parents[2] / "computer_vision/detection/food_demo_model.json").read_text(encoding="utf-8")
    )
    service = MealService(database, source_mode="production")
    try:
        service.register_taxonomy(
            profile["taxonomy"]["version"],
            tuple(row["food_id"] for row in profile["classes"]),
            source_mode="production",
            reviewed_by="test-reviewed-taxonomy",
            reviewed_at=datetime(2026, 12, 13, tzinfo=timezone.utc),
        )
        assert install_fixed14_usda_catalog(service) == 14
        assert install_fixed14_usda_catalog(service) == 14
        catalog = service.catalog(limit=100)
        assert len(catalog) == 14
        assert all(item["source"] == "USDA FoodData Central SR Legacy" for item in catalog)
        rice = next(item for item in catalog if item["food_id"] == "myfoodrepo-v2.1:rice")
        assert rice["fdc_id"] == 168878
        assert rice["preparation"] == "Cooked enriched white long-grain rice"
    finally:
        service.close()


def test_authenticated_api_catalog_exposes_default_and_combined_class_warning(tmp_path: Path) -> None:
    database = tmp_path / "smartnutri-production-api-test.sqlite3"
    profile = json.loads(
        (Path(__file__).resolve().parents[2] / "computer_vision/detection/food_demo_model.json").read_text(encoding="utf-8")
    )
    service = MealService(database, source_mode="production")
    try:
        service.register_taxonomy(
            profile["taxonomy"]["version"],
            tuple(row["food_id"] for row in profile["classes"]),
            source_mode="production",
            reviewed_by="test-reviewed-taxonomy",
            reviewed_at=datetime(2026, 12, 13, tzinfo=timezone.utc),
        )
        install_fixed14_usda_catalog(service)
    finally:
        service.close()

    app = create_app(database, source_mode="production", allow_insecure_test_transport=True)
    with TestClient(app) as client:
        credentials = {"email": "catalog@example.com", "password": "verified nutrition test 42"}
        assert client.post("/api/v1/auth/register", json=credentials).status_code == 202
        login = client.post("/api/v1/auth/login", json=credentials)
        assert login.status_code == 200
        headers = {"Authorization": "Bearer " + login.json()["access_token"]}
        response = client.get("/api/v1/catalog", headers=headers)
        assert response.status_code == 200
        rows = response.json()
        assert len(rows) == 14
        rice = next(item for item in rows if item["food_id"] == "myfoodrepo-v2.1:rice")
        assert rice["fdc_id"] == 168878
        assert rice["preparation"] == "Cooked enriched white long-grain rice"
        fries = next(item for item in rows if item["food_id"] == "myfoodrepo-v2.1:chips_french_fries")
        assert "potato chips" in fries["mapping_note"]
