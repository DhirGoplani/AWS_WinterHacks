"""Shared API response envelopes and health check schemas."""
from __future__ import annotations

from typing import Any, Generic, TypeVar

from pydantic import BaseModel, Field

from app.utils.datetime_utils import to_utc_iso, utc_now

T = TypeVar("T")


class MetaInfo(BaseModel):
    """Standard metadata attached to every successful response."""

    request_id: str
    generated_at: str = Field(default_factory=lambda: to_utc_iso(utc_now()))


class ApiResponse(BaseModel, Generic[T]):
    """Standard success envelope: {data, meta}."""

    data: T
    meta: MetaInfo


class ErrorDetail(BaseModel):
    """Standard error detail payload."""

    code: str
    message: str
    details: dict[str, Any] = Field(default_factory=dict)
    request_id: str


class ErrorResponse(BaseModel):
    """Standard error envelope: {error}."""

    error: ErrorDetail


class HealthStatus(BaseModel):
    """Payload for GET /api/v1/health."""

    status: str
    service: str
    version: str


class DependencyStatus(BaseModel):
    """Status entry for a single backend dependency."""

    status: str
    message: str | None = None
    latest_observation: str | None = None


class DependenciesHealth(BaseModel):
    """Payload for GET /api/v1/health/dependencies."""

    dynamodb: DependencyStatus
    weather_provider: DependencyStatus
    aqi_data: DependencyStatus


def ok_response(data: T, request_id: str) -> ApiResponse[T]:
    """Wrap any payload in the standard success envelope."""
    return ApiResponse(data=data, meta=MetaInfo(request_id=request_id))
