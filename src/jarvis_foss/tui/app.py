"""Jarvis-FOSS Textual application and `jarvis` entry point."""

from __future__ import annotations

import sys

from jarvis_foss.core.router import CommandRouter
from jarvis_foss.core.models import BatteryInfo
from jarvis_foss.platforms.base import Platform
from jarvis_foss.platforms.termux import TermuxPlatform
from jarvis_foss.tui.screens import MainScreen
from jarvis_foss.tui.theme import JARVIS_TCSS, JARVIS_THEME

from textual.app import App, ComposeResult
from textual.message import Message


class BatteryUpdated(Message):
    """Posted by the background battery worker when a new reading arrives."""

    def __init__(self, info: BatteryInfo) -> None:
        super().__init__()
        self.info = info


class JarvisApp(App[None]):
    """Jarvis-FOSS terminal UI app."""

    CSS = JARVIS_TCSS
    TITLE = "Jarvis-FOSS"

    def __init__(self, platform: Platform | None = None) -> None:
        super().__init__()
        self._platform: Platform = platform or TermuxPlatform()

    def compose(self) -> ComposeResult:
        yield MainScreen(CommandRouter(self._platform), self._platform)

    def on_mount(self) -> None:
        self.theme = JARVIS_THEME
        self._battery_worker = self.run_worker(self._refresh_battery_loop, exclusive=True)

    def on_battery_updated(self, event: BatteryUpdated) -> None:
        """Update the status panel when a battery reading arrives."""
        try:
            self.query_one(MainScreen).on_battery_updated(event.info)
        except Exception:
            pass

    async def _refresh_battery_loop(self) -> None:
        """Periodically refresh battery status in the background without blocking the UI."""
        import asyncio

        while True:
            try:
                info = await self._platform.get_battery()
                self.post_message(BatteryUpdated(info))
            except Exception:
                # Keep the UI responsive: never surface battery worker errors inline.
                pass
            await asyncio.sleep(30)


def main(argv: list[str] | None = None) -> int:
    """CLI entry point for the `jarvis` console script."""
    app = JarvisApp()
    app.run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
