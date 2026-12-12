"""Import reference nutrition for the reviewed SmartNutri demo foods."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path

from backend.meals.contracts import NutritionRecord
from backend.meals.service import MealService


def reference_foods() -> dict[str, dict]:
    reference = json.loads(Path(__file__).with_suffix(".json").read_text(encoding="utf-8"))
    return {row["food_id"]: row for row in reference["foods"]}


def install(database: Path, taxonomy_path: Path, reviewer: str) -> None:
    reference = json.loads(Path(__file__).with_suffix(".json").read_text(encoding="utf-8"))
    taxonomy = json.loads(taxonomy_path.read_text(encoding="utf-8"))
    food_ids = {item["food_id"] for item in taxonomy["canonical_classes"]}
    rows = reference["foods"]
    if len({row["food_id"] for row in rows}) != 20 or not all(row["food_id"] in food_ids for row in rows):
        raise ValueError("Demo catalog and detector taxonomy differ")
    service = MealService(database, source_mode="production")
    try:
        service.register_taxonomy(taxonomy["version"], food_ids, source_mode="production",
                                  reviewed_by=reviewer, reviewed_at=datetime(2026, 12, 13, tzinfo=timezone.utc))
        for row in rows:
            service.import_nutrition_record(NutritionRecord(
                food_id=row["food_id"], version=reference["version"], source=reference["source"],
                source_record_id=row["source_record_id"], nutrients_per_100g=row["nutrients_per_100g"],
                verified=True,
            ), evidence_verified=True)
    finally:
        service.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, required=True)
    parser.add_argument("--taxonomy", type=Path, required=True)
    parser.add_argument("--reviewer", required=True)
    args = parser.parse_args()
    install(args.database, args.taxonomy, args.reviewer)
