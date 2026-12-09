"""Persistent, user-owned daily goals without inferred nutrition targets."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
import re
from typing import Mapping
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from backend.database.sqlite import SQLiteStore
from backend.meals.contracts import DomainValidationError, identifier


_GOAL_KEYS = ("energy_kcal", "protein_g", "carbohydrate_g", "fat_g", "fiber_g", "sodium_mg")
_FIXED_OFFSET = re.compile(r"^([+-])(\d{2}):(\d{2})$")
_UTC = timezone.utc


@dataclass(frozen=True, slots=True)
class UserGoals:
    user_id: str
    timezone_name: str
    targets: Mapping[str, Decimal | None]
    updated_at: datetime | None

    @property
    def configured(self) -> bool:
        return self.updated_at is not None


def validate_timezone_name(value: str) -> str:
    if not isinstance(value, str) or not 1 <= len(value) <= 64:
        raise DomainValidationError("timezone_name must be a supported IANA zone or UTC offset")
    if value == "UTC":
        return value
    match = _FIXED_OFFSET.fullmatch(value)
    if match:
        hours, minutes = int(match.group(2)), int(match.group(3))
        if hours > 14 or minutes > 59 or (hours == 14 and minutes != 0):
            raise DomainValidationError("timezone offset is outside the supported range")
        return value
    try:
        ZoneInfo(value)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise DomainValidationError("timezone_name must be a supported IANA zone or UTC offset") from exc
    return value


def _parse_timestamp(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(_UTC)


def _target(value: Decimal | int | float | str | None, key: str) -> Decimal | None:
    if value is None:
        return None
    if isinstance(value, bool):
        raise DomainValidationError(f"{key} must be a finite nonnegative number")
    try:
        result = value if isinstance(value, Decimal) else Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise DomainValidationError(f"{key} must be a finite nonnegative number") from exc
    if not result.is_finite() or result < 0 or result > Decimal("20000"):
        raise DomainValidationError(f"{key} must be between 0 and 20000")
    return result.quantize(Decimal("0.001"))


class GoalService:
    """Store optional user-entered targets; unset targets remain null."""

    def __init__(self, database_path: str | Path, *, source_mode: str = "production") -> None:
        self._store = SQLiteStore(database_path, source_mode=source_mode)  # type: ignore[arg-type]

    def get(self, user_id: str) -> UserGoals:
        user_id = identifier(user_id, "user_id")
        with self._store.read() as connection:
            row = connection.execute("SELECT * FROM user_goals WHERE user_id=?", (user_id,)).fetchone()
        if row is None:
            return UserGoals(
                user_id=user_id,
                timezone_name="Africa/Cairo",
                targets={key: None for key in _GOAL_KEYS},
                updated_at=None,
            )
        return UserGoals(
            user_id=user_id,
            timezone_name=row["timezone_name"],
            targets={key: None if row[key] is None else Decimal(row[key]) for key in _GOAL_KEYS},
            updated_at=_parse_timestamp(row["updated_at"]),
        )

    def set(
        self,
        user_id: str,
        targets: Mapping[str, Decimal | int | float | str | None],
        timezone_name: str,
        *,
        updated_at: datetime | None = None,
    ) -> UserGoals:
        user_id = identifier(user_id, "user_id")
        if not isinstance(targets, Mapping) or set(targets) - set(_GOAL_KEYS):
            raise DomainValidationError("goals contain an unknown nutrient key")
        timezone_name = validate_timezone_name(timezone_name)
        values = {key: _target(targets.get(key), key) for key in _GOAL_KEYS}
        moment = updated_at or datetime.now(_UTC)
        if moment.tzinfo is None or moment.utcoffset() is None:
            raise DomainValidationError("updated_at must include a timezone")
        moment = moment.astimezone(_UTC)
        stamp = moment.isoformat(timespec="microseconds").replace("+00:00", "Z")
        with self._store.transaction() as connection:
            if connection.execute("SELECT 1 FROM users WHERE user_id=?", (user_id,)).fetchone() is None:
                raise DomainValidationError("user does not exist")
            connection.execute(
                "INSERT INTO user_goals(user_id,timezone_name,energy_kcal,protein_g,carbohydrate_g,fat_g,fiber_g,sodium_mg,updated_at) "
                "VALUES (?,?,?,?,?,?,?,?,?) ON CONFLICT(user_id) DO UPDATE SET "
                "timezone_name=excluded.timezone_name,energy_kcal=excluded.energy_kcal,protein_g=excluded.protein_g,"
                "carbohydrate_g=excluded.carbohydrate_g,fat_g=excluded.fat_g,fiber_g=excluded.fiber_g,"
                "sodium_mg=excluded.sodium_mg,updated_at=excluded.updated_at",
                (user_id, timezone_name, *(None if values[key] is None else str(values[key]) for key in _GOAL_KEYS), stamp),
            )
        return self.get(user_id)

    def close(self) -> None:
        self._store.close()
