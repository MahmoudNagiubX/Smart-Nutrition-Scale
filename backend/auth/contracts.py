"""Public result and error types for local account authentication."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Literal


class AuthServiceError(RuntimeError):
    """Base error for rejected authentication operations."""


class AuthInputError(AuthServiceError, ValueError):
    """Registration or login input violates a bounded input rule."""


class AuthenticationError(AuthServiceError):
    """Credentials or bearer session are invalid, revoked, or expired."""


class RegistrationConflict(AuthServiceError):
    """An account already uses the normalized email address."""


@dataclass(frozen=True, slots=True)
class AuthenticatedUser:
    user_id: str
    email: str
    display_name: str | None = None


@dataclass(frozen=True, slots=True)
class TokenSession:
    access_token: str
    token_type: Literal["bearer"]
    expires_at: datetime
    user: AuthenticatedUser
