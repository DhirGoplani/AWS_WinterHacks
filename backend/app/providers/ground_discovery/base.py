"""Abstract interface for ground discovery adapters (Section 6.1)."""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any


class GroundDiscoveryProvider(ABC):
    """Base contract for discovering candidate cricket grounds."""

    @abstractmethod
    async def discover(self, latitude: float, longitude: float, radius_km: float) -> list[dict[str, Any]]:
        """Return normalized candidate ground dicts near (latitude, longitude)."""
