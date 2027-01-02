"""Jarvis-FOSS Textual application and `jarvis` entry point."""

from __future__ import annotations

import os
import sys

from jarvis_foss.core.router import CommandRouter
from jarvis_foss.platforms.base import Platform
from jarvis_foss.platforms.shell import BASH_ENV_VAR
from jarvis_foss.platforms.termux import TermuxPlatform
from jarvis_foss.tui.screens import MainScreen
from jarvis_foss.tui.theme import JARVIS_TCSS, JARVIS_THEME

from textual.app import App


class JarvisApp(App[None]):
    """Jarvis-FOSS terminal UI app."""

    CSS = JARVIS_TCSS
    TITLE = "Jarvis-FOSS"

    def __init__(self, platform: Platform | None = None) -> None:
        super().__init__()
        self._platform: Platform = platform or TermuxPlatform()
        self._router: CommandRouter | None = None

    def on_mount(self) -> None:
        self.register_theme(JARVIS_THEME)
        self.theme = JARVIS_THEME.name
        self._router = CommandRouter(self._platform)
        self.install_screen(
            MainScreen(self._router, self._platform), name="main"
        )
        self.push_screen("main")

    async def on_unmount(self) -> None:
        """Stop background processes and any active recording on exit."""
        if self._router is not None:
            try:
                await self._router.shutdown()
            except Exception:
                pass
        stop_recording = getattr(self._platform, "stop_recording_on_exit", None)
        if stop_recording is not None:
            try:
                await stop_recording()
            except Exception:
                pass


ALREADY_RUNNING_MESSAGE = (
    "Jarvis-FOSS is already running. Type exit to go back."
)


def main(argv: list[str] | None = None) -> int:
    """CLI entry point for the `jarvis` console script."""
    if os.environ.get(BASH_ENV_VAR):
        print(ALREADY_RUNNING_MESSAGE)
        return 0
    app = JarvisApp()
    app.run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
