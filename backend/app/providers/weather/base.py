"""Abstract contract for current-weather providers."""
from __future__ import annotations

from abc import ABC, abstractmethod

from app.schemas.environment import WeatherAssessment


class WeatherProvider(ABC):
    """Provider interface returning current weather context for coordinates."""

    @abstractmethod
    async def get_current_weather(self, latitude: float, longitude: float) -> WeatherAssessment:
        """Fetch current weather; return status='unavailable' cleanly if unreachable."""
