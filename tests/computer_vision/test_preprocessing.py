from __future__ import annotations

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess
import sys
import cv2
import numpy as np
import pytest

from computer_vision.preprocessing.decode import FrameDecodeError, FrameLimits, FramePacket, decode_frame
from computer_vision.preprocessing.pipeline import (
    FreshnessGuard,
    ProcessingConfig,
    ROI,
    process_frame,
)


def jpeg_bytes(image_bgr: np.ndarray) -> bytes:
    ok, encoded = cv2.imencode(".jpg", image_bgr, [cv2.IMWRITE_JPEG_QUALITY, 96])
    assert ok
    return encoded.tobytes()


def packet(
    payload: bytes,
    *,
    encoding: str = "jpeg",
    width: int = 32,
    height: int = 24,
    sequence: int = 1,
    frame_id: str = "frame-1",
    received_ns: int = 1_000,
) -> FramePacket:
    return FramePacket(
        frame_id=frame_id,
        device_id="fixture-camera",
        session_id="session-1",
        event_id="event-1",
        sequence=sequence,
        captured_at=datetime(2026, 12, 6, tzinfo=timezone.utc),
        received_monotonic_ns=received_ns,
        encoding=encoding,
        payload=payload,
        expected_width=width,
        expected_height=height,
    )


def textured_frame(height: int = 24, width: int = 32) -> np.ndarray:
    y, x = np.indices((height, width))
    base = ((x * 11 + y * 7) % 180 + 30).astype(np.uint8)
    return cv2.cvtColor(base, cv2.COLOR_GRAY2BGR)


def test_decode_jpeg_returns_bgr_and_rejects_corrupt_or_wrong_dimensions() -> None:
    source = np.zeros((24, 32, 3), dtype=np.uint8)
    source[:] = (10, 80, 220)
    decoded = decode_frame(packet(jpeg_bytes(source)))
    assert decoded.image_bgr.dtype == np.uint8
    assert decoded.image_bgr.shape == (24, 32, 3)
    assert decoded.image_bgr[10, 10, 2] > decoded.image_bgr[10, 10, 0]
    with pytest.raises(FrameDecodeError, match="corrupt"):
        decode_frame(packet(b"not a jpeg"))
    with pytest.raises(FrameDecodeError, match="dimension"):
        decode_frame(packet(jpeg_bytes(source), width=31))


def test_decode_rejects_payload_and_decoded_dimension_limits() -> None:
    limits = FrameLimits(max_payload_bytes=8, max_width=64, max_height=64, max_pixels=4096)
    with pytest.raises(FrameDecodeError, match="payload"):
        decode_frame(packet(b"x" * 9), limits)
    huge = np.zeros((48, 48, 3), dtype=np.uint8)
    with pytest.raises(FrameDecodeError, match="dimensions"):
        decode_frame(packet(jpeg_bytes(huge), width=48, height=48), FrameLimits(max_width=32, max_height=32, max_pixels=1024))


@pytest.mark.parametrize(
    ("encoding", "payload"),
    [
        ("rgb565_le", bytes((0x00, 0xF8))),
        ("rgb565_be", bytes((0xF8, 0x00))),
    ],
)
def test_rgb565_requires_explicit_byte_order_and_decodes_rgb_word(encoding: str, payload: bytes) -> None:
    decoded = decode_frame(packet(payload, encoding=encoding, width=1, height=1))
    assert tuple(decoded.image_bgr[0, 0]) == (0, 0, 255)
    with pytest.raises(FrameDecodeError, match="length"):
        decode_frame(packet(payload[:-1], encoding=encoding, width=1, height=1))


def test_freshness_guard_rejects_duplicate_out_of_order_and_stale_frames() -> None:
    config = ProcessingConfig(max_frame_age_ns=100)
    guard = FreshnessGuard(max_streams=2, max_seen_frames=4)
    source = textured_frame()
    first = packet(jpeg_bytes(source), received_ns=950)
    assert process_frame(first, config, guard, receiver_now_monotonic_ns=1_000).valid
    duplicate = process_frame(first, config, guard, receiver_now_monotonic_ns=1_001)
    assert not duplicate.valid and duplicate.reason == "duplicate_frame"
    older = process_frame(packet(jpeg_bytes(source), sequence=1, frame_id="frame-older", received_ns=980), config, guard, receiver_now_monotonic_ns=1_001)
    assert not older.valid and older.reason == "out_of_order_sequence"
    stale = process_frame(packet(jpeg_bytes(source), sequence=2, frame_id="frame-stale", received_ns=800), config, guard, receiver_now_monotonic_ns=1_001)
    assert not stale.valid and stale.reason == "stale_frame"


