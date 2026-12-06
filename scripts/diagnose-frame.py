from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys
import time

import cv2

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from computer_vision.preprocessing.decode import FrameLimits, FramePacket, decode_frame
from computer_vision.preprocessing.pipeline import FreshnessGuard, ProcessingConfig, ROI, process_frame


def _metrics_dict(metrics: object) -> dict[str, object] | None:
    if metrics is None:
        return None
    return {
        "luminance_mean": metrics.luminance_mean,
        "luminance_std": metrics.luminance_std,
        "laplacian_variance": metrics.laplacian_variance,
        "dark_fraction": metrics.dark_fraction,
        "clipped_fraction": metrics.clipped_fraction,
        "noise_sigma_proxy": metrics.noise_sigma_proxy,
        "roi_bounds": metrics.roi_bounds,
    }


def _comparison(original: object, processed: object) -> object:
    height = max(original.shape[0], processed.shape[0])
    canvas = cv2.copyMakeBorder(original, 0, height - original.shape[0], 0, 0, cv2.BORDER_CONSTANT, value=(32, 32, 32))
    right = cv2.copyMakeBorder(processed, 0, height - processed.shape[0], 0, 0, cv2.BORDER_CONSTANT, value=(32, 32, 32))
    return cv2.hconcat((canvas, right))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Create a local, deterministic JPEG preprocessing diagnostic")
    parser.add_argument("--image", type=Path, required=True, help="explicit local JPEG image path")
    parser.add_argument("--output", type=Path, required=True, help="new output directory; use ignored outputs/ or a folder outside the repository")
    parser.add_argument("--roi", nargs=4, type=float, metavar=("X", "Y", "WIDTH", "HEIGHT"))
    args = parser.parse_args(argv)
    repo_root = Path(__file__).resolve().parents[1]
    image_path = args.image
    try:
        if image_path.is_symlink() or (hasattr(image_path, "is_junction") and image_path.is_junction()):
            print("diagnostic refused: image cannot be a symlink or junction", file=sys.stderr)
            return 2
        image_path = image_path.resolve(strict=True)
    except OSError as exc:
        print(f"diagnostic refused: cannot resolve image: {exc}", file=sys.stderr)
        return 2
    if image_path.suffix.lower() not in {".jpg", ".jpeg"}:
        print("diagnostic refused: this command accepts JPEG files only", file=sys.stderr)
        return 2
    limits = FrameLimits()
    if image_path.stat().st_size > limits.max_payload_bytes:
        print(f"diagnostic refused: image exceeds {limits.max_payload_bytes} byte frame limit", file=sys.stderr)
        return 2
    try:
        output_parent = args.output.parent.resolve(strict=True)
    except OSError as exc:
        print(f"diagnostic refused: output parent must already exist: {exc}", file=sys.stderr)
        return 2
    output_path = output_parent / args.output.name
    if output_path.exists():
        print("diagnostic refused: output directory already exists", file=sys.stderr)
        return 2
    try:
        output_path.relative_to(repo_root)
    except ValueError:
        pass
    else:
        relative = output_path.relative_to(repo_root)
        if not relative.parts or relative.parts[0].casefold() != "outputs":
            print("diagnostic refused: repository output must be under ignored outputs/", file=sys.stderr)
            return 2
    try:
        payload = image_path.read_bytes()
        digest = hashlib.sha256(payload).hexdigest()
        now = datetime.now(timezone.utc)
        received_ns = time.monotonic_ns()
        config = ProcessingConfig(roi=ROI(*args.roi) if args.roi else None)
        packet = FramePacket(
            frame_id=digest,
            device_id="local-diagnostic-fixture",
            session_id="single-image",
            event_id=digest,
            sequence=0,
            captured_at=now,
            received_monotonic_ns=received_ns,
            encoding="jpeg",
            payload=payload,
            expected_width=None,
            expected_height=None,
        )
        decoded = decode_frame(packet, limits)
        result = process_frame(packet, config, FreshnessGuard(), time.monotonic_ns())
    except (OSError, ValueError) as exc:
        print(f"diagnostic refused: {exc}", file=sys.stderr)
        return 2
    output_path.mkdir()
    if not cv2.imwrite(str(output_path / "original.png"), decoded.image_bgr):
        print("diagnostic failed: could not write original image", file=sys.stderr)
        return 2
    if result.valid and result.image_bgr is not None:
        if not cv2.imwrite(str(output_path / "processed.png"), result.image_bgr):
            print("diagnostic failed: could not write processed image", file=sys.stderr)
            return 2
        if not cv2.imwrite(str(output_path / "comparison.png"), _comparison(decoded.image_bgr, result.image_bgr)):
            print("diagnostic failed: could not write comparison image", file=sys.stderr)
            return 2
    report = {
        "source_sha256": digest,
        "source_name": image_path.name,
        "source_dimensions": [decoded.width, decoded.height],
        "encoding": packet.encoding,
        "color_order": "BGR",
        "valid": result.valid,
        "reason": result.reason,
        "profile": result.profile,
        "config_sha256": result.config_sha256,
        "before": _metrics_dict(result.before),
        "after": _metrics_dict(result.after),
        "transform": None if result.transform is None else {
            "source_width": result.transform.source_width,
            "source_height": result.transform.source_height,
            "crop_x": result.transform.crop_x,
            "crop_y": result.transform.crop_y,
            "output_width": result.transform.output_width,
            "output_height": result.transform.output_height,
        },
        "duration_ms_host_only": result.duration_ms,
        "physical_latency_verified": False,
        "detector_benefit_measured": False,
    }
    (output_path / "report.json").write_text(json.dumps(report, sort_keys=True, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(json.dumps({"output": str(output_path), "profile": result.profile, "valid": result.valid, "reason": result.reason}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
