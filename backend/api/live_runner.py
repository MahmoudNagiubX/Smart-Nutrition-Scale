"""Explicit, local-only entry point for a reviewed hardware deployment."""
import argparse
from dataclasses import asdict
import hashlib
import json
from pathlib import Path
import sqlite3
from contextlib import closing

import uvicorn

from backend.acquisition.live import LiveHardware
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
    parser.add_argument("--port", required=True, help="Explicit USB COM port")
    parser.add_argument("--device-id", required=True)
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
    )
    app = create_app(args.database, hardware=hardware)
    uvicorn.run(app, host="127.0.0.1", port=8000, ws_max_size=1_048_576)


if __name__ == "__main__":
    main()
