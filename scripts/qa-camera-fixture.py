"""Operator-only mixed QA. Physical camera, synthetic scale and detector, no diary save."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
import sys
import time
from contextlib import closing

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.acquisition.scan_pipeline import MealScanPipeline
from backend.meals.service import MealService
from computer_vision.acquisition.contracts import WeightObservation
from computer_vision.acquisition.sources import OpenCVCameraSource
from computer_vision.detection.contracts import Detection


def report(**values):
    print(json.dumps(values), flush=True)


class QAWeights:
    def __init__(self):
        self.sequence = 1
        self.samples = iter([(0, "stable")])
        self.opened = False

    def open(self):
        self.opened = True

    def change(self, before, after):
        self.samples = iter([
            (before + 0.1, "stable"), ((before + after) / 2, "unstable"),
            (after, "warming"), *[(after, "stable")] * 5,
        ])

    def read(self):
        if not self.opened:
            raise RuntimeError("QA source closed")
        grams, state = next(self.samples)
        time.sleep(0.11)
        self.sequence += 1
        now = datetime.now(timezone.utc)
        report(synthetic_g=grams, state=state, at=now.isoformat())
        return WeightObservation(
            1, "fixture-scale", "fixture-scale-boot", self.sequence,
            time.monotonic_ns() // 1_000_000, now, int(grams * 100), grams * 100, grams,
            state, "valid", "fixture-cal-v1", "tared", "ok", None,
        )

    def close(self):
        self.opened = False


class QADetector:
    def __init__(self):
        self.foods = []
        self.calls = 0

    def detect(self, frame):
        self.calls += 1
        report(test_detector_call=self.calls, captured=frame.captured_at.isoformat())
        return tuple(
            Detection(food, (20.0 + i * 100, 40.0, 80.0 + i * 100, 100.0),
                      0.95, frame.frame_id, frame.captured_at)
            for i, food in enumerate(self.foods)
        )


def main():
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--device-index", required=True, type=int)
    args.add_argument("--hands-clear", required=True, action="store_true")
    params = args.parse_args()
    path = ROOT / "outputs/precal-qa/phone-fixture.sqlite3"
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        rows = db.execute(
            "SELECT owner_user_id,session_id FROM meal_sessions WHERE source_mode='fixture' "
            "AND device_id='fixture-scale' AND status='ready' AND revision=2 AND net_mass_mg=0 "
            "AND last_sequence=1 AND last_boot_id='fixture-scale-boot' AND calibration_version='fixture-cal-v1'"
        ).fetchall()
    if len(rows) != 1:
        raise RuntimeError("Require exactly one fresh, explicitly tared phone fixture draft")
    user, session = rows[0]
    camera = OpenCVCameraSource(params.device_index, session_id=session, backend="dshow",
                                requested_size=(1280, 720), requested_fps=30, fourcc="MJPG")
    weights = QAWeights()
    detector = QADetector()
    service = MealService(path, source_mode="fixture")
    phases = []

    def progress(phase):
        if phase != "heartbeat":
            phases.append(phase)
            report(phase=phase, sequence=weights.sequence, calls=detector.calls,
                   camera=camera.health().state, at=datetime.now(timezone.utc).isoformat())

    pipeline = MealScanPipeline(weights, camera, detector, service, source_mode="fixture", live_phase=progress)
    start = time.perf_counter()
    cpu = time.process_time()
    try:
        pipeline.start(user, session)
        for index, (before, after, food) in enumerate([
            (0, 100, "apple_raw"), (100, 150, "apple_raw"), (150, 230, "strawberry_raw"),
        ]):
            weights.change(before, after)
            previous = detector.calls
            sequence = weights.sequence

            def confirm():
                if detector.calls != previous or weights.sequence != sequence + 5:
                    raise RuntimeError("Detector invoked before settling or unexpected sample ordering")
                if food not in detector.foods:
                    detector.foods.append(food)
                return params.hands_clear

            result = pipeline.process_next_change(hand_clear_confirmed=confirm)
            if (not result or result.status != "ready" or result.net_mass_g != after
                    or not pipeline.health.active or detector.calls != previous + 6
                    or phases[-3:] != ["settling", "detecting", "waiting"]
                    or camera.health().state != "closed"):
                raise RuntimeError("Mixed QA failed")
            report(revision=result.revision, grams=float(result.net_mass_g),
                   kcal=float(result.nutrient_totals["energy_kcal"]), foods=list(result.attributed_mass_g))
            if index == 0:
                time.sleep(5)  # Allow inspection of the single-food state on the phone.
    finally:
        pipeline.close()
        service.close()
        report(camera=camera.health().state, seconds=time.perf_counter()-start,
               cpu_seconds=time.process_time()-cpu, detector_calls=detector.calls)


if __name__ == "__main__":
    main()
