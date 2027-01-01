"""Color palette, logo builder, and TCSS for the Jarvis-FOSS TUI.

Designed in the style of OpenCode's home screen: near-black background,
centred logo with JARVIS (#2DD4BF), dash (#6B7280), FOSS (#22D3EE),
version underneath, dark grey input panel with a left accent bar, and
key hints on their own line below.
"""

from rich.text import Text
from textual.theme import Theme

PALETTE = {
    "surface": "#0b0d10",
    "panel": "#161b22",
    "border": "#2c3440",
    "text": "#e8eaee",
    "muted": "#6B7280",
    "accent": "#2DD4BF",
    "cyan": "#22D3EE",
    "warn": "#ffab6b",
    "error": "#ff6b6b",
    "ok": "#2DD4BF",
    "orb": "#38BDF8",
}

#: Exact 3-row block-letter logo (45 columns wide).
LOGO_ROWS = (
    "  █ █▀█ █▀█ █ █ ▀█▀ █▀▀       █▀▀ █▀█ █▀▀ █▀▀",
    "▄ █ █▀█ █▀▄ █ █  █  ▀▀█  ▀▀▀  █▀▀ █ █ ▀▀█ ▀▀█",
    "▀▀▀ ▀ ▀ ▀ ▀  ▀  ▀▀▀ ▀▀▀       ▀   ▀▀▀ ▀▀▀ ▀▀▀",
)

LOGO_MIN_COLS = 47

# Column boundaries inside LOGO_ROWS (each row is 45 characters).
_JARVIS_END = 23
_DASH_END = 30


def build_logo(width: int) -> Text:
    """Return the styled logo Text for the given terminal width.

    Below 47 columns, returns a plain one-line ``JARVIS-FOSS`` in the
    same colours. At or above 47 columns, returns the exact 3-row logo
    with ``no_wrap=True``.
    """
    text = Text(no_wrap=True, overflow="crop")
    if width < LOGO_MIN_COLS:
        text.append("JARVIS", style=PALETTE["accent"])
        text.append("-", style=PALETTE["muted"])
        text.append("FOSS", style=PALETTE["cyan"])
        return text

    for idx, row in enumerate(LOGO_ROWS):
        if idx:
            text.append("\n")
        text.append(row[:_JARVIS_END], style=PALETTE["accent"])
        text.append(row[_JARVIS_END:_DASH_END], style=PALETTE["muted"])
        text.append(row[_DASH_END:], style=PALETTE["cyan"])
    return text


JARVIS_TCSS = """
Screen {
    background: #0b0d10;
    color: #e8eaee;
    layout: vertical;
    scrollbar-size: 0 0;
}

Screen.jarvis-main {
    padding: 0 1;
}

Screen.home {
    align: center middle;
    padding: 0 1 2 1;
}

#status-bar {
    display: block;
    height: 1;
    width: 100%;
    background: #161b22;
    color: #e8eaee;
    border: none;
    border-left: thick #2DD4BF;
    padding: 0 1;
    margin: 0;
}

Screen.home #status-bar {
    display: none;
}

#home-hero {
    display: none;
    height: auto;
    width: 100%;
    align: center middle;
    margin-bottom: 1;
}

Screen.home #home-hero {
    display: block;
}

Screen.jarvis-main.leaving-home #home-hero {
    display: block;
    position: absolute;
    width: 100%;
    layer: base;
}

#orb {
    display: none;
    position: absolute;
    overlay: screen;
    width: 24;
    height: 12;
    background: transparent;
    color: #e8eaee;
    padding: 0;
    margin: 0;
    border: none;
}

#echo-shield {
    display: none;
    position: absolute;
    overlay: screen;
    width: 100%;
    height: 1;
    background: #0b0d10;
    color: #e8eaee;
    padding: 0;
    margin: 0;
    border: none;
    text-wrap: nowrap;
    overflow: hidden;
}

Screen.slash-open #home-hero,
Screen.messenger-open #home-hero {
    display: none;
}

Screen.home.slash-open,
Screen.home.messenger-open {
    padding: 0 1 0 1;
    align: left bottom;
}

#logo {
    width: 100%;
    height: auto;
    content-align: center middle;
    text-align: center;
}

#version {
    width: 100%;
    height: 1;
    color: #22D3EE;
    content-align: center middle;
    text-align: center;
    margin-top: 1;
}

#output {
    display: block;
    height: 1fr;
    width: 100%;
    background: #0b0d10;
    color: #e8eaee;
    padding: 0 1;
    scrollbar-size: 0 0;
}

Screen.home #output {
    display: none;
}

Screen.jarvis-main #output {
    padding: 0;
}

#slash-menu,
#messenger-menu {
    display: none;
    height: auto;
    width: 100%;
    background: #161b22;
    border: none;
    border-left: thick #2DD4BF;
    padding: 0;
    layout: vertical;
}

#slash-menu-list,
#messenger-menu-list {
    display: block;
    height: auto;
    width: 100%;
    max-height: 100%;
    background: #161b22;
    color: #e8eaee;
    border: none;
    padding: 0;
    margin: 0;
    scrollbar-size: 0 0;
    overflow-x: hidden;
    overflow-y: auto;
}

#slash-menu-list > .option-list--option,
#messenger-menu-list > .option-list--option {
    padding: 0;
}

#slash-menu-list > .option-list--option-highlighted,
#messenger-menu-list > .option-list--option-highlighted {
    background: #1f3a3a;
    color: #e8eaee;
    text-style: bold;
}

#slash-menu-list > .option-list--option-disabled,
#messenger-menu-list > .option-list--option-disabled {
    color: #2DD4BF;
}

#slash-menu-preview,
#messenger-menu-preview {
    height: 1;
    width: 100%;
    background: #10151a;
    color: #22D3EE;
    padding: 0;
}

.orb-preview {
    display: none;
    height: 8;
    width: 100%;
    background: #0b0d10;
    color: #e8eaee;
    padding: 0;
    margin: 0;
    border: none;
}

.orb-duration-slider {
    display: none;
    height: auto;
    width: 100%;
    background: #0b0d10;
    color: #e8eaee;
    padding: 0 1;
    margin: 0;
    border: none;
    text-wrap: nowrap;
    overflow: hidden;
}

#input-bar {
    height: 3;
    width: 100%;
    background: #161b22;
    border: none;
    border-left: thick #2DD4BF;
    padding: 0 1;
    layout: vertical;
    align: left top;
}

Screen.jarvis-main #input-bar,
BashScreen #input-bar {
    padding: 0;
}

#command-input {
    width: 1fr;
    height: 1;
    margin-top: 1;
    background: #161b22;
    border: none;
    color: #e8eaee;
    padding: 0;
}

Screen.jarvis-main #command-input {
    margin: 1 1 0 1;
}

#command-input:focus {
    border: none;
}

#activity-spinner {
    width: 100%;
    height: 1;
    display: none;
    background: #161b22;
    color: #22D3EE;
    border: none;
    padding: 0;
    margin: 0;
}

#key-hints {
    height: 1;
    width: 100%;
    background: #0b0d10;
    color: #6B7280;
    content-align: center middle;
    text-align: center;
    margin-top: 1;
}

Screen.compact #key-hints {
    margin-top: 0;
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
