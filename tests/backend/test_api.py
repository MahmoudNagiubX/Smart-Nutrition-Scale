from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

from backend.api.app import create_app
from backend.api.rate_limit import LoginThrottle
from backend.nutrition.records import NutritionRecord
from computer_vision.detection.contracts import Detection


UTC = timezone.utc
BASE = datetime(2026, 12, 6, 10, 0, tzinfo=UTC)
PASSWORD = "correct horse battery staple"


@pytest.fixture
def api(tmp_path):
    app = create_app(
        tmp_path / "smartnutri-fixture-api.sqlite3",
        source_mode="fixture",
        allow_insecure_test_transport=True,
        login_throttle=LoginThrottle(maximum_failures=5, window_seconds=60),
    )
    with TestClient(app) as client:
        yield app, client


def _account(client: TestClient, email: str = "owner@example.com") -> str:
    registered = client.post("/api/v1/auth/register", json={"email": email, "password": PASSWORD})
    assert registered.status_code == 202
    assert "access_token" not in registered.text
    session = client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    assert session.status_code == 200
    return session.json()["access_token"]


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _weight(sequence: int, grams: float, seconds: float) -> dict[str, object]:
    at = BASE + timedelta(seconds=seconds)
    return {
        "schema_version": 1,
        "device_id": "scale-1",
        "boot_id": "scale-boot-1",
        "sequence": sequence,
        "device_monotonic_ms": sequence * 500,
        "host_received_at": at.isoformat().replace("+00:00", "Z"),
        "raw_counts": int(grams * 100),
        "filtered_counts": float(grams * 100),
        "calibrated_grams": grams,
        "stability_state": "stable",
        "calibration_status": "valid",
        "calibration_version": "fixture-cal-v1",
        "tare_status": "tared",
        "status": "ok",
        "error": None,
    }


def _frame(sequence: int, seconds: float, *, apple: bool = False) -> dict[str, object]:
    at = BASE + timedelta(seconds=seconds)
    frame_id = f"camera-boot-1:{sequence}"
    detections = []
    if apple:
        detections.append(
            {
                "canonical_food_id": "apple",
                "bbox_xyxy": [20, 20, 80, 80],
                "score": 0.95,
                "frame_id": frame_id,
                "captured_at": at.isoformat().replace("+00:00", "Z"),
            }
        )
    return {
        "camera_id": "camera-1",
        "boot_id": "camera-boot-1",
        "sequence": sequence,
        "frame_id": frame_id,
        "captured_at": at.isoformat().replace("+00:00", "Z"),
        "width": 200,
        "height": 200,
        "quality_status": "accepted",
        "detections": detections,
    }


def _register_food(app) -> None:
    app.state.meals.register_taxonomy("fixture-taxonomy-v1", ("apple",), source_mode="fixture")
    app.state.meals.import_nutrition_record(
        NutritionRecord(
            food_id="apple",
            version="fixture-nutrition-v1",
            source="fixture",
            source_record_id="fixture:apple-1",
            nutrients_per_100g={"energy_kcal": Decimal("52"), "protein_g": Decimal("0.3")},
            verified=True,
        ),
        evidence_verified=True,
    )


def _start_and_tare(client: TestClient, token: str) -> dict[str, object]:
    headers = _auth(token)
    device = client.post("/api/v1/devices", headers=headers, json={"device_id": "scale-1"})
    assert device.status_code == 200
    started = client.post(
        "/api/v1/sessions",
        headers=headers,
        json={
            "device_id": "scale-1",
            "session_id": "session-1",
            "taxonomy_version": "fixture-taxonomy-v1",
            "idempotency_key": "start-1",
            "started_at": BASE.isoformat().replace("+00:00", "Z"),
        },
    )
    assert started.status_code == 200, started.text
    tare_body = {
        "event_id": "tare-1",
        "idempotency_key": "tare-1",
        "expected_revision": 1,
        "weight": _weight(1, 0, 1),
        "empty_plate_verified": True,
        "tare_acknowledged": True,
    }
    tared = client.post("/api/v1/sessions/session-1/tare", headers=headers, json=tare_body)
    assert tared.status_code == 200, tared.text
    assert tared.json()["tare_acknowledged"] is True
    return tare_body


