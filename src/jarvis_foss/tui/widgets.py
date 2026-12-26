"""Reusable Textual widgets for Jarvis-FOSS."""

from rich.text import Text

from textual.widgets import Label, RichLog


class OutputLog(RichLog):
    """Scrollable command output log.

    Uses Rich Text and never interprets user input as markup.
    """

    def write_line(self, text: str, style: str | None = None) -> None:
        rich_text = Text(text)
        if style is not None:
            rich_text.stylize(style)
        self.write(rich_text)


class KeyHints(Label):
    """Bottom key hint strip."""

    def __init__(self, **kwargs) -> None:
        super().__init__("^L Clear  |  ^Q Quit  |  Enter Run", **kwargs)


__all__ = ["OutputLog", "KeyHints"]