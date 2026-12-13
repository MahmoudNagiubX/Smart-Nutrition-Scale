"""Production-only password authentication and opaque bearer sessions."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import re
import secrets
import sqlite3
from pathlib import Path

from backend.auth.contracts import (
    AuthInputError,
    AuthenticatedUser,
    AuthenticationError,
    RegistrationConflict,
    TokenSession,
)
from backend.database.sqlite import SQLiteStore
from backend.meals.contracts import SourceMode


_UTC = timezone.utc
_SCRYPT_N = 1 << 14
_SCRYPT_R = 8
_SCRYPT_P = 5
_SCRYPT_KEY_BYTES = 32
_SCRYPT_SALT_BYTES = 16
_SCRYPT_MAX_MEMORY = 64 * 1024 * 1024
_SUPPORTED_SCRYPT_CONFIGS = {(_SCRYPT_N, _SCRYPT_R, _SCRYPT_P)}
_DEFAULT_SESSION_TTL_SECONDS = 12 * 60 * 60
_MAX_SESSION_TTL_SECONDS = 30 * 24 * 60 * 60
_MAX_PASSWORD_BYTES = 1024
_EMAIL_TOKEN = re.compile(r"^[^\s@]+@[^\s@]+$")
_BEARER_TOKEN = re.compile(r"^[A-Za-z0-9_-]{43}$")


def _password_bytes(value: str, *, registration: bool) -> bytes:
    if not isinstance(value, str):
        raise AuthInputError("password must be text")
    if len(value) > _MAX_PASSWORD_BYTES:
        raise AuthInputError("password must be between 1 and 1024 UTF-8 bytes")
    try:
        encoded = value.encode("utf-8")
    except UnicodeEncodeError as exc:
        raise AuthInputError("password contains invalid Unicode") from exc
    if not encoded or len(encoded) > _MAX_PASSWORD_BYTES:
        raise AuthInputError("password must be between 1 and 1024 UTF-8 bytes")
    if registration and len(value) < 12:
        raise AuthInputError("password must contain at least 12 characters")
    return encoded


def _normalize_email(value: str) -> str:
    if not isinstance(value, str):
        raise AuthInputError("email must be text")
    if len(value) > 1024:
        raise AuthInputError("email must be a valid address no longer than 254 UTF-8 bytes")
    normalized = value.strip().casefold()
    try:
        encoded = normalized.encode("utf-8")
    except UnicodeEncodeError as exc:
        raise AuthInputError("email contains invalid Unicode") from exc
    if (
        not encoded
        or len(encoded) > 254
        or not _EMAIL_TOKEN.fullmatch(normalized)
        or any(ord(character) < 33 or ord(character) == 127 for character in normalized)
    ):
        raise AuthInputError("email must be a valid address no longer than 254 UTF-8 bytes")
    local_part, domain = normalized.split("@", maxsplit=1)
    if len(local_part.encode("utf-8")) > 64 or len(domain.encode("utf-8")) > 253:
        raise AuthInputError("email address part exceeds its supported length")
    if local_part.startswith(".") or local_part.endswith(".") or ".." in local_part:
        raise AuthInputError("email local part is invalid")
    if domain.startswith(".") or domain.endswith(".") or ".." in domain:
        raise AuthInputError("email domain is invalid")
    return normalized


def _normalize_display_name(value: str | None) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise AuthInputError("display name must be text")
    normalized = value.strip()
    if (
        not normalized
        or len(normalized) > 60
        or any(ord(character) < 32 or ord(character) == 127 for character in normalized)
    ):
        raise AuthInputError("display name must contain 1 to 60 printable characters")
    return normalized


def _derive_password_hash(
    password: bytes,
    salt: bytes,
    *,
    n: int = _SCRYPT_N,
    r: int = _SCRYPT_R,
    p: int = _SCRYPT_P,
) -> bytes:
    return hashlib.scrypt(
        password,
        salt=salt,
        n=n,
        r=r,
        p=p,
        dklen=_SCRYPT_KEY_BYTES,
        maxmem=_SCRYPT_MAX_MEMORY,
    )


def _as_utc(value: datetime) -> datetime:
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise RuntimeError("authentication clock must return a timezone-aware datetime")
    return value.astimezone(_UTC)


def _timestamp(value: datetime) -> str:
    return _as_utc(value).isoformat(timespec="microseconds").replace("+00:00", "Z")


def _token_digest(token: str) -> str:
    if not isinstance(token, str) or not _BEARER_TOKEN.fullmatch(token):
        raise AuthenticationError("invalid credentials")
    return hashlib.sha256(token.encode("ascii")).hexdigest()


class AuthService:
    """Manage normalized-email accounts in a production-mode SQLite database.

    Passwords use salted scrypt hashes. The client receives a 256-bit opaque
    token once; only its SHA-256 digest is persisted. Fixture databases are
    rejected by the shared SQLite source-mode guard.
    """

    def __init__(
        self,
        database_path: str | Path,
        *,
        session_ttl_seconds: int = _DEFAULT_SESSION_TTL_SECONDS,
        clock: Callable[[], datetime] | None = None,
        source_mode: SourceMode = "production",
    ) -> None:
        if (
            isinstance(session_ttl_seconds, bool)
            or not isinstance(session_ttl_seconds, int)
            or session_ttl_seconds < 1
            or session_ttl_seconds > _MAX_SESSION_TTL_SECONDS
        ):
            raise AuthInputError("session lifetime must be between 1 second and 30 days")
        self._store = SQLiteStore(database_path, source_mode=source_mode)
        self._session_ttl_seconds = session_ttl_seconds
        self._clock = clock or (lambda: datetime.now(_UTC))
        self._dummy_salt = secrets.token_bytes(_SCRYPT_SALT_BYTES)

    def register(
        self,
        email: str,
        password: str,
        *,
        display_name: str | None = None,
    ) -> AuthenticatedUser:
        normalized_email = _normalize_email(email)
        normalized_name = _normalize_display_name(display_name)
        encoded_password = _password_bytes(password, registration=True)
        salt = secrets.token_bytes(_SCRYPT_SALT_BYTES)
        password_hash = _derive_password_hash(encoded_password, salt)
        now = _timestamp(self._clock())
        user_id = f"user-{secrets.token_hex(16)}"
        try:
            with self._store.transaction() as connection:
                connection.execute(
                    "INSERT INTO users(user_id,display_name) VALUES (?,?)",
                    (user_id, normalized_name),
                )
                connection.execute(
                    "INSERT INTO auth_credentials "
                    "(user_id,email_normalized,password_salt,password_hash,scrypt_n,scrypt_r,scrypt_p,created_at) "
                    "VALUES (?,?,?,?,?,?,?,?)",
                    (
                        user_id,
                        normalized_email,
                        salt,
                        password_hash,
                        _SCRYPT_N,
                        _SCRYPT_R,
                        _SCRYPT_P,
                        now,
                    ),
                )
        except sqlite3.IntegrityError as exc:
            raise RegistrationConflict("an account cannot be registered with that email") from exc
        return AuthenticatedUser(
            user_id=user_id,
            email=normalized_email,
            display_name=normalized_name,
        )

    def login(self, email: str, password: str) -> TokenSession:
        normalized_email = _normalize_email(email)
        encoded_password = _password_bytes(password, registration=False)
        with self._store.read() as connection:
            row = connection.execute(
                "SELECT credentials.user_id,credentials.email_normalized,credentials.password_salt,"
                "credentials.password_hash,credentials.scrypt_n,credentials.scrypt_r,credentials.scrypt_p,"
                "users.display_name FROM auth_credentials AS credentials "
                "JOIN users ON users.user_id=credentials.user_id "
                "WHERE credentials.email_normalized=?",
                (normalized_email,),
            ).fetchone()
        if row is None:
            _derive_password_hash(encoded_password, self._dummy_salt)
            raise AuthenticationError("invalid email or password")

        try:
            params = (int(row["scrypt_n"]), int(row["scrypt_r"]), int(row["scrypt_p"]))
            salt = bytes(row["password_salt"])
            stored_hash = bytes(row["password_hash"])
        except (TypeError, ValueError):
            raise AuthenticationError("invalid email or password") from None
        if (
            params not in _SUPPORTED_SCRYPT_CONFIGS
            or len(salt) != _SCRYPT_SALT_BYTES
            or len(stored_hash) != _SCRYPT_KEY_BYTES
        ):
            raise AuthenticationError("invalid email or password")
        try:
            candidate = _derive_password_hash(
                encoded_password,
                salt,
                n=params[0],
                r=params[1],
                p=params[2],
            )
        except (ValueError, TypeError) as exc:
            raise AuthenticationError("invalid email or password") from exc
        if not hmac.compare_digest(candidate, stored_hash):
            raise AuthenticationError("invalid email or password")

        now = _as_utc(self._clock())
        created_at = _timestamp(now)
        expires_at = now + timedelta(seconds=self._session_ttl_seconds)
        token = secrets.token_urlsafe(32)
        digest = hashlib.sha256(token.encode("ascii")).hexdigest()
        with self._store.transaction() as connection:
            connection.execute(
                "INSERT INTO auth_sessions(token_hash,user_id,created_at,expires_at) VALUES (?,?,?,?)",
                (digest, row["user_id"], created_at, _timestamp(expires_at)),
            )
        return TokenSession(
            access_token=token,
            token_type="bearer",
            expires_at=expires_at,
            user=AuthenticatedUser(
                user_id=row["user_id"],
                email=row["email_normalized"],
                display_name=row["display_name"],
            ),
        )

    def current_user(self, access_token: str) -> AuthenticatedUser:
        digest = _token_digest(access_token)
        now = _timestamp(self._clock())
        with self._store.read() as connection:
            row = connection.execute(
                "SELECT credentials.user_id,credentials.email_normalized,users.display_name "
                "FROM auth_sessions AS sessions "
                "JOIN auth_credentials AS credentials ON credentials.user_id=sessions.user_id "
                "JOIN users ON users.user_id=credentials.user_id "
                "WHERE sessions.token_hash=? AND sessions.revoked_at IS NULL AND sessions.expires_at>?",
                (digest, now),
            ).fetchone()
        if row is None:
            raise AuthenticationError("invalid credentials")
        return AuthenticatedUser(
            user_id=row["user_id"],
            email=row["email_normalized"],
            display_name=row["display_name"],
        )

    def logout(self, access_token: str) -> bool:
        try:
            digest = _token_digest(access_token)
        except AuthenticationError:
            return False
        revoked_at = _timestamp(self._clock())
        with self._store.transaction() as connection:
            cursor = connection.execute(
                "UPDATE auth_sessions SET revoked_at=? WHERE token_hash=? AND revoked_at IS NULL",
                (revoked_at, digest),
            )
        return cursor.rowcount == 1

    def close(self) -> None:
        self._store.close()