def _observation_body(expected_revision: int = 2) -> dict[str, object]:
    return {
        "event_id": "add-apple-1",
        "idempotency_key": "add-apple-1",
        "device_id": "scale-1",
        "expected_revision": expected_revision,
        "before_weight": _weight(2, 0, 2),
        "capture_weights": [_weight(3, 100, 3), _weight(4, 100, 4)],
        "after_weight": _weight(5, 100, 6),
        "before_frames": [_frame(1, 2.1), _frame(2, 2.2)],
        "after_frames": [_frame(3, 4.5, apple=True), _frame(4, 4.7, apple=True)],
    }


def test_authentication_throttle_generic_errors_revocation_and_openapi(api):
    _app, client = api
    bad_a = client.post("/api/v1/auth/login", json={"email": "owner@example.com", "password": "bad-password"})
    bad_b = client.post("/api/v1/auth/login", json={"email": "owner@example.com", "password": "wrong-password"})
    assert bad_a.status_code == bad_b.status_code == 401
    assert bad_a.json() == bad_b.json() == {"code": "unauthorized", "message": "Invalid or expired credentials.", "current_revision": None}

    token = _account(client)
    assert client.get("/api/v1/auth/me", headers=_auth(token)).json()["email"] == "owner@example.com"
    assert client.get("/openapi.json").status_code == 200
    paths = client.get("/openapi.json").json()["paths"]
    assert "/api/v1/auth/login" in paths and "/api/v1/sessions/{session_id}/observations" in paths

    logout = client.post("/api/v1/auth/logout", headers=_auth(token))
    assert logout.status_code == 204
    assert client.get("/api/v1/auth/me", headers=_auth(token)).status_code == 401


def test_registration_and_login_failures_do_not_echo_submitted_password(api):
    _app, client = api
    secret = "z" * 1025
    response = client.post("/api/v1/auth/login", json={"email": "owner@example.com", "password": secret})
    assert response.status_code == 422
    assert secret not in response.text
    created = client.post("/api/v1/auth/register", json={"email": "owner@example.com", "password": PASSWORD})
    duplicate = client.post("/api/v1/auth/register", json={"email": "owner@example.com", "password": PASSWORD})
    assert created.status_code == duplicate.status_code == 202
    assert created.json() == duplicate.json()


def test_display_name_round_trips_through_registration_login_and_me(api):
    _app, client = api
    registered = client.post(
        "/api/v1/auth/register",
        json={
            "email": "karim@example.com",
            "password": PASSWORD,
            "display_name": "  Karim Nagiub  ",
        },
    )
    assert registered.status_code == 202

    signed_in = client.post(
        "/api/v1/auth/login",
        json={"email": "karim@example.com", "password": PASSWORD},
    )
    assert signed_in.status_code == 200
    token = signed_in.json()["access_token"]
    assert signed_in.json()["user"]["display_name"] == "Karim Nagiub"
    profile = client.get("/api/v1/auth/me", headers=_auth(token))
    assert profile.status_code == 200
    assert profile.json()["display_name"] == "Karim Nagiub"


def test_login_throttle_is_bounded_and_uses_retry_after(tmp_path):
    app = create_app(
        tmp_path / "smartnutri-fixture-throttle.sqlite3",
        source_mode="fixture",
        allow_insecure_test_transport=True,
        login_throttle=LoginThrottle(maximum_failures=2, window_seconds=60, maximum_keys=8),
    )
    with TestClient(app) as client:
        for _ in range(2):
            assert client.post("/api/v1/auth/login", json={"email": "x@example.com", "password": "wrong"}).status_code == 401
        limited = client.post("/api/v1/auth/login", json={"email": "x@example.com", "password": "wrong"})
        assert limited.status_code == 429
        assert int(limited.headers["Retry-After"]) > 0
        assert len(app.state.login_throttle._failures) <= 8


def test_expired_api_token_is_rejected(tmp_path):
    class Clock:
        now = BASE

        def __call__(self):
            return self.now

    clock = Clock()
    app = create_app(
        tmp_path / "smartnutri-fixture-expiry.sqlite3",
        source_mode="fixture",
        allow_insecure_test_transport=True,
        session_ttl_seconds=1,
        auth_clock=clock,
    )
    with TestClient(app) as client:
        token = _account(client)
        clock.now += timedelta(seconds=2)
        assert client.get("/api/v1/auth/me", headers=_auth(token)).status_code == 401


