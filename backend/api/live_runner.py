"""Explicit, local-only entry point for a reviewed hardware deployment."""
import argparse
from dataclasses import asdict
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import sqlite3
from contextlib import closing

import uvicorn

from backend.acquisition.live import LiveHardware
from backend.acquisition.lan_scale import LanScaleLink, decode_device_secret
from backend.api.app import create_app
from backend.model_handoff import load_published_model_manifest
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
    model_ids = set(manifest.class_map.values())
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
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--trusted-root", required=True, type=Path)
    parser.add_argument("--manifest-sha256", required=True)
    parser.add_argument("--taxonomy-sha256", required=True)
    parser.add_argument("--approve-checkpoint-load", action="store_true", required=True)
    args = parser.parse_args()
    if not args.database.is_file() or args.camera_index < 0:
        parser.error("An initialized production database and explicit camera index are required")
    if not 1 <= args.http_port <= 65535:
        parser.error("--http-port must be in 1..65535")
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
    manifest = load_published_model_manifest(
        args.manifest, trusted_root=args.trusted_root,
        expected_manifest_sha256=args.manifest_sha256, expected_taxonomy_sha256=args.taxonomy_sha256,
    )
    if manifest.preprocessing_config_sha256 != processing_digest():
        parser.error("Published preprocessing differs from the local camera processing settings")
    try:
        missing = catalog_coverage(args.database, manifest)
    except (ValueError, sqlite3.Error):
        parser.error("Verify the production database and reviewed taxonomy before loading weights")
    print(f"Classes without verified nutrition ({len(missing)}): {', '.join(missing)}")
    hardware = LiveHardware.configured(
        port=args.port, device_id=args.device_id, camera_index=args.camera_index,
        backend=args.backend, requested_size=(1280, 720) if args.camera_size == "720p" else (1920, 1080),
        manifest=manifest, checkpoint_load_approved=args.approve_checkpoint_load,
        scale_transport=args.scale_transport, scale_link=scale_link,
    )
    app = create_app(
        args.database,
        hardware=hardware,
        scale_link=scale_link,
        allow_insecure_lan_demo=args.scale_transport == "wifi",
        lan_demo_subnet=args.lan_subnet if args.scale_transport == "wifi" else None,
    )
    uvicorn.run(app, host=bind_host, port=args.http_port, ws_max_size=1_048_576)


if __name__ == "__main__":
    main()
