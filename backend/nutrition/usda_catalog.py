"""Pinned, offline USDA SR Legacy subset for SmartNutri's canonical food IDs."""

from __future__ import annotations

import argparse
import csv
from copy import deepcopy
from datetime import datetime
from decimal import Decimal, InvalidOperation
import hashlib
import io
import json
from functools import lru_cache
from pathlib import Path
from typing import TYPE_CHECKING, Literal
import zipfile

from backend.meals.contracts import DomainValidationError, NUTRIENT_KEYS, NutritionRecord

if TYPE_CHECKING:
    from backend.meals.service import MealService


_PACKAGE_PATH = Path(__file__).with_name("data") / "usda_sr_legacy_2018_04.json"
_PACKAGE_SHA256 = "f0ec1fd181ceaeecd2b28dfc40828221860eeb6559f4bb6435ccb0bbca068fbb"
_ARCHIVE_SHA256 = "b80817294b8850530aaedf2e515c02593b1824f763a0ff356e5c2081643e6fd0"
_SOURCE = "USDA FoodData Central"
_SOURCE_VERSION = "usda-sr-legacy-2018-04-b8081729-provisional"
USDA_CATALOG_VERSION = _SOURCE_VERSION
_NUTRIENTS = {
    1008: ("energy_kcal", "Energy", "KCAL"),
    1003: ("protein_g", "Protein", "G"),
    1005: ("carbohydrate_g", "Carbohydrate, by difference", "G"),
    1004: ("fat_g", "Total lipid (fat)", "G"),
    1079: ("fiber_g", "Fiber, total dietary", "G"),
    2000: ("sugar_g", "Sugars, Total", "G"),
    1093: ("sodium_mg", "Sodium, Na", "MG"),
}


@lru_cache(maxsize=1)
def _read_package() -> dict[str, object]:
    payload = _PACKAGE_PATH.read_bytes()
    if hashlib.sha256(payload).hexdigest() != _PACKAGE_SHA256:
        raise ValueError("USDA catalog package digest does not match its pinned value")
    package = json.loads(payload)
    if not isinstance(package, dict):
        raise ValueError("USDA catalog package must be a JSON object")
    if package.get("catalog_version") != _SOURCE_VERSION:
        raise ValueError("USDA catalog version does not match the pinned source release")
    if package.get("mapping_status") not in {"provisional", "reviewed"}:
        raise ValueError("USDA catalog mapping status is invalid")
    source = package.get("source")
    if not isinstance(source, dict) or source.get("archive_sha256") != _ARCHIVE_SHA256:
        raise ValueError("USDA catalog source archive hash is invalid")
    mapped = package.get("mapped_foods")
    unmapped = package.get("unmapped_foods")
    if not isinstance(mapped, list) or not mapped or not isinstance(unmapped, list):
        raise ValueError("USDA catalog mapping lists are invalid")
    seen_food_ids: set[str] = set()
    seen_fdc_ids: set[int] = set()
    for entry in mapped:
        if not isinstance(entry, dict):
            raise ValueError("USDA catalog mapped entry must be an object")
        food_id = entry.get("canonical_food_id")
        fdc_id = entry.get("fdc_id")
        if not isinstance(food_id, str) or not food_id or food_id in seen_food_ids:
            raise ValueError("USDA catalog canonical food IDs must be unique nonempty strings")
        if isinstance(fdc_id, bool) or not isinstance(fdc_id, int) or fdc_id < 1 or fdc_id in seen_fdc_ids:
            raise ValueError("USDA catalog FDC IDs must be unique positive integers")
        if entry.get("data_type") != "sr_legacy_food":
            raise ValueError("USDA catalog entries must come from SR Legacy foods")
        if not all(isinstance(entry.get(key), str) and entry[key].strip() for key in (
            "source_description", "preparation", "edible_portion_assumption"
        )):
            raise ValueError("USDA catalog entry is missing source or preparation metadata")
        if entry.get("mapping_status", package["mapping_status"]) not in {"provisional", "reviewed"}:
            raise ValueError("USDA food mapping status is invalid")
        nutrients = entry.get("nutrients")
        if not isinstance(nutrients, list):
            raise ValueError("USDA nutrients must be a list")
        found: set[str] = set()
        for nutrient in nutrients:
            if not isinstance(nutrient, dict):
                raise ValueError("USDA nutrient entry must be an object")
            nutrient_id = nutrient.get("nutrient_id")
            definition = _NUTRIENTS.get(nutrient_id) if isinstance(nutrient_id, int) else None
            if definition is None:
                raise ValueError("USDA nutrient ID is not part of the supported nutrient contract")
            key, expected_name, expected_unit = definition
            if key in found or nutrient.get("name") != expected_name or nutrient.get("unit") != expected_unit:
                raise ValueError("USDA nutrient name, ID, unit, or uniqueness check failed")
            try:
                amount = Decimal(str(nutrient["amount"]))
            except (KeyError, InvalidOperation, ValueError) as exc:
                raise ValueError("USDA nutrient amount is not a decimal") from exc
            if not amount.is_finite() or amount < 0:
                raise ValueError("USDA nutrient amount must be finite and nonnegative")
            found.add(key)
        if found != set(NUTRIENT_KEYS):
            raise ValueError(f"USDA record {food_id} must preserve all supported nutrients, including zero values")
        seen_food_ids.add(food_id)
        seen_fdc_ids.add(fdc_id)
    for entry in unmapped:
        if not isinstance(entry, dict):
            raise ValueError("USDA catalog unmapped entry must be an object")
        food_id, reason = entry.get("canonical_food_id"), entry.get("reason")
        if not isinstance(food_id, str) or not food_id or food_id in seen_food_ids:
            raise ValueError("USDA catalog unmapped IDs must be unique and disjoint")
        if not isinstance(reason, str) or not reason.strip():
            raise ValueError("Unmapped USDA foods must include a reason")
        seen_food_ids.add(food_id)
    return package