def test_authenticated_fixture_meal_slice_history_goals_and_user_isolation(api):
    app, client = api
    token = _account(client)
    _register_food(app)
    _start_and_tare(client, token)

    goals = client.put(
        "/api/v1/goals",
        headers=_auth(token),
        json={
            "timezone_name": "Africa/Cairo",
            "energy_kcal": 2000,
            "protein_g": 100,
            "carbohydrate_g": None,
            "fat_g": None,
            "fiber_g": 25,
            "sodium_mg": None,
        },
    )
    assert goals.status_code == 200
    assert goals.json()["configured"] is True
    assert goals.json()["carbohydrate_g"] is None

    catalog = client.get("/api/v1/catalog?query=apple", headers=_auth(token))
    assert catalog.status_code == 200
    assert catalog.json()[0]["source_record_id"] == "fixture:apple-1"

    current = client.get("/api/v1/sessions/current", headers=_auth(token))
    assert current.status_code == 200 and current.json()["revision"] == 2
    event = client.post(
        "/api/v1/sessions/session-1/observations",
        headers=_auth(token),
        json=_observation_body(),
    )
    assert event.status_code == 200, event.text
    assert event.json()["revision"] == 3
    assert event.json()["attributed_mass_g"] == {"apple": 100.0}
    assert event.json()["ingredients"]["apple"]["mass_g"] == 100.0
    assert event.json()["ingredients"]["apple"]["nutrition_version"] == "fixture-nutrition-v1"
    assert event.json()["ingredients"]["apple"]["nutrients_total"]["energy_kcal"] == 52.0
    assert event.json()["nutrient_totals"]["energy_kcal"] == 52.0
    assert event.json()["nutrition_complete"] is False

    stale = client.post(
        "/api/v1/sessions/session-1/tare",
        headers=_auth(token),
        json={
            "event_id": "tare-stale",
            "idempotency_key": "tare-stale",
            "expected_revision": 1,
            "weight": _weight(6, 0, 7),
            "empty_plate_verified": True,
            "tare_acknowledged": True,
        },
    )
    assert stale.status_code == 409
    assert stale.json()["current_revision"] == 3

    save_body = {
        "save_id": "meal-1",
        "idempotency_key": "save-1",
        "expected_revision": 3,
        "saved_at": (BASE + timedelta(minutes=1)).isoformat().replace("+00:00", "Z"),
        "timezone_name": "Africa/Cairo",
    }
    saved = client.post("/api/v1/sessions/session-1/save", headers=_auth(token), json=save_body)
    repeated = client.post("/api/v1/sessions/session-1/save", headers=_auth(token), json=save_body)
    assert saved.status_code == repeated.status_code == 200
    assert saved.json() == repeated.json()
    assert saved.json()["ingredients"]["apple"]["source_record_id"] == "fixture:apple-1"
    assert saved.json()["nutrient_totals"]["energy_kcal"] == 52.0

    second_token = _account(client, "other@example.com")
    assert client.get("/api/v1/sessions/session-1", headers=_auth(second_token)).status_code == 404
    assert client.get("/api/v1/meals/meal-1", headers=_auth(second_token)).status_code == 404
    other_device = client.post("/api/v1/devices", headers=_auth(second_token), json={"device_id": "scale-1"})
    assert other_device.status_code == 404

    diary = client.get("/api/v1/diary", headers=_auth(token))
    assert diary.status_code == 200 and [item["meal_id"] for item in diary.json()] == ["meal-1"]
    daily = client.get(
        "/api/v1/diary/daily?local_day=2026-12-06&timezone=Africa%2FCairo",
        headers=_auth(token),
    )
    assert daily.status_code == 200 and daily.json()["meal_count"] == 1
    assert daily.json()["nutrient_totals"]["energy_kcal"] == 52.0

    edited = client.patch(
        "/api/v1/meals/meal-1",
        headers=_auth(token),
        json={
            "correction_id": "correction-1",
            "idempotency_key": "edit-1",
            "expected_revision": 1,
            "edited_at": (BASE + timedelta(minutes=2)).isoformat().replace("+00:00", "Z"),
            "ingredients_g": {"apple": 100},
        },
    )
    assert edited.status_code == 200 and edited.json()["revision"] == 2
    deleted = client.request(
        "DELETE",
        "/api/v1/meals/meal-1",
        headers=_auth(token),
        json={
            "deletion_id": "deletion-1",
            "idempotency_key": "delete-1",
            "expected_revision": 2,
            "deleted_at": (BASE + timedelta(minutes=3)).isoformat().replace("+00:00", "Z"),
        },
    )
    assert deleted.status_code == 200 and deleted.json()["is_deleted"] is True
    assert client.get("/api/v1/diary", headers=_auth(token)).json() == []


