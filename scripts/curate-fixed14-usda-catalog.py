"""Build the reviewed fixed-14 USDA catalog from the pinned local SR Legacy ZIP."""

from __future__ import annotations

import argparse
import csv
from decimal import Decimal, InvalidOperation
import hashlib
import io
import json
from pathlib import Path
import zipfile


ROOT = Path(__file__).resolve().parents[1]
PROFILE = ROOT / "computer_vision/detection/food_demo_model.json"
OUTPUT = ROOT / "backend/nutrition/data/fixed14_usda_2018_04.json"
ARCHIVE_SHA256 = "b80817294b8850530aaedf2e515c02593b1824f763a0ff356e5c2081643e6fd0"
VERSION = "usda-sr-legacy-2018-04-fixed14-defaults-v1"
NUTRIENTS = {
    "1008": ("energy_kcal", "Energy", "KCAL"),
    "1003": ("protein_g", "Protein", "G"),
    "1005": ("carbohydrate_g", "Carbohydrate, by difference", "G"),
    "1004": ("fat_g", "Total lipid (fat)", "G"),
    "1079": ("fiber_g", "Fiber, total dietary", "G"),
    "2000": ("sugar_g", "Sugars, Total", "G"),
    "1093": ("sodium_mg", "Sodium, Na", "MG"),
}

# Each selected model label receives one explicit, user-visible preparation default.
# The combined chips/fries class is disclosed because the detector cannot resolve it.
MAPPINGS = (
    (1, "apple", 171688, "Apples, raw, with skin (Includes foods for USDA's Food Distribution Program)",
     "Raw apple with skin", "Weigh the edible apple; exclude the core and seeds if not eaten.", None),
    (5, "banana", 173944, "Bananas, raw", "Raw banana, peeled edible portion",
     "Weigh peeled banana flesh; exclude peel and stem.", None),
    (53, "orange", 169097, "Oranges, raw, all commercial varieties",
     "Raw orange, peeled edible portion; all commercial varieties",
     "Weigh edible orange flesh; exclude peel and seeds.", None),
    (75, "tomato", 170457, "Tomatoes, red, ripe, raw, year round average",
     "Red, ripe tomato, raw; year-round average", "Weigh the edible tomato portion.", None),
    (27, "cucumber", 168409, "Cucumber, with peel, raw", "Raw cucumber with peel",
     "Weigh the edible cucumber portion.", None),
    (19, "carrot", 170393, "Carrots, raw", "Raw carrot", "Weigh the edible carrot portion.", None),
    (60, "potato", 170026, "Potatoes, flesh and skin, raw", "Raw potato, flesh and skin",
     "Raw potato is the default; cooked and fried potato values differ.", None),
    (64, "salad_leaf_salad_green", 169249, "Lettuce, green leaf, raw",
     "Raw green-leaf lettuce without dressing", "Dressing and other salad ingredients are not included.", None),
    (30, "egg", 173424, "Egg, whole, cooked, hard-boiled", "Whole egg, hard-boiled, without shell",
     "Hard-boiled egg is the default; weigh without shell.", None),
    (12, "bread", 174924, "Bread, white, commercially prepared (includes soft bread crumbs)",
     "Commercially prepared white bread", "White bread is the default; other bread types differ.", None),
    (81, "yogurt", 171284, "Yogurt, plain, whole milk", "Plain, whole-milk yogurt",
     "Plain unsweetened whole-milk yogurt is the default.", None),
    (63, "rice", 168878, "Rice, white, long-grain, regular, enriched, cooked",
     "Cooked enriched white long-grain rice", "Cooked rice; dry rice has a different nutrition density.", None),
    (23, "chips_french_fries", 170698, "Fast foods, potato, french fried in vegetable oil",
     "French fries prepared in vegetable oil", "Weigh all prepared fries placed on the plate.",
     "The model combines potato chips and french fries; this catalog uses the French-fries record. If the item is potato chips, do not accept this nutrition mapping.",),
    (0, "almonds", 170158, "Nuts, almonds, dry roasted, without salt added",
     "Dry-roasted, unsalted almonds", "Dry-roasted unsalted almonds are the default; raw or salted almonds differ.", None),
)


def _csv_rows(archive: zipfile.ZipFile, basename: str):
    suffix = "/" + basename.casefold()
    member = next((name for name in archive.namelist() if name.casefold().endswith(suffix)), None)
    if member is None:
        raise ValueError(f"USDA archive is missing {basename}")
    with archive.open(member) as payload:
        yield from csv.DictReader(io.TextIOWrapper(payload, encoding="utf-8-sig", newline=""))


