"""Loopback-only, persistent fixture API for the native app demo."""

from __future__ import annotations

from pathlib import Path

import uvicorn
from fastapi import FastAPI

from backend.api.app import create_app
from backend.nutrition.usda_catalog import USDA_CATALOG_VERSION, install_usda_catalog


def create_fixture_app(database_path: str | Path | None = None) -> FastAPI:
    workspace = Path(__file__).resolve().parents[2]
    path = (
        Path(database_path)
        if database_path is not None
        else workspace / "outputs" / "fixture-api" / "smartnutri-fixture.sqlite3"
    )
    app = create_app(
        path,
        source_mode="fixture",
        allow_insecure_test_transport=True,
    )
    install_usda_catalog(
        app.state.meals,
        taxonomy_version=USDA_CATALOG_VERSION,
        source_mode="fixture",
    )
    return app


def main() -> None:
    uvicorn.run(
        create_fixture_app(),
        host="127.0.0.1",
        port=8765,
        ws_max_size=1_048_576,
        log_level="info",
    )


if __name__ == "__main__":
    main()
