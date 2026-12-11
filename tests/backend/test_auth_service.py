from __future__ import annotations

from datetime import datetime, timedelta, timezone
import hashlib
import sqlite3

import pytest

from backend.auth import (
    AuthInputError,
    AuthService,
    AuthenticationError,
    RegistrationConflict,
)
from backend.meals.contracts import DatabaseModeError


UTC = timezone.utc
NOW = datetime(2026, 12, 9, 12, 0, tzinfo=UTC)
PASSWORD = "correct horse battery staple"


class MutableClock:
    def __init__(self, now: datetime = NOW) -> None:
        self.now = now

    def __call__(self) -> datetime:
        return self.now


def test_registration_login_and_logout_persist_only_hashes(tmp_path):
    database_path = tmp_path / "accounts.sqlite3"
    service = AuthService(database_path, clock=MutableClock())
    user = service.register(" Owner@Example.com ", PASSWORD)
    assert user.email == "owner@example.com"

    session = service.login("OWNER@example.com", PASSWORD)
    assert session.user == user
    assert session.token_type == "bearer"
    assert service.current_user(session.access_token) == user

    with sqlite3.connect(database_path) as connection:
        credential = connection.execute(
            "SELECT email_normalized,password_salt,password_hash,scrypt_n,scrypt_r,scrypt_p "
            "FROM auth_credentials WHERE user_id=?",
            (user.user_id,),
        ).fetchone()
        stored_token_hash = connection.execute(
            "SELECT token_hash FROM auth_sessions WHERE user_id=?",
            (user.user_id,),
        ).fetchone()[0]
    assert credential[0] == user.email
    assert len(credential[1]) == 16
    assert len(credential[2]) == 32
    assert credential[1] != PASSWORD.encode("utf-8")
    assert credential[2] != PASSWORD.encode("utf-8")
    assert (credential[3], credential[4], credential[5]) == (1 << 14, 8, 5)
    assert stored_token_hash == hashlib.sha256(session.access_token.encode("ascii")).hexdigest()
    assert stored_token_hash != session.access_token

    assert service.logout(session.access_token) is True
    assert service.logout(session.access_token) is False
    with pytest.raises(AuthenticationError):
        service.current_user(session.access_token)
    service.close()


def test_login_errors_do_not_distinguish_unknown_email_from_wrong_password(tmp_path):
    service = AuthService(tmp_path / "accounts.sqlite3", clock=MutableClock())
    service.register("owner@example.com", PASSWORD)

    with pytest.raises(AuthenticationError, match="invalid email or password"):
        service.login("missing@example.com", PASSWORD)
    with pytest.raises(AuthenticationError, match="invalid email or password"):
        service.login("owner@example.com", "not the right password")
    service.close()


def test_registration_normalizes_unique_email_and_enforces_password_policy(tmp_path):
    service = AuthService(tmp_path / "accounts.sqlite3", clock=MutableClock())
    service.register("owner@example.com", PASSWORD)
    with pytest.raises(RegistrationConflict):
        service.register(" OWNER@EXAMPLE.COM ", PASSWORD)
    with pytest.raises(AuthInputError, match="12 characters"):
        service.register("short@example.com", "too-short")
    with pytest.raises(AuthInputError, match="email"):
        service.register("not-an-email", PASSWORD)
    service.close()


def test_registration_persists_trimmed_display_name_for_login_and_current_user(tmp_path):
    database_path = tmp_path / "accounts.sqlite3"
    service = AuthService(database_path, clock=MutableClock())

    user = service.register(
        "owner@example.com",
        PASSWORD,
        display_name="  Karim Nagiub  ",
    )
    session = service.login("owner@example.com", PASSWORD)

    assert user.display_name == "Karim Nagiub"
    assert session.user == user
    assert service.current_user(session.access_token) == user
    with sqlite3.connect(database_path) as connection:
        stored_name = connection.execute(
            "SELECT display_name FROM users WHERE user_id=?",
            (user.user_id,),
        ).fetchone()[0]
    assert stored_name == "Karim Nagiub"
    service.close()


@pytest.mark.parametrize("display_name", ["", "   ", "x" * 61, "bad\nname"])
def test_registration_rejects_invalid_display_name(tmp_path, display_name):
    service = AuthService(tmp_path / "accounts.sqlite3", clock=MutableClock())
    with pytest.raises(AuthInputError, match="display name"):
        service.register("owner@example.com", PASSWORD, display_name=display_name)
    service.close()