def load_usda_catalog() -> dict[str, object]:
    """Return validated immutable-source metadata and its provisional mappings."""
    return deepcopy(_read_package())


def usda_nutrition_records() -> tuple[NutritionRecord, ...]:
    package = _read_package()
    version = str(package["catalog_version"])
    records: list[NutritionRecord] = []
    for entry in package["mapped_foods"]:
        amounts: dict[str, str | None] = {key: None for key in NUTRIENT_KEYS}
        for nutrient in entry["nutrients"]:
            key = _NUTRIENTS[nutrient["nutrient_id"]][0]
            amounts[key] = str(nutrient["amount"])
        records.append(
            NutritionRecord(
                food_id=entry["canonical_food_id"],
                version=version,
                source=_SOURCE,
                source_record_id=f"FDC:{entry['fdc_id']}",
                nutrients_per_100g=amounts,
                verified=True,
            )
        )
    return tuple(records)


def usda_food_metadata(food_id: str, version: str) -> dict[str, object] | None:
    """Return exact USDA description and assumptions for a matching record version."""
    package = _read_package()
    if version == package["catalog_version"]:
        for entry in package["mapped_foods"]:
            if entry["canonical_food_id"] == food_id:
                return {
                    "fdc_id": entry["fdc_id"],
                    "source_description": entry["source_description"],
                    "preparation": entry["preparation"],
                    "edible_portion_assumption": entry["edible_portion_assumption"],
                    "mapping_status": entry.get("mapping_status", package["mapping_status"]),
                }
    from backend.nutrition.fixed14_catalog import fixed14_food_metadata

    return fixed14_food_metadata(food_id, version)


