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

JARVIS_THEME = JARVIS_THEME  # Keep theme reference


class JarvisApp(App[None]):
    """Jarvis-FOSS terminal UI app."""

    CSS = JARVIS_TCSS
    TITLE = "Jarvis-FOSS"

    def __init__(self, platform: Platform | None = None) -> None:
        super().__init__()
        self._platform: Platform = platform or TermuxPlatform()

    def compose(self) -> ComposeResult:
        # MainScreen is installed and pushed in on_mount.
        yield MainScreen(CommandRouter(self._platform), self._platform)

    def on_mount(self) -> None:
        # Register the theme, then select it by name.
        self.register_theme(JARVIS_THEME)
        self.theme = JARVIS_THEME.name
        self.install_screen(
            MainScreen(CommandRouter(self._platform), self._platform), name="main"
        )
        self.push_screen("main")

    def on_input_submitted(self, event) -> None:
        pass


def main(argv: list[str] | None = None) -> int:
    """CLI entry point for the `jarvis` console script."""
    app = JarvisApp()
    app.run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))