"""Current weather service with safe fallback and zero data fabrication (Section 6.10)."""
from __future__ import annotations

from app.core.config import Settings, get_settings
from app.providers.weather.base import WeatherProvider
from app.providers.weather.configured_provider import OpenMeteoWeatherProvider
from app.schemas.environment import WeatherAssessment


class WeatherService:
    """Retrieve current weather from the configured provider cleanly."""

    def __init__(
        self,
        provider: WeatherProvider | None = None,
        settings: Settings | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.provider = provider or OpenMeteoWeatherProvider(settings=self.settings)

    async def get_current_weather(self, latitude: float, longitude: float) -> WeatherAssessment:
        if not self.settings.weather_provider:
            return WeatherAssessment(source="none", status="unavailable")
        try:
            return await self.provider.get_current_weather(latitude, longitude)
        except Exception:
            return WeatherAssessment(source=self.settings.weather_provider, status="unavailable")
