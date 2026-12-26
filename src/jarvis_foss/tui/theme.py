"""Color palette and responsive TCSS for the Jarvis-FOSS TUI.

Designed to fit narrow portrait phone screens (~40 columns) while scaling
up cleanly on wider terminals.
"""

from textual.theme import Theme

PALETTE = {
    "surface": "#0f1216",
    "panel": "#171c23",
    "border": "#2c3440",
    "text": "#e8eaee",
    "muted": "#8b93a1",
    "accent": "#4fc3a7",
    "warn": "#ffab6b",
    "error": "#ff6b6b",
    "ok": "#5ed28f",
}

JARVIS_TCSS = """
Screen {
    background: $surface;
}

#header {
    dock: top;
    height: 3;
    background: $panel;
    border-bottom: heavy $border;
    color: $text;
    padding: 0 1;
}

#title {
    text-style: bold;
    color: $accent;
}

#status-panel {
    dock: top;
    height: 3;
    background: $surface;
    border-bottom: heavy $border;
    color: $muted;
    padding: 0 1;
    layout: horizontal;
}

#status-battery {
    width: 1fr;
}

#status-time {
    width: 1fr;
    align: right middle;
}

#output {
    height: 1fr;
    background: $surface;
    color: $text;
    padding: 1;
    border-bottom: heavy $border;
}

#input-bar {
    dock: bottom;
    height: 3;
    background: $panel;
    border-top: heavy $border;
    color: $text;
    padding: 0 1;
}

#key-hints {
    dock: bottom;
    height: 1;
    background: $surface;
    color: $muted;
    padding: 0 1;
    text-align: right;
}

#command-input {
    width: 1fr;
    background: $surface;
    border: none;
    color: $text;
}
"""

JARVIS_THEME = Theme(
    name="jarvis-dark",
    primary=PALETTE["accent"],
    secondary=PALETTE["muted"],
    warning=PALETTE["warn"],
    error=PALETTE["error"],
    success=PALETTE["ok"],
    surface=PALETTE["surface"],
    panel=PALETTE["panel"],
    dark=True,
)
