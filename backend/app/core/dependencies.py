"""Common FastAPI dependencies (settings, request metadata, admin guard)."""
from __future__ import annotations

import secrets
from typing import Annotated

from fastapi import Depends, Header, Request, status

from app.core.config import Settings, get_settings
from app.core.exceptions import AppError


def get_app_settings() -> Settings:
    """Provide application settings."""
    return get_settings()


def get_request_id(request: Request) -> str:
    """Retrieve the request_id attached by middleware."""
    return getattr(request.state, "request_id", "")


def require_admin_key(
    settings: Annotated[Settings, Depends(get_app_settings)],
    x_admin_key: Annotated[str | None, Header(alias="X-Admin-Key")] = None,
) -> None:
    """Protect admin write/review endpoints using a configured admin API key."""
    if not settings.admin_api_key:
        raise AppError(
            code="ADMIN_NOT_CONFIGURED",
            message="Admin authentication is not configured on this server.",
            status_code=status.HTTP_403_FORBIDDEN,
        )
    if not x_admin_key or not secrets.compare_digest(x_admin_key, settings.admin_api_key):
        raise AppError(
            code="UNAUTHORIZED",
            message="Missing or invalid admin credentials.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )
