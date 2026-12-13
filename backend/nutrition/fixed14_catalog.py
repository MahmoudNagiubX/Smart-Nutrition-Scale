"""Verified USDA defaults for the locally approved fixed-14 assisted model."""

from __future__ import annotations

import argparse
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sqlite3
from typing import TYPE_CHECKING

from backend.meals.contracts import DomainValidationError, NUTRIENT_KEYS, NutritionRecord

if TYPE_CHECKING:
    from backend.meals.service import MealService


_DATA_PATH = Path(__file__).with_name("data") / "fixed14_usda_2018_04.json"
_DATA_SHA256 = "972e67b8230f8b9db7d48b883ad96418ef9daa284f9b5f6ad1be7b418b968bc7"
_PROFILE_PATH = Path(__file__).parents[2] / "computer_vision" / "detection" / "food_demo_model.json"
_VERSION = "usda-sr-legacy-2018-04-fixed14-defaults-v1"
_SOURCE = "USDA FoodData Central SR Legacy"
_NUTRIENTS = {
    1008: ("energy_kcal", "Energy", "KCAL"),
    1003: ("protein_g", "Protein", "G"),
    1005: ("carbohydrate_g", "Carbohydrate, by difference", "G"),
    1004: ("fat_g", "Total lipid (fat)", "G"),
    1079: ("fiber_g", "Fiber, total dietary", "G"),
    2000: ("sugar_g", "Sugars, Total", "G"),
    1093: ("sodium_mg", "Sodium, Na", "MG"),
}
_SELECTED_CLASS_IDS = (1, 5, 53, 75, 27, 19, 60, 64, 30, 12, 81, 63, 23, 0)


def _read_catalog() -> dict[str, object]:
    payload = _DATA_PATH.read_bytes()
    if hashlib.sha256(payload).hexdigest() != _DATA_SHA256:
        raise ValueError("fixed-14 USDA catalog digest does not match its reviewed value")
    catalog = json.loads(payload)
    if (
        not isinstance(catalog, dict)
        or catalog.get("catalog_version") != _VERSION
        or catalog.get("mapping_status") != "reviewed_preparation_defaults"
        or catalog.get("source", {}).get("archive_sha256")
        != "b80817294b8850530aaedf2e515c02593b1824f763a0ff356e5c2081643e6fd0"
    ):
        raise ValueError("fixed-14 nutrition source or review metadata is invalid")
    foods = catalog.get("foods")
    profile = json.loads(_PROFILE_PATH.read_text(encoding="utf-8"))
    classes = profile.get("classes")
    if (
        not isinstance(foods, list)
        or len(foods) != len(_SELECTED_CLASS_IDS)
        or not isinstance(classes, list)
        or profile.get("inference", {}).get("selected_class_ids") != list(_SELECTED_CLASS_IDS)
    ):
        raise ValueError("fixed-14 catalog does not match the approved model selection")
    seen_ids: set[str] = set()
    for expected_id, entry in zip(_SELECTED_CLASS_IDS, foods, strict=True):
        if not isinstance(entry, dict) or entry.get("model_class_id") != expected_id:
            raise ValueError("fixed-14 catalog class order or IDs changed")
        if entry.get("food_id") != classes[expected_id].get("food_id"):
            raise ValueError("fixed-14 nutrition food ID does not match the model class map")
        if entry.get("mapping_status") != "owner_authorized_default":
            raise ValueError("fixed-14 preparation default is not explicitly reviewed")
        if not all(isinstance(entry.get(key), str) and entry[key].strip() for key in (
            "source_description", "preparation", "edible_portion_assumption"
        )):
            raise ValueError("fixed-14 source record is missing its preparation metadata")
        if expected_id == 23 and not entry.get("mapping_note"):
            raise ValueError("combined chips/fries class must disclose its preparation default")
        if entry["food_id"] in seen_ids:
            raise ValueError("fixed-14 food IDs must be unique")
        seen_ids.add(entry["food_id"])
        nutrients = entry.get("nutrients")
        if not isinstance(nutrients, list):
            raise ValueError("fixed-14 source nutrients must be a list")
        found: set[str] = set()
        for nutrient in nutrients:
            if not isinstance(nutrient, dict) or nutrient.get("nutrient_id") not in _NUTRIENTS:
                raise ValueError("fixed-14 nutrient ID is not supported")
            nutrient_id = nutrient["nutrient_id"]
            key, name, unit = _NUTRIENTS[nutrient_id]
            if nutrient.get("name") != name or nutrient.get("unit") != unit or key in found:
                raise ValueError("fixed-14 nutrient name, unit, or uniqueness check failed")
            amount = nutrient.get("amount")
            from decimal import Decimal, InvalidOperation
            try:
                number = Decimal(str(amount))
            except (InvalidOperation, ValueError) as exc:
                raise ValueError("fixed-14 nutrient amount is invalid") from exc
            if not number.is_finite() or number < 0:
                raise ValueError("fixed-14 nutrients must be finite and nonnegative")
            found.add(key)
        if found != set(NUTRIENT_KEYS):
            raise ValueError("fixed-14 source record must contain all seven nutrients")
    return catalog


