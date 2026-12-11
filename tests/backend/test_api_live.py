from __future__ import annotations

import asyncio
import socket
from threading import Thread
import time

import httpx
import uvicorn

from backend.api.app import create_app


def test_loopback_uvicorn_startup_auth_and_openapi(tmp_path):
    app = create_app(tmp_path / "smartnutri-production-live.sqlite3")
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    listener.bind(("127.0.0.1", 0))
    listener.listen(128)
    port = listener.getsockname()[1]
    server = uvicorn.Server(
        uvicorn.Config(
            app,
            log_level="critical",
            access_log=False,
            ws_max_size=1_048_576,
            lifespan="on",
        )
    )
    thread = Thread(target=lambda: asyncio.run(server.serve(sockets=[listener])), daemon=True)
    thread.start()
    try:
        deadline = time.monotonic() + 10
        while not server.started and thread.is_alive() and time.monotonic() < deadline:
            time.sleep(0.02)
        assert server.started, "Uvicorn did not start on the pre-bound loopback socket"

        with httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=5) as client:
            health = client.get("/api/v1/health")
            assert health.status_code == 200
            assert health.json() == {
                "api": "available",
                "mode": "production",
                "host": "loopback",
                "camera": "not_configured",
                "scale": "not_configured",
                "detector": "model_not_ready",
            }
            registration = client.post(
                "/api/v1/auth/register",
                json={"email": "live@example.com", "password": "correct horse battery staple"},
            )
            assert registration.status_code == 202
            login = client.post(
                "/api/v1/auth/login",
                json={"email": "live@example.com", "password": "correct horse battery staple"},
            )
            assert login.status_code == 200
            token = login.json()["access_token"]
            me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
            assert me.status_code == 200 and me.json()["email"] == "live@example.com"
            schema = client.get("/openapi.json")
            assert schema.status_code == 200
            assert "/api/v1/sessions/{session_id}/observations" in schema.json()["paths"]
    finally:
        server.should_exit = True
        thread.join(timeout=10)
        listener.close()
        assert not thread.is_alive(), "Uvicorn loopback service did not shut down cleanly"
