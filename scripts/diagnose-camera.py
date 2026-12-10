from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import statistics
import sys
import time

import cv2

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from computer_vision.acquisition.sources import OpenCVCameraSource, SourceError
from computer_vision.preprocessing.decode import FrameLimits, decode_frame
from computer_vision.preprocessing.pipeline import FreshnessGuard, ProcessingConfig, ROI, process_frame


def _metrics(metrics: object) -> dict[str, object] | None:
    if metrics is None:
        return None
    return {
        "luminance_mean": metrics.luminance_mean,
        "luminance_std": metrics.luminance_std,
        "luminance_histogram_16": list(metrics.luminance_histogram_16),
        "laplacian_variance_focus_proxy": metrics.laplacian_variance,
        "dark_fraction": metrics.dark_fraction,
        "clipped_fraction": metrics.clipped_fraction,
        "noise_sigma_proxy": metrics.noise_sigma_proxy,
        "roi_bounds_xyxy": metrics.roi_bounds,
    }


def _comparison(original: object, processed: object) -> object:
    height = max(original.shape[0], processed.shape[0])
    left = cv2.copyMakeBorder(
        original, 0, height - original.shape[0], 0, 0, cv2.BORDER_CONSTANT, value=(32, 32, 32)
    )
    right = cv2.copyMakeBorder(
        processed, 0, height - processed.shape[0], 0, 0, cv2.BORDER_CONSTANT, value=(32, 32, 32)
    )
    return cv2.hconcat((left, right))


