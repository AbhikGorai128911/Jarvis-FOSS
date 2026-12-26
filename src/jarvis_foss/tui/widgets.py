"""Reusable Textual widgets for Jarvis-FOSS."""

from datetime import datetime

from textual.widgets import Label, RichLog

from jarvis_foss.core.models import BatteryInfo


class Header(Label):
    """Top application header bar."""

    DEFAULT_CSS = """
    Header {
        dock: top;
        height: 3;
        background: $panel;
        border-bottom: heavy $border;
        color: $text;
        padding: 0 1;
    }
    """

    def compose(self) -> None:
        yield Label("Jarvis-FOSS v0.1", id="title")


class StatusPanel(Label):
    """Battery + time status row. Compacts cleanly on narrow screens."""

    def __init__(self) -> None:
        super().__init__("BAT: --%  |  TIME: --:--:--")

    def set_battery(self, info: BatteryInfo) -> None:
        self.update(f"BAT: {info.percentage}% ({info.status})  |  TIME: {self._now()}")

    def set_time_only(self) -> None:
        self.update(f"BAT: --%  |  TIME: {self._now()}")

    @staticmethod
    def _now() -> str:
        return datetime.now().strftime("%H:%M:%S")


class OutputLog(RichLog):
    """Scrollable command output log."""

    def write_line(self, text: str, style: str | None = None) -> None:
        self.write(text, style=style)


class KeyHints(Label):
    """Bottom key hint strip."""

    DEFAULT_CSS = """
    KeyHints {
        dock: bottom;
        height: 1;
        background: $surface;
        color: $muted;
        padding: 0 1;
        text-align: right;
    }
    """

    def __init__(self) -> None:
        super().__init__("^L Clear  |  ^C Exit  |  Enter Run")


__all__ = ["Header", "StatusPanel", "OutputLog", "KeyHints"]