def test_invalid_dark_frame_and_roi_return_no_image() -> None:
    dark = np.zeros((24, 32, 3), dtype=np.uint8)
    result = process_frame(packet(jpeg_bytes(dark)), ProcessingConfig(), FreshnessGuard(), 1_010)
    assert not result.valid
    assert result.image_bgr is None
    assert result.profile == "invalid"
    assert result.before is not None

    bad_roi = process_frame(
        packet(jpeg_bytes(textured_frame())),
        ProcessingConfig(roi=ROI(x=0.9, y=0.9, width=0.2, height=0.2)),
        FreshnessGuard(),
        1_010,
    )
    assert not bad_roi.valid and bad_roi.reason == "invalid_roi"
    assert bad_roi.image_bgr is None


def test_roi_crops_without_mutating_source_and_maps_box_back_to_original() -> None:
    source = textured_frame()
    source_copy = source.copy()
    result = process_frame(
        packet(jpeg_bytes(source)),
        ProcessingConfig(roi=ROI(x=0.25, y=0.25, width=0.5, height=0.5)),
        FreshnessGuard(),
        1_010,
    )
    assert result.valid
    assert result.image_bgr.shape[:2] == (12, 16)
    assert np.array_equal(source, source_copy)
    assert result.transform.to_source_bbox((1, 2, 10, 8)) == (9, 8, 18, 14)


def test_selective_profiles_are_deterministic_and_preserve_input() -> None:
    source = textured_frame(96, 128)
    original = source.copy()
    low_light = np.clip(source.astype(np.float32) * 0.25, 0, 255).astype(np.uint8)
    noisy_rng = np.random.default_rng(42)
    noisy = np.clip(source.astype(np.int16) + noisy_rng.normal(0, 30, source.shape).astype(np.int16), 0, 255).astype(np.uint8)
    blurred = cv2.GaussianBlur(source, (9, 9), 3.0)

    standard_result = process_frame(packet(jpeg_bytes(source), width=128, height=96), ProcessingConfig(), FreshnessGuard(), 1_010)
    dark_result = process_frame(packet(jpeg_bytes(low_light), width=128, height=96, frame_id="dark"), ProcessingConfig(), FreshnessGuard(), 1_010)
    noisy_packet = packet(jpeg_bytes(noisy), width=128, height=96, frame_id="noisy")
    noisy_result = process_frame(noisy_packet, ProcessingConfig(), FreshnessGuard(), 1_010)
    noisy_again = process_frame(noisy_packet, ProcessingConfig(), FreshnessGuard(), 1_010)
    blur_result = process_frame(packet(jpeg_bytes(blurred), width=128, height=96, frame_id="blur"), ProcessingConfig(), FreshnessGuard(), 1_010)

    assert standard_result.profile == "standard"
    assert dark_result.profile == "low_light"
    assert noisy_result.profile == "noisy"
    assert blur_result.profile == "mild_blur"
    assert noisy_result.config_sha256 == noisy_again.config_sha256
    assert np.array_equal(noisy_result.image_bgr, noisy_again.image_bgr)
    assert np.array_equal(source, original)


def test_frame_metadata_requires_timezone_and_rgb565_requires_dimensions() -> None:
    with pytest.raises(ValueError, match="timezone"):
        FramePacket(
            frame_id="x", device_id="d", session_id="s", event_id="e", sequence=0,
            captured_at=datetime(2026, 1, 1), received_monotonic_ns=10,
            encoding="jpeg", payload=b"x", expected_width=1, expected_height=1,
        )
    with pytest.raises(FrameDecodeError, match="dimensions"):
        decode_frame(packet(b"\x00\x00", encoding="rgb565_le", width=None, height=1))


def test_diagnostic_script_writes_only_to_new_explicit_output(tmp_path: Path) -> None:
    workspace = Path(__file__).resolve().parents[2]
    image_path = tmp_path / "fixture.jpg"
    assert cv2.imwrite(str(image_path), textured_frame())
    output_path = tmp_path / "diagnostic"
    env = os.environ.copy()
    env.update(
        {
            "HF_HUB_OFFLINE": "1",
            "TRANSFORMERS_OFFLINE": "1",
            "ULTRALYTICS_OFFLINE": "true",
            "WANDB_DISABLED": "true",
            "DO_NOT_TRACK": "1",
        }
    )
    completed = subprocess.run(
        [
            sys.executable,
            str(workspace / "scripts" / "diagnose-frame.py"),
            "--image",
            str(image_path),
            "--output",
            str(output_path),
        ],
        cwd=workspace,
        env=env,
        capture_output=True,
        text=True,
        timeout=15,
        check=False,
    )
    assert completed.returncode == 0, completed.stderr
    report = json.loads((output_path / "report.json").read_text(encoding="utf-8"))
    assert report["profile"] == "standard"
    assert report["physical_latency_verified"] is False
    assert report["detector_benefit_measured"] is False
    assert (output_path / "original.png").is_file()
    assert (output_path / "processed.png").is_file()
    assert (output_path / "comparison.png").is_file()
