"""Bounded Pydantic request and response models for API v1."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ErrorOut(StrictModel):
    code: str
    message: str
    current_revision: int | None = None


class AuthInput(StrictModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=1024)


class RegistrationInput(AuthInput):
    password: str = Field(min_length=12, max_length=1024)
    display_name: str | None = Field(default=None, min_length=1, max_length=60)


class UserOut(StrictModel):
    user_id: str
    email: str
    display_name: str | None = None


class TokenOut(StrictModel):
    access_token: str
    token_type: Literal["bearer"]
    expires_at: AwareDatetime
    user: UserOut


class RegistrationOut(StrictModel):
    message: str


class LiveCommand(StrictModel):
    action: Literal["start", "tare_empty", "resume", "hands_clear", "stop", "poll"]
    session_id: str | None = Field(default=None, min_length=1, max_length=96)


class HealthOut(StrictModel):
    api: Literal["available"]
    mode: Literal["production", "fixture"]
    host: Literal["loopback", "lan_demo"]
    camera: Literal["not_configured", "configured"]
    scale: Literal["not_configured", "configured", "offline", "calibration_required", "ready"]
    detector: Literal[
        "not_configured", "local_checkpoint_available", "model_not_ready", "ready"
    ]


class DetectionPredictionOut(StrictModel):
    canonical_food_id: str
    bbox_xyxy: tuple[float, float, float, float]
    score: float = Field(ge=0, le=1, allow_inf_nan=False)
    frame_id: str
    captured_at: AwareDatetime


class FrameInferenceOut(StrictModel):
    frame_id: str
    event_id: str
    taxonomy_version: str
    width: int = Field(ge=1, le=4096)
    height: int = Field(ge=1, le=4096)
    preprocessing_profile: str
    preprocessing_duration_ms: float = Field(ge=0, allow_inf_nan=False)
    inference_duration_ms: float = Field(ge=0, allow_inf_nan=False)
    result_status: Literal["supported_foods_detected", "no_supported_food_detected"]
    detections: list[DetectionPredictionOut] = Field(max_length=300)


class DeviceOut(StrictModel):
    device_id: str
    state: Literal["registered_offline", "offline", "calibration_required", "ready"]


class GoalsInput(StrictModel):
    timezone_name: str = Field(min_length=1, max_length=64)
    energy_kcal: Decimal | None = Field(ge=0, le=20000, max_digits=8, decimal_places=3)
    protein_g: Decimal | None = Field(ge=0, le=20000, max_digits=8, decimal_places=3)
    carbohydrate_g: Decimal | None = Field(ge=0, le=20000, max_digits=8, decimal_places=3)
    fat_g: Decimal | None = Field(ge=0, le=20000, max_digits=8, decimal_places=3)
    fiber_g: Decimal | None = Field(ge=0, le=20000, max_digits=8, decimal_places=3)
    sodium_mg: Decimal | None = Field(ge=0, le=20000, max_digits=8, decimal_places=3)


class GoalsOut(StrictModel):
    user_id: str
    configured: bool
    timezone_name: str
    energy_kcal: float | None
    protein_g: float | None
    carbohydrate_g: float | None
    fat_g: float | None
    fiber_g: float | None
    sodium_mg: float | None
    updated_at: AwareDatetime | None


class DeviceInput(StrictModel):
    device_id: str = Field(min_length=1, max_length=96)


class SessionStartInput(StrictModel):
    device_id: str = Field(min_length=1, max_length=96)
    session_id: str = Field(min_length=1, max_length=96)
    taxonomy_version: str = Field(min_length=1, max_length=96)
    idempotency_key: str = Field(min_length=1, max_length=96)
    started_at: AwareDatetime


class WeightInput(StrictModel):
    schema_version: Literal[1] = 1
    device_id: str = Field(min_length=1, max_length=96)
    boot_id: str = Field(min_length=1, max_length=96)
    sequence: int = Field(ge=0, le=2**63 - 1)
    device_monotonic_ms: int = Field(ge=0, le=2**63 - 1)
    host_received_at: AwareDatetime
    raw_counts: int = Field(ge=-(2**63), le=2**63 - 1)
    filtered_counts: float | None = Field(default=None, allow_inf_nan=False)
    calibrated_grams: float | None = Field(default=None, ge=-200000, le=200000, allow_inf_nan=False)
    stability_state: str = Field(max_length=32)
    calibration_status: str = Field(max_length=32)
    calibration_version: str | None = Field(default=None, max_length=96)
    tare_status: str = Field(max_length=32)
    status: Literal["ok"] = "ok"
    error: None = None


class DetectionInput(StrictModel):
    canonical_food_id: str = Field(min_length=1, max_length=96)
    bbox_xyxy: tuple[float, float, float, float]
    score: float = Field(ge=0, le=1, allow_inf_nan=False)
    frame_id: str = Field(min_length=1, max_length=96)
    captured_at: AwareDatetime


class FrameInput(StrictModel):
    camera_id: str = Field(min_length=1, max_length=96)
    boot_id: str = Field(min_length=1, max_length=96)
    sequence: int = Field(ge=1, le=2**63 - 1)
    frame_id: str = Field(min_length=1, max_length=96)
    captured_at: AwareDatetime
    width: int = Field(ge=1, le=4096)
    height: int = Field(ge=1, le=2160)
    quality_status: Literal["accepted", "rejected"]
    detections: list[DetectionInput] = Field(max_length=32)


class TareInput(StrictModel):
    event_id: str = Field(min_length=1, max_length=96)
    idempotency_key: str = Field(min_length=1, max_length=96)
    expected_revision: int = Field(ge=1, le=2**31 - 1)
    weight: WeightInput
    empty_plate_verified: bool
    tare_acknowledged: bool


class ObservationInput(StrictModel):
    event_id: str = Field(min_length=1, max_length=96)
    idempotency_key: str = Field(min_length=1, max_length=96)
    device_id: str = Field(min_length=1, max_length=96)
    expected_revision: int = Field(ge=1, le=2**31 - 1)
    before_weight: WeightInput
    capture_weights: list[WeightInput] = Field(min_length=2, max_length=16)
    after_weight: WeightInput
    before_frames: list[FrameInput] = Field(min_length=2, max_length=8)
    after_frames: list[FrameInput] = Field(min_length=2, max_length=8)


class EventResolutionInput(StrictModel):
    food_id: str = Field(min_length=1, max_length=96)
    resolution_id: str = Field(min_length=1, max_length=96)
    idempotency_key: str = Field(min_length=1, max_length=96)
    expected_revision: int = Field(ge=1, le=2**31 - 1)
    resolved_at: AwareDatetime
    assigned_mass_g: float | None = Field(default=None, ge=-200000, le=200000, allow_inf_nan=False)


class SessionInvalidateInput(StrictModel):
    event_id: str = Field(min_length=1, max_length=96)
    idempotency_key: str = Field(min_length=1, max_length=96)
    expected_revision: int = Field(ge=1, le=2**31 - 1)
    reason: str = Field(min_length=1, max_length=160)
    occurred_at: AwareDatetime


class MealSaveInput(StrictModel):
    save_id: str = Field(min_length=1, max_length=96)
    idempotency_key: str = Field(min_length=1, max_length=96)
    expected_revision: int = Field(ge=1, le=2**31 - 1)
    saved_at: AwareDatetime
    timezone_name: str = Field(min_length=1, max_length=64)


class MealEditInput(StrictModel):
    correction_id: str = Field(min_length=1, max_length=96)
    idempotency_key: str = Field(min_length=1, max_length=96)
    expected_revision: int = Field(ge=1, le=2**31 - 1)
    edited_at: AwareDatetime
    ingredients_g: dict[str, Decimal] = Field(min_length=1, max_length=64)


class MealDeleteInput(StrictModel):
    deletion_id: str = Field(min_length=1, max_length=96)
    idempotency_key: str = Field(min_length=1, max_length=96)
    expected_revision: int = Field(ge=1, le=2**31 - 1)
    deleted_at: AwareDatetime


class IngredientOut(StrictModel):
    food_id: str
    mass_g: float
    nutrition_version: str | None
    source: str | None
    source_record_id: str | None
    nutrients_per_100g: dict[str, float | None]
    nutrients_total: dict[str, float | None]


class SnapshotOut(StrictModel):
    session_id: str
    user_id: str
    device_id: str
    source_mode: Literal["production", "fixture"]
    taxonomy_version: str
    status: str
    revision: int
    tare_acknowledged: bool
    net_mass_g: float
    unresolved_mass_g: float
    attributed_mass_g: dict[str, float]
    ingredients: dict[str, IngredientOut] = Field(default_factory=dict)
    nutrient_totals: dict[str, float | None] = Field(default_factory=dict)
    nutrient_coverage_g: dict[str, float] = Field(default_factory=dict)
    nutrition_complete: bool = False
    latest_boot_id: str | None
    latest_weight_sequence: int


class EventOut(StrictModel):
    event_id: str
    kind: str
    status: str
    food_id: str | None
    delta_mass_g: float
    revision: int
    resolves_event_id: str | None


class SavedMealOut(StrictModel):
    meal_id: str
    session_id: str
    user_id: str
    revision: int
    saved_at: AwareDatetime
    timezone_name: str
    net_mass_g: float
    unresolved_mass_g: float
    ingredients: dict[str, IngredientOut]
    nutrient_totals: dict[str, float | None]
    nutrient_coverage_g: dict[str, float]
    nutrition_complete: bool
    is_deleted: bool


class DailyTotalsOut(StrictModel):
    local_day: date
    timezone_name: str
    meal_count: int
    net_mass_g: float
    nutrient_totals: dict[str, float | None]
    nutrient_coverage_g: dict[str, float]
    nutrition_complete: bool