def test_api_partial_event_resolution_keeps_the_remaining_signed_mass(api):
    app, client = api
    token = _account(client)
    _register_food(app)
    _start_and_tare(client, token)

    observation = _observation_body()
    observation.update(
        event_id="ambiguous-food-addition",
        idempotency_key="ambiguous-food-addition",
        after_frames=[_frame(3, 4.5), _frame(4, 4.7)],
    )
    pending = client.post(
        "/api/v1/sessions/session-1/observations",
        headers=_auth(token),
        json=observation,
    )
    assert pending.status_code == 200
    assert pending.json()["status"] == "review_required"
    assert pending.json()["unresolved_mass_g"] == 100.0

    first_resolution = client.post(
        "/api/v1/sessions/session-1/events/ambiguous-food-addition/resolution",
        headers=_auth(token),
        json={
            "food_id": "apple",
            "resolution_id": "resolution-apple-35",
            "idempotency_key": "resolution-apple-35",
            "expected_revision": pending.json()["revision"],
            "resolved_at": (BASE + timedelta(minutes=1)).isoformat().replace("+00:00", "Z"),
            "assigned_mass_g": 35,
        },
    )
    assert first_resolution.status_code == 200, first_resolution.text
    assert first_resolution.json()["status"] == "review_required"
    assert first_resolution.json()["net_mass_g"] == 100.0
    assert first_resolution.json()["unresolved_mass_g"] == 65.0
    assert first_resolution.json()["attributed_mass_g"] == {"apple": 35.0}

    events = client.get(
        "/api/v1/sessions/session-1/events?after_revision=0",
        headers=_auth(token),
    )
    assert events.status_code == 200
    event_by_id = {event["event_id"]: event for event in events.json()}
    assert event_by_id["ambiguous-food-addition"]["status"] == "unresolved"
    assert event_by_id["ambiguous-food-addition"]["delta_mass_g"] == 65.0
    assert event_by_id["resolution-apple-35"]["delta_mass_g"] == 35.0
    assert event_by_id["resolution-apple-35"]["resolves_event_id"] == "ambiguous-food-addition"


def test_websocket_auth_event_order_and_reconnect_snapshot(api):
    app, client = api
    token = _account(client)
    _register_food(app)
    _start_and_tare(client, token)

    with client.websocket_connect("/api/v1/ws/sessions/session-1", headers=_auth(token)) as socket:
        initial = socket.receive_json()
        assert initial["type"] == "snapshot" and initial["revision"] == 2
        result = client.post(
            "/api/v1/sessions/session-1/observations",
            headers=_auth(token),
            json=_observation_body(),
        )
        assert result.status_code == 200
        update = socket.receive_json()
        assert update["type"] == "event" and update["revision"] == 3

    with client.websocket_connect("/api/v1/ws/sessions/session-1", headers=_auth(token)) as socket:
        resumed = socket.receive_json()
        assert resumed["type"] == "snapshot" and resumed["revision"] == 3


def test_websocket_keeps_event_committed_during_poll(api, monkeypatch):
    app, client = api
    token = _account(client)
    _register_food(app)
    _start_and_tare(client, token)
    original = app.state.meals.event_history
    committed = False

    def event_history(*args, **kwargs):
        nonlocal committed
        batch = original(*args, **kwargs)
        if not committed:
            committed = True
            # Use an independent portal while the socket's poll is in progress.
            writer = TestClient(app)
            result = writer.post(
                "/api/v1/sessions/session-1/observations",
                headers=_auth(token), json=_observation_body(),
            )
            assert result.status_code == 200
        return batch

    monkeypatch.setattr(app.state.meals, "event_history", event_history)
    with client.websocket_connect("/api/v1/ws/sessions/session-1", headers=_auth(token)) as socket:
        assert socket.receive_json()["revision"] == 2
        update = socket.receive_json()
        assert update["type"] == "event" and update["revision"] == 3


