"""Versioned FastAPI adapter over the existing authentication and meal domains."""

import asyncio
from collections.abc import Mapping
from contextlib import asynccontextmanager, suppress
from dataclasses import fields, is_dataclass
from datetime import date, datetime, timedelta, timezone
from collections.abc import Callable
from decimal import Decimal
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import re
import sqlite3
from time import monotonic_ns, perf_counter
from typing import Annotated, Literal
from zoneinfo import ZoneInfo

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request, Response, WebSocket, WebSocketDisconnect
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from starlette.concurrency import run_in_threadpool
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from backend.api.models import (
    AuthInput,
    DailyTotalsOut,
    DetectionPredictionOut,
    DeviceInput,
    DeviceOut,
    ErrorOut,
    EventOut,
    EventResolutionInput,
    GoalsInput,
    GoalsOut,
    HealthOut,
    FrameInferenceOut,
    LiveCommand,
    IngredientOut,
    MealDeleteInput,
    MealEditInput,
    MealSaveInput,
    ObservationInput,
    RegistrationInput,
    RegistrationOut,
    SavedMealOut,
    SessionInvalidateInput,
    SessionStartInput,
    SnapshotOut,
    TareInput,
    TokenOut,
    UserOut,
)
from backend.auth.contracts import AuthInputError, AuthenticatedUser, AuthenticationError, RegistrationConflict
from backend.auth.service import AuthService
from backend.goals.service import GoalService, validate_timezone_name
from backend.meals.contracts import (
    DatabaseModeError,
    DomainValidationError,
    DetectionFrame,
    IdempotencyConflict,
    MealObservation,
    OwnershipError,
    RevisionConflict,
    SourceMode,
)
from backend.meals.service import MealService
from backend.nutrition.demo_catalog import reference_foods
from computer_vision.acquisition.contracts import ObservationValidationError, parse_weight_json
from computer_vision.acquisition.contracts import WeightObservation
from computer_vision.detection.contracts import Detection, Detector, ModelUnavailableError
from computer_vision.preprocessing.decode import FramePacket
from computer_vision.preprocessing.pipeline import FreshnessGuard, ProcessingConfig, process_frame
from backend.api.rate_limit import LoginThrottle
from backend.acquisition.lan_scale import LanScaleError


_API_PREFIX = "/api/v1"
_BODY_LIMIT = 4 * 1024 * 1024
_REVISION_IN_ERROR = re.compile(r"current revision is (\d+)")
_BEARER = HTTPBearer(auto_error=False)
_UTC = timezone.utc


def _default_database_path() -> Path:
    base = Path(os.environ.get("LOCALAPPDATA") or (Path.home() / "AppData" / "Local"))
    return base / "SmartNutri" / "smartnutri-production.sqlite3"


def _to_payload(value):
    if is_dataclass(value) and not isinstance(value, type):
        return {field.name: _to_payload(getattr(value, field.name)) for field in fields(value)}
    if isinstance(value, Mapping):
        return {str(key): _to_payload(item) for key, item in value.items()}
    if isinstance(value, (tuple, list)):
        return [_to_payload(item) for item in value]
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, datetime):
        return value.isoformat().replace("+00:00", "Z")
    if isinstance(value, date):
        return value.isoformat()
    return value


class RequestBodyLimit:
    """Bound JSON and other HTTP request bodies, including chunked requests."""

    def __init__(self, app: ASGIApp, maximum_bytes: int = _BODY_LIMIT) -> None:
        self.app = app
        self.maximum_bytes = maximum_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        declared = next(
            (value for key, value in scope.get("headers", ()) if key.lower() == b"content-length"),
            None,
        )
        if declared is not None:
            try:
                if int(declared) > self.maximum_bytes:
                    await JSONResponse(
                        {"code": "request_too_large", "message": "Request body exceeds the size limit."},
                        status_code=413,
                    )(scope, receive, send)
                    return
            except ValueError:
                await JSONResponse(
                    {"code": "invalid_content_length", "message": "Content-Length is invalid."},
                    status_code=400,
                )(scope, receive, send)
                return
        size = 0
        response_started = False

        async def limited_receive() -> Message:
            nonlocal size
            message = await receive()
            if message["type"] == "http.request":
                size += len(message.get("body", b""))
                if size > self.maximum_bytes:
                    raise _RequestTooLarge
            return message

        async def tracked_send(message: Message) -> None:
            nonlocal response_started
            if message["type"] == "http.response.start":
                response_started = True
            await send(message)

        try:
            await self.app(scope, limited_receive, tracked_send)
        except _RequestTooLarge:
            if not response_started:
                await JSONResponse(
                    {"code": "request_too_large", "message": "Request body exceeds the size limit."},
                    status_code=413,
                )(scope, receive, send)


