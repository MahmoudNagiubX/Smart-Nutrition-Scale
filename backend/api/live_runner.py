"""Explicit, local-only entry point for a reviewed hardware deployment."""
import argparse
from dataclasses import asdict
import hashlib
import ipaddress
import json
import math
import os
from pathlib import Path
import sqlite3
from contextlib import closing

import uvicorn

from backend.acquisition.live import LiveHardware
from backend.acquisition.lan_scale import LanScaleLink, decode_device_secret
from backend.api.app import create_app
from backend.model_handoff import (
    ModelManifestError,
    build_approved_assisted_demo_detector,
    build_approved_oiv7_demo_runtime,
    load_published_model_manifest,
)
from computer_vision.preprocessing.pipeline import ProcessingConfig


def processing_digest():
    data = json.dumps(asdict(ProcessingConfig()), sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(data.encode()).hexdigest()


def catalog_coverage(database, manifest):
    """Check exact model IDs against a reviewed taxonomy without modifying the database."""
    uri = database.resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as connection:
        rows = connection.execute(
            "SELECT f.food_id, n.source_record_id FROM taxonomy_foods f "
            "JOIN taxonomies t ON f.version=t.version AND f.source_mode=t.source_mode "
            "LEFT JOIN nutrition_records n ON n.food_id=f.food_id AND n.source_mode=f.source_mode "
            "AND n.verified=1 AND n.is_current=1 "
            "WHERE f.source_mode='production' AND f.version=? AND t.reviewed_by IS NOT NULL",
            (manifest.taxonomy_version,),
        ).fetchall()
    active_class_ids = getattr(manifest, "allowed_class_ids", None)
    class_ids = active_class_ids if active_class_ids is not None else manifest.class_map.keys()
    model_ids = {manifest.class_map[class_id] for class_id in class_ids}
    records = dict(rows)
    if not model_ids or model_ids - records.keys():
        raise ValueError("Published model IDs are missing from the reviewed production taxonomy")
    return sorted(food_id for food_id in model_ids if not records[food_id])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", required=True, type=Path)
    parser.add_argument("--scale-transport", choices=("wifi", "usb"), required=True,
                        help="Select Wi-Fi LAN scale or explicit USB fallback; no automatic fallback")
    parser.add_argument("--port", help="Explicit USB COM port; required only with --scale-transport usb")
    parser.add_argument("--device-id", required=True)
    parser.add_argument("--lan-demo-http", action="store_true",
                        help="Allow HTTP only from the explicitly configured private IPv4 subnet")
    parser.add_argument("--lan-bind-host", help="The laptop's explicit private Wi-Fi IPv4 address")
    parser.add_argument("--lan-subnet", help="The phone/scale private Wi-Fi CIDR, e.g. 192.168.1.0/24")
    parser.add_argument("--http-port", type=int, default=8000)
    parser.add_argument("--device-secret-env", default="SMARTNUTRI_SCALE_SECRET",
                        help="Environment variable containing the paired device's 64-character HMAC key")
    parser.add_argument("--camera-index", required=True, type=int)
    parser.add_argument("--camera-size", choices=("720p", "1080p"), default="1080p")
    parser.add_argument("--backend", required=True, choices=["dshow", "msmf"])
    parser.add_argument("--change-threshold-g", type=float, default=5.0)
    parser.add_argument("--stability-tolerance-g", type=float, default=2.0)
    parser.add_argument("--stability-window-seconds", type=float, default=7.0)
    parser.add_argument("--stabilization-timeout-seconds", type=float, default=30.0)
    model_source = parser.add_mutually_exclusive_group(required=True)
    model_source.add_argument("--manifest", type=Path,
                              help="strict published production model handoff")
    model_source.add_argument("--assisted-demo", action="store_true",
                              help="fixed local approved demo model; user confirmation remains mandatory")
    parser.add_argument("--trusted-root", type=Path)
    parser.add_argument("--manifest-sha256")
    parser.add_argument("--taxonomy-sha256")
    parser.add_argument("--approve-checkpoint-load", action="store_true",
                        help="explicitly approve loading the published production checkpoint")
    parser.add_argument("--approve-assisted-demo-model", action="store_true",
                        help="explicitly approve the fixed local assisted-demo checkpoint")
    parser.add_argument("--detector-profile", choices=("yolo26s-fixed14", "yolov8m-oiv7"),
                        help="choose the local assisted-demo model; default keeps the approved YOLO26s fallback")
    args = parser.parse_args()
    if not args.database.is_file() or args.camera_index < 0:
        parser.error("An initialized production database and explicit camera index are required")
    if not 1 <= args.http_port <= 65535:
        parser.error("--http-port must be in 1..65535")
    if (not math.isfinite(args.change_threshold_g) or not math.isfinite(args.stability_tolerance_g)
            or not math.isfinite(args.stability_window_seconds)
            or not math.isfinite(args.stabilization_timeout_seconds)
            or args.change_threshold_g <= 0 or args.stability_tolerance_g < 0
            or args.stability_window_seconds <= 0
            or args.stabilization_timeout_seconds < args.stability_window_seconds):
        parser.error("scan thresholds must be positive, tolerance nonnegative, and timeout at least the stability window")
    scale_link = None
    bind_host = "127.0.0.1"
    if args.scale_transport == "usb":
        if not args.port or args.lan_demo_http or args.lan_bind_host or args.lan_subnet:
            parser.error("USB mode requires --port and does not accept LAN demo bind options")
    else:
        if args.port:
            parser.error("Wi-Fi mode does not accept a USB COM port")
        if not args.lan_demo_http or not args.lan_bind_host or not args.lan_subnet:
            parser.error("Wi-Fi mode requires --lan-demo-http, --lan-bind-host and --lan-subnet")
        try:
            bind_address = ipaddress.ip_address(args.lan_bind_host)
            network = ipaddress.ip_network(args.lan_subnet, strict=False)
        except ValueError:
            parser.error("LAN bind host and subnet must be valid IP/CIDR values")
        if bind_address.version != 4 or network.version != 4 or not network.is_private or bind_address not in network:
            parser.error("LAN bind host must be an IPv4 address inside the explicit private IPv4 subnet")
        secret_hex = os.environ.get(args.device_secret_env, "")
        try:
            device_secret = decode_device_secret(secret_hex)
        except ValueError as exc:
            parser.error(f"{args.device_secret_env} must contain the provisioned 64-character device HMAC key: {exc}")
        scale_link = LanScaleLink(args.device_id, device_secret, paired_check=lambda: False)
        bind_host = str(bind_address)
    if args.assisted_demo:
        if not args.approve_assisted_demo_model:
            parser.error("--assisted-demo requires --approve-assisted-demo-model")
        if args.approve_checkpoint_load or args.trusted_root or args.manifest_sha256 or args.taxonomy_sha256:
            parser.error("assisted-demo mode uses its pinned local profile; do not pass published-manifest options")
        try:
            if args.detector_profile == "yolov8m-oiv7":
                assisted_detector, processing = build_approved_oiv7_demo_runtime(
                    checkpoint_load_approved=True, scan_session_active=False
                )
                manifest = assisted_detector
            else:
                manifest = build_approved_assisted_demo_detector(
                    checkpoint_load_approved=True, scan_session_active=False
                )
                assisted_detector = manifest
                processing = ProcessingConfig()
        except (ModelManifestError, OSError, ValueError) as exc:
            parser.error(f"approved assisted-demo model is unavailable: {exc}")
        model_contract = manifest
        published_manifest = None
    else:
        if args.approve_assisted_demo_model or args.detector_profile:
            parser.error("assisted-demo approval and detector profile are valid only with --assisted-demo")
        if not args.trusted_root or not args.manifest_sha256 or not args.taxonomy_sha256:
            parser.error("published mode requires --trusted-root, --manifest-sha256 and --taxonomy-sha256")
        if not args.approve_checkpoint_load:
            parser.error("published mode requires --approve-checkpoint-load")
        manifest = load_published_model_manifest(
            args.manifest, trusted_root=args.trusted_root,
            expected_manifest_sha256=args.manifest_sha256, expected_taxonomy_sha256=args.taxonomy_sha256,
        )
        if manifest.preprocessing_config_sha256 != processing_digest():
            parser.error("Published preprocessing differs from the local camera processing settings")
        model_contract = manifest
        published_manifest = manifest
        assisted_detector = None
        processing = ProcessingConfig()
    try:
        missing = catalog_coverage(args.database, model_contract)
    except (ValueError, sqlite3.Error):
        parser.error("Verify the production database and reviewed taxonomy before loading weights")
    print(f"Classes without verified nutrition ({len(missing)}): {', '.join(missing)}")
    hardware = LiveHardware.configured(
        port=args.port, device_id=args.device_id, camera_index=args.camera_index,
        backend=args.backend, requested_size=(1280, 720) if args.camera_size == "720p" else (1920, 1080),
        manifest=published_manifest,
        checkpoint_load_approved=args.approve_checkpoint_load or args.approve_assisted_demo_model,
        scale_transport=args.scale_transport, scale_link=scale_link, approved_detector=assisted_detector,
        processing=processing,
    )
    app = create_app(
        args.database,
        detector=hardware.detector,
        frame_processing=processing,
        hardware=hardware,
        scale_link=scale_link,
        live_scan_options={
            "change_threshold_g": args.change_threshold_g,
            "stability_tolerance_g": args.stability_tolerance_g,
            "stability_window_seconds": args.stability_window_seconds,
            "stabilization_timeout_seconds": args.stabilization_timeout_seconds,
        },
        allow_insecure_lan_demo=args.scale_transport == "wifi",
        lan_demo_subnet=args.lan_subnet if args.scale_transport == "wifi" else None,
    )
    uvicorn.run(app, host=bind_host, port=args.http_port, ws_max_size=1_048_576)


if __name__ == "__main__":
    main()
