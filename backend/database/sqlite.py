"""Versioned SQLite store with serialized, rollback-safe write transactions."""

from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path
import sqlite3
from threading import RLock
from typing import Iterator

from backend.meals.contracts import DatabaseModeError, DomainValidationError, SourceMode


_SCHEMA_VERSION = 4


class SQLiteStore:
    def __init__(self, database_path: str | Path, *, source_mode: SourceMode) -> None:
        if source_mode not in {"fixture", "production"}:
            raise DomainValidationError("source_mode must be fixture or production")
        if str(database_path) == ":memory:":
            self.database_path: str | Path = ":memory:"
            connection_target = ":memory:"
        else:
            path = Path(database_path).expanduser().absolute()
            self.database_path = path
            connection_target = str(path)
        self.source_mode = source_mode
        self._lock = RLock()
        self._closed = False
        self._connection = sqlite3.connect(
            connection_target,
            timeout=10,
            isolation_level=None,
            check_same_thread=False,
        )
        self._connection.row_factory = sqlite3.Row
        self._connection.execute("PRAGMA foreign_keys = ON")
        self._connection.execute("PRAGMA busy_timeout = 10000")
        self._check_mode_and_migrate()

    @property
    def connection(self) -> sqlite3.Connection:
        if self._closed:
            raise RuntimeError("SQLite store is closed")
        return self._connection

    def _check_mode_and_migrate(self) -> None:
        existing_meta = self._connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='store_meta'"
        ).fetchone()
        if existing_meta:
            row = self._connection.execute(
                "SELECT value FROM store_meta WHERE key='source_mode'"
            ).fetchone()
            if row is not None and row["value"] != self.source_mode:
                self._connection.close()
                self._closed = True
                raise DatabaseModeError(
                    f"database is {row['value']} mode and cannot open as {self.source_mode}"
                )
        current_version = int(self._connection.execute("PRAGMA user_version").fetchone()[0])
        if current_version > _SCHEMA_VERSION:
            self._connection.close()
            self._closed = True
            raise DomainValidationError(
                f"database schema {current_version} is newer than supported {_SCHEMA_VERSION}"
            )
        with self.transaction() as connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS store_meta (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS users (
                    user_id TEXT PRIMARY KEY,
                    display_name TEXT
                );
                CREATE TABLE IF NOT EXISTS auth_credentials (
                    user_id TEXT PRIMARY KEY REFERENCES users(user_id) ON DELETE CASCADE,
                    email_normalized TEXT NOT NULL UNIQUE,
                    password_salt BLOB NOT NULL CHECK(length(password_salt) = 16),
                    password_hash BLOB NOT NULL CHECK(length(password_hash) = 32),
                    scrypt_n INTEGER NOT NULL CHECK(scrypt_n >= 16384),
                    scrypt_r INTEGER NOT NULL CHECK(scrypt_r = 8),
                    scrypt_p INTEGER NOT NULL CHECK(scrypt_p = 5),
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS auth_sessions (
                    token_hash TEXT PRIMARY KEY CHECK(length(token_hash) = 64),
                    user_id TEXT NOT NULL REFERENCES auth_credentials(user_id) ON DELETE CASCADE,
                    created_at TEXT NOT NULL,
                    expires_at TEXT NOT NULL,
                    revoked_at TEXT
                );
                CREATE INDEX IF NOT EXISTS auth_sessions_user_expiry
                    ON auth_sessions(user_id, expires_at);
                CREATE TABLE IF NOT EXISTS user_goals (
                    user_id TEXT PRIMARY KEY REFERENCES users(user_id) ON DELETE CASCADE,
                    timezone_name TEXT NOT NULL,
                    energy_kcal TEXT,
                    protein_g TEXT,
                    carbohydrate_g TEXT,
                    fat_g TEXT,
                    fiber_g TEXT,
                    sodium_mg TEXT,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS devices (
                    device_id TEXT PRIMARY KEY,
                    owner_user_id TEXT NOT NULL REFERENCES users(user_id),
                    UNIQUE (device_id, owner_user_id)
                );
                CREATE TABLE IF NOT EXISTS taxonomies (
                    source_mode TEXT NOT NULL CHECK (source_mode IN ('fixture','production')),
                    version TEXT NOT NULL,
                    reviewed_by TEXT,
                    reviewed_at TEXT,
                    PRIMARY KEY (source_mode, version)
                );
                CREATE TABLE IF NOT EXISTS taxonomy_foods (
                    source_mode TEXT NOT NULL,
                    version TEXT NOT NULL,
                    food_id TEXT NOT NULL,
                    PRIMARY KEY (source_mode, version, food_id),
                    FOREIGN KEY (source_mode, version)
                        REFERENCES taxonomies(source_mode, version)
                );
                CREATE TABLE IF NOT EXISTS nutrition_records (
                    source_mode TEXT NOT NULL CHECK (source_mode IN ('fixture','production')),
                    food_id TEXT NOT NULL,
                    version TEXT NOT NULL,
                    source TEXT NOT NULL,
                    source_record_id TEXT,
                    verified INTEGER NOT NULL CHECK (verified IN (0,1)),
                    nutrients_json TEXT NOT NULL,
                    is_current INTEGER NOT NULL CHECK (is_current IN (0,1)),
                    PRIMARY KEY (source_mode, food_id, version)
                );
                CREATE UNIQUE INDEX IF NOT EXISTS one_current_nutrition_per_food
                    ON nutrition_records(source_mode, food_id) WHERE is_current=1;
                CREATE TABLE IF NOT EXISTS meal_sessions (
                    session_id TEXT PRIMARY KEY,
                    owner_user_id TEXT NOT NULL REFERENCES users(user_id),
                    device_id TEXT NOT NULL,
                    source_mode TEXT NOT NULL CHECK (source_mode IN ('fixture','production')),
                    taxonomy_version TEXT NOT NULL,
                    status TEXT NOT NULL CHECK (status IN ('awaiting_tare','ready','review_required','saved','closed')),
                    revision INTEGER NOT NULL CHECK (revision >= 1),
                    started_at TEXT NOT NULL,
                    timezone_name TEXT NOT NULL,
                    calibration_version TEXT,
                    last_boot_id TEXT,
                    last_sequence INTEGER NOT NULL DEFAULT 0,
                    net_mass_mg INTEGER NOT NULL DEFAULT 0,
                    unresolved_mass_mg INTEGER NOT NULL DEFAULT 0,
                    tare_event_id TEXT,
                    UNIQUE (session_id, owner_user_id),
                    FOREIGN KEY (device_id, owner_user_id)
                        REFERENCES devices(device_id, owner_user_id)
                );
                CREATE TABLE IF NOT EXISTS session_ingredients (
                    session_id TEXT NOT NULL REFERENCES meal_sessions(session_id) ON DELETE CASCADE,
                    food_id TEXT NOT NULL,
                    mass_mg INTEGER NOT NULL CHECK (mass_mg > 0),
                    PRIMARY KEY (session_id, food_id)
                );
                CREATE TABLE IF NOT EXISTS meal_events (
                    event_id TEXT PRIMARY KEY,
                    session_id TEXT NOT NULL,
                    owner_user_id TEXT NOT NULL,
                    kind TEXT NOT NULL,
                    status TEXT NOT NULL,
                    food_id TEXT,
                    delta_mg INTEGER NOT NULL,
                    before_mg INTEGER,
                    after_mg INTEGER,
                    created_at TEXT NOT NULL,
                    revision INTEGER NOT NULL,
                    resolves_event_id TEXT REFERENCES meal_events(event_id),
                    details_json TEXT NOT NULL,
                    UNIQUE (session_id, event_id),
                    FOREIGN KEY (session_id, owner_user_id)
                        REFERENCES meal_sessions(session_id, owner_user_id)
                );
                CREATE TABLE IF NOT EXISTS event_frames (
                    session_id TEXT NOT NULL REFERENCES meal_sessions(session_id) ON DELETE CASCADE,
                    frame_id TEXT NOT NULL,
                    camera_id TEXT NOT NULL,
                    boot_id TEXT NOT NULL,
                    sequence INTEGER NOT NULL,
                    event_id TEXT NOT NULL,
                    phase TEXT NOT NULL CHECK (phase IN ('before','after')),
                    PRIMARY KEY (session_id, frame_id),
                    UNIQUE (session_id, camera_id, boot_id, sequence),
                    FOREIGN KEY (session_id, event_id)
                        REFERENCES meal_events(session_id, event_id) ON DELETE CASCADE
                );
                CREATE TABLE IF NOT EXISTS idempotency_records (
                    owner_user_id TEXT NOT NULL REFERENCES users(user_id),
                    scope_id TEXT NOT NULL,
                    action TEXT NOT NULL,
                    idempotency_key TEXT NOT NULL,
                    request_hash TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    PRIMARY KEY (owner_user_id, scope_id, idempotency_key)
                );
                CREATE TABLE IF NOT EXISTS meals (
                    meal_id TEXT PRIMARY KEY,
                    session_id TEXT NOT NULL UNIQUE,
                    owner_user_id TEXT NOT NULL,
                    source_mode TEXT NOT NULL CHECK (source_mode IN ('fixture','production')),
                    saved_at TEXT NOT NULL,
                    saved_at_us INTEGER NOT NULL,
                    timezone_name TEXT NOT NULL,
                    local_day TEXT NOT NULL,
                    revision INTEGER NOT NULL CHECK (revision >= 1),
                    net_mass_mg INTEGER NOT NULL,
                    unresolved_mass_mg INTEGER NOT NULL,
                    is_complete INTEGER NOT NULL CHECK (is_complete IN (0,1)),
                    deleted_at_us INTEGER,
                    FOREIGN KEY (session_id, owner_user_id)
                        REFERENCES meal_sessions(session_id, owner_user_id)
                );
                CREATE TABLE IF NOT EXISTS meal_ingredients (
                    meal_id TEXT NOT NULL REFERENCES meals(meal_id) ON DELETE CASCADE,
                    food_id TEXT NOT NULL,
                    mass_mg INTEGER NOT NULL CHECK (mass_mg > 0),
                    nutrition_version TEXT,
                    nutrition_source TEXT,
                    source_record_id TEXT,
                    nutrients_per_100_json TEXT NOT NULL,
                    nutrients_total_json TEXT NOT NULL,
                    PRIMARY KEY (meal_id, food_id)
                );
                CREATE TABLE IF NOT EXISTS meal_changes (
                    change_id TEXT PRIMARY KEY,
                    meal_id TEXT NOT NULL REFERENCES meals(meal_id),
                    owner_user_id TEXT NOT NULL REFERENCES users(user_id),
                    action TEXT NOT NULL CHECK (action IN ('edit','delete')),
                    revision INTEGER NOT NULL,
                    changed_at TEXT NOT NULL,
                    old_state_json TEXT NOT NULL,
                    new_state_json TEXT NOT NULL
                );
                """
            )
            user_columns = {
                row["name"] for row in connection.execute("PRAGMA table_info(users)")
            }
            if "display_name" not in user_columns:
                connection.execute("ALTER TABLE users ADD COLUMN display_name TEXT")
            mode_row = connection.execute(
                "SELECT value FROM store_meta WHERE key='source_mode'"
            ).fetchone()
            if mode_row is None:
                connection.execute(
                    "INSERT INTO store_meta(key, value) VALUES ('source_mode', ?)",
                    (self.source_mode,),
                )
            elif mode_row["value"] != self.source_mode:
                raise DatabaseModeError(
                    f"database is {mode_row['value']} mode and cannot open as {self.source_mode}"
                )
            connection.execute(f"PRAGMA user_version = {_SCHEMA_VERSION}")

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        if self._closed:
            raise RuntimeError("SQLite store is closed")
        with self._lock:
            self._connection.execute("BEGIN IMMEDIATE")
            try:
                yield self._connection
            except BaseException:
                self._connection.rollback()
                raise
            else:
                self._connection.commit()

    @contextmanager
    def read(self) -> Iterator[sqlite3.Connection]:
        if self._closed:
            raise RuntimeError("SQLite store is closed")
        with self._lock:
            yield self._connection

    def close(self) -> None:
        with self._lock:
            if not self._closed:
                self._connection.close()
                self._closed = True