class _RequestTooLarge(Exception):
    pass


class _TrustedSourceUnavailable(Exception):
    pass


def _is_loopback(host: str | None) -> bool:
    if host is None:
        return False
    if host.casefold() == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def _error(code: str, message: str, status: int, *, current_revision: int | None = None):
    payload = ErrorOut(code=code, message=message, current_revision=current_revision)
    headers = {"WWW-Authenticate": "Bearer"} if status == 401 else None
    return JSONResponse(jsonable_encoder(payload), status_code=status, headers=headers)


def _weight(value) -> WeightObservation:
    try:
        return parse_weight_json(value.model_dump_json())
    except ObservationValidationError as exc:
        raise DomainValidationError("weight observation violates the acquisition contract") from exc


def _frame(value, source_mode: SourceMode) -> DetectionFrame:
    detections = tuple(Detection(**item.model_dump()) for item in value.detections)
    return DetectionFrame(
        camera_id=value.camera_id,
        boot_id=value.boot_id,
        sequence=value.sequence,
        frame_id=value.frame_id,
        captured_at=value.captured_at,
        width=value.width,
        height=value.height,
        quality_status=value.quality_status,
        source_mode=source_mode,
        detections=detections,
    )


def _timezone_today(timezone_name: str) -> date:
    timezone_name = validate_timezone_name(timezone_name)
    if timezone_name == "UTC":
        tz = _UTC
    elif re.fullmatch(r"[+-]\d{2}:\d{2}", timezone_name):
        sign = 1 if timezone_name[0] == "+" else -1
        hours, minutes = (int(part) for part in timezone_name[1:].split(":"))
        tz = timezone(sign * timedelta(hours=hours, minutes=minutes))
    else:
        tz = ZoneInfo(timezone_name)
    return datetime.now(tz).date()


