"""Create an isolated local database with the owner-approved demo taxonomy only."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sqlite3

from backend.meals.service import MealService
from backend.model_handoff import _ASSISTED_DEMO_PROFILE, _ASSISTED_DEMO_PROFILE_SHA256


def initialize_database(database: Path, *, taxonomy_approved: bool, project_root: Path | None = None) -> int:
    if taxonomy_approved is not True:
        raise ValueError("explicit approval of the assisted-demo taxonomy is required")
    root = (project_root or Path(__file__).resolve().parents[2]).resolve(strict=True)
    target = database if database.is_absolute() else root / database
    target = target.resolve(strict=False)
    try:
        target.relative_to(root)
    except ValueError as exc:
        raise ValueError("assisted-demo database must remain inside the local workspace") from exc
    if target.exists():
        raise FileExistsError("refusing to replace an existing database")

    profile_path = root / _ASSISTED_DEMO_PROFILE
    raw = profile_path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != _ASSISTED_DEMO_PROFILE_SHA256:
        raise ValueError("assisted-demo profile does not match the approved immutable version")
    profile = json.loads(raw)
    taxonomy = profile.get("taxonomy")
    classes = profile.get("classes")
    if (
        profile.get("status") != "approved_demo_fallback"
        or not isinstance(taxonomy, dict)
        or taxonomy.get("version") != "myfoodrepo-v2.1-83-supported-r1"
        or not isinstance(classes, list)
        or len(classes) != 83
        or any(not isinstance(row, dict) or row.get("model_class_id") != index for index, row in enumerate(classes))
    ):
        raise ValueError("assisted-demo profile taxonomy is incomplete or changed")

    local_taxonomy_path = root / "data/processed/myfoodrepo-v2.1-yolo/taxonomy.json"
    if local_taxonomy_path.is_file():
        local_taxonomy_bytes = local_taxonomy_path.read_bytes()
        if hashlib.sha256(local_taxonomy_bytes).hexdigest() != taxonomy.get("sha256"):
            raise ValueError("prepared taxonomy does not match the owner-approved demo profile")
        local_rows = json.loads(local_taxonomy_bytes).get("canonical_classes", [])
        expected = [
            {"model_class_id": index, "food_id": row.get("food_id"), "display_name": row.get("display_name")}
            for index, row in enumerate(local_rows)
        ]
        if expected != classes:
            raise ValueError("prepared taxonomy class order differs from the demo model mapping")

    target.parent.mkdir(parents=True, exist_ok=True)
    meals = MealService(target, source_mode="production")
    try:
        meals.register_taxonomy(
            taxonomy["version"],
            tuple(row["food_id"] for row in classes),
            source_mode="production",
            reviewed_by="owner-approved-assisted-demo-taxonomy",
            reviewed_at=datetime.now(timezone.utc),
        )
    except BaseException:
        meals.close()
        raise
    meals.close()

    with sqlite3.connect(target) as connection:
        class_count = connection.execute(
            "SELECT count(*) FROM taxonomy_foods WHERE source_mode='production' AND version=?",
            (taxonomy["version"],),
        ).fetchone()[0]
        nutrition_count = connection.execute(
            "SELECT count(*) FROM nutrition_records WHERE source_mode='production'"
        ).fetchone()[0]
    if class_count != 83 or nutrition_count != 0:
        raise RuntimeError("assisted-demo database verification failed")
    return class_count


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", required=True, type=Path)
    parser.add_argument("--approve-assisted-demo-taxonomy", action="store_true", required=True,
                        help="confirm the owner-approved model class taxonomy for this local database")
    args = parser.parse_args()
    try:
        count = initialize_database(args.database, taxonomy_approved=args.approve_assisted_demo_taxonomy)
    except (OSError, ValueError, sqlite3.Error) as exc:
        parser.error(str(exc))
    print(f"Created isolated assisted-demo taxonomy with {count} model class IDs.")
    print("Nutrition records added: 0. All nutrition remains unavailable until individually reviewed and imported.")


if __name__ == "__main__":
    main()
