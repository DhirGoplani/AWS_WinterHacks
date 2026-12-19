"""Ground station evidence and current environment routes (Section 5.5 F & G)."""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends

from app.api.v1.grounds import get_ground_service
from app.core.dependencies import get_request_id
from app.schemas.common import ApiResponse, ok_response
from app.schemas.environment import GroundEnvironmentData, GroundStationsData
from app.services.environment import EnvironmentService
from app.services.ground import GroundService

router = APIRouter(prefix="/grounds", tags=["environment"])

_environment_service = EnvironmentService()


def get_environment_service() -> EnvironmentService:
    """Dependency provider for EnvironmentService (overridable in tests)."""
    return _environment_service


@router.get("/{ground_id}/stations", response_model=ApiResponse[GroundStationsData])
async def get_ground_stations(
    ground_id: str,
    request_id: Annotated[str, Depends(get_request_id)],
    ground_service: Annotated[GroundService, Depends(get_ground_service)],
    env_service: Annotated[EnvironmentService, Depends(get_environment_service)],
) -> ApiResponse[GroundStationsData]:
    """Return nearby AQI station evidence, distance, reading age, and freshness for a ground."""
    ground = await ground_service.get_ground(ground_id)
    stations = await env_service.get_ground_stations(ground.model_dump())
    return ok_response(GroundStationsData(ground_id=ground_id, stations=stations), request_id)


@router.get("/{ground_id}/environment", response_model=ApiResponse[GroundEnvironmentData])
async def get_ground_environment(
    ground_id: str,
    request_id: Annotated[str, Depends(get_request_id)],
    ground_service: Annotated[GroundService, Depends(get_ground_service)],
    env_service: Annotated[EnvironmentService, Depends(get_environment_service)],
) -> ApiResponse[GroundEnvironmentData]:
    """Return current CPCB AQI, raw pollutants, current weather, and warnings for a ground."""
    ground = await ground_service.get_ground(ground_id)
    env_data, _stations = await env_service.get_ground_environment(ground.model_dump())
    return ok_response(env_data, request_id)