def load_fixed14_catalog() -> dict[str, object]:
    """Return a validated copy of USDA-backed class mappings and defaults."""
    return deepcopy(_read_catalog())


def fixed14_nutrition_records() -> tuple[NutritionRecord, ...]:
    """Create exact per-100-g nutrition records from the pinned source values."""
    records = []
    for entry in _read_catalog()["foods"]:
        amounts: dict[str, str | None] = {key: None for key in NUTRIENT_KEYS}
        for nutrient in entry["nutrients"]:
            amounts[_NUTRIENTS[nutrient["nutrient_id"]][0]] = nutrient["amount"]
        records.append(NutritionRecord(
            food_id=entry["food_id"],
            version=_VERSION,
            source=_SOURCE,
            source_record_id=f"fdc:{entry['fdc_id']}",
            nutrients_per_100g=amounts,
            verified=True,
        ))
    return tuple(records)


def fixed14_food_metadata(food_id: str, version: str) -> dict[str, object] | None:
    """Expose source and preparation-default disclosures through the food catalog."""
    if version != _VERSION:
        return None
    for entry in _read_catalog()["foods"]:
        if entry["food_id"] == food_id:
            return {
                "fdc_id": entry["fdc_id"],
                "source_description": entry["source_description"],
                "preparation": entry["preparation"],
                "edible_portion_assumption": entry["edible_portion_assumption"],
                "mapping_status": entry["mapping_status"],
                "mapping_note": entry["mapping_note"],
                "display_name": entry["display_name"],
            }
    return None


def install_fixed14_usda_catalog(service: "MealService") -> int:
    """Idempotently install all 14 sourced records into an existing reviewed DB."""
    if service.source_mode != "production":
        raise DomainValidationError("fixed-14 production nutrition requires a production database")
    catalog = _read_catalog()
    taxonomy_version = "myfoodrepo-v2.1-83-supported-r1"
    wanted = {entry["food_id"] for entry in catalog["foods"]}
    with service._store.read() as connection:
        taxonomy = connection.execute(
            "SELECT reviewed_by FROM taxonomies WHERE source_mode='production' AND version=?",
            (taxonomy_version,),
        ).fetchone()
        known = {
            row["food_id"] for row in connection.execute(
                "SELECT food_id FROM taxonomy_foods WHERE source_mode='production' AND version=?",
                (taxonomy_version,),
            )
        }
    if taxonomy is None or taxonomy["reviewed_by"] is None or not wanted <= known:
        raise DomainValidationError("existing reviewed fixed-14 model taxonomy is required before nutrition import")
    for record in fixed14_nutrition_records():
        service.import_nutrition_record(record, evidence_verified=True)
    return len(wanted)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, required=True)
    parser.add_argument("--owner-authorized-defaults", action="store_true", required=True)
    args = parser.parse_args()
    if not args.database.is_file():
        parser.error("refusing to create or replace a runtime database; initialize the reviewed database first")
    from backend.meals.service import MealService

    service = MealService(args.database, source_mode="production")
    try:
        count = install_fixed14_usda_catalog(service)
        visible = service.catalog(limit=100)
        expected_ids = {record.food_id for record in fixed14_nutrition_records()}
        if {item["food_id"] for item in visible} != expected_ids:
            raise RuntimeError("runtime catalog does not expose all 14 fixed-14 USDA records")
    except (OSError, ValueError, sqlite3.Error, DomainValidationError) as exc:
        parser.error(str(exc))
    finally:
        service.close()
    print(f"Installed or verified {count} fixed-14 USDA records in the existing production database.")
    print("Every class has one clearly disclosed preparation default; the model remains assisted and requires user confirmation.")


if __name__ == "__main__":
    main()