def install_usda_catalog(
    service: "MealService",
    *,
    taxonomy_version: str,
    source_mode: Literal["fixture", "production"],
    reviewed_by: str | None = None,
    reviewed_at: datetime | None = None,
) -> int:
    """Idempotently load this subset through the existing meal/nutrition service.

    Production use remains closed until every mapping is explicitly reviewed and
    the caller supplies the review identity and timestamp required by the domain.
    Fixture mode can exercise the sourced nutrients without implying a detector,
    scale, or production taxonomy handoff.
    """
    package = _read_package()
    if source_mode == "production":
        if package["mapping_status"] != "reviewed" or any(
            entry.get("mapping_status", package["mapping_status"]) != "reviewed"
            for entry in package["mapped_foods"]
        ):
            raise DomainValidationError("USDA mappings are provisional and cannot initialize production taxonomy")
        if reviewed_by is None or reviewed_at is None:
            raise DomainValidationError("production USDA catalog import requires explicit mapping review")
    elif source_mode != "fixture":
        raise DomainValidationError("USDA catalog source mode must be fixture or production")
    records = usda_nutrition_records()
    service.register_taxonomy(
        taxonomy_version,
        tuple(record.food_id for record in records),
        source_mode=source_mode,
        reviewed_by=reviewed_by,
        reviewed_at=reviewed_at,
    )
    for record in records:
        service.import_nutrition_record(record, evidence_verified=True)
    return len(records)


def verify_usda_source_archive(archive_path: str | Path) -> int:
    """Check the curated values and descriptions against the pinned USDA ZIP."""
    package = _read_package()
    archive_path = Path(archive_path)
    digest = hashlib.sha256()
    with archive_path.open("rb") as source_file:
        for block in iter(lambda: source_file.read(1024 * 1024), b""):
            digest.update(block)
    if digest.hexdigest() != _ARCHIVE_SHA256:
        raise ValueError("USDA archive hash does not match the pinned April 2018 release")

    def rows(source_zip: zipfile.ZipFile, basename: str):
        member = next((name for name in source_zip.namelist() if name.casefold().endswith("/" + basename.casefold())), None)
        if member is None:
            raise ValueError(f"USDA archive is missing {basename}")
        with source_zip.open(member) as member_file:
            yield from csv.DictReader(io.TextIOWrapper(member_file, encoding="utf-8-sig", newline=""))

    with zipfile.ZipFile(archive_path) as source_zip:
        bad_member = source_zip.testzip()
        if bad_member is not None:
            raise ValueError(f"USDA archive member failed CRC validation: {bad_member}")
        mapped = package["mapped_foods"]
        expected_by_id = {str(entry["fdc_id"]): entry for entry in mapped}
        observed_foods: dict[str, dict[str, str]] = {}
        for row in rows(source_zip, "food.csv"):
            if row["fdc_id"] in expected_by_id:
                observed_foods[row["fdc_id"]] = row
        if set(observed_foods) != set(expected_by_id):
            raise ValueError("USDA archive is missing one or more curated FDC records")
        for fdc_id, expected in expected_by_id.items():
            actual = observed_foods[fdc_id]
            if actual["data_type"] != expected["data_type"] or actual["description"] != expected["source_description"]:
                raise ValueError(f"USDA FDC {fdc_id} source type or description differs from the curated package")

        nutrient_values: dict[str, dict[int, Decimal]] = {fdc_id: {} for fdc_id in expected_by_id}
        for row in rows(source_zip, "food_nutrient.csv"):
            fdc_id = row["fdc_id"]
            try:
                nutrient_id = int(row["nutrient_id"])
            except (ValueError, TypeError):
                continue
            if fdc_id not in nutrient_values or nutrient_id not in _NUTRIENTS:
                continue
            if not row["amount"]:
                continue
            amount = Decimal(row["amount"])
            if nutrient_id in nutrient_values[fdc_id]:
                raise ValueError(f"USDA FDC {fdc_id} has a duplicate curated nutrient ID {nutrient_id}")
            nutrient_values[fdc_id][nutrient_id] = amount
        for fdc_id, entry in expected_by_id.items():
            wanted = {int(item["nutrient_id"]): Decimal(str(item["amount"])) for item in entry["nutrients"]}
            if nutrient_values[fdc_id] != wanted:
                raise ValueError(f"USDA FDC {fdc_id} nutrient values differ from the curated package")
    return len(mapped)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify-archive", required=True, type=Path)
    args = parser.parse_args()
    count = verify_usda_source_archive(args.verify_archive)
    print(f"Verified {count} curated records against the pinned USDA SR Legacy archive.")


if __name__ == "__main__":
    main()