def test_sessions_expire_and_ttl_is_bounded(tmp_path):
    clock = MutableClock()
    service = AuthService(
        tmp_path / "accounts.sqlite3",
        session_ttl_seconds=60,
        clock=clock,
    )
    user = service.register("owner@example.com", PASSWORD)
    session = service.login("owner@example.com", PASSWORD)
    assert service.current_user(session.access_token) == user
    clock.now += timedelta(seconds=60)
    with pytest.raises(AuthenticationError):
        service.current_user(session.access_token)
    service.close()

    with pytest.raises(AuthInputError, match="session lifetime"):
        AuthService(tmp_path / "invalid-ttl.sqlite3", session_ttl_seconds=0)


def test_corrupt_hash_parameters_cannot_increase_login_work_factor(tmp_path):
    database_path = tmp_path / "accounts.sqlite3"
    service = AuthService(database_path, clock=MutableClock())
    user = service.register("owner@example.com", PASSWORD)
    with sqlite3.connect(database_path) as connection:
        connection.execute("PRAGMA ignore_check_constraints=ON")
        connection.execute(
            "UPDATE auth_credentials SET scrypt_n=?,scrypt_p=? WHERE user_id=?",
            (1 << 30, 1_000_000, user.user_id),
        )

    with pytest.raises(AuthenticationError, match="invalid email or password"):
        service.login("owner@example.com", PASSWORD)
    service.close()


def test_auth_migration_preserves_existing_production_user_data(tmp_path):
    database_path = tmp_path / "existing-v1.sqlite3"
    with sqlite3.connect(database_path) as connection:
        connection.execute("CREATE TABLE store_meta(key TEXT PRIMARY KEY,value TEXT NOT NULL)")
        connection.execute("INSERT INTO store_meta(key,value) VALUES ('source_mode','production')")
        connection.execute("CREATE TABLE users(user_id TEXT PRIMARY KEY)")
        connection.execute("INSERT INTO users(user_id) VALUES ('existing-user')")
        connection.execute("PRAGMA user_version=1")

    service = AuthService(database_path, clock=MutableClock())
    service.register("new@example.com", PASSWORD)
    with sqlite3.connect(database_path) as connection:
        version = connection.execute("PRAGMA user_version").fetchone()[0]
        users = {row[0] for row in connection.execute("SELECT user_id FROM users")}
        tables = {row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert version == 4
    assert "existing-user" in users
    assert {"auth_credentials", "auth_sessions", "user_goals"} <= tables
    with sqlite3.connect(database_path) as connection:
        user_columns = {row[1] for row in connection.execute("PRAGMA table_info(users)")}
    assert "display_name" in user_columns
    service.close()


def test_schema_three_migration_preserves_existing_account_and_session(tmp_path):
    database_path = tmp_path / "schema-three.sqlite3"
    original = AuthService(database_path, clock=MutableClock())
    user = original.register("owner@example.com", PASSWORD)
    session = original.login("owner@example.com", PASSWORD)
    original.close()

    with sqlite3.connect(database_path) as connection:
        connection.execute("ALTER TABLE users DROP COLUMN display_name")
        connection.execute("PRAGMA user_version=3")

    upgraded = AuthService(database_path, clock=MutableClock())
    restored = upgraded.current_user(session.access_token)
    signed_in = upgraded.login("owner@example.com", PASSWORD).user

    assert restored.user_id == signed_in.user_id == user.user_id
    assert restored.email == signed_in.email == user.email
    assert restored.display_name is None
    with sqlite3.connect(database_path) as connection:
        version = connection.execute("PRAGMA user_version").fetchone()[0]
        user_columns = {row[1] for row in connection.execute("PRAGMA table_info(users)")}
    assert version == 4
    assert "display_name" in user_columns
    upgraded.close()


def test_fixture_database_cannot_be_used_for_real_authentication(tmp_path):
    from backend.database.sqlite import SQLiteStore

    database_path = tmp_path / "fixture.sqlite3"
    fixture_store = SQLiteStore(database_path, source_mode="fixture")
    fixture_store.close()
    with pytest.raises(DatabaseModeError):
        AuthService(database_path, clock=MutableClock())


def test_auth_user_is_usable_by_the_existing_production_meal_service(tmp_path):
    from backend.meals.service import MealService

    database_path = tmp_path / "shared-production.sqlite3"
    auth = AuthService(database_path, clock=MutableClock())
    user = auth.register("owner@example.com", PASSWORD)
    auth.close()

    meals = MealService(database_path, source_mode="production")
    meals.register_device(user.user_id, "scale-owner-device")
    meals.close()
