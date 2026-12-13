"""Transactional meal fusion and SQLite service; no HTTP or model loading."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import re
import sqlite3
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from backend.database.sqlite import SQLiteStore
from backend.meals.contracts import (
    NUTRIENT_KEYS,
    DatabaseModeError,
    DailyTotals,
    DetectionFrame,
    DomainValidationError,
    IdempotencyConflict,
    IngredientSnapshot,
    MealEventSnapshot,
    MealObservation,
    MealSnapshot,
    NutritionRecord,
    OwnershipError,
    RevisionConflict,
    SavedMeal,
    SourceMode,
    aware_datetime,
    as_decimal,
    grams_to_milligrams,
    identifier,
    milligrams_to_grams,
)
from backend.nutrition.usda_catalog import usda_food_metadata
from backend.nutrition.records import decode_nutrients, encode_nutrients, nutrient_totals, record_payload
from backend.sensor_fusion.consensus import attribute_food_id


_UTC = timezone.utc
_OFFSET = re.compile(r"^([+-])(\d{2}):(\d{2})$")
_EPOCH = datetime(1970, 1, 1, tzinfo=_UTC)


def _timestamp(value: datetime, label: str) -> str:
    return aware_datetime(value, label).astimezone(_UTC).isoformat(timespec="microseconds").replace("+00:00", "Z")


def _from_timestamp(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def _timestamp_us(value: datetime) -> int:
    delta = aware_datetime(value, "timestamp").astimezone(_UTC) - _EPOCH
    return ((delta.days * 86400 + delta.seconds) * 1_000_000) + delta.microseconds


def _timezone(name: str):
    if not isinstance(name, str) or not name:
        raise DomainValidationError("timezone_name must be UTC, an IANA zone, or a UTC offset")
    if name in {"UTC", "Z", "+00:00", "-00:00"}:
        return _UTC
    offset = _OFFSET.fullmatch(name)
    if offset:
        hours = int(offset.group(2))
        minutes = int(offset.group(3))
        if hours > 23 or minutes > 59:
            raise DomainValidationError("timezone offset is outside the supported range")
        total = hours * 60 + minutes
        if offset.group(1) == "-":
            total = -total
        return timezone(timedelta(minutes=total), name)
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise DomainValidationError(f"timezone {name!r} is unavailable on this offline host") from exc


def _canonical_json(value: object) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def _request_hash(value: object) -> str:
    return hashlib.sha256(_canonical_json(value).encode("utf-8")).hexdigest()


def _weight_payload(value) -> dict[str, object]:
    return {
        "schema_version": value.schema_version,
        "device_id": value.device_id,
        "boot_id": value.boot_id,
        "sequence": value.sequence,
        "device_monotonic_ms": value.device_monotonic_ms,
        "host_received_at": _timestamp(value.host_received_at, "weight host_received_at"),
        "raw_counts": value.raw_counts,
        "filtered_counts": value.filtered_counts,
        "calibrated_grams": value.calibrated_grams,
        "stability_state": value.stability_state,
        "calibration_status": value.calibration_status,
        "calibration_version": value.calibration_version,
        "tare_status": value.tare_status,
        "status": value.status,
        "error": value.error,
    }


def _frame_payload(frame: DetectionFrame) -> dict[str, object]:
    return {
        "camera_id": frame.camera_id,
        "boot_id": frame.boot_id,
        "sequence": frame.sequence,
        "frame_id": frame.frame_id,
        "captured_at": _timestamp(frame.captured_at, "frame captured_at"),
        "width": frame.width,
        "height": frame.height,
        "quality_status": frame.quality_status,
        "source_mode": frame.source_mode,
        "detections": [
            {
                "canonical_food_id": item.canonical_food_id,
                "bbox_xyxy": list(item.bbox_xyxy),
                "score": item.score,
            }
            for item in frame.detections
        ],
    }


def _observation_payload(value: MealObservation) -> dict[str, object]:
    return {
        "event_id": value.event_id,
        "idempotency_key": value.idempotency_key,
        "user_id": value.user_id,
        "device_id": value.device_id,
        "session_id": value.session_id,
        "expected_revision": value.expected_revision,
        "source_mode": value.source_mode,
        "before_weight": _weight_payload(value.before_weight),
        "capture_weights": [_weight_payload(item) for item in value.capture_weights],
        "after_weight": _weight_payload(value.after_weight),
        "before_frames": [_frame_payload(item) for item in value.before_frames],
        "after_frames": [_frame_payload(item) for item in value.after_frames],
    }


def _snapshot_from_row(connection: sqlite3.Connection, row: sqlite3.Row) -> MealSnapshot:
    ingredient_rows = connection.execute(
        "SELECT food_id, mass_mg FROM session_ingredients WHERE session_id=? ORDER BY food_id",
        (row["session_id"],),
    ).fetchall()
    ingredients: dict[str, IngredientSnapshot] = {}
    nutrient_sums = {key: Decimal(0) for key in NUTRIENT_KEYS}
    nutrient_coverage = {key: 0 for key in NUTRIENT_KEYS}
    nutrient_any = {key: False for key in NUTRIENT_KEYS}
    nutrition_complete = bool(ingredient_rows) and row["unresolved_mass_mg"] == 0
    for item in ingredient_rows:
        record = connection.execute(
            "SELECT version,source,source_record_id,nutrients_json FROM nutrition_records "
            "WHERE source_mode=? AND food_id=? AND is_current=1 AND verified=1",
            (row["source_mode"], item["food_id"]),
        ).fetchone()
        if record is None:
            per_100 = {key: None for key in NUTRIENT_KEYS}
            version = source = source_record_id = None
        else:
            per_100 = decode_nutrients(record["nutrients_json"])
            version = record["version"]
            source = record["source"]
            source_record_id = record["source_record_id"]
        totals = nutrient_totals(per_100, item["mass_mg"])
        ingredient = IngredientSnapshot(
            food_id=item["food_id"],
            mass_g=milligrams_to_grams(item["mass_mg"]),
            nutrition_version=version,
            source=source,
            source_record_id=source_record_id,
            nutrients_per_100g=per_100,
            nutrients_total=totals,
        )
        ingredients[item["food_id"]] = ingredient
        for key in NUTRIENT_KEYS:
            value = totals[key]
            if value is None:
                nutrition_complete = False
            else:
                nutrient_sums[key] += value
                nutrient_coverage[key] += item["mass_mg"]
                nutrient_any[key] = True
    combined_totals = {
        key: None if not nutrient_any[key] else nutrient_sums[key].quantize(Decimal("0.001"))
        for key in NUTRIENT_KEYS
    }
    return MealSnapshot(
        session_id=row["session_id"],
        user_id=row["owner_user_id"],
        device_id=row["device_id"],
        source_mode=row["source_mode"],
        taxonomy_version=row["taxonomy_version"],
        status=row["status"],
        revision=row["revision"],
        tare_acknowledged=row["tare_event_id"] is not None,
        net_mass_g=milligrams_to_grams(row["net_mass_mg"]),
        unresolved_mass_g=milligrams_to_grams(row["unresolved_mass_mg"]),
        attributed_mass_g={
            item["food_id"]: milligrams_to_grams(item["mass_mg"])
            for item in ingredient_rows
        },
        ingredients=ingredients,
        nutrient_totals=combined_totals,
        nutrient_coverage_g={
            key: milligrams_to_grams(value) for key, value in nutrient_coverage.items()
        },
        nutrition_complete=nutrition_complete,
        latest_boot_id=row["last_boot_id"],
        latest_weight_sequence=row["last_sequence"],
    )


class MealService:
    """Single-mode meal service backed by a versioned SQLite database.

    Fixture and production modes are persisted in the database metadata and
    cannot be mixed by reopening a database under another mode.
    """

    def __init__(
        self,
        database_path: str | Path,
        *,
        source_mode: SourceMode,
        mass_tolerance_g: Decimal | int | float | str = Decimal("0.500"),
        zero_tolerance_g: Decimal | int | float | str = Decimal("0.500"),
        stability_tolerance_g: Decimal | int | float | str = Decimal("1.000"),
        minimum_box_iou: float = 0.35,
    ) -> None:
        self._store = SQLiteStore(database_path, source_mode=source_mode)
        self.database_path = self._store.database_path
        self.source_mode = source_mode
        self._mass_tolerance_mg = grams_to_milligrams(mass_tolerance_g, "mass_tolerance_g")
        self._zero_tolerance_mg = grams_to_milligrams(zero_tolerance_g, "zero_tolerance_g")
        self._stability_tolerance_mg = grams_to_milligrams(
            stability_tolerance_g, "stability_tolerance_g"
        )
        if not 0 < minimum_box_iou <= 1:
            raise DomainValidationError("minimum_box_iou must be in (0, 1]")
        self._minimum_box_iou = minimum_box_iou

    @property
    def mass_tolerance_g(self) -> Decimal:
        return milligrams_to_grams(self._mass_tolerance_mg)

    def close(self) -> None:
        self._store.close()

    def register_user(self, user_id: str) -> None:
        user_id = identifier(user_id, "user_id")
        with self._store.transaction() as connection:
            connection.execute("INSERT OR IGNORE INTO users(user_id) VALUES (?)", (user_id,))

    def register_device(self, user_id: str, device_id: str) -> None:
        user_id = identifier(user_id, "user_id")
        device_id = identifier(device_id, "device_id")
        with self._store.transaction() as connection:
            user = connection.execute("SELECT 1 FROM users WHERE user_id=?", (user_id,)).fetchone()
            if user is None:
                raise OwnershipError("user must exist before registering a device")
            existing = connection.execute(
                "SELECT owner_user_id FROM devices WHERE device_id=?", (device_id,)
            ).fetchone()
            if existing is not None and existing["owner_user_id"] != user_id:
                raise OwnershipError("device is already owned by another user")
            connection.execute(
                "INSERT OR IGNORE INTO devices(device_id, owner_user_id) VALUES (?, ?)",
                (device_id, user_id),
            )

    def register_taxonomy(
        self,
        version: str,
        food_ids,
        *,
        source_mode: SourceMode,
        reviewed_by: str | None = None,
        reviewed_at: datetime | None = None,
    ) -> None:
        version = identifier(version, "taxonomy version")
        ids = tuple(sorted({identifier(item, "food_id") for item in food_ids}))
        if not ids:
            raise DomainValidationError("taxonomy must contain at least one canonical food ID")
        if source_mode != self.source_mode:
            raise DatabaseModeError("taxonomy source mode does not match this database")
        if source_mode == "production":
            if reviewed_by is None or reviewed_at is None:
                raise DomainValidationError("production taxonomy requires explicit reviewer and review time")
            identifier(reviewed_by, "taxonomy reviewer")
            aware_datetime(reviewed_at, "taxonomy reviewed_at")
        elif reviewed_by is not None or reviewed_at is not None:
            raise DomainValidationError("fixture taxonomy must not claim production review")
        with self._store.transaction() as connection:
            prior = connection.execute(
                "SELECT reviewed_by, reviewed_at FROM taxonomies WHERE source_mode=? AND version=?",
                (source_mode, version),
            ).fetchone()
            if prior is not None:
                existing_ids = tuple(
                    row["food_id"]
                    for row in connection.execute(
                        "SELECT food_id FROM taxonomy_foods WHERE source_mode=? AND version=? ORDER BY food_id",
                        (source_mode, version),
                    )
                )
                wanted_review = None if reviewed_at is None else _timestamp(reviewed_at, "reviewed_at")
                if existing_ids != ids or prior["reviewed_by"] != reviewed_by or prior["reviewed_at"] != wanted_review:
                    raise IdempotencyConflict("taxonomy versions are immutable")
                return
            connection.execute(
                "INSERT INTO taxonomies(source_mode,version,reviewed_by,reviewed_at) VALUES (?,?,?,?)",
                (
                    source_mode,
                    version,
                    reviewed_by,
                    None if reviewed_at is None else _timestamp(reviewed_at, "reviewed_at"),
                ),
            )
            connection.executemany(
                "INSERT INTO taxonomy_foods(source_mode,version,food_id) VALUES (?,?,?)",
                [(source_mode, version, food_id) for food_id in ids],
            )

    def import_nutrition_record(self, record: NutritionRecord, *, evidence_verified: bool) -> None:
        if not isinstance(evidence_verified, bool):
            raise DomainValidationError("evidence_verified must be boolean")
        if self.source_mode == "fixture":
            fixture_record = (
                record.source == "fixture"
                and record.verified
                and (record.source_record_id or "").startswith("fixture:")
            )
            sourced_reference = (
                record.source == "USDA FoodData Central"
                and record.verified
                and evidence_verified
                and (record.source_record_id or "").startswith("FDC:")
            )
            if not (fixture_record or sourced_reference):
                raise DomainValidationError(
                    "fixture nutrition must use explicit fixture provenance or a verified local USDA record"
                )
        else:
            if not evidence_verified or not record.verified or not record.source_record_id:
                raise DomainValidationError("production nutrition requires verified source, record ID and version")
        values_json = record_payload(record)
        with self._store.transaction() as connection:
            known_food = connection.execute(
                "SELECT 1 FROM taxonomy_foods WHERE source_mode=? AND food_id=? LIMIT 1",
                (self.source_mode, record.food_id),
            ).fetchone()
            if known_food is None:
                raise DomainValidationError("nutrition food ID is not in a registered taxonomy")
            existing = connection.execute(
                "SELECT source, source_record_id, verified, nutrients_json FROM nutrition_records "
                "WHERE source_mode=? AND food_id=? AND version=?",
                (self.source_mode, record.food_id, record.version),
            ).fetchone()
            expected = (record.source, record.source_record_id, int(record.verified), values_json)
            if existing is not None:
                actual = (
                    existing["source"],
                    existing["source_record_id"],
                    existing["verified"],
                    existing["nutrients_json"],
                )
                if actual != expected:
                    raise IdempotencyConflict("nutrition versions are immutable")
                return
            connection.execute(
                "UPDATE nutrition_records SET is_current=0 WHERE source_mode=? AND food_id=?",
                (self.source_mode, record.food_id),
            )
            connection.execute(
                "INSERT INTO nutrition_records(source_mode,food_id,version,source,source_record_id,verified,nutrients_json,is_current) "
                "VALUES (?,?,?,?,?,?,?,1)",
                (
                    self.source_mode,
                    record.food_id,
                    record.version,
                    record.source,
                    record.source_record_id,
                    int(record.verified),
                    values_json,
                ),
            )

    def start_session(
        self,
        user_id: str,
        device_id: str,
        session_id: str,
        *,
        source_mode: SourceMode,
        idempotency_key: str,
        started_at: datetime,
        taxonomy_version: str | None = None,
    ) -> MealSnapshot:
        user_id = identifier(user_id, "user_id")
        device_id = identifier(device_id, "device_id")
        session_id = identifier(session_id, "session_id")
        idempotency_key = identifier(idempotency_key, "idempotency_key")
        aware_datetime(started_at, "started_at")
        if source_mode != self.source_mode:
            raise DatabaseModeError("session source mode does not match this database")
        if taxonomy_version is None:
            raise DomainValidationError("session requires a pinned taxonomy version")
        taxonomy_version = identifier(taxonomy_version, "taxonomy_version")
        payload = {
            "user_id": user_id,
            "device_id": device_id,
            "session_id": session_id,
            "source_mode": source_mode,
            "started_at": _timestamp(started_at, "started_at"),
            "taxonomy_version": taxonomy_version,
        }
        digest = _request_hash(payload)
        with self._store.transaction() as connection:
            if self._is_replay(connection, user_id, session_id, "start", idempotency_key, digest):
                return self._snapshot_for_owner(connection, user_id, session_id)
            existing = connection.execute(
                "SELECT owner_user_id FROM meal_sessions WHERE session_id=?", (session_id,)
            ).fetchone()
            if existing is not None:
                raise IdempotencyConflict("session ID is already bound to another start request")
            device = connection.execute(
                "SELECT owner_user_id FROM devices WHERE device_id=?", (device_id,)
            ).fetchone()
            if device is None or device["owner_user_id"] != user_id:
                raise OwnershipError("device is not registered to this user")
            taxonomy = connection.execute(
                "SELECT reviewed_by FROM taxonomies WHERE source_mode=? AND version=?",
                (source_mode, taxonomy_version),
            ).fetchone()
            if taxonomy is None:
                raise DomainValidationError("taxonomy version is not registered in this database")
            if source_mode == "production" and taxonomy["reviewed_by"] is None:
                raise DomainValidationError("production session requires a reviewed taxonomy")
            connection.execute(
                "INSERT INTO meal_sessions(session_id,owner_user_id,device_id,source_mode,taxonomy_version,status,revision,started_at,timezone_name) "
                "VALUES (?,?,?,?,?,'awaiting_tare',1,?,'UTC')",
                (session_id, user_id, device_id, source_mode, taxonomy_version, _timestamp(started_at, "started_at")),
            )
            self._record_idempotency(connection, user_id, session_id, "start", idempotency_key, digest, started_at)
            return self._snapshot_for_owner(connection, user_id, session_id)

    def acknowledge_tare(
        self,
        user_id: str,
        session_id: str,
        *,
        event_id: str,
        idempotency_key: str,
        expected_revision: int,
        weight,
        empty_plate_verified: bool,
        tare_acknowledged: bool,
    ) -> MealSnapshot:
        user_id = identifier(user_id, "user_id")
        session_id = identifier(session_id, "session_id")
        event_id = identifier(event_id, "event_id")
        idempotency_key = identifier(idempotency_key, "idempotency_key")
        self._validate_revision(expected_revision)
        if not isinstance(empty_plate_verified, bool) or not isinstance(tare_acknowledged, bool):
            raise DomainValidationError("tare verification and acknowledgement must be boolean")
        payload = {
            "user_id": user_id,
            "session_id": session_id,
            "event_id": event_id,
            "expected_revision": expected_revision,
            "weight": _weight_payload(weight),
            "empty_plate_verified": empty_plate_verified,
            "tare_acknowledged": tare_acknowledged,
        }
        digest = _request_hash(payload)
        with self._store.transaction() as connection:
            if self._is_replay(connection, user_id, session_id, "tare", idempotency_key, digest):
                return self._snapshot_for_owner(connection, user_id, session_id)
            session = self._owned_session(connection, user_id, session_id)
            self._expect_revision(session, expected_revision)
            if session["status"] != "awaiting_tare" or session["tare_event_id"] is not None:
                raise DomainValidationError("session is not awaiting its first tare")
            if not empty_plate_verified or not tare_acknowledged:
                raise DomainValidationError("tare requires empty-plate verification and user acknowledgement")
            grams_mg = self._validate_weight(
                weight,
                expected_device=session["device_id"],
                calibration_version=None,
                allow_any_boot=True,
            )
            if abs(grams_mg) > self._zero_tolerance_mg or weight.tare_status != "tared":
                raise DomainValidationError("tare requires a stable, tared zero reading")
            new_revision = session["revision"] + 1
            if connection.execute("SELECT 1 FROM meal_events WHERE event_id=?", (event_id,)).fetchone():
                raise IdempotencyConflict("event ID is already in use")
            connection.execute(
                "INSERT INTO meal_events(event_id,session_id,owner_user_id,kind,status,delta_mg,before_mg,after_mg,created_at,revision,details_json) "
                "VALUES (?,?,?,'tare','acknowledged',0,0,?,?,?,?)",
                (
                    event_id,
                    session_id,
                    user_id,
                    grams_mg,
                    _timestamp(weight.host_received_at, "tare timestamp"),
                    new_revision,
                    _canonical_json({"source_mode": self.source_mode, "calibration_version": weight.calibration_version}),
                ),
            )
            connection.execute(
                "UPDATE meal_sessions SET status='ready',revision=?,calibration_version=?,last_boot_id=?,last_sequence=?,tare_event_id=? WHERE session_id=?",
                (
                    new_revision,
                    weight.calibration_version,
                    weight.boot_id,
                    weight.sequence,
                    event_id,
                    session_id,
                ),
            )
            self._record_idempotency(connection, user_id, session_id, "tare", idempotency_key, digest, weight.host_received_at)
            return self._snapshot_for_owner(connection, user_id, session_id)

    def apply_observation(self, observation: MealObservation) -> MealSnapshot:
        if not isinstance(observation, MealObservation):
            raise DomainValidationError("apply_observation requires a MealObservation")
        digest = _request_hash(_observation_payload(observation))
        with self._store.transaction() as connection:
            if self._is_replay(
                connection,
                observation.user_id,
                observation.session_id,
                "observation",
                observation.idempotency_key,
                digest,
            ):
                return self._snapshot_for_owner(connection, observation.user_id, observation.session_id)
            session = self._owned_session(connection, observation.user_id, observation.session_id)
            self._expect_revision(session, observation.expected_revision)
            if observation.source_mode != self.source_mode or observation.source_mode != session["source_mode"]:
                raise DatabaseModeError("observation mode does not match its service and session")
            if observation.device_id != session["device_id"]:
                raise OwnershipError("observation scale device does not match its session")
            if session["status"] != "ready":
                raise DomainValidationError("session must be ready and resolved before another capture")
            before_mg, after_mg = self._validate_observation(observation, session, connection)
            delta_mg = after_mg - before_mg
            baseline_adjustment_mg = before_mg - session["net_mass_mg"]
            food_id = attribute_food_id(
                observation.before_frames,
                observation.after_frames,
                delta_mg,
                minimum_iou=self._minimum_box_iou,
            )
            if food_id is not None and connection.execute(
                "SELECT 1 FROM taxonomy_foods WHERE source_mode=? AND version=? AND food_id=?",
                (self.source_mode, session["taxonomy_version"], food_id),
            ).fetchone() is None:
                food_id = None

            new_ingredients = {
                row["food_id"]: row["mass_mg"]
                for row in connection.execute(
                    "SELECT food_id,mass_mg FROM session_ingredients WHERE session_id=?",
                    (observation.session_id,),
                )
            }
            new_unresolved = session["unresolved_mass_mg"] + baseline_adjustment_mg
            event_status = "no_change"
            event_kind = "observation"
            attributed_food_id = None
            if delta_mg != 0:
                event_kind = "addition" if delta_mg > 0 else "removal"
                if food_id is not None:
                    updated_mass = new_ingredients.get(food_id, 0) + delta_mg
                    if updated_mass >= 0:
                        attributed_food_id = food_id
                        if updated_mass:
                            new_ingredients[food_id] = updated_mass
                        else:
                            new_ingredients.pop(food_id, None)
                        event_status = "committed"
                    else:
                        event_status = "unresolved"
                        new_unresolved += delta_mg
                else:
                    event_status = "unresolved"
                    new_unresolved += delta_mg
            elif baseline_adjustment_mg != 0:
                event_status = "unresolved"
                event_kind = "baseline_adjustment"

            new_net = after_mg
            if sum(new_ingredients.values()) + new_unresolved != new_net:
                raise DomainValidationError("mass conservation invariant failed before commit")
            state_changed = event_status != "no_change"
            new_revision = session["revision"] + int(state_changed)
            new_status = (
                "ready"
                if new_unresolved == 0
                and event_status != "unresolved"
                and not self._has_unresolved_events(connection, observation.session_id)
                else "review_required"
            )
            if not state_changed:
                new_status = session["status"]
            if connection.execute(
                "SELECT 1 FROM meal_events WHERE event_id=?", (observation.event_id,)
            ).fetchone():
                raise IdempotencyConflict("event ID is already in use")
            event_detail = {
                "source_mode": observation.source_mode,
                "baseline_adjustment_mg": baseline_adjustment_mg,
                "before_frame_ids": [item.frame_id for item in observation.before_frames],
                "after_frame_ids": [item.frame_id for item in observation.after_frames],
                "taxonomy_version": session["taxonomy_version"],
            }
            connection.execute(
                "INSERT INTO meal_events(event_id,session_id,owner_user_id,kind,status,food_id,delta_mg,before_mg,after_mg,created_at,revision,details_json) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    observation.event_id,
                    observation.session_id,
                    observation.user_id,
                    event_kind,
                    event_status,
                    attributed_food_id,
                    delta_mg,
                    before_mg,
                    after_mg,
                    _timestamp(observation.after_weight.host_received_at, "event timestamp"),
                    new_revision,
                    _canonical_json(event_detail),
                ),
            )
            for phase, frames in (("before", observation.before_frames), ("after", observation.after_frames)):
                connection.executemany(
                    "INSERT INTO event_frames(session_id,frame_id,camera_id,boot_id,sequence,event_id,phase) VALUES (?,?,?,?,?,?,?)",
                    [
                        (
                            observation.session_id,
                            frame.frame_id,
                            frame.camera_id,
                            frame.boot_id,
                            frame.sequence,
                            observation.event_id,
                            phase,
                        )
                        for frame in frames
                    ],
                )
            connection.execute(
                "DELETE FROM session_ingredients WHERE session_id=?", (observation.session_id,)
            )
            connection.executemany(
                "INSERT INTO session_ingredients(session_id,food_id,mass_mg) VALUES (?,?,?)",
                [
                    (observation.session_id, food_id_value, mass)
                    for food_id_value, mass in sorted(new_ingredients.items())
                    if mass > 0
                ],
            )
            connection.execute(
                "UPDATE meal_sessions SET status=?,revision=?,last_boot_id=?,last_sequence=?,net_mass_mg=?,unresolved_mass_mg=? WHERE session_id=?",
                (
                    new_status,
                    new_revision,
                    observation.after_weight.boot_id,
                    observation.after_weight.sequence,
                    new_net,
                    new_unresolved,
                    observation.session_id,
                ),
            )
            self._record_idempotency(
                connection,
                observation.user_id,
                observation.session_id,
                "observation",
                observation.idempotency_key,
                digest,
                observation.after_weight.host_received_at,
            )
            return self._snapshot_for_owner(connection, observation.user_id, observation.session_id)

    def invalidate_session(
        self,
        user_id: str,
        session_id: str,
        *,
        event_id: str,
        idempotency_key: str,
        expected_revision: int,
        reason: str,
        occurred_at: datetime,
    ) -> MealSnapshot:
        """Close a session when its plate/device baseline is no longer valid."""
        user_id = identifier(user_id, "user_id")
        session_id = identifier(session_id, "session_id")
        event_id = identifier(event_id, "event_id")
        idempotency_key = identifier(idempotency_key, "idempotency_key")
        self._validate_revision(expected_revision)
        aware_datetime(occurred_at, "occurred_at")
        if reason not in {"plate_removed", "device_reset", "owner_cancelled"}:
            raise DomainValidationError("session invalidation reason is not supported")
        payload = {
            "user_id": user_id,
            "session_id": session_id,
            "event_id": event_id,
            "expected_revision": expected_revision,
            "reason": reason,
            "occurred_at": _timestamp(occurred_at, "occurred_at"),
        }
        digest = _request_hash(payload)
        with self._store.transaction() as connection:
            if self._is_replay(connection, user_id, session_id, "invalidate", idempotency_key, digest):
                return self._snapshot_for_owner(connection, user_id, session_id)
            session = self._owned_session(connection, user_id, session_id)
            self._expect_revision(session, expected_revision)
            if session["status"] in {"saved", "closed"}:
                raise DomainValidationError("session is already terminal")
            if connection.execute(
                "SELECT 1 FROM meal_events WHERE event_id=?", (event_id,)
            ).fetchone():
                raise IdempotencyConflict("event ID is already in use")
            new_revision = session["revision"] + 1
            connection.execute(
                "INSERT INTO meal_events(event_id,session_id,owner_user_id,kind,status,delta_mg,created_at,revision,details_json) "
                "VALUES (?,?,?,'invalidation','baseline_invalidated',0,?,?,?)",
                (
                    event_id,
                    session_id,
                    user_id,
                    _timestamp(occurred_at, "occurred_at"),
                    new_revision,
                    _canonical_json({"reason": reason, "source_mode": self.source_mode}),
                ),
            )
            connection.execute(
                "UPDATE meal_sessions SET status='closed',revision=?,tare_event_id=NULL,last_boot_id=NULL,last_sequence=0 WHERE session_id=?",
                (new_revision, session_id),
            )
            self._record_idempotency(
                connection, user_id, session_id, "invalidate", idempotency_key, digest, occurred_at
            )
            return self._snapshot_for_owner(connection, user_id, session_id)

    def resolve_event(
        self,
        user_id: str,
        session_id: str,
        event_id: str,
        food_id: str,
        *,
        resolution_id: str,
        idempotency_key: str,
        expected_revision: int,
        resolved_at: datetime,
        assigned_mass_g: Decimal | int | float | str | None = None,
    ) -> MealSnapshot:
        user_id = identifier(user_id, "user_id")
        session_id = identifier(session_id, "session_id")
        event_id = identifier(event_id, "event_id")
        food_id = identifier(food_id, "food_id")
        resolution_id = identifier(resolution_id, "resolution_id")
        idempotency_key = identifier(idempotency_key, "idempotency_key")
        self._validate_revision(expected_revision)
        aware_datetime(resolved_at, "resolved_at")
        requested_mass_mg = (
            None
            if assigned_mass_g is None
            else grams_to_milligrams(assigned_mass_g, "assigned_mass_g")
        )
        payload = {
            "user_id": user_id,
            "session_id": session_id,
            "event_id": event_id,
            "food_id": food_id,
            "resolution_id": resolution_id,
            "expected_revision": expected_revision,
            "resolved_at": _timestamp(resolved_at, "resolved_at"),
        }
        if requested_mass_mg is not None:
            payload["assigned_mass_mg"] = requested_mass_mg
        digest = _request_hash(payload)
        with self._store.transaction() as connection:
            if self._is_replay(connection, user_id, session_id, "resolve", idempotency_key, digest):
                return self._snapshot_for_owner(connection, user_id, session_id)
            session = self._owned_session(connection, user_id, session_id)
            self._expect_revision(session, expected_revision)
            if session["status"] != "review_required":
                raise DomainValidationError("session has no event awaiting review")
            target = connection.execute(
                "SELECT * FROM meal_events WHERE event_id=? AND session_id=? AND owner_user_id=?",
                (event_id, session_id, user_id),
            ).fetchone()
            if target is None:
                raise OwnershipError("event does not belong to this user and session")
            if target["status"] != "unresolved" or target["delta_mg"] == 0:
                raise DomainValidationError("event is not an unresolved signed mass change")
            allocated_mass_mg = target["delta_mg"] if requested_mass_mg is None else requested_mass_mg
            if (
                allocated_mass_mg == 0
                or (allocated_mass_mg > 0) != (target["delta_mg"] > 0)
                or abs(allocated_mass_mg) > abs(target["delta_mg"])
            ):
                raise DomainValidationError(
                    "assigned mass must have the event sign and fit within its unresolved remainder"
                )
            if connection.execute(
                "SELECT 1 FROM taxonomy_foods WHERE source_mode=? AND version=? AND food_id=?",
                (self.source_mode, session["taxonomy_version"], food_id),
            ).fetchone() is None:
                raise DomainValidationError("resolution food ID is not in the pinned taxonomy")
            current_food = connection.execute(
                "SELECT mass_mg FROM session_ingredients WHERE session_id=? AND food_id=?",
                (session_id, food_id),
            ).fetchone()
            updated_food_mass = (0 if current_food is None else current_food["mass_mg"]) + allocated_mass_mg
            if updated_food_mass < 0:
                raise DomainValidationError("resolution would make attributed food mass negative")
            updated_unresolved = session["unresolved_mass_mg"] - allocated_mass_mg
            remaining_event_mass_mg = target["delta_mg"] - allocated_mass_mg
            new_revision = session["revision"] + 1
            if connection.execute(
                "SELECT 1 FROM meal_events WHERE event_id=?", (resolution_id,)
            ).fetchone():
                raise IdempotencyConflict("resolution ID is already in use")
            if updated_food_mass:
                connection.execute(
                    "INSERT INTO session_ingredients(session_id,food_id,mass_mg) VALUES (?,?,?) "
                    "ON CONFLICT(session_id,food_id) DO UPDATE SET mass_mg=excluded.mass_mg",
                    (session_id, food_id, updated_food_mass),
                )
            else:
                connection.execute(
                    "DELETE FROM session_ingredients WHERE session_id=? AND food_id=?",
                    (session_id, food_id),
                )
            connection.execute(
                "UPDATE meal_events SET status=?,food_id=?,delta_mg=?,revision=? WHERE event_id=?",
                (
                    "committed" if remaining_event_mass_mg == 0 else "unresolved",
                    food_id if remaining_event_mass_mg == 0 else None,
                    remaining_event_mass_mg,
                    new_revision,
                    event_id,
                ),
            )
            connection.execute(
                "INSERT INTO meal_events(event_id,session_id,owner_user_id,kind,status,food_id,delta_mg,created_at,revision,resolves_event_id,details_json) "
                "VALUES (?,?,?,'resolution','committed',?,?,?,?,?,?)",
                (
                    resolution_id,
                    session_id,
                    user_id,
                    food_id,
                    allocated_mass_mg,
                    _timestamp(resolved_at, "resolved_at"),
                    new_revision,
                    event_id,
                    _canonical_json({"source_mode": self.source_mode}),
                ),
            )
            new_status = (
                "ready"
                if updated_unresolved == 0 and not self._has_unresolved_events(connection, session_id)
                else "review_required"
            )
            connection.execute(
                "UPDATE meal_sessions SET status=?,revision=?,unresolved_mass_mg=? WHERE session_id=?",
                (new_status, new_revision, updated_unresolved, session_id),
            )
            self._assert_conservation(connection, session_id)
            self._record_idempotency(
                connection, user_id, session_id, "resolve", idempotency_key, digest, resolved_at
            )
            return self._snapshot_for_owner(connection, user_id, session_id)

    def save_meal(
        self,
        user_id: str,
        session_id: str,
        *,
        save_id: str,
        idempotency_key: str,
        expected_revision: int,
        saved_at: datetime,
        timezone_name: str,
    ) -> SavedMeal:
        user_id = identifier(user_id, "user_id")
        session_id = identifier(session_id, "session_id")
        save_id = identifier(save_id, "save_id")
        idempotency_key = identifier(idempotency_key, "idempotency_key")
        self._validate_revision(expected_revision)
        aware_datetime(saved_at, "saved_at")
        tz = _timezone(timezone_name)
        saved_at_text = _timestamp(saved_at, "saved_at")
        payload = {
            "user_id": user_id,
            "session_id": session_id,
            "save_id": save_id,
            "expected_revision": expected_revision,
            "saved_at": saved_at_text,
            "timezone_name": timezone_name,
        }
        digest = _request_hash(payload)
        with self._store.transaction() as connection:
            if self._is_replay(connection, user_id, session_id, "save", idempotency_key, digest):
                return self._saved_meal_for_owner(connection, user_id, save_id)
            session = self._owned_session(connection, user_id, session_id)
            self._expect_revision(session, expected_revision)
            self._assert_conservation(connection, session_id)
            if session["status"] not in {"ready", "review_required"}:
                raise DomainValidationError("session is not eligible to save")
            if session["tare_event_id"] is None:
                raise DomainValidationError("session has no acknowledged tare")
            if abs(session["unresolved_mass_mg"]) > self._mass_tolerance_mg:
                raise DomainValidationError("unresolved mass exceeds the save tolerance")
            if session["net_mass_mg"] <= 0:
                raise DomainValidationError("a zero-mass session cannot be saved as a meal")
            existing = connection.execute(
                "SELECT meal_id FROM meals WHERE session_id=?", (session_id,)
            ).fetchone()
            if existing is not None:
                raise IdempotencyConflict("session already has a saved meal")
            if connection.execute("SELECT 1 FROM meals WHERE meal_id=?", (save_id,)).fetchone():
                raise IdempotencyConflict("save ID is already in use")
            ingredients = connection.execute(
                "SELECT food_id,mass_mg FROM session_ingredients WHERE session_id=? AND mass_mg>0 ORDER BY food_id",
                (session_id,),
            ).fetchall()
            if not ingredients:
                raise DomainValidationError("meal has no attributed ingredients")
            unresolved_events = connection.execute(
                "SELECT COALESCE(SUM(ABS(delta_mg)),0) AS total FROM meal_events "
                "WHERE session_id=? AND status='unresolved'",
                (session_id,),
            ).fetchone()["total"]
            if unresolved_events > self._mass_tolerance_mg:
                raise DomainValidationError("unresolved event mass exceeds the save tolerance")
            complete = session["unresolved_mass_mg"] == 0 and not self._has_unresolved_events(
                connection, session_id
            )
            new_revision = session["revision"] + 1
            local_day = saved_at.astimezone(tz).date().isoformat()
            connection.execute(
                "INSERT INTO meals(meal_id,session_id,owner_user_id,source_mode,saved_at,saved_at_us,timezone_name,local_day,revision,net_mass_mg,unresolved_mass_mg,is_complete) "
                "VALUES (?,?,?,?,?,?,?,?,1,?,?,?)",
                (
                    save_id,
                    session_id,
                    user_id,
                    self.source_mode,
                    saved_at_text,
                    _timestamp_us(saved_at),
                    timezone_name,
                    local_day,
                    session["net_mass_mg"],
                    session["unresolved_mass_mg"],
                    int(complete),
                ),
            )
            for ingredient in ingredients:
                nutrition = self._current_nutrition(
                    connection, self.source_mode, ingredient["food_id"]
                )
                per_100 = (
                    {key: None for key in NUTRIENT_KEYS}
                    if nutrition is None
                    else decode_nutrients(nutrition["nutrients_json"])
                )
                total = nutrient_totals(per_100, ingredient["mass_mg"])
                connection.execute(
                    "INSERT INTO meal_ingredients(meal_id,food_id,mass_mg,nutrition_version,nutrition_source,source_record_id,nutrients_per_100_json,nutrients_total_json) "
                    "VALUES (?,?,?,?,?,?,?,?)",
                    (
                        save_id,
                        ingredient["food_id"],
                        ingredient["mass_mg"],
                        None if nutrition is None else nutrition["version"],
                        None if nutrition is None else nutrition["source"],
                        None if nutrition is None else nutrition["source_record_id"],
                        encode_nutrients(per_100),
                        encode_nutrients(total),
                    ),
                )
            connection.execute(
                "UPDATE meal_sessions SET status='saved',revision=? WHERE session_id=?",
                (new_revision, session_id),
            )
            self._record_idempotency(
                connection, user_id, session_id, "save", idempotency_key, digest, saved_at
            )
            return self._saved_meal_for_owner(connection, user_id, save_id)

    def edit_meal(
        self,
        user_id: str,
        meal_id: str,
        ingredients_g,
        *,
        correction_id: str,
        idempotency_key: str,
        expected_revision: int,
        edited_at: datetime,
    ) -> SavedMeal:
        user_id = identifier(user_id, "user_id")
        meal_id = identifier(meal_id, "meal_id")
        correction_id = identifier(correction_id, "correction_id")
        idempotency_key = identifier(idempotency_key, "idempotency_key")
        self._validate_revision(expected_revision)
        aware_datetime(edited_at, "edited_at")
        if not isinstance(ingredients_g, dict) or not ingredients_g:
            raise DomainValidationError("meal edit must provide a complete nonempty ingredient mapping")
        new_masses = {
            identifier(food_id, "food_id"): grams_to_milligrams(mass, "ingredient grams")
            for food_id, mass in ingredients_g.items()
        }
        if any(mass < 0 for mass in new_masses.values()):
            raise DomainValidationError("edited ingredient masses cannot be negative")
        new_masses = {food_id: mass for food_id, mass in new_masses.items() if mass > 0}
        payload = {
            "user_id": user_id,
            "meal_id": meal_id,
            "ingredients_mg": new_masses,
            "correction_id": correction_id,
            "expected_revision": expected_revision,
            "edited_at": _timestamp(edited_at, "edited_at"),
        }
        digest = _request_hash(payload)
        with self._store.transaction() as connection:
            if self._is_replay(connection, user_id, meal_id, "edit", idempotency_key, digest):
                return self._saved_meal_for_owner(connection, user_id, meal_id)
            meal = self._owned_meal(connection, user_id, meal_id)
            if meal["deleted_at_us"] is not None:
                raise DomainValidationError("deleted meal cannot be edited")
            self._expect_revision(meal, expected_revision)
            session = self._owned_session(connection, user_id, meal["session_id"])
            invalid_foods = [
                food_id
                for food_id in new_masses
                if connection.execute(
                    "SELECT 1 FROM taxonomy_foods WHERE source_mode=? AND version=? AND food_id=?",
                    (self.source_mode, session["taxonomy_version"], food_id),
                ).fetchone()
                is None
            ]
            if invalid_foods:
                raise DomainValidationError("edited food ID is not in the pinned taxonomy")
            if abs(sum(new_masses.values()) + meal["unresolved_mass_mg"] - meal["net_mass_mg"]) > self._mass_tolerance_mg:
                raise DomainValidationError("edited ingredients must preserve measured net mass within tolerance")
            old_rows = connection.execute(
                "SELECT * FROM meal_ingredients WHERE meal_id=? ORDER BY food_id", (meal_id,)
            ).fetchall()
            old_state = self._meal_state(connection, meal_id)
            if connection.execute("SELECT 1 FROM meal_changes WHERE change_id=?", (correction_id,)).fetchone():
                raise IdempotencyConflict("correction ID is already in use")
            connection.execute("DELETE FROM meal_ingredients WHERE meal_id=?", (meal_id,))
            for food_id, mass_mg in new_masses.items():
                previous = next((row for row in old_rows if row["food_id"] == food_id), None)
                nutrition = None
                if previous is not None and previous["nutrition_version"] is not None:
                    nutrition = connection.execute(
                        "SELECT * FROM nutrition_records WHERE source_mode=? AND food_id=? AND version=?",
                        (self.source_mode, food_id, previous["nutrition_version"]),
                    ).fetchone()
                if nutrition is None:
                    nutrition = self._current_nutrition(connection, self.source_mode, food_id)
                per_100 = (
                    {key: None for key in NUTRIENT_KEYS}
                    if nutrition is None
                    else decode_nutrients(nutrition["nutrients_json"])
                )
                total = nutrient_totals(per_100, mass_mg)
                connection.execute(
                    "INSERT INTO meal_ingredients(meal_id,food_id,mass_mg,nutrition_version,nutrition_source,source_record_id,nutrients_per_100_json,nutrients_total_json) "
                    "VALUES (?,?,?,?,?,?,?,?)",
                    (
                        meal_id,
                        food_id,
                        mass_mg,
                        None if nutrition is None else nutrition["version"],
                        None if nutrition is None else nutrition["source"],
                        None if nutrition is None else nutrition["source_record_id"],
                        encode_nutrients(per_100),
                        encode_nutrients(total),
                    ),
                )
            new_unresolved = meal["net_mass_mg"] - sum(new_masses.values())
            if sum(new_masses.values()) + new_unresolved != meal["net_mass_mg"]:
                raise DomainValidationError("meal edit violates the mass conservation invariant")
            new_revision = meal["revision"] + 1
            connection.execute(
                "UPDATE meals SET unresolved_mass_mg=?,is_complete=?,revision=? WHERE meal_id=?",
                (
                    new_unresolved,
                    int(new_unresolved == 0),
                    new_revision,
                    meal_id,
                ),
            )
            new_state = self._meal_state(connection, meal_id)
            connection.execute(
                "INSERT INTO meal_changes(change_id,meal_id,owner_user_id,action,revision,changed_at,old_state_json,new_state_json) "
                "VALUES (?,?,?,'edit',?,?,?,?)",
                (
                    correction_id,
                    meal_id,
                    user_id,
                    new_revision,
                    _timestamp(edited_at, "edited_at"),
                    _canonical_json(old_state),
                    _canonical_json(new_state),
                ),
            )
            self._record_idempotency(connection, user_id, meal_id, "edit", idempotency_key, digest, edited_at)
            return self._saved_meal_for_owner(connection, user_id, meal_id)

    def delete_meal(
        self,
        user_id: str,
        meal_id: str,
        *,
        deletion_id: str,
        idempotency_key: str,
        expected_revision: int,
        deleted_at: datetime,
    ) -> SavedMeal:
        user_id = identifier(user_id, "user_id")
        meal_id = identifier(meal_id, "meal_id")
        deletion_id = identifier(deletion_id, "deletion_id")
        idempotency_key = identifier(idempotency_key, "idempotency_key")
        self._validate_revision(expected_revision)
        aware_datetime(deleted_at, "deleted_at")
        payload = {
            "user_id": user_id,
            "meal_id": meal_id,
            "deletion_id": deletion_id,
            "expected_revision": expected_revision,
            "deleted_at": _timestamp(deleted_at, "deleted_at"),
        }
        digest = _request_hash(payload)
        with self._store.transaction() as connection:
            if self._is_replay(connection, user_id, meal_id, "delete", idempotency_key, digest):
                return self._saved_meal_for_owner(connection, user_id, meal_id)
            meal = self._owned_meal(connection, user_id, meal_id)
            self._expect_revision(meal, expected_revision)
            if meal["deleted_at_us"] is not None:
                raise DomainValidationError("meal is already deleted")
            if connection.execute("SELECT 1 FROM meal_changes WHERE change_id=?", (deletion_id,)).fetchone():
                raise IdempotencyConflict("deletion ID is already in use")
            old_state = self._meal_state(connection, meal_id)
            new_revision = meal["revision"] + 1
            deleted_at_us = _timestamp_us(deleted_at)
            connection.execute(
                "UPDATE meals SET deleted_at_us=?,revision=? WHERE meal_id=?",
                (deleted_at_us, new_revision, meal_id),
            )
            connection.execute(
                "INSERT INTO meal_changes(change_id,meal_id,owner_user_id,action,revision,changed_at,old_state_json,new_state_json) "
                "VALUES (?,?,?,'delete',?,?,?,?)",
                (
                    deletion_id,
                    meal_id,
                    user_id,
                    new_revision,
                    _timestamp(deleted_at, "deleted_at"),
                    _canonical_json(old_state),
                    _canonical_json({"deleted_at": _timestamp(deleted_at, "deleted_at")}),
                ),
            )
            self._record_idempotency(connection, user_id, meal_id, "delete", idempotency_key, digest, deleted_at)
            return self._saved_meal_for_owner(connection, user_id, meal_id)

    def snapshot(self, user_id: str, session_id: str) -> MealSnapshot:
        user_id = identifier(user_id, "user_id")
        session_id = identifier(session_id, "session_id")
        with self._store.read() as connection:
            return self._snapshot_for_owner(connection, user_id, session_id)

    def event_history(
        self,
        user_id: str,
        session_id: str,
        *,
        after_revision: int = 0,
        limit: int = 100,
    ) -> tuple[MealEventSnapshot, ...]:
        user_id = identifier(user_id, "user_id")
        session_id = identifier(session_id, "session_id")
        if isinstance(after_revision, bool) or not isinstance(after_revision, int) or after_revision < 0:
            raise DomainValidationError("after_revision must be a nonnegative integer")
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 256:
            raise DomainValidationError("event history limit must be between 1 and 256")
        with self._store.read() as connection:
            self._owned_session(connection, user_id, session_id)
            rows = connection.execute(
                "SELECT event_id,kind,status,food_id,delta_mg,revision,resolves_event_id FROM meal_events "
                "WHERE session_id=? AND revision>? ORDER BY revision,created_at,event_id LIMIT ?",
                (session_id, after_revision, limit),
            ).fetchall()
            return tuple(
                MealEventSnapshot(
                    event_id=row["event_id"],
                    kind=row["kind"],
                    status=row["status"],
                    food_id=row["food_id"],
                    delta_mass_g=milligrams_to_grams(row["delta_mg"]),
                    revision=row["revision"],
                    resolves_event_id=row["resolves_event_id"],
                )
                for row in rows
            )

    def daily_totals(self, user_id: str, local_day: date, timezone_name: str) -> DailyTotals:
        user_id = identifier(user_id, "user_id")
        if not isinstance(local_day, date) or isinstance(local_day, datetime):
            raise DomainValidationError("local_day must be a date")
        tz = _timezone(timezone_name)
        start = datetime.combine(local_day, time.min, tzinfo=tz)
        end = datetime.combine(local_day + timedelta(days=1), time.min, tzinfo=tz)
        start_us, end_us = _timestamp_us(start), _timestamp_us(end)
        with self._store.read() as connection:
            rows = connection.execute(
                "SELECT * FROM meals WHERE owner_user_id=? AND source_mode=? AND deleted_at_us IS NULL "
                "AND saved_at_us>=? AND saved_at_us<? ORDER BY saved_at_us,meal_id",
                (user_id, self.source_mode, start_us, end_us),
            ).fetchall()
            total_mass = sum(row["net_mass_mg"] for row in rows)
            nutrient_sum = {key: Decimal(0) for key in NUTRIENT_KEYS}
            nutrient_coverage = {key: 0 for key in NUTRIENT_KEYS}
            nutrient_any = {key: False for key in NUTRIENT_KEYS}
            nutrient_complete = True
            for meal in rows:
                if not meal["is_complete"]:
                    nutrient_complete = False
                ingredients = connection.execute(
                    "SELECT mass_mg,nutrients_total_json FROM meal_ingredients WHERE meal_id=?",
                    (meal["meal_id"],),
                ).fetchall()
                for ingredient in ingredients:
                    values = decode_nutrients(ingredient["nutrients_total_json"])
                    for key in NUTRIENT_KEYS:
                        if values[key] is None:
                            nutrient_complete = False
                        else:
                            nutrient_sum[key] += values[key]
                            nutrient_coverage[key] += ingredient["mass_mg"]
                            nutrient_any[key] = True
            totals = {
                key: (
                    None
                    if not nutrient_any[key]
                    else nutrient_sum[key].quantize(Decimal("0.001"))
                )
                for key in NUTRIENT_KEYS
            }
            return DailyTotals(
                local_day=local_day,
                timezone_name=timezone_name,
                meal_count=len(rows),
                net_mass_g=milligrams_to_grams(total_mass),
                nutrient_totals=totals,
                nutrient_coverage_g={
                    key: milligrams_to_grams(value) for key, value in nutrient_coverage.items()
                },
                nutrition_complete=nutrient_complete,
            )

    def registered_devices(self, user_id: str) -> tuple[str, ...]:
        """Return only device IDs registered to this principal; no online state is inferred."""
        user_id = identifier(user_id, "user_id")
        with self._store.read() as connection:
            rows = connection.execute(
                "SELECT device_id FROM devices WHERE owner_user_id=? ORDER BY device_id LIMIT 100",
                (user_id,),
            ).fetchall()
        return tuple(row["device_id"] for row in rows)

    def is_device_registered(self, device_id: str) -> bool:
        """Return whether an app principal has paired this device on this database."""
        device_id = identifier(device_id, "device_id")
        with self._store.read() as connection:
            row = connection.execute(
                "SELECT 1 FROM devices WHERE device_id=? LIMIT 1", (device_id,)
            ).fetchone()
        return row is not None

    def current_session(self, user_id: str) -> MealSnapshot | None:
        """Return the newest active session owned by a user, if one exists."""
        user_id = identifier(user_id, "user_id")
        with self._store.read() as connection:
            row = connection.execute(
                "SELECT session_id FROM meal_sessions WHERE owner_user_id=? "
                "AND status IN ('awaiting_tare','ready','review_required') "
                "ORDER BY started_at DESC,session_id DESC LIMIT 1",
                (user_id,),
            ).fetchone()
            if row is None:
                return None
            return self._snapshot_for_owner(connection, user_id, row["session_id"])

    def catalog(self, *, query: str = "", limit: int = 50) -> tuple[dict[str, object], ...]:
        """Search only foods with a current, verified nutrition record in this mode."""
        if not isinstance(query, str) or len(query) > 96:
            raise DomainValidationError("catalog query must be at most 96 characters")
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 100:
            raise DomainValidationError("catalog limit must be between 1 and 100")
        pattern = f"%{query.strip().casefold()}%"
        with self._store.read() as connection:
            rows = connection.execute(
                "SELECT DISTINCT n.food_id,n.version,n.source,n.source_record_id,n.nutrients_json "
                "FROM nutrition_records AS n "
                "JOIN taxonomy_foods AS tf ON tf.source_mode=n.source_mode AND tf.food_id=n.food_id "
                "JOIN taxonomies AS t ON t.source_mode=tf.source_mode AND t.version=tf.version "
                "WHERE n.source_mode=? AND n.is_current=1 AND n.verified=1 "
                "AND (? != 'production' OR t.reviewed_by IS NOT NULL) "
                "AND lower(n.food_id) LIKE ? ORDER BY n.food_id LIMIT ?",
                (self.source_mode, self.source_mode, pattern, limit),
            ).fetchall()
        items = []
        for row in rows:
            item = {
                "food_id": row["food_id"],
                "nutrition_version": row["version"],
                "source": row["source"],
                "source_record_id": row["source_record_id"],
                "nutrients_per_100g": decode_nutrients(row["nutrients_json"]),
            }
            item.update(usda_food_metadata(row["food_id"], row["version"]) or {})
            items.append(item)
        return tuple(items)

    def saved_meal(self, user_id: str, meal_id: str) -> SavedMeal:
        user_id = identifier(user_id, "user_id")
        meal_id = identifier(meal_id, "meal_id")
        with self._store.read() as connection:
            return self._saved_meal_for_owner(connection, user_id, meal_id)

    def meal_history(self, user_id: str, *, limit: int = 50, offset: int = 0) -> tuple[SavedMeal, ...]:
        user_id = identifier(user_id, "user_id")
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 100:
            raise DomainValidationError("history limit must be between 1 and 100")
        if isinstance(offset, bool) or not isinstance(offset, int) or not 0 <= offset <= 100_000:
            raise DomainValidationError("history offset must be between 0 and 100000")
        with self._store.read() as connection:
            rows = connection.execute(
                "SELECT meal_id FROM meals WHERE owner_user_id=? AND source_mode=? AND deleted_at_us IS NULL "
                "ORDER BY saved_at_us DESC,meal_id DESC LIMIT ? OFFSET ?",
                (user_id, self.source_mode, limit, offset),
            ).fetchall()
            return tuple(self._saved_meal_for_owner(connection, user_id, row["meal_id"]) for row in rows)

    def _validate_observation(self, observation, session, connection) -> tuple[int, int]:
        before = observation.before_weight
        after = observation.after_weight
        before_mg = self._validate_weight(
            before,
            expected_device=session["device_id"],
            calibration_version=session["calibration_version"],
            allow_any_boot=False,
        )
        if before.boot_id != session["last_boot_id"] or before.sequence <= session["last_sequence"]:
            raise DomainValidationError("before weight is stale, replayed, or from a different device boot")
        if abs(before_mg - session["net_mass_mg"]) > self._mass_tolerance_mg:
            raise DomainValidationError("before weight does not match the stored meal mass within tolerance")
        readings = [before, *observation.capture_weights, after]
        if len(observation.capture_weights) < 2:
            raise DomainValidationError("capture requires at least two independent stable readings")
        previous_sequence = before.sequence
        previous_time = before.host_received_at
        values = [before_mg]
        for reading in readings[1:]:
            value = self._validate_weight(
                reading,
                expected_device=session["device_id"],
                calibration_version=session["calibration_version"],
                allow_any_boot=False,
            )
            if reading.boot_id != before.boot_id or reading.sequence <= previous_sequence:
                raise DomainValidationError("weight sequences must increase within one device boot")
            if reading.host_received_at <= previous_time:
                raise DomainValidationError("weight timestamps must increase")
            previous_sequence = reading.sequence
            previous_time = reading.host_received_at
            values.append(value)
        capture_values = values[1:]
        if max(capture_values) - min(capture_values) > self._stability_tolerance_mg:
            raise DomainValidationError("mass changed during the pending capture")
        if max(abs(value - values[-1]) for value in capture_values) > self._stability_tolerance_mg:
            raise DomainValidationError("after weight does not agree with stable capture readings")
        self._validate_frame_groups(observation, connection)
        return before_mg, values[-1]

    def _validate_frame_groups(self, observation: MealObservation, connection: sqlite3.Connection) -> None:
        before_frames = observation.before_frames
        after_frames = observation.after_frames
        if len(before_frames) < 2 or len(after_frames) < 2:
            raise DomainValidationError("capture requires at least two before and two after frames")
        all_frames = before_frames + after_frames
        if len({frame.frame_id for frame in all_frames}) != len(all_frames):
            raise DomainValidationError("frame IDs must be independent within an observation")
        for group in (before_frames, after_frames):
            camera_ids = {frame.camera_id for frame in group}
            boots = {frame.boot_id for frame in group}
            if len(camera_ids) != 1 or len(boots) != 1:
                raise DomainValidationError("each frame group must use one camera and boot")
            if any(frame.source_mode != observation.source_mode for frame in group):
                raise DatabaseModeError("frame source mode differs from observation mode")
            if any(frame.quality_status != "accepted" for frame in group):
                raise DomainValidationError("rejected frame quality cannot enter meal fusion")
            if any(
                second.sequence <= first.sequence or second.captured_at <= first.captured_at
                for first, second in zip(group, group[1:])
            ):
                raise DomainValidationError("frame sequence and timestamps must be fresh and increasing")
        if before_frames[0].camera_id != after_frames[0].camera_id:
            raise DomainValidationError("camera identity changed during a meal session")
        if before_frames[0].boot_id != after_frames[0].boot_id:
            raise DomainValidationError("camera reboot invalidates the pending frame baseline")
        if after_frames[0].sequence <= before_frames[-1].sequence:
            raise DomainValidationError("after frames must follow the before frames")
        if not observation.before_weight.host_received_at < before_frames[0].captured_at:
            raise DomainValidationError("before frames must follow the baseline weight")
        if not before_frames[-1].captured_at < observation.capture_weights[0].host_received_at:
            raise DomainValidationError("before frames must precede the capture readings")
        if not observation.capture_weights[-1].host_received_at < after_frames[0].captured_at:
            raise DomainValidationError("after frames must follow stable capture readings")
        if not after_frames[-1].captured_at < observation.after_weight.host_received_at:
            raise DomainValidationError("after frames must precede the terminal weight")
        prior = connection.execute(
            "SELECT camera_id,boot_id,MAX(sequence) AS last_sequence FROM event_frames WHERE session_id=? GROUP BY camera_id,boot_id",
            (observation.session_id,),
        ).fetchall()
        for row in prior:
            if row["camera_id"] != before_frames[0].camera_id or row["boot_id"] != before_frames[0].boot_id:
                raise DomainValidationError("camera identity or boot changed during this session")
        if prior and min(frame.sequence for frame in all_frames) <= max(row["last_sequence"] for row in prior):
            raise DomainValidationError("frame sequence is stale or replayed")

    def _validate_weight(
        self,
        observation,
        *,
        expected_device: str,
        calibration_version: str | None,
        allow_any_boot: bool,
    ) -> int:
        if observation.schema_version != 1:
            raise DomainValidationError("unsupported weight observation schema version")
        identifier(observation.device_id, "weight device_id")
        identifier(observation.boot_id, "weight boot_id")
        if (
            isinstance(observation.sequence, bool)
            or not isinstance(observation.sequence, int)
            or observation.sequence < 1
            or isinstance(observation.device_monotonic_ms, bool)
            or not isinstance(observation.device_monotonic_ms, int)
            or observation.device_monotonic_ms < 0
        ):
            raise DomainValidationError("weight sequence and device time must be valid integers")
        if observation.device_id != expected_device:
            raise OwnershipError("weight observation came from the wrong device")
        if observation.status != "ok" or observation.error is not None:
            raise DomainValidationError("device-reported errors cannot enter meal fusion")
        if observation.stability_state != "stable":
            raise DomainValidationError("weight observation must be stable")
        if observation.calibration_status != "valid" or observation.calibrated_grams is None:
            raise DomainValidationError("weight observation requires valid calibration")
        identifier(observation.calibration_version, "calibration_version")
        if observation.tare_status != "tared":
            raise DomainValidationError("weight observation must use the acknowledged virtual tare")
        if calibration_version is not None and observation.calibration_version != calibration_version:
            raise DomainValidationError("calibration version changed during an active session")
        if not allow_any_boot and not observation.boot_id:
            raise DomainValidationError("weight boot identity is missing")
        grams = as_decimal(observation.calibrated_grams, "calibrated_grams")
        if grams < 0:
            raise DomainValidationError("net food mass cannot be negative")
        aware_datetime(observation.host_received_at, "weight host_received_at")
        return grams_to_milligrams(grams, "calibrated_grams")

    def _snapshot_for_owner(self, connection, user_id: str, session_id: str) -> MealSnapshot:
        row = connection.execute(
            "SELECT * FROM meal_sessions WHERE session_id=? AND owner_user_id=?",
            (session_id, user_id),
        ).fetchone()
        if row is None:
            raise OwnershipError("session does not exist for this user")
        return _snapshot_from_row(connection, row)

    @staticmethod
    def _owned_session(connection, user_id: str, session_id: str):
        row = connection.execute(
            "SELECT * FROM meal_sessions WHERE session_id=? AND owner_user_id=?",
            (session_id, user_id),
        ).fetchone()
        if row is None:
            raise OwnershipError("session does not exist for this user")
        return row

    @staticmethod
    def _owned_meal(connection, user_id: str, meal_id: str):
        row = connection.execute(
            "SELECT * FROM meals WHERE meal_id=? AND owner_user_id=?",
            (meal_id, user_id),
        ).fetchone()
        if row is None:
            raise OwnershipError("meal does not exist for this user")
        return row

    @staticmethod
    def _validate_revision(revision: int) -> None:
        if isinstance(revision, bool) or not isinstance(revision, int) or revision < 1:
            raise DomainValidationError("expected revision must be a positive integer")

    @staticmethod
    def _expect_revision(row, expected: int) -> None:
        if row["revision"] != expected:
            raise RevisionConflict(f"expected revision {expected}, current revision is {row['revision']}")

    @staticmethod
    def _is_replay(connection, user_id, scope_id, action, key, request_hash) -> bool:
        row = connection.execute(
            "SELECT action,request_hash FROM idempotency_records WHERE owner_user_id=? AND scope_id=? AND idempotency_key=?",
            (user_id, scope_id, key),
        ).fetchone()
        if row is None:
            return False
        if row["action"] != action or row["request_hash"] != request_hash:
            raise IdempotencyConflict("idempotency key was reused with different request content")
        return True

    @staticmethod
    def _has_unresolved_events(connection, session_id: str) -> bool:
        return connection.execute(
            "SELECT 1 FROM meal_events WHERE session_id=? AND status='unresolved' LIMIT 1",
            (session_id,),
        ).fetchone() is not None

    @staticmethod
    def _record_idempotency(connection, user_id, scope_id, action, key, request_hash, created_at) -> None:
        connection.execute(
            "INSERT INTO idempotency_records(owner_user_id,scope_id,action,idempotency_key,request_hash,created_at) "
            "VALUES (?,?,?,?,?,?)",
            (user_id, scope_id, action, key, request_hash, _timestamp(created_at, "command timestamp")),
        )

    @staticmethod
    def _current_nutrition(connection, source_mode: str, food_id: str):
        return connection.execute(
            "SELECT * FROM nutrition_records WHERE source_mode=? AND food_id=? AND is_current=1 AND verified=1",
            (source_mode, food_id),
        ).fetchone()

    @staticmethod
    def _assert_conservation(connection, session_id: str) -> None:
        session = connection.execute(
            "SELECT net_mass_mg,unresolved_mass_mg FROM meal_sessions WHERE session_id=?",
            (session_id,),
        ).fetchone()
        attributed = connection.execute(
            "SELECT COALESCE(SUM(mass_mg),0) AS total FROM session_ingredients WHERE session_id=?",
            (session_id,),
        ).fetchone()["total"]
        if attributed + session["unresolved_mass_mg"] != session["net_mass_mg"]:
            raise DomainValidationError("mass conservation invariant failed")

    def _saved_meal_for_owner(self, connection, user_id: str, meal_id: str) -> SavedMeal:
        row = connection.execute(
            "SELECT * FROM meals WHERE meal_id=? AND owner_user_id=?", (meal_id, user_id)
        ).fetchone()
        if row is None:
            raise OwnershipError("saved meal does not exist for this user")
        ingredient_rows = connection.execute(
            "SELECT * FROM meal_ingredients WHERE meal_id=? ORDER BY food_id", (meal_id,)
        ).fetchall()
        ingredients: dict[str, IngredientSnapshot] = {}
        nutrient_sums = {key: Decimal(0) for key in NUTRIENT_KEYS}
        coverage = {key: 0 for key in NUTRIENT_KEYS}
        any_value = {key: False for key in NUTRIENT_KEYS}
        complete = bool(row["is_complete"])
        for item in ingredient_rows:
            per_100 = decode_nutrients(item["nutrients_per_100_json"])
            totals = decode_nutrients(item["nutrients_total_json"])
            ingredients[item["food_id"]] = IngredientSnapshot(
                food_id=item["food_id"],
                mass_g=milligrams_to_grams(item["mass_mg"]),
                nutrition_version=item["nutrition_version"],
                source=item["nutrition_source"],
                source_record_id=item["source_record_id"],
                nutrients_per_100g=per_100,
                nutrients_total=totals,
            )
            for key in NUTRIENT_KEYS:
                if totals[key] is None:
                    complete = False
                else:
                    nutrient_sums[key] += totals[key]
                    coverage[key] += item["mass_mg"]
                    any_value[key] = True
        nutrient_totals = {
            key: None if not any_value[key] else nutrient_sums[key].quantize(Decimal("0.001"))
            for key in NUTRIENT_KEYS
        }
        return SavedMeal(
            meal_id=row["meal_id"],
            session_id=row["session_id"],
            user_id=row["owner_user_id"],
            revision=row["revision"],
            saved_at=_from_timestamp(row["saved_at"]),
            timezone_name=row["timezone_name"],
            net_mass_g=milligrams_to_grams(row["net_mass_mg"]),
            unresolved_mass_g=milligrams_to_grams(row["unresolved_mass_mg"]),
            ingredients=ingredients,
            nutrient_totals=nutrient_totals,
            nutrient_coverage_g={key: milligrams_to_grams(value) for key, value in coverage.items()},
            nutrition_complete=complete,
            is_deleted=row["deleted_at_us"] is not None,
        )

    def _meal_state(self, connection, meal_id: str) -> dict[str, object]:
        row = connection.execute("SELECT * FROM meals WHERE meal_id=?", (meal_id,)).fetchone()
        ingredients = connection.execute(
            "SELECT * FROM meal_ingredients WHERE meal_id=? ORDER BY food_id", (meal_id,)
        ).fetchall()
        return {
            "revision": row["revision"],
            "net_mass_mg": row["net_mass_mg"],
            "unresolved_mass_mg": row["unresolved_mass_mg"],
            "ingredients": {
                item["food_id"]: {
                    "mass_mg": item["mass_mg"],
                    "nutrition_version": item["nutrition_version"],
                    "nutrition_source": item["nutrition_source"],
                    "source_record_id": item["source_record_id"],
                    "nutrients_per_100_json": item["nutrients_per_100_json"],
                    "nutrients_total_json": item["nutrients_total_json"],
                }
                for item in ingredients
            },
            "deleted_at_us": row["deleted_at_us"],
        }
