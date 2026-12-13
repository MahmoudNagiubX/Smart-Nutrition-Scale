from __future__ import annotations

import json

from fastapi.testclient import TestClient

from backend.acquisition.lan_scale import LanScaleLink, telemetry_signature
from backend.api.app import create_app


DEVICE_ID = "scale-0123456789ab"
SECRET = bytes(range(32))


def _account(client: TestClient) -> str:
    client.post(
        "/api/v1/auth/register",
        json={"email": "lan-scale@example.com", "password": "correct horse battery staple"},
    )
    login = client.post(
        "/api/v1/auth/login",
        json={"email": "lan-scale@example.com", "password": "correct horse battery staple"},
    )
    return login.json()["access_token"]


def _body() -> bytes:
    return json.dumps(
        {
            "schema_version": 1,
            "device_id": DEVICE_ID,
            "boot_id": "boot-lan",
            "sequence": 1,
            "device_monotonic_ms": 100,
            "raw_counts": 39540,
            "filtered_counts": 39540.0,
            "calibrated_grams": 100.0,
            "stability_state": "stable",
            "calibration_status": "valid",
            "calibration_version": "cal-1",
            "tare_status": "not_tared",
            "status": "ok",
            "error": None,
        },
        separators=(",", ":"),
    ).encode("ascii")


def test_lan_pairing_gates_challenge_and_authenticated_telemetry(tmp_path):
    link = LanScaleLink(DEVICE_ID, SECRET, paired_check=lambda: False)
    app = create_app(
        tmp_path / "smartnutri-production-lan.sqlite3",
        scale_link=link,
        allow_insecure_test_transport=True,
        allow_insecure_lan_demo=True,
        lan_demo_subnet="192.168.1.0/24",
    )
    with TestClient(app) as client:
        assert client.get("/api/v1/scale/challenge", params={"device_id": DEVICE_ID}).status_code == 409
        assert client.get("/api/v1/scale/challenge", params={"device_id": "scale-ffffffffffff"}).status_code == 404
        token = _account(client)
        headers = {"Authorization": f"Bearer {token}"}
        paired = client.post("/api/v1/devices", headers=headers, json={"device_id": DEVICE_ID})
        assert paired.status_code == 200
        assert paired.json()["state"] == "offline"
        challenge = client.get("/api/v1/scale/challenge", params={"device_id": DEVICE_ID})
        assert challenge.status_code == 200
        nonce = challenge.json()["nonce"]
        body = _body()
        signature = telemetry_signature(SECRET, nonce, DEVICE_ID, "", "", body)
        sent = client.post(
            "/api/v1/scale/telemetry",
            content=body,
            headers={
                "X-SN-Device-Id": DEVICE_ID,
                "X-SN-Nonce": nonce,
                "X-SN-Signature": signature,
                "Content-Type": "application/json",
            },
        )
        assert sent.status_code == 200
        assert len(sent.headers["x-sn-response-signature"]) == 64
        assert sent.json()["command"] is None
        health = client.get("/api/v1/health")
        assert health.json()["host"] == "lan_demo"
        assert health.json()["scale"] == "ready"


def test_wrong_hmac_and_duplicate_messages_cannot_refresh_scale_state(tmp_path):
    link = LanScaleLink(DEVICE_ID, SECRET, paired_check=lambda: True)
    app = create_app(
        tmp_path / "smartnutri-production-lan-replay.sqlite3",
        scale_link=link,
        allow_insecure_test_transport=True,
        allow_insecure_lan_demo=True,
        lan_demo_subnet="192.168.1.0/24",
    )
    with TestClient(app) as client:
        token = _account(client)
        paired = client.post(
            "/api/v1/devices",
            headers={"Authorization": f"Bearer {token}"},
            json={"device_id": DEVICE_ID},
        )
        assert paired.status_code == 200
        nonce = client.get("/api/v1/scale/challenge", params={"device_id": DEVICE_ID}).json()["nonce"]
        body = _body()
        headers = {
            "X-SN-Device-Id": DEVICE_ID,
            "X-SN-Nonce": nonce,
            "X-SN-Signature": "0" * 64,
            "Content-Type": "application/json",
        }
        assert client.post("/api/v1/scale/telemetry", content=body, headers=headers).status_code == 401
        signature = telemetry_signature(SECRET, nonce, DEVICE_ID, "", "", body)
        headers["X-SN-Signature"] = signature
        assert client.post("/api/v1/scale/telemetry", content=body, headers=headers).status_code == 200
        next_nonce = client.get("/api/v1/scale/challenge", params={"device_id": DEVICE_ID}).json()["nonce"]
        headers["X-SN-Nonce"] = next_nonce
        headers["X-SN-Signature"] = telemetry_signature(SECRET, next_nonce, DEVICE_ID, "", "", body)
        assert client.post("/api/v1/scale/telemetry", content=body, headers=headers).status_code == 422
