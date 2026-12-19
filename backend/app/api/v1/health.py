"""Health and dependency status endpoints (Section 5.4 & 5.5)."""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends

from app.core.config import Settings
from app.core.dependencies import get_app_settings, get_request_id
from app.repositories.dynamodb import DynamoHealthChecker
from app.schemas.common import (
    ApiResponse,
    DependenciesHealth,
    DependencyStatus,
    HealthStatus,
    ok_response,
)

router = APIRouter(prefix="/health", tags=["health"])


def get_health_checker(
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> DynamoHealthChecker:
    """Dependency provider for DynamoDB health checks (overridable in tests)."""
    return DynamoHealthChecker(settings=settings)


@router.get("", response_model=ApiResponse[HealthStatus])
async def get_health(
    settings: Annotated[Settings, Depends(get_app_settings)],
    request_id: Annotated[str, Depends(get_request_id)],
) -> ApiResponse[HealthStatus]:
    """Return API process health."""
    payload = HealthStatus(
        status="ok",
        service=settings.app_name,
        version=settings.app_version,
    )
    return ok_response(payload, request_id)


@router.get("/dependencies", response_model=ApiResponse[DependenciesHealth])
async def get_dependencies_health(
    settings: Annotated[Settings, Depends(get_app_settings)],
    request_id: Annotated[str, Depends(get_request_id)],
    checker: Annotated[DynamoHealthChecker, Depends(get_health_checker)],
) -> ApiResponse[DependenciesHealth]:
    """Check DynamoDB and configured provider status without leaking secrets."""
    ddb_result = await checker.check_tables()
    ddb_status = DependencyStatus(**ddb_result)

    if ddb_status.status == "ok":
        aqi_status = DependencyStatus(status="ok")
    else:
        aqi_status = DependencyStatus(
            status=ddb_status.status,
            message="AQI data unavailable because DynamoDB dependency is not ready.",
        )

    if settings.weather_provider:
        weather_status = DependencyStatus(status="ok")
    else:
        weather_status = DependencyStatus(
            status="degraded",
            message="No external weather provider configured.",
        )

    payload = DependenciesHealth(
        dynamodb=ddb_status,
        weather_provider=weather_status,
        aqi_data=aqi_status,
    )
    return ok_response(payload, request_id)