def build(archive_path: Path) -> dict[str, object]:
    digest = hashlib.sha256(archive_path.read_bytes()).hexdigest()
    if digest != ARCHIVE_SHA256:
        raise ValueError("USDA archive SHA-256 differs from the pinned SR Legacy release")
    profile = json.loads(PROFILE.read_text(encoding="utf-8"))
    classes = profile.get("classes")
    selected_ids = profile.get("inference", {}).get("selected_class_ids")
    if not isinstance(classes, list) or len(classes) != 83 or selected_ids != [1, 5, 53, 75, 27, 19, 60, 64, 30, 12, 81, 63, 23, 0]:
        raise ValueError("Approved fixed-14 model taxonomy does not match the curated mapping")

    fdc_ids = {str(row[2]) for row in MAPPINGS}
    with zipfile.ZipFile(archive_path) as archive:
        bad_member = archive.testzip()
        if bad_member:
            raise ValueError(f"USDA archive member failed CRC validation: {bad_member}")
        food_rows = {row["fdc_id"]: row for row in _csv_rows(archive, "food.csv") if row["fdc_id"] in fdc_ids}
        values: dict[str, dict[str, str]] = {fdc_id: {} for fdc_id in fdc_ids}
        for row in _csv_rows(archive, "food_nutrient.csv"):
            fdc_id = row["fdc_id"]
            nutrient_id = row["nutrient_id"]
            if fdc_id not in values or nutrient_id not in NUTRIENTS or not row["amount"]:
                continue
            if nutrient_id in values[fdc_id]:
                raise ValueError(f"FDC {fdc_id} has duplicate nutrient {nutrient_id}")
            try:
                amount = Decimal(row["amount"])
            except InvalidOperation as exc:
                raise ValueError(f"FDC {fdc_id} has an invalid nutrient amount") from exc
            if not amount.is_finite() or amount < 0:
                raise ValueError(f"FDC {fdc_id} has a negative or non-finite nutrient amount")
            values[fdc_id][nutrient_id] = row["amount"]

    foods = []
    for class_id, expected_name, fdc_id, expected_description, preparation, assumption, mapping_note in MAPPINGS:
        if class_id >= len(classes) or classes[class_id].get("display_name") != expected_name:
            raise ValueError(f"Model class {class_id} no longer maps to {expected_name}")
        source_row = food_rows.get(str(fdc_id))
        if source_row is None or source_row["data_type"] != "sr_legacy_food" or source_row["description"] != expected_description:
            raise ValueError(f"FDC {fdc_id} differs from the reviewed SR Legacy source row")
        nutrient_rows = values[str(fdc_id)]
        if set(nutrient_rows) != set(NUTRIENTS):
            raise ValueError(f"FDC {fdc_id} is missing one or more of the seven stored nutrients")
        foods.append({
            "model_class_id": class_id,
            "model_class_name": expected_name,
            "food_id": classes[class_id]["food_id"],
            "display_name": expected_name.replace("_", " "),
            "fdc_id": fdc_id,
            "data_type": "sr_legacy_food",
            "source_description": source_row["description"],
            "preparation": preparation,
            "edible_portion_assumption": assumption,
            "mapping_status": "owner_authorized_default",
            "mapping_note": mapping_note,
            "nutrients": [
                {"nutrient_id": int(nutrient_id), "name": NUTRIENTS[nutrient_id][1],
                 "unit": NUTRIENTS[nutrient_id][2], "amount": nutrient_rows[nutrient_id]}
                for nutrient_id in NUTRIENTS
            ],
        })

    return {
        "catalog_version": VERSION,
        "mapping_status": "reviewed_preparation_defaults",
        "reviewed_on": "2026-12-13",
        "review_basis": "Owner requested verified nutrition mappings for every fixed-14 class and explicitly authorized clearly identified preparation defaults.",
        "source": {
            "name": "USDA FoodData Central SR Legacy CSV",
            "release": "April 2018",
            "archive_file": "FoodData_Central_sr_legacy_food_csv_2018-04.zip",
            "archive_sha256": digest,
            "citation": "U.S. Department of Agriculture, Agricultural Research Service. FoodData Central, 2019. https://fdc.nal.usda.gov/",
            "license": "USDA FoodData Central public domain / CC0 1.0",
        },
        "foods": foods,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--replace-existing", action="store_true")
    args = parser.parse_args()
    target = args.output.resolve()
    if target.exists() and not args.replace_existing:
        parser.error("refusing to replace an existing catalog without --replace-existing")
    payload = (json.dumps(build(args.archive), ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(payload)
    print(f"Wrote {len(json.loads(payload)['foods'])} model-class mappings to {target}")
    print(f"Catalog SHA-256: {hashlib.sha256(payload).hexdigest()}")


if __name__ == "__main__":
    main()