def create_app(
    database_path: str | Path | None = None,
    *,
    source_mode: SourceMode = "production",
    allow_insecure_test_transport: bool = False,
    detector: Detector | None = None,
    frame_processing: ProcessingConfig | None = None,
    login_throttle: LoginThrottle | None = None,
    session_ttl_seconds: int = 12 * 60 * 60,
    hardware=None,
    scale_link=None,
    live_scan_options: Mapping[str, float] | None = None,
    allow_insecure_lan_demo: bool = False,
    lan_demo_subnet: str | None = None,
    auth_clock: Callable[[], datetime] | None = None,
) -> FastAPI:
    """Create an API instance; fixture mode is an explicit, separate test database."""
    if source_mode not in {"production", "fixture"}:
        raise ValueError("source_mode must be production or fixture")
    if hardware is not None and source_mode != "production":
        raise ValueError("hardware requires production mode")
    if scale_link is None and hardware is not None:
        scale_link = getattr(hardware, "scale_link", None)
    lan_network = None
    if allow_insecure_lan_demo:
        if not lan_demo_subnet:
            raise ValueError("LAN demo HTTP requires an explicit private subnet")
        lan_network = ipaddress.ip_network(lan_demo_subnet, strict=False)
        if lan_network.version != 4 or not lan_network.is_private:
            raise ValueError("LAN demo HTTP is limited to a private IPv4 subnet")
    elif lan_demo_subnet is not None:
        raise ValueError("lan_demo_subnet requires allow_insecure_lan_demo")
    path = Path(database_path) if database_path is not None and str(database_path) != ":memory:" else database_path
    if path is None:
        path = _default_database_path()
    if str(path) == ":memory:":
        raise ValueError("API services share one SQLite file; an in-memory path is not supported")
    path = Path(path).expanduser().absolute()
    if source_mode == "fixture" and not any(token in path.stem.casefold() for token in ("fixture", "test")):
        raise ValueError("fixture API databases must be explicitly named fixture or test")
    path.parent.mkdir(parents=True, exist_ok=True)
    auth = AuthService(
        path,
        source_mode=source_mode,
        session_ttl_seconds=session_ttl_seconds,
        clock=auth_clock,
    )
    meals = MealService(path, source_mode=source_mode)
    demo_references = reference_foods() if source_mode == "production" else {}
    goals = GoalService(path, source_mode=source_mode)
    if scale_link is not None:
        scale_link.set_paired_check(lambda: meals.is_device_registered(scale_link.device_id))
    live = None
    if hardware is not None:
        from backend.acquisition.live import LiveScan
        live = LiveScan(hardware, meals, **dict(live_scan_options or {}))
    limiter = login_throttle or LoginThrottle()

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        try:
            yield
        finally:
            if live:
                live.close()
            goals.close()
            meals.close()
            auth.close()

    app = FastAPI(
        title="SmartNutri Local API",
        version="1.0.0",
        description="Authenticated SmartNutri API over the configured local transport.",
        lifespan=lifespan,
    )
    app.add_middleware(RequestBodyLimit)
    app.state.database_path = path
    app.state.source_mode = source_mode
    app.state.detector = detector
    app.state.frame_freshness = FreshnessGuard()
    app.state.frame_processing = frame_processing or ProcessingConfig()
    app.state.allow_insecure_test_transport = allow_insecure_test_transport
    app.state.allow_insecure_lan_demo = allow_insecure_lan_demo
    app.state.lan_demo_subnet = None if lan_network is None else str(lan_network)
    app.state.auth = auth
    app.state.meals = meals
    app.state.goals = goals
    app.state.login_throttle = limiter
    app.state.scale_link = scale_link

    def _lan_demo_client(host: str | None) -> bool:
        if lan_network is None or host is None:
            return False
        try:
            address = ipaddress.ip_address(host)
        except ValueError:
            return False
        return address.version == 4 and address in lan_network

    @app.middleware("http")
    async def require_safe_transport(request: Request, call_next):
        if request.url.scheme != "https":
            host = request.client.host if request.client else None
            if not _is_loopback(host) and not (
                allow_insecure_test_transport and host in {"testclient", "10.0.2.2"}
            ) and not (allow_insecure_lan_demo and _lan_demo_client(host)):
                return _error("https_required", "TLS is required outside loopback or the explicit private LAN demo subnet.", 426)
        return await call_next(request)

    async def principal(
        credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_BEARER)],
    ) -> AuthenticatedUser:
        if credentials is None or credentials.scheme.casefold() != "bearer":
            raise AuthenticationError("invalid credentials")
        return auth.current_user(credentials.credentials)

    Principal = Annotated[AuthenticatedUser, Depends(principal)]

    @app.exception_handler(AuthenticationError)
    async def authentication_error(_request: Request, _exc: AuthenticationError):
        return _error("unauthorized", "Invalid or expired credentials.", 401)

    @app.exception_handler(AuthInputError)
    async def auth_input_error(_request: Request, _exc: AuthInputError):
        return _error("invalid_auth_input", "Authentication input is invalid.", 422)

    @app.exception_handler(OwnershipError)
    async def ownership_error(_request: Request, _exc: OwnershipError):
        return _error("not_found", "The requested resource was not found.", 404)

    @app.exception_handler(RevisionConflict)
    async def revision_conflict(_request: Request, exc: RevisionConflict):
        match = _REVISION_IN_ERROR.search(str(exc))
        return _error(
            "revision_conflict",
            "The resource changed; reload its current state before retrying.",
            409,
            current_revision=None if match is None else int(match.group(1)),
        )

    @app.exception_handler(IdempotencyConflict)
    async def idempotency_conflict(_request: Request, _exc: IdempotencyConflict):
        return _error("idempotency_conflict", "The request identifier conflicts with prior content.", 409)

    @app.exception_handler(DomainValidationError)
    async def domain_validation_error(_request: Request, _exc: DomainValidationError):
        return _error("domain_validation", "The command violates the domain contract.", 422)

    @app.exception_handler(DatabaseModeError)
    async def database_mode_error(_request: Request, _exc: DatabaseModeError):
        return _error("database_mode_conflict", "The database mode does not match this service.", 409)

    @app.exception_handler(ModelUnavailableError)
    async def model_unavailable(_request: Request, _exc: ModelUnavailableError):
        return _error("model_unavailable", "The local food-recognition model is unavailable.", 503)

    @app.exception_handler(_TrustedSourceUnavailable)
    async def trusted_source_unavailable(_request: Request, _exc: _TrustedSourceUnavailable):
        return _error("source_unavailable", "No trusted live scale and camera adapter is configured.", 503)

    @app.exception_handler(sqlite3.IntegrityError)
    async def integrity_error(_request: Request, _exc: sqlite3.IntegrityError):
        return _error("integrity_conflict", "The operation conflicts with existing data.", 409)

    @app.exception_handler(RequestValidationError)
    async def request_validation_error(_request: Request, _exc: RequestValidationError):
        # Never echo submitted input: invalid requests can contain credentials.
        return _error("invalid_request", "Request validation failed.", 422)

    @app.exception_handler(HTTPException)
    async def http_error(_request: Request, exc: HTTPException):
        if exc.status_code == 401:
            return _error("unauthorized", "Invalid or expired credentials.", 401)
        return _error("http_error", "The request could not be completed.", exc.status_code)

    @app.exception_handler(Exception)
    async def unexpected_error(_request: Request, _exc: Exception):
        return _error("internal_error", "The service could not complete the request.", 500)

    @app.get(f"{_API_PREFIX}/health", response_model=HealthOut, tags=["system"])
    def health() -> HealthOut:
        return HealthOut(
            api="available",
            mode=source_mode,
            host="lan_demo" if allow_insecure_lan_demo else "loopback",
            camera="configured" if live else "not_configured",
            scale=(scale_link.scale_state() if scale_link is not None else
                   ("configured" if live else "not_configured")),
            detector=("ready" if live else
                      "local_checkpoint_available" if detector is not None else
                      "not_configured" if source_mode == "fixture" else "model_not_ready"),
        )

    @app.get(f"{_API_PREFIX}/scale/challenge", tags=["scale transport"])
    def scale_challenge(device_id: str = Query(min_length=1, max_length=96)):
        if scale_link is None:
            return _error("scale_not_configured", "LAN scale transport is not configured.", 404)
        try:
            return {"nonce": scale_link.issue_challenge(device_id)}
        except LanScaleError as exc:
            return _error(exc.code, str(exc), exc.status_code)

    @app.post(f"{_API_PREFIX}/scale/telemetry", tags=["scale transport"])
    async def scale_telemetry(
        request: Request,
        x_sn_device_id: Annotated[str, Header(alias="X-SN-Device-Id")],
        x_sn_nonce: Annotated[str, Header(alias="X-SN-Nonce")],
        x_sn_signature: Annotated[str, Header(alias="X-SN-Signature")],
        x_sn_ack_id: Annotated[str, Header(alias="X-SN-Ack-Id")] = "",
        x_sn_ack_result: Annotated[str, Header(alias="X-SN-Ack-Result")] = "",
    ):
        if scale_link is None:
            return _error("scale_not_configured", "LAN scale transport is not configured.", 404)
        body = await request.body()
        try:
            response_body, response_hmac = scale_link.accept_telemetry(
                device_id=x_sn_device_id,
                nonce=x_sn_nonce,
                signature=x_sn_signature,
                ack_id=x_sn_ack_id,
                ack_result=x_sn_ack_result,
                body=body,
            )
        except LanScaleError as exc:
            return _error(exc.code, str(exc), exc.status_code)
        return Response(
            content=response_body,
            media_type="application/json",
            headers={"X-SN-Response-Signature": response_hmac},
        )

    @app.post(
        f"{_API_PREFIX}/detections",
        response_model=FrameInferenceOut,
        tags=["computer vision"],
        summary="Run one explicitly submitted frame through the local food model",
        openapi_extra={
            "requestBody": {
                "required": True,
                "content": {
                    "image/jpeg": {"schema": {"type": "string", "format": "binary"}},
                    "image/png": {"schema": {"type": "string", "format": "binary"}},
                },
            }
        },
    )
    async def detect_frame(
        request: Request,
        user: Principal,
        frame_id: Annotated[str, Query(min_length=1, max_length=96)],
        device_id: Annotated[str, Query(min_length=1, max_length=96)],
        session_id: Annotated[str, Query(min_length=1, max_length=96)],
        event_id: Annotated[str, Query(min_length=1, max_length=96)],
        sequence: Annotated[int, Query(ge=0, le=2**63 - 1)],
        captured_at: Annotated[datetime, Query()],
        width: Annotated[int | None, Query(ge=1, le=4096)] = None,
        height: Annotated[int | None, Query(ge=1, le=4096)] = None,
    ) -> FrameInferenceOut:
        """Infer on a single explicit JPEG/PNG upload; never opens a camera or commits a meal."""
        active_detector: Detector | None = app.state.detector
        if active_detector is None:
            return _error("model_unavailable", "The local food model is not configured.", 503)
        if captured_at.tzinfo is None or captured_at.utcoffset() is None:
            return _error("invalid_frame", "captured_at must include a timezone.", 422)
        media_type = request.headers.get("content-type", "").split(";", 1)[0].strip().casefold()
        encoding = {"image/jpeg": "jpeg", "image/png": "png"}.get(media_type)
        if encoding is None:
            return _error("unsupported_media_type", "Submit one JPEG or PNG image.", 415)
        payload = await request.body()
        received_ns = monotonic_ns()
        packet = FramePacket(
            frame_id=frame_id,
            device_id=f"{user.user_id}:{device_id}",
            session_id=f"{user.user_id}:{session_id}",
            event_id=event_id,
            sequence=sequence,
            captured_at=captured_at,
            received_monotonic_ns=received_ns,
            encoding=encoding,
            payload=payload,
            expected_width=width,
            expected_height=height,
        )
        def infer() -> FrameInferenceOut | JSONResponse:
            processed = process_frame(
                packet,
                app.state.frame_processing,
                app.state.frame_freshness,
                receiver_now_monotonic_ns=monotonic_ns(),
            )
            if not processed.valid or processed.transform is None:
                reason = processed.reason or "invalid_frame"
                return _error("frame_rejected", f"Frame rejected by freshness or image-quality checks ({reason}).", 422)
            inference_started = perf_counter()
            detections = active_detector.detect(processed)
            inference_duration_ms = (perf_counter() - inference_started) * 1000
            predictions = [
                DetectionPredictionOut(
                    canonical_food_id=item.canonical_food_id,
                    bbox_xyxy=item.bbox_xyxy,
                    score=item.score,
                    frame_id=item.frame_id,
                    captured_at=item.captured_at,
                )
                for item in detections
            ]
            return FrameInferenceOut(
                frame_id=frame_id,
                event_id=event_id,
                taxonomy_version=getattr(active_detector, "taxonomy_version", "unknown"),
                width=processed.transform.source_width,
                height=processed.transform.source_height,
                preprocessing_profile=processed.profile,
                preprocessing_duration_ms=processed.duration_ms,
                inference_duration_ms=inference_duration_ms,
                result_status="supported_foods_detected" if predictions else "no_supported_food_detected",
                detections=predictions,
            )

        return await run_in_threadpool(infer)

    @app.post(
        f"{_API_PREFIX}/auth/register",
        response_model=RegistrationOut,
        status_code=202,
        tags=["authentication"],
    )
    def register(body: RegistrationInput) -> RegistrationOut:
        try:
            auth.register(body.email, body.password, display_name=body.display_name)
        except RegistrationConflict:
            # Same status and message for new and existing addresses.
            pass
        return RegistrationOut(message="If registration can be completed, sign in to continue.")

    def _throttle_keys(email: str, source: str) -> tuple[str, str]:
        account_hash = hashlib.sha256(email.strip().casefold().encode("utf-8", errors="replace")).hexdigest()
        source_hash = hashlib.sha256((source or "unknown").encode("utf-8", errors="replace")).hexdigest()
        return f"account:{account_hash}", f"source:{source_hash}"

    @app.post(f"{_API_PREFIX}/auth/login", response_model=TokenOut, tags=["authentication"])
    def login(body: AuthInput, request: Request) -> TokenOut:
        source = request.client.host if request.client else "unknown"
        keys = _throttle_keys(body.email, source)
        retry_after = max((value or 0 for key in keys if (value := limiter.retry_after(key)) is not None), default=0)
        if retry_after:
            return JSONResponse(
                {"code": "login_throttled", "message": "Login is temporarily unavailable."},
                status_code=429,
                headers={"Retry-After": str(retry_after)},
            )  # type: ignore[return-value]
        try:
            session = auth.login(body.email, body.password)
        except AuthenticationError:
            for key in keys:
                limiter.fail(key)
            raise
        for key in keys:
            limiter.succeed(key)
        return TokenOut(
            access_token=session.access_token,
            token_type=session.token_type,
            expires_at=session.expires_at,
            user=UserOut(
                user_id=session.user.user_id,
                email=session.user.email,
                display_name=session.user.display_name,
            ),
        )

    @app.get(f"{_API_PREFIX}/auth/me", response_model=UserOut, tags=["authentication"])
    def me(user: Principal) -> UserOut:
        return UserOut(
            user_id=user.user_id,
            email=user.email,
            display_name=user.display_name,
        )

    @app.post(f"{_API_PREFIX}/auth/logout", status_code=204, tags=["authentication"])
    def logout(user: Principal, credentials: Annotated[HTTPAuthorizationCredentials, Depends(_BEARER)]) -> Response:
        del user
        auth.logout(credentials.credentials)
        return Response(status_code=204)

    @app.get(f"{_API_PREFIX}/devices", response_model=list[DeviceOut], tags=["devices"])
    def list_devices(user: Principal) -> list[DeviceOut]:
        result = []
        for item in meals.registered_devices(user.user_id):
            state = scale_link.scale_state() if scale_link is not None and item == scale_link.device_id else "registered_offline"
            result.append(DeviceOut(device_id=item, state=state))
        return result

    @app.post(f"{_API_PREFIX}/devices", response_model=DeviceOut, tags=["devices"])
    def register_device(body: DeviceInput, user: Principal) -> DeviceOut:
        if live and body.device_id != hardware.device_id:
            raise HTTPException(status_code=422)
        meals.register_device(user.user_id, body.device_id)
        state = scale_link.scale_state() if scale_link is not None and body.device_id == scale_link.device_id else "registered_offline"
        return DeviceOut(device_id=body.device_id, state=state)

    def _goals_out(user_id: str) -> GoalsOut:
        item = goals.get(user_id)
        return GoalsOut(
            user_id=item.user_id,
            configured=item.configured,
            timezone_name=item.timezone_name,
            energy_kcal=item.targets["energy_kcal"],
            protein_g=item.targets["protein_g"],
            carbohydrate_g=item.targets["carbohydrate_g"],
            fat_g=item.targets["fat_g"],
            fiber_g=item.targets["fiber_g"],
            sodium_mg=item.targets["sodium_mg"],
            updated_at=item.updated_at,
        )

    @app.get(f"{_API_PREFIX}/goals", response_model=GoalsOut, tags=["goals"])
    def get_goals(user: Principal) -> GoalsOut:
        return _goals_out(user.user_id)

    @app.put(f"{_API_PREFIX}/goals", response_model=GoalsOut, tags=["goals"])
    def put_goals(body: GoalsInput, user: Principal) -> GoalsOut:
        goals.set(
            user.user_id,
            {
                "energy_kcal": body.energy_kcal,
                "protein_g": body.protein_g,
                "carbohydrate_g": body.carbohydrate_g,
                "fat_g": body.fat_g,
                "fiber_g": body.fiber_g,
                "sodium_mg": body.sodium_mg,
            },
            body.timezone_name,
        )
        return _goals_out(user.user_id)

    @app.get(f"{_API_PREFIX}/catalog", tags=["nutrition"])
    def catalog(
        user: Principal,
        query: Annotated[str, Query(max_length=96)] = "",
        limit: Annotated[int, Query(ge=1, le=100)] = 50,
    ) -> list[dict[str, object]]:
        del user
        rows = meals.catalog(query=query, limit=limit)
        result = []
        for row in rows:
            reference = demo_references.get(row["food_id"])
            if (reference and row["source_record_id"] == reference["source_record_id"]
                    and row["source"] == "USDA FoodData Central SR Legacy"):
                row = dict(row, display_name=reference["english"], display_name_ar=reference["arabic"],
                           reference_preparation=reference["reference_preparation"],
                           reference_url=reference["source_url"])
            result.append(row)
        return jsonable_encoder(_to_payload(result))

    @app.post(f"{_API_PREFIX}/scan/live", tags=["sessions"])
    def live_command(body: LiveCommand, user: Principal):
        if live is None:
            raise _TrustedSourceUnavailable
        if (body.action == "start") != (body.session_id is None):
            raise HTTPException(status_code=422)
        from backend.acquisition.live import Busy
        try:
            snapshot, phase = live.command(user.user_id, body.action, body.session_id)
        except Busy:
            return _error("scan_busy", "Check the active session and scale.", 409)
        return {"phase": phase, "session": SnapshotOut.model_validate(_to_payload(snapshot))}

    @app.post(f"{_API_PREFIX}/sessions", response_model=SnapshotOut, tags=["sessions"])
    def start_session(body: SessionStartInput, user: Principal) -> SnapshotOut:
        snapshot = meals.start_session(
            user.user_id,
            body.device_id,
            body.session_id,
            source_mode=source_mode,
            idempotency_key=body.idempotency_key,
            started_at=body.started_at,
            taxonomy_version=body.taxonomy_version,
        )
        return SnapshotOut.model_validate(_to_payload(snapshot))

    @app.get(f"{_API_PREFIX}/sessions/current", response_model=SnapshotOut | None, tags=["sessions"])
    def current_session(user: Principal) -> SnapshotOut | None:
        snapshot = meals.current_session(user.user_id)
        return None if snapshot is None else SnapshotOut.model_validate(_to_payload(snapshot))

    @app.get(f"{_API_PREFIX}/sessions/{{session_id}}", response_model=SnapshotOut, tags=["sessions"])
    def session_snapshot(session_id: str, user: Principal) -> SnapshotOut:
        return SnapshotOut.model_validate(_to_payload(meals.snapshot(user.user_id, session_id)))

    @app.post(f"{_API_PREFIX}/sessions/{{session_id}}/tare", response_model=SnapshotOut, tags=["sessions"])
    def tare(session_id: str, body: TareInput, user: Principal) -> SnapshotOut:
        if source_mode == "production":
            raise _TrustedSourceUnavailable
        result = meals.acknowledge_tare(
            user.user_id,
            session_id,
            event_id=body.event_id,
            idempotency_key=body.idempotency_key,
            expected_revision=body.expected_revision,
            weight=_weight(body.weight),
            empty_plate_verified=body.empty_plate_verified,
            tare_acknowledged=body.tare_acknowledged,
        )
        return SnapshotOut.model_validate(_to_payload(result))

    @app.post(f"{_API_PREFIX}/sessions/{{session_id}}/observations", response_model=SnapshotOut, tags=["sessions"])
    def observation(session_id: str, body: ObservationInput, user: Principal) -> SnapshotOut:
        if source_mode == "production":
            raise _TrustedSourceUnavailable
        result = meals.apply_observation(
            MealObservation(
                event_id=body.event_id,
                idempotency_key=body.idempotency_key,
                user_id=user.user_id,
                device_id=body.device_id,
                session_id=session_id,
                expected_revision=body.expected_revision,
                source_mode=source_mode,
                before_weight=_weight(body.before_weight),
                capture_weights=tuple(_weight(item) for item in body.capture_weights),
                after_weight=_weight(body.after_weight),
                before_frames=tuple(_frame(item, source_mode) for item in body.before_frames),
                after_frames=tuple(_frame(item, source_mode) for item in body.after_frames),
            )
        )
        return SnapshotOut.model_validate(_to_payload(result))

    @app.post(f"{_API_PREFIX}/sessions/{{session_id}}/events/{{event_id}}/resolution", response_model=SnapshotOut, tags=["sessions"])
    def resolve_event(session_id: str, event_id: str, body: EventResolutionInput, user: Principal) -> SnapshotOut:
        result = meals.resolve_event(
            user.user_id,
            session_id,
            event_id,
            body.food_id,
            resolution_id=body.resolution_id,
            idempotency_key=body.idempotency_key,
            expected_revision=body.expected_revision,
            resolved_at=body.resolved_at,
            assigned_mass_g=body.assigned_mass_g,
        )
        return SnapshotOut.model_validate(_to_payload(result))

    @app.post(f"{_API_PREFIX}/sessions/{{session_id}}/invalidate", response_model=SnapshotOut, tags=["sessions"])
    def invalidate(session_id: str, body: SessionInvalidateInput, user: Principal) -> SnapshotOut:
        if live:
            live.stop_session(user.user_id, session_id)
        result = meals.invalidate_session(
            user.user_id,
            session_id,
            event_id=body.event_id,
            idempotency_key=body.idempotency_key,
            expected_revision=body.expected_revision,
            reason=body.reason,
            occurred_at=body.occurred_at,
        )
        return SnapshotOut.model_validate(_to_payload(result))

    @app.get(f"{_API_PREFIX}/sessions/{{session_id}}/events", response_model=list[EventOut], tags=["sessions"])
    def events(
        session_id: str,
        user: Principal,
        after_revision: Annotated[int, Query(ge=0)] = 0,
        limit: Annotated[int, Query(ge=1, le=256)] = 100,
    ) -> list[EventOut]:
        result = meals.event_history(user.user_id, session_id, after_revision=after_revision, limit=limit)
        return [EventOut.model_validate(_to_payload(item)) for item in result]

    @app.post(f"{_API_PREFIX}/sessions/{{session_id}}/save", response_model=SavedMealOut, tags=["meals"])
    def save_meal(session_id: str, body: MealSaveInput, user: Principal) -> SavedMealOut:
        if live:
            live.stop_session(user.user_id, session_id)
        saved = meals.save_meal(
            user.user_id,
            session_id,
            save_id=body.save_id,
            idempotency_key=body.idempotency_key,
            expected_revision=body.expected_revision,
            saved_at=body.saved_at,
            timezone_name=body.timezone_name,
        )
        return SavedMealOut.model_validate(_to_payload(saved))

    @app.get(f"{_API_PREFIX}/meals/{{meal_id}}", response_model=SavedMealOut, tags=["meals"])
    def meal_detail(meal_id: str, user: Principal) -> SavedMealOut:
        return SavedMealOut.model_validate(_to_payload(meals.saved_meal(user.user_id, meal_id)))

    @app.patch(f"{_API_PREFIX}/meals/{{meal_id}}", response_model=SavedMealOut, tags=["meals"])
    def edit_meal(meal_id: str, body: MealEditInput, user: Principal) -> SavedMealOut:
        saved = meals.edit_meal(
            user.user_id,
            meal_id,
            body.ingredients_g,
            correction_id=body.correction_id,
            idempotency_key=body.idempotency_key,
            expected_revision=body.expected_revision,
            edited_at=body.edited_at,
        )
        return SavedMealOut.model_validate(_to_payload(saved))

    @app.delete(f"{_API_PREFIX}/meals/{{meal_id}}", response_model=SavedMealOut, tags=["meals"])
    def delete_meal(meal_id: str, body: MealDeleteInput, user: Principal) -> SavedMealOut:
        saved = meals.delete_meal(
            user.user_id,
            meal_id,
            deletion_id=body.deletion_id,
            idempotency_key=body.idempotency_key,
            expected_revision=body.expected_revision,
            deleted_at=body.deleted_at,
        )
        return SavedMealOut.model_validate(_to_payload(saved))

    @app.get(f"{_API_PREFIX}/diary", response_model=list[SavedMealOut], tags=["diary"])
    def diary(
        user: Principal,
        limit: Annotated[int, Query(ge=1, le=100)] = 50,
        offset: Annotated[int, Query(ge=0, le=100000)] = 0,
    ) -> list[SavedMealOut]:
        return [SavedMealOut.model_validate(_to_payload(item)) for item in meals.meal_history(user.user_id, limit=limit, offset=offset)]

    @app.get(f"{_API_PREFIX}/diary/daily", response_model=DailyTotalsOut, tags=["diary"])
    def daily_summary(
        user: Principal,
        local_day: date | None = None,
        timezone_name: Annotated[str | None, Query(alias="timezone", max_length=64)] = None,
    ) -> DailyTotalsOut:
        name = validate_timezone_name(timezone_name or goals.get(user.user_id).timezone_name)
        day = local_day or _timezone_today(name)
        return DailyTotalsOut.model_validate(_to_payload(meals.daily_totals(user.user_id, day, name)))

    @app.websocket(f"{_API_PREFIX}/ws/sessions/{{session_id}}")
    async def session_socket(websocket: WebSocket, session_id: str) -> None:
        if websocket.url.scheme != "wss":
            host = websocket.client.host if websocket.client else None
            if not _is_loopback(host) and not (
                allow_insecure_test_transport and host in {"testclient", "10.0.2.2"}
            ) and not (allow_insecure_lan_demo and _lan_demo_client(host)):
                await websocket.close(code=4403, reason="secure transport required")
                return
        authorization = websocket.headers.get("authorization", "")
        scheme, _, token = authorization.partition(" ")
        if scheme.casefold() != "bearer" or not token:
            await websocket.close(code=4401, reason="authentication required")
            return
        try:
            user = auth.current_user(token)
            snapshot = meals.snapshot(user.user_id, session_id)
        except AuthenticationError:
            await websocket.close(code=4401, reason="invalid credentials")
            return
        except OwnershipError:
            await websocket.close(code=4404, reason="session not found")
            return
        await websocket.accept()
        last_revision = snapshot.revision
        last_scale_key: tuple[str, int] | None = None
        last_scale_state: str | None = None
        next_meal_poll = 0.0
        try:
            await websocket.send_json(
                {"type": "snapshot", "revision": snapshot.revision, "data": _to_payload(snapshot)}
            )
            while True:
                auth.current_user(token)
                if scale_link is not None:
                    scale_state = scale_link.scale_state()
                    observation, _received_at = scale_link.latest()
                    scale_key = (
                        (observation.boot_id, observation.sequence)
                        if observation is not None and scale_state in {"ready", "calibration_required"}
                        else None
                    )
                    if scale_state != last_scale_state or scale_key != last_scale_key:
                        await websocket.send_json({
                            "type": "weight",
                            "revision": last_revision,
                            "data": {
                                "state": scale_state,
                                "weight": _to_payload(observation)
                                if observation is not None and scale_state in {"ready", "calibration_required"}
                                else None,
                            },
                        })
                        last_scale_state = scale_state
                        last_scale_key = scale_key

                now = perf_counter()
                if now >= next_meal_poll:
                    # Read the snapshot first so it cannot advance past an event
                    # committed between the event query and the snapshot query.
                    latest = meals.snapshot(user.user_id, session_id)
                    batch = meals.event_history(
                        user.user_id, session_id, after_revision=last_revision, limit=128
                    )
                    for event in batch:
                        await websocket.send_json(
                            {"type": "event", "revision": event.revision, "data": _to_payload(event)}
                        )
                        last_revision = event.revision
                    if len(batch) < 128:
                        if latest.revision > last_revision:
                            await websocket.send_json(
                                {"type": "snapshot", "revision": latest.revision, "data": _to_payload(latest)}
                            )
                            last_revision = latest.revision
                    next_meal_poll = now + 0.25
                try:
                    message = await asyncio.wait_for(websocket.receive(), timeout=0.1)
                except TimeoutError:
                    continue
                if message["type"] == "websocket.disconnect":
                    return
                await asyncio.sleep(0.25)
        except WebSocketDisconnect:
            return
        except (AuthenticationError, OwnershipError):
            with suppress(WebSocketDisconnect):
                await websocket.close(code=4401, reason="session no longer available")

    return app


__all__ = ["create_app"]
