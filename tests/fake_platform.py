"""In-memory FakePlatform implementing Platform for tests."""

from __future__ import annotations

from jarvis_foss.core.models import BatteryInfo
from jarvis_foss.platforms.base import Platform


class FakePlatform(Platform):
    """Platform double that records calls and returns canned battery state."""

    def __init__(
        self,
        battery: BatteryInfo | None = None,
        raise_on_battery: Exception | None = None,
        raise_on_torch: Exception | None = None,
    ) -> None:
        self._battery = battery or BatteryInfo(percentage=50, status="CHARGING")
        self._raise_on_battery = raise_on_battery
        self._raise_on_torch = raise_on_torch
        self.torch_calls: list[bool] = []
        self.battery_calls = 0

    async def get_battery(self) -> BatteryInfo:
        self.battery_calls += 1
        if self._raise_on_battery is not None:
            raise self._raise_on_battery
        return self._battery

    async def set_torch(self, enabled: bool) -> None:
        self.torch_calls.append(enabled)
        if self._raise_on_torch is not None:
            raise self._raise_on_torch


__all__ = ["FakePlatform"]
