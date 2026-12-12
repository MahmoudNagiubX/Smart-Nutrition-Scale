"""Check a selected demo profile on local validation images and the nutrition path."""
import argparse
from datetime import datetime, timezone
from decimal import Decimal
import json
from pathlib import Path
import socket

import cv2
import numpy as np

from backend.nutrition.records import nutrient_totals
from backend.meals.service import MealService
from backend.nutrition.demo_catalog import install
from computer_vision.detection.demo_profile import load_demo_detector
from computer_vision.preprocessing.pipeline import FrameTransform, ProcessingResult
from training.demo_recovery import DATA, write


def check(profile, output):
    def offline(*args, **kwargs):
        raise OSError("Network disabled for the demo pipeline check")
    socket.socket.connect = offline
    socket.create_connection = offline
    detector = load_demo_detector(profile, DATA / "taxonomy.json")
    profile_data = json.loads(profile.read_text(encoding="utf-8"))
    selection_path = Path(profile_data["selection_report"])
    prediction_path = selection_path.parent.parent / "predictions.jsonl"
    selected = profile_data["selected_ids"]
    selected_thresholds = {selected[int(k)]: v for k, v in profile_data["per_class"].items()}
    floor = profile_data["confidence"]
    validated_paths = [row["image"] for row in
                       map(json.loads, prediction_path.read_text(encoding="utf-8").splitlines())
                       if any(pred["class_id"] in selected and
                              pred["score"] >= selected_thresholds.get(pred["class_id"], floor)
                              for pred in row["predictions"])]
    outputs = []
    for index, path in enumerate(validated_paths[:12]):
        image = cv2.imdecode(np.fromfile(DATA / path, dtype=np.uint8), cv2.IMREAD_COLOR)
        height, width = image.shape[:2]
        frame = ProcessingResult(
            valid=True, reason=None, profile="dataset-image", image_bgr=image, before=None,
            after=None, transform=FrameTransform(width, height, 0, 0, width, height),
            frame_id=f"validation-{index}", event_id=f"demo-{index}",
            captured_at=datetime.now(timezone.utc), config_sha256="dataset-image", duration_ms=0,
        )
        detections = detector.detect(frame)
        outputs.append({"image": path, "detections": [
            {"food_id": item.canonical_food_id, "score": item.score, "box": item.bbox_xyxy}
            for item in detections
        ]})
    values = nutrient_totals({"energy_kcal": Decimal("100")}, 150_000)
    if values["energy_kcal"] != Decimal("150.000"):
        raise ValueError("Nutrition mass scaling failed for known arithmetic fixture")
    if not outputs:
        raise ValueError("The selected profile has no accepted validation examples to verify")
    if not any(item["detections"] for item in outputs):
        raise ValueError("The backend adapter did not reproduce any accepted validation detections")
    catalog_db = output.with_name("demo-nutrition.sqlite3")
    install(catalog_db, DATA / "taxonomy.json", "smartnutri-demo-catalog-review")
    service = MealService(catalog_db, source_mode="production")
    try:
        catalog = {item["food_id"]: item for item in service.catalog()}
    finally:
        service.close()
    expected_ids = {detector.class_map[index] for index in detector.allowed_class_ids}
    if not expected_ids.issubset(catalog):
        raise ValueError("Some selected food IDs have no nutrition reference")
    for item in outputs:
        for detection in item["detections"]:
            reference = catalog[detection["food_id"]]
            detection["nutrition_at_demo_100g"] = {
                key: str(value) if value is not None else None
                for key, value in nutrient_totals(reference["nutrients_per_100g"], 100_000).items()
            }
    write(output, {
        "dataset_images": outputs,
        "adapter_returned_detections": any(item["detections"] for item in outputs),
        "nutrition_formula_fixture": {"input_kcal_per_100g": 100, "input_mass_g": 150,
                                      "result_kcal": str(values["energy_kcal"])},
        "production_catalog_records": len(catalog),
    })


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    check(args.profile, args.output)