def test_request_body_is_bounded_and_production_rejects_fixture_mode(api, tmp_path):
    _app, client = api
    assert client.get("/api/v1/health").json()["detector"] == "not_configured"
    too_large = client.post("/api/v1/auth/login", content=b"{" + b" " * (4 * 1024 * 1024))
    assert too_large.status_code == 413

    production = create_app(
        tmp_path / "smartnutri-production-test.sqlite3",
        allow_insecure_test_transport=True,
    )
    with TestClient(production) as production_client:
        health = production_client.get("/api/v1/health").json()
        assert health["mode"] == "production"
        assert health["detector"] == "model_not_ready"
        token = _account(production_client)
        response = production_client.post(
            "/api/v1/sessions",
            headers=_auth(token),
            json={
                "source_mode": "fixture",
                "device_id": "scale-1",
                "session_id": "session-1",
                "taxonomy_version": "fixture-taxonomy-v1",
                "idempotency_key": "start-1",
                "started_at": BASE.isoformat().replace("+00:00", "Z"),
            },
        )
        assert response.status_code == 422
        assert "fixture-taxonomy" not in response.text

        tare = production_client.post(
            "/api/v1/sessions/session-1/tare",
            headers=_auth(token),
            json={
                "event_id": "tare-1",
                "idempotency_key": "tare-1",
                "expected_revision": 1,
                "weight": _weight(1, 0, 1),
                "empty_plate_verified": True,
                "tare_acknowledged": True,
            },
        )
        assert tare.status_code == 503
        assert tare.json()["code"] == "source_unavailable"

        observation = production_client.post(
            "/api/v1/sessions/session-1/observations",
            headers=_auth(token),
            json=_observation_body(),
        )
        assert observation.status_code == 503
        assert observation.json()["code"] == "source_unavailable"


def test_health_reports_local_checkpoint_when_detector_is_injected(tmp_path):
    detector = object()
    app = create_app(
        tmp_path / "smartnutri-production-model-test.sqlite3",
        allow_insecure_test_transport=True,
        detector=detector,
    )
    assert app.state.detector is detector
    with TestClient(app) as client:
        health = client.get("/api/v1/health")
        assert health.status_code == 200
        assert health.json() == {
            "api": "available",
            "mode": "production",
            "host": "loopback",
            "camera": "not_configured",
            "scale": "not_configured",
            "detector": "local_checkpoint_available",
        }


def test_authenticated_detection_endpoint_runs_one_explicit_frame_without_persisting(tmp_path):
    class FixedDetector:
        taxonomy_version = "demo-taxonomy-v1"

        def detect(self, processed):
            return (
                Detection(
                    canonical_food_id="apple",
                    bbox_xyxy=(12.0, 10.0, 84.0, 92.0),
                    score=0.87,
                    frame_id=processed.frame_id,
                    captured_at=processed.captured_at,
                ),
            )

    app = create_app(
        tmp_path / "smartnutri-fixture-detection-test.sqlite3",
        source_mode="fixture",
        allow_insecure_test_transport=True,
        detector=FixedDetector(),
    )
    image = np.random.default_rng(12).integers(0, 255, (128, 128, 3), dtype=np.uint8)
    ok, encoded = cv2.imencode(".jpg", image)
    assert ok
    query = {
        "frame_id": "frame-1",
        "device_id": "camera-1",
        "session_id": "session-1",
        "event_id": "event-1",
        "sequence": 1,
        "captured_at": datetime.now(UTC).isoformat(),
        "width": 128,
        "height": 128,
    }
    with TestClient(app) as client:
        openapi = client.get("/openapi.json").json()
        image_types = openapi["paths"]["/api/v1/detections"]["post"]["requestBody"]["content"]
        assert set(image_types) == {"image/jpeg", "image/png"}
        unauthorized = client.post("/api/v1/detections", params=query, content=encoded.tobytes(), headers={"Content-Type": "image/jpeg"})
        assert unauthorized.status_code == 401
        token = _account(client, "detection@example.com")
        headers = {**_auth(token), "Content-Type": "image/jpeg"}
        response = client.post("/api/v1/detections", params=query, content=encoded.tobytes(), headers=headers)
        assert response.status_code == 200, response.text
        result = response.json()
        assert result["frame_id"] == "frame-1"
        assert result["taxonomy_version"] == "demo-taxonomy-v1"
        assert result["width"] == result["height"] == 128
        assert result["result_status"] == "supported_foods_detected"
        assert result["detections"] == [
            {
                "canonical_food_id": "apple",
                "bbox_xyxy": [12.0, 10.0, 84.0, 92.0],
                "score": 0.87,
                "frame_id": "frame-1",
                "captured_at": result["detections"][0]["captured_at"],
            }
        ]
        duplicate = client.post("/api/v1/detections", params=query, content=encoded.tobytes(), headers=headers)
        assert duplicate.status_code == 422
        assert duplicate.json()["code"] == "frame_rejected"
        unsupported = client.post(
            "/api/v1/detections",
            params={**query, "frame_id": "frame-2", "sequence": 2},
            content=encoded.tobytes(),
            headers={**_auth(token), "Content-Type": "image/webp"},
        )
        assert unsupported.status_code == 415
