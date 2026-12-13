"""Typed contracts shared by the meal service and offline replay tools."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from types import MappingProxyType
from typing import Literal, Mapping
import math
import re

from computer_vision.acquisition.contracts import WeightObservation
from computer_vision.detection.contracts import Detection


SourceMode = Literal["fixture", "production"]
NUTRIENT_KEYS = (
    "energy_kcal",
    "protein_g",
    "carbohydrate_g",
    "fat_g",
    "fiber_g",
    "sugar_g",
    "sodium_mg",
)
_IDENTIFIER = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,95}$")


class MealServiceError(RuntimeError):
    """Base error for rejected meal-domain operations."""


class DomainValidationError(MealServiceError, ValueError):
    """An event violates measurement, identity, taxonomy, or state rules."""


class OwnershipError(MealServiceError):
    """The principal does not own the requested session, device, or meal."""


class IdempotencyConflict(MealServiceError):
    """An idempotency key or event ID was reused with different content."""


class RevisionConflict(MealServiceError):
    """A command was based on an obsolete session or meal revision."""


class DatabaseModeError(MealServiceError):
    """A fixture and production database mode was mixed or changed."""


def identifier(value: str, label: str) -> str:
    if not isinstance(value, str) or not _IDENTIFIER.fullmatch(value):
        raise DomainValidationError(f"{label} must be a bounded stable identifier")
    return value


def as_decimal(value: Decimal | int | float | str, label: str) -> Decimal:
    if isinstance(value, bool):
        raise DomainValidationError(f"{label} must be a finite decimal")
    try:
        result = value if isinstance(value, Decimal) else Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise DomainValidationError(f"{label} must be a finite decimal") from exc
    if not result.is_finite():
        raise DomainValidationError(f"{label} must be finite")
    return result


def grams_to_milligrams(value: Decimal | int | float | str, label: str = "grams") -> int:
    grams = as_decimal(value, label)
    scaled = (grams * Decimal(1000)).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    return int(scaled)


def milligrams_to_grams(value: int) -> Decimal:
    return (Decimal(value) / Decimal(1000)).quantize(Decimal("0.001"))


def aware_datetime(value: datetime, label: str) -> datetime:
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise DomainValidationError(f"{label} must include a timezone")
    return value


def _nutrient_mapping(values: Mapping[str, Decimal | int | float | str | None]) -> Mapping[str, Decimal | None]:
    if not isinstance(values, Mapping) or set(values) - set(NUTRIENT_KEYS):
        raise DomainValidationError("nutrient values contain an unknown nutrient key")
    result: dict[str, Decimal | None] = {}
    for key in NUTRIENT_KEYS:
        value = values.get(key)
        if value is None:
            result[key] = None
            continue
        amount = as_decimal(value, key)
        if amount < 0:
            raise DomainValidationError(f"{key} cannot be negative")
        result[key] = amount
    return MappingProxyType(result)


@dataclass(frozen=True, slots=True)
class NutritionRecord:
    food_id: str
    version: str
    source: str
    source_record_id: str | None
    nutrients_per_100g: Mapping[str, Decimal | int | float | str | None]
    verified: bool

    def __post_init__(self) -> None:
        identifier(self.food_id, "food_id")
        identifier(self.version, "nutrition version")
        if not isinstance(self.source, str) or not self.source.strip():
            raise DomainValidationError("nutrition source is required")
        if self.source_record_id is not None:
            identifier(self.source_record_id, "source_record_id")
        if not isinstance(self.verified, bool):
            raise DomainValidationError("nutrition verified flag must be boolean")
        object.__setattr__(self, "nutrients_per_100g", _nutrient_mapping(self.nutrients_per_100g))


@dataclass(frozen=True, slots=True)
class DetectionFrame:
    camera_id: str
    boot_id: str
    sequence: int
    frame_id: str
    captured_at: datetime
    width: int
    height: int
    quality_status: Literal["accepted", "rejected"]
    source_mode: SourceMode
    detections: tuple[Detection, ...]

    def __post_init__(self) -> None:
        identifier(self.camera_id, "camera_id")
        identifier(self.boot_id, "camera boot_id")
        identifier(self.frame_id, "frame_id")
        aware_datetime(self.captured_at, "frame captured_at")
        if isinstance(self.sequence, bool) or not isinstance(self.sequence, int) or self.sequence < 1:
            raise DomainValidationError("camera sequence must be a positive integer")
        if self.frame_id != f"{self.boot_id}:{self.sequence}":
            raise DomainValidationError("frame_id must match the camera boot and sequence")
        if (
            isinstance(self.width, bool)
            or isinstance(self.height, bool)
            or not isinstance(self.width, int)
            or not isinstance(self.height, int)
            or not 1 <= self.width <= 4096
            or not 1 <= self.height <= 2160
        ):
            raise DomainValidationError("frame dimensions exceed the host camera contract")
        if self.quality_status not in {"accepted", "rejected"}:
            raise DomainValidationError("quality_status must be accepted or rejected")
        if self.source_mode not in {"fixture", "production"}:
            raise DomainValidationError("unknown frame source mode")
        detections = tuple(self.detections)
        for detection in detections:
            if not isinstance(detection, Detection):
                raise DomainValidationError("frame detections must use the shared Detection contract")
            if detection.frame_id != self.frame_id or detection.captured_at != self.captured_at:
                raise DomainValidationError("detection frame identity or timestamp does not match its frame")
            x0, y0, x1, y1 = detection.bbox_xyxy
            if x0 < 0 or y0 < 0 or x1 > self.width or y1 > self.height:
                raise DomainValidationError("detection box must fit inside the source frame")
        object.__setattr__(self, "detections", detections)


@dataclass(frozen=True, slots=True)
class MealObservation:
    event_id: str
    idempotency_key: str
    user_id: str
    device_id: str
    session_id: str
    expected_revision: int
    source_mode: SourceMode
    before_weight: WeightObservation
    capture_weights: tuple[WeightObservation, ...]
    after_weight: WeightObservation
    before_frames: tuple[DetectionFrame, ...]
    after_frames: tuple[DetectionFrame, ...]

    def __post_init__(self) -> None:
        for value, label in (
            (self.event_id, "event_id"),
            (self.idempotency_key, "idempotency_key"),
            (self.user_id, "user_id"),
            (self.device_id, "device_id"),
            (self.session_id, "session_id"),
        ):
            identifier(value, label)
        if isinstance(self.expected_revision, bool) or not isinstance(self.expected_revision, int) or self.expected_revision < 1:
            raise DomainValidationError("expected_revision must be a positive integer")
        if self.source_mode not in {"fixture", "production"}:
            raise DomainValidationError("unknown observation source mode")
        if not isinstance(self.before_weight, WeightObservation) or not isinstance(self.after_weight, WeightObservation):
            raise DomainValidationError("before and after readings must use the shared WeightObservation contract")
        capture_weights = tuple(self.capture_weights)
        before_frames = tuple(self.before_frames)
        after_frames = tuple(self.after_frames)
        if not all(isinstance(item, WeightObservation) for item in capture_weights):
            raise DomainValidationError("capture readings must use the shared WeightObservation contract")
        if not all(isinstance(item, DetectionFrame) for item in before_frames + after_frames):
            raise DomainValidationError("frame groups must use DetectionFrame records")
        object.__setattr__(self, "capture_weights", capture_weights)
        object.__setattr__(self, "before_frames", before_frames)
        object.__setattr__(self, "after_frames", after_frames)


@dataclass(frozen=True, slots=True)
class IngredientSnapshot:
    food_id: str
    mass_g: Decimal
    nutrition_version: str | None
    source: str | None
    source_record_id: str | None
    nutrients_per_100g: Mapping[str, Decimal | None]
    nutrients_total: Mapping[str, Decimal | None]


@dataclass(frozen=True, slots=True)
class MealSnapshot:
    session_id: str
    user_id: str
    device_id: str
    source_mode: SourceMode
    taxonomy_version: str
    status: str
    revision: int
    tare_acknowledged: bool
    net_mass_g: Decimal
    unresolved_mass_g: Decimal
    attributed_mass_g: Mapping[str, Decimal]
    ingredients: Mapping[str, IngredientSnapshot]
    nutrient_totals: Mapping[str, Decimal | None]
    nutrient_coverage_g: Mapping[str, Decimal]
    nutrition_complete: bool
    latest_boot_id: str | None
    latest_weight_sequence: int


@dataclass(frozen=True, slots=True)
class MealEventSnapshot:
    event_id: str
    kind: str
    status: str
    food_id: str | None
    delta_mass_g: Decimal
    revision: int
    resolves_event_id: str | None


@dataclass(frozen=True, slots=True)
class SavedMeal:
    meal_id: str
    session_id: str
    user_id: str
    revision: int
    saved_at: datetime
    timezone_name: str
    net_mass_g: Decimal
    unresolved_mass_g: Decimal
    ingredients: Mapping[str, IngredientSnapshot]
    nutrient_totals: Mapping[str, Decimal | None]
    nutrient_coverage_g: Mapping[str, Decimal]
    nutrition_complete: bool
    is_deleted: bool


@dataclass(frozen=True, slots=True)
class DailyTotals:
    local_day: date
    timezone_name: str
    meal_count: int
    net_mass_g: Decimal
    nutrient_totals: Mapping[str, Decimal | None]
    nutrient_coverage_g: Mapping[str, Decimal]
    nutrition_complete: bool