def _output_path(path: Path, repo_root: Path) -> Path:
    if path.is_symlink() or (hasattr(path, "is_junction") and path.is_junction()):
        raise ValueError("output cannot be a symlink or junction")
    parent = path.parent.resolve(strict=True)
    target = parent / path.name
    if target.exists():
        raise ValueError("output directory already exists")
    try:
        relative = target.relative_to(repo_root)
    except ValueError:
        return target
    if not relative.parts or relative.parts[0].casefold() != "outputs":
        raise ValueError("repository output must be under ignored outputs/")
    return target


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Capture a bounded AW615 USB camera diagnostic; explicitly select the camera index and backend"
    )
    parser.add_argument("--device-index", type=int, required=True, help="explicit OpenCV camera index; no probing or fallback")
    parser.add_argument("--backend", choices=("dshow", "msmf"), required=True, help="explicit DirectShow or Media Foundation backend")
    parser.add_argument("--width", type=int, default=1920)
    parser.add_argument("--height", type=int, default=1080)
    parser.add_argument("--fps", type=float, default=30.0)
    parser.add_argument("--fourcc", default="MJPG", help="requested four-character camera format (default: MJPG)")
    parser.add_argument("--frames", type=int, default=60, help="number of delivered frames to measure, in [2, 600]")
    parser.add_argument("--warmup-frames", type=int, default=5)
    parser.add_argument("--read-timeout", type=float, default=3.0)
    parser.add_argument("--output", type=Path, required=True, help="new output directory; inside repository, use ignored outputs/")
    parser.add_argument("--roi", nargs=4, type=float, metavar=("X", "Y", "WIDTH", "HEIGHT"), help="normalized original-frame ROI")
    args = parser.parse_args(argv)
    if args.device_index < 0 or not 2 <= args.frames <= 600:
        parser.error("device index must be nonnegative and frames must be in [2, 600]")
    if args.width <= 0 or args.height <= 0:
        parser.error("requested width and height must be positive")
    if not 0 < args.fps <= 120:
        parser.error("requested FPS must be in (0, 120]")
    if not 0 <= args.warmup_frames <= 120:
        parser.error("warm-up frames must be in [0, 120]")
    if not 0.05 <= args.read_timeout <= 60:
        parser.error("read timeout must be in [0.05, 60] seconds")
    if len(args.fourcc) != 4 or not args.fourcc.isascii():
        parser.error("fourcc must contain exactly four ASCII characters")

    repo_root = Path(__file__).resolve().parents[1]
    try:
        output_path = _output_path(args.output, repo_root)
    except (OSError, ValueError) as exc:
        print(f"diagnostic refused: {exc}", file=sys.stderr)
        return 2

    source = OpenCVCameraSource(
        args.device_index,
        session_id=f"camera-diagnostic-{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}",
        backend=args.backend,
        requested_size=(args.width, args.height),
        requested_fps=args.fps,
        fourcc=args.fourcc,
        warmup_frames=args.warmup_frames,
        read_timeout_seconds=args.read_timeout,
    )
    opened_ns = time.monotonic_ns()
    packets = []
    delivery_delays_ms: list[float] = []
    source_return_ms: list[float] = []
    shutdown_error: str | None = None
    try:
        source.open()
        open_elapsed_ms = (time.monotonic_ns() - opened_ns) / 1_000_000
        for _ in range(args.frames):
            before_read_ns = time.monotonic_ns()
            packet = source.read()
            returned_ns = time.monotonic_ns()
            packets.append(packet)
            delivery_delays_ms.append(max(0.0, (returned_ns - packet.received_monotonic_ns) / 1_000_000))
            source_return_ms.append(max(0.0, (returned_ns - before_read_ns) / 1_000_000))
    except (SourceError, cv2.error, OSError, ValueError) as exc:
        print(f"camera diagnostic failed: {exc}", file=sys.stderr)
        return 3
    finally:
        try:
            source.close()
        except SourceError as exc:
            shutdown_error = str(exc)
            print(f"camera shutdown warning: {exc}", file=sys.stderr)

    if shutdown_error is not None:
        print("camera diagnostic failed: capture could not be confirmed stopped", file=sys.stderr)
        return 3

    if len(packets) < 2:
        print("camera diagnostic failed: fewer than two frames were captured", file=sys.stderr)
        return 3
    mode = source.diagnostics()
    intervals_s = [
        (packets[index].received_monotonic_ns - packets[index - 1].received_monotonic_ns) / 1_000_000_000
        for index in range(1, len(packets))
    ]
    positive_intervals = [interval for interval in intervals_s if interval > 0]
    delivered_fps = (len(packets) - 1) / sum(positive_intervals) if len(positive_intervals) == len(intervals_s) else None
    effective_fps = mode["effective_fps_host_measured"]
    final_packet = packets[-1]
    try:
        decoded = decode_frame(final_packet, FrameLimits())
        config = ProcessingConfig(roi=ROI(*args.roi) if args.roi else None)
        processed = process_frame(
            final_packet,
            config,
            FreshnessGuard(),
            receiver_now_monotonic_ns=time.monotonic_ns(),
        )
    except (ValueError, cv2.error) as exc:
        print(f"camera diagnostic failed: frame processing refused ({exc})", file=sys.stderr)
        return 3
    if not processed.valid or processed.image_bgr is None:
        print(f"camera diagnostic failed: preprocessing rejected frame ({processed.reason})", file=sys.stderr)
        return 3

    output_path.mkdir()
    if not cv2.imwrite(str(output_path / "original.png"), decoded.image_bgr):
        print("camera diagnostic failed: could not save original frame", file=sys.stderr)
        return 3
    if not cv2.imwrite(str(output_path / "processed.png"), processed.image_bgr):
        print("camera diagnostic failed: could not save processed ROI", file=sys.stderr)
        return 3
    if not cv2.imwrite(str(output_path / "comparison.png"), _comparison(decoded.image_bgr, processed.image_bgr)):
        print("camera diagnostic failed: could not save frame comparison", file=sys.stderr)
        return 3

    actual = mode["actual"]
    exact_mode = bool(
        isinstance(actual, dict)
        and actual.get("width") == args.width
        and actual.get("height") == args.height
        and actual.get("fourcc", "").casefold() == args.fourcc.casefold()
    )
    report = {
        "device_identity": "not API-verified; owner must visually confirm the saved frame is the AUSDOM AW615",
        "device_index": args.device_index,
        "backend": args.backend,
        "requested_mode": mode["requested"],
        "reported_mode": actual,
        "capture_mode_matches_width_height_fourcc": exact_mode,
        "effective_fps_host_measured": effective_fps,
        "delivered_packet_fps_host_measured": delivered_fps,
        "requested_fps": args.fps,
        "open_plus_warmup_ms_host_measured": open_elapsed_ms,
        "frame_delivery_delay_ms_host_measured": {
            "mean": statistics.fmean(delivery_delays_ms),
            "max": max(delivery_delays_ms),
        },
        "source_read_return_ms_host_measured": {
            "mean": statistics.fmean(source_return_ms),
            "p95": sorted(source_return_ms)[min(len(source_return_ms) - 1, int(0.95 * len(source_return_ms)))],
        },
        "capture": mode,
        "sample_count": len(packets),
        "first_last_sequence": [packets[0].sequence, packets[-1].sequence],
        "decoded_dimensions": [decoded.width, decoded.height],
        "timestamp_origin": "host receipt after OpenCV read returned; no sensor timestamp",
        "focus_proxy_and_image_quality": {
            "before": _metrics(processed.before),
            "after": _metrics(processed.after),
        },
        "processing_profile": processed.profile,
        "roi_transform": None if processed.transform is None else {
            "source_width": processed.transform.source_width,
            "source_height": processed.transform.source_height,
            "crop_x": processed.transform.crop_x,
            "crop_y": processed.transform.crop_y,
            "output_width": processed.transform.output_width,
            "output_height": processed.transform.output_height,
        },
        "field_of_view": "NOT MEASURED; requires a known target and distance at the intended camera height",
        "physical_food_recognition": "NOT RUN",
    }
    (output_path / "report.json").write_text(
        json.dumps(report, sort_keys=True, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    print(json.dumps({"output": str(output_path), "capture_fps": effective_fps, "mode_match": exact_mode}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
