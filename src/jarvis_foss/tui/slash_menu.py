"""Interactive slash menu widget and its navigation controller."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from rich.text import Text

from textual.binding import Binding
from textual.containers import Vertical
from textual.events import MouseDown, MouseMove, MouseUp
from textual.widgets import Input, OptionList, Static
from textual.widgets.option_list import Option

from jarvis_foss.tui.orb import ORB_MODES, normalize_orb_mode
from jarvis_foss.tui.settings import (
    DEFAULT_ORB_ANIMATION,
    DEFAULT_ORB_DURATION,
    MAX_SPINNER_SPEED,
    MIN_SPINNER_SPEED,
    ORB_DURATION_STOPS,
    load_orb_duration,
    save_orb_duration,
    spinner_cycle_seconds,
)
from jarvis_foss.tui.slash_menu_data import (
    APP_ENTRIES,
    APP_GROUP_TITLE,
    AppEntry,
    BACK_LABEL,
    CUSTOMIZE_TITLE,
    DEFAULT_MESSENGER_ENTRY_LABEL,
    DEFAULT_MESSENGER_SUBMENU_TITLE,
    LOCAL_MODEL_ENTRY_LABEL,
    LOCAL_MODEL_OFF_LABEL,
    LOCAL_MODEL_ON_LABEL,
    LOCAL_MODEL_SUBMENU_TITLE,
    MESSENGER_ASK_LABEL,
    MESSENGER_SMS_LABEL,
    MESSENGER_WHATSAPP_LABEL,
    ORB_DURATION_ENTRY_LABEL,
    ORB_DURATION_SUBMENU_TITLE,
    ORB_ENTRY_LABEL,
    ORB_SUBMENU_TITLE,
    SPEED_ENTRY_LABEL,
    SPEED_SUBMENU_TITLE,
    SPINNER_ENTRY_LABEL,
    SPINNER_SUBMENU_TITLE,
)
from jarvis_foss.tui.theme import PALETTE
from jarvis_foss.tui.widgets import OrbDurationSlider, OrbPreview


@dataclass(frozen=True)
class MenuRow:
    """One rendered line in the slash menu."""

    key: str
    kind: str
    label: str
    description: str = ""
    example: str = ""
    payload: object = None
    selectable: bool = True
    current: bool = False


@dataclass(frozen=True)
class SelectResult:
    """Outcome of selecting the highlighted row."""

    handled: bool
    kind: str | None = None
    text: str = ""


class SlashMenuController:
    """State machine for slash menu navigation, filtering, and selection."""

    def __init__(
        self,
        get_saved_speed: Callable[[], int],
        save_speed: Callable[[int], str | None],
        preview_speed: Callable[[int], None],
        restore_speed: Callable[[int], None],
        get_saved_messenger: Callable[[], str] | None = None,
        save_messenger: Callable[[str], str | None] | None = None,
        get_saved_orb: Callable[[], str] | None = None,
        save_orb: Callable[[str], str | None] | None = None,
        get_saved_orb_duration: Callable[[], float] | None = None,
        save_orb_duration: Callable[[float], str | None] | None = None,
        get_saved_local_model: Callable[[], bool] | None = None,
        save_local_model: Callable[[bool], str | None] | None = None,
    ) -> None:
        self._get_saved_speed = get_saved_speed
        self._save_speed = save_speed
        self._preview_speed_callback = preview_speed
        self._restore_speed_callback = restore_speed
        self._get_saved_messenger = get_saved_messenger or (lambda: "ask")
        self._save_messenger = save_messenger or (lambda _value: None)
        self._get_saved_orb = (
            get_saved_orb or (lambda: DEFAULT_ORB_ANIMATION)
        )
        self._save_orb = save_orb or (lambda _value: None)
        self._get_saved_orb_duration = (
            get_saved_orb_duration or (lambda: DEFAULT_ORB_DURATION)
        )
        self._save_orb_duration = save_orb_duration or (lambda _value: None)
        self._get_saved_local_model = (
            get_saved_local_model or (lambda: False)
        )
        self._save_local_model = save_local_model or (lambda _value: None)
        self._stack: list[str] = []
        self._query = ""
        self._rows: list[MenuRow] = []
        self._highlight: int | None = None
        self._status: str | None = None
        self._preview_level: int | None = None
        self._selected_orb: str | None = None

    @property
    def active(self) -> bool:
        return bool(self._stack)

    @property
    def node(self) -> str | None:
        return self._stack[-1] if self._stack else None

    @property
    def rows(self) -> tuple[MenuRow, ...]:
        return tuple(self._rows)

    @property
    def highlighted(self) -> int | None:
        return self._highlight

    @property
    def highlighted_row(self) -> MenuRow | None:
        if self._highlight is None:
            return None
        if not 0 <= self._highlight < len(self._rows):
            return None
        return self._rows[self._highlight]

    @property
    def preview_text(self) -> str:
        if not self.active:
            return ""
        if self._status:
            return f" {self._status}"
        return ""

    @property
    def orb_preview_mode(self) -> str | None:
        """Mode currently highlighted in the Orb animation submenu."""
        if not self.active or self.node != "orb":
            return None
        row = self.highlighted_row
        if row is None or row.kind != "orb":
            return None
        return str(row.payload)

    @property
    def orb_duration(self) -> float:
        """Current saved orb play duration in seconds."""
        return self._get_saved_orb_duration()

    def _row(self, key: str, kind: str, label: str, description: str = "",
             example: str = "", payload: object = None, *,
             selectable: bool = True, current: bool = False) -> MenuRow:
        return MenuRow(
            key=key,
            kind=kind,
            label=label,
            description=description,
            example=example,
            payload=payload,
            selectable=selectable,
            current=current,
        )

    def _back_row(self, description: str = "Go back") -> MenuRow:
        return self._row(
            "back",
            "back",
            BACK_LABEL,
            description,
            "Esc goes back",
        )

    def _current_orb_mode(self) -> str:
        if self._selected_orb is not None:
            return self._selected_orb
        return normalize_orb_mode(self._get_saved_orb())

    def _build_rows(self) -> list[MenuRow]:
        node = self.node
        if node == "root":
            query = self._query.strip().lower()
            rows: list[MenuRow] = []
            for index, entry in enumerate(APP_ENTRIES):
                haystack = f"{entry.label} {entry.command}".lower()
                if not query or query in haystack:
                    rows.append(
                        self._row(
                            f"app-{index}",
                            "app",
                            entry.label,
                            entry.description,
                            entry.example,
                            entry,
                        )
                    )
            if not rows:
                rows.append(
                    self._row(
                        "no-matches",
                        "empty",
                        "No matches",
                        "Try another filter",
                        selectable=False,
                    )
                )
            return rows

        if node == "customize":
            current_messenger = self._get_saved_messenger()
            messenger_label = (
                MESSENGER_SMS_LABEL
                if current_messenger == "sms"
                else MESSENGER_ASK_LABEL
            )
            return [
                self._back_row(CUSTOMIZE_TITLE),
                self._row(
                    "customize-spinner",
                    "customize",
                    SPINNER_ENTRY_LABEL,
                    "Change spinner",
                    "Speed 1-10",
                    "spinner",
                ),
                self._row(
                    "customize-orb",
                    "customize",
                    ORB_ENTRY_LABEL,
                    self._current_orb_mode(),
                    "10 modes",
                    "orb",
                ),
                self._row(
                    "customize-messenger",
                    "customize",
                    DEFAULT_MESSENGER_ENTRY_LABEL,
                    messenger_label,
                    "Ask or SMS",
                    "messenger",
                ),
                self._row(
                    "customize-local-model",
                    "customize",
                    LOCAL_MODEL_ENTRY_LABEL,
                    LOCAL_MODEL_ON_LABEL
                    if self._get_saved_local_model()
                    else LOCAL_MODEL_OFF_LABEL,
                    "Off or On",
                    "local-model",
                ),
                self._row(
                    "customize-orb-duration",
                    "customize",
                    ORB_DURATION_ENTRY_LABEL,
                    f"{self._get_saved_orb_duration():g}s",
                    "Play time",
                    "orb-duration",
                ),
            ]

        if node == "messenger":
            saved_messenger = self._get_saved_messenger()
            return [
                self._back_row(DEFAULT_MESSENGER_SUBMENU_TITLE),
                self._row(
                    "messenger-ask",
                    "messenger",
                    MESSENGER_ASK_LABEL,
                    payload="ask",
                    current=saved_messenger == "ask",
                ),
                self._row(
                    "messenger-sms",
                    "messenger",
                    MESSENGER_SMS_LABEL,
                    payload="sms",
                    current=saved_messenger == "sms",
                ),
                self._row(
                    "messenger-whatsapp",
                    "messenger",
                    MESSENGER_WHATSAPP_LABEL,
                    payload="whatsapp",
                    selectable=False,
                ),
            ]

        if node == "local-model":
            saved_local_model = bool(self._get_saved_local_model())
            return [
                self._back_row(LOCAL_MODEL_SUBMENU_TITLE),
                self._row(
                    "local-model-off",
                    "local-model",
                    LOCAL_MODEL_OFF_LABEL,
                    payload=False,
                    current=not saved_local_model,
                ),
                self._row(
                    "local-model-on",
                    "local-model",
                    LOCAL_MODEL_ON_LABEL,
                    payload=True,
                    current=saved_local_model,
                ),
            ]

        if node == "spinner":
            return [
                self._back_row(SPINNER_SUBMENU_TITLE),
                self._row(
                    "spinner-speed",
                    "spinner",
                    SPEED_ENTRY_LABEL,
                    "Spinner speed",
                    "1-10",
                    "speed",
                ),
            ]

        if node == "speed":
            saved = self._get_saved_speed()
            rows = [self._back_row(SPEED_SUBMENU_TITLE)]
            for level in range(MIN_SPINNER_SPEED, MAX_SPINNER_SPEED + 1):
                rows.append(
                    self._row(
                        f"speed-{level}",
                        "speed",
                        str(level),
                        f"{spinner_cycle_seconds(level):.1f}s",
                        f"speed {level}",
                        level,
                        current=level == saved,
                    )
                )
            return rows

        if node == "orb":
            saved = self._current_orb_mode()
            rows = [self._back_row(ORB_SUBMENU_TITLE)]
            for mode in ORB_MODES:
                rows.append(
                    self._row(
                        f"orb-{mode}",
                        "orb",
                        mode,
                        "",
                        f"orb {mode}",
                        mode,
                        current=mode == saved,
                    )
                )
            return rows

        if node == "orb-duration":
            # The orb duration submenu shows the slider widget instead of
            # a list of options; only a back row is listed here.
            return [self._back_row(ORB_DURATION_SUBMENU_TITLE)]

        return []

    def _apply_rows(
        self,
        rows: list[MenuRow],
        *,
        preferred_key: str | None = None,
        prefer_non_back: bool = False,
    ) -> None:
        self._rows = rows
        selectable = [i for i, row in enumerate(rows) if row.selectable]
        if not selectable:
            self._highlight = None
            return
        target: int | None = None
        if preferred_key is not None:
            for index in selectable:
                if rows[index].key == preferred_key:
                    target = index
                    break
        if target is None and prefer_non_back:
            for index in selectable:
                if rows[index].kind != "back":
                    target = index
                    break
        if target is None:
            target = selectable[0]
        self._highlight = target

    def _rebuild(
        self,
        *,
        preferred_key: str | None = None,
        prefer_non_back: bool = False,
    ) -> None:
        self._apply_rows(
            self._build_rows(),
            preferred_key=preferred_key,
            prefer_non_back=prefer_non_back,
        )

    def _restore_preview(self) -> None:
        if self._preview_level is not None:
            self._restore_speed_callback(self._get_saved_speed())
            self._preview_level = None

    def _preview_level_now(self, level: int) -> None:
        self._preview_level = level
        self._preview_speed_callback(level)

    def open_root(self, query: str = "") -> None:
        if self.active:
            self.close()
        self._stack = ["root"]
        self._query = query
        self._status = None
        self._rebuild()

    def open_customize(self) -> None:
        if self.active:
            self.close()
        self._stack = ["root", "customize"]
        self._query = ""
        self._status = None
        self._rebuild(prefer_non_back=True)

    def close(self) -> None:
        self._restore_preview()
        self._stack = []
        self._query = ""
        self._rows = []
        self._highlight = None
        self._status = None

    def set_filter(self, raw_value: str) -> bool:
        if not self.active or self.node != "root":
            return False
        query = raw_value[1:] if raw_value.startswith("/") else raw_value
        if query == self._query:
            return False
        old_key = (
            self._rows[self._highlight].key
            if self._highlight is not None
            and 0 <= self._highlight < len(self._rows)
            else None
        )
        self._query = query
        self._status = None
        self._rebuild(preferred_key=old_key)
        return True

    def move(self, delta: int) -> bool:
        if not self.active:
            return False
        selectable = [
            i for i, row in enumerate(self._rows) if row.selectable
        ]
        if not selectable:
            return False
        if self._highlight in selectable:
            position = selectable.index(self._highlight)
        else:
            position = 0
        self._highlight = selectable[(position + delta) % len(selectable)]
        self._status = None
        row = self._rows[self._highlight]
        if self.node == "speed" and row.kind == "speed":
            self._preview_level_now(int(row.payload))
        return True

    def back(self) -> bool:
        if not self.active:
            return False
        if self.node == "speed":
            self._restore_preview()
        if len(self._stack) <= 1:
            self.close()
            return True
        self._stack.pop()
        self._status = None
        self._rebuild(prefer_non_back=True)
        return True

    def _rebuild_for_current(self, preferred_key: str | None = None) -> None:
        self._rebuild(preferred_key=preferred_key, prefer_non_back=True)

    def select_key(self, key: str | None) -> SelectResult:
        if not self.active or key is None:
            return SelectResult(False)
        for index, row in enumerate(self._rows):
            if row.key == key:
                if not row.selectable:
                    return SelectResult(False)
                self._highlight = index
                if row.kind == "speed":
                    self._preview_level_now(int(row.payload))
                return self.select_highlighted()
        return SelectResult(False)

    def select_highlighted(self) -> SelectResult:
        if not self.active or self._highlight is None:
            return SelectResult(False)
        if not 0 <= self._highlight < len(self._rows):
            return SelectResult(False)
        row = self._rows[self._highlight]
        if not row.selectable:
            return SelectResult(False)

        if row.kind == "app":
            assert isinstance(row.payload, AppEntry)
            entry = row.payload
            if entry.command == "customize":
                self.open_customize()
                return SelectResult(True)
            self.close()
            return SelectResult(True, "app", entry.command)

        if row.kind == "back":
            self.back()
            return SelectResult(True)

        if row.kind == "customize":
            if row.payload == "local-model":
                self._stack.append("local-model")
                self._status = None
                saved_local_model = bool(self._get_saved_local_model())
                self._rebuild(
                    preferred_key=(
                        "local-model-on"
                        if saved_local_model
                        else "local-model-off"
                    ),
                    prefer_non_back=True,
                )
                return SelectResult(True)
            if row.payload == "messenger":
                self._stack.append("messenger")
                self._status = None
                saved = self._get_saved_messenger()
                preferred = (
                    "messenger-sms"
                    if saved == "sms"
                    else "messenger-ask"
                )
                self._rebuild(preferred_key=preferred, prefer_non_back=True)
                return SelectResult(True)
            if row.payload == "orb":
                self._stack.append("orb")
                self._status = None
                saved = self._current_orb_mode()
                self._rebuild(
                    preferred_key=f"orb-{saved}", prefer_non_back=True
                )
                return SelectResult(True)
            if row.payload == "orb-duration":
                self._stack.append("orb-duration")
                self._status = None
                self._rebuild(prefer_non_back=True)
                return SelectResult(True)
            self._stack.append("spinner")
            self._status = None
            self._rebuild_for_current()
            return SelectResult(True)

        if row.kind == "messenger":
            value = str(row.payload)
            error = self._save_messenger(value)
            self._status = error
            preferred = (
                "messenger-sms" if value == "sms" else "messenger-ask"
            )
            self._rebuild_for_current(preferred_key=preferred)
            return SelectResult(True)

        if row.kind == "local-model":
            value = bool(row.payload)
            error = self._save_local_model(value)
            self._status = error
            preferred = "local-model-on" if value else "local-model-off"
            self._rebuild_for_current(preferred_key=preferred)
            return SelectResult(True)

        if row.kind == "spinner":
            self._stack.append("speed")
            self._status = None
            saved = self._get_saved_speed()
            self._rebuild(preferred_key=f"speed-{saved}", prefer_non_back=True)
            self._preview_level_now(saved)
            return SelectResult(True)

        if row.kind == "speed":
            level = int(row.payload)
            if self._preview_level != level:
                self._preview_level_now(level)
            error = self._save_speed(level)
            self._preview_level = level
            self._status = error
            self._rebuild_for_current(preferred_key=f"speed-{level}")
            return SelectResult(True)

        if row.kind == "orb":
            mode = normalize_orb_mode(row.payload)
            error = self._save_orb(mode)
            self._status = error
            if error is None:
                self._selected_orb = mode
            self._rebuild_for_current(preferred_key=f"orb-{mode}")
            return SelectResult(True)

        return SelectResult(False)


class SlashOptionList(OptionList, can_focus=False):
    """Non-focusable option list with swipe scrolling support."""

    def __init__(self, **kwargs: object) -> None:
        kwargs.setdefault("markup", False)
        kwargs.setdefault("compact", True)
        super().__init__(**kwargs)
        self._press_y: float | None = None
        self._press_scroll = 0.0
        self._drag_moved = False
        self._suppress_click = False

    @staticmethod
    def _event_y(event: MouseDown | MouseMove | MouseUp) -> float:
        screen_y = getattr(event, "screen_y", None)
        if screen_y is not None:
            return float(screen_y)
        return float(event.y)

    async def _on_mouse_down(self, event: MouseDown) -> None:
        if event.button != 1:
            return
        self._press_y = self._event_y(event)
        self._press_scroll = float(self.scroll_y)
        self._drag_moved = False
        self._suppress_click = False
        self.capture_mouse()
        event.stop()

    async def _on_mouse_move(self, event: MouseMove) -> None:
        if self._press_y is None:
            return
        delta = self._press_y - self._event_y(event)
        if abs(delta) >= 2:
            self._drag_moved = True
            self._suppress_click = True
            target = max(0.0, self._press_scroll + delta)
            self.scroll_to(y=target, animate=False)
        event.stop()

    async def _on_mouse_up(self, event: MouseUp) -> None:
        if self._press_y is None:
            return
        self._press_y = None
        self._suppress_click = self._drag_moved
        self.release_mouse()
        event.stop()

    def action_select(self) -> None:
        if self._suppress_click:
            self._suppress_click = False
            return
        super().action_select()

    def scroll_to_highlight(self, top: bool = False) -> None:
        # Wait until the menu's new max-height has been laid out so we
        # only scroll when the highlighted row is actually off-screen.
        self.call_after_refresh(self._scroll_to_highlight_now, top)

    def _scroll_to_highlight_now(self, top: bool = False) -> None:
        super().scroll_to_highlight(top)


def render_row(row: MenuRow) -> Text:
    """Build the Rich Text prompt for a menu row."""
    if row.kind == "header":
        return Text(
            f" {row.label}",
            style=f"bold {PALETTE['accent']}",
            no_wrap=True,
            overflow="ellipsis",
        )
    text = Text(no_wrap=True, overflow="ellipsis")
    if row.kind == "empty":
        label_style = PALETTE["muted"]
    elif row.kind in ("app", "back", "messenger"):
        label_style = f"bold {PALETTE['accent']}"
    elif row.kind in ("speed", "orb", "local-model") and row.current:
        label_style = f"bold {PALETTE['accent']}"
    elif row.kind in (
        "customize",
        "spinner",
        "orb-duration",
        "local-model",
    ):
        label_style = f"bold {PALETTE['text']}"
    else:
        label_style = PALETTE["text"]
    text.append(f" {row.label}", style=label_style)
    if row.description:
        text.append("  ", style=PALETTE["muted"])
        text.append(row.description, style=PALETTE["muted"])
    if row.current:
        text.append("  (current)", style=f"bold {PALETTE['accent']}")
    return text


class SlashMenu(Vertical):
    """Slash menu panel with a scrollable list, preview line, and sliders."""

    can_focus = False
    LIST_ID = "slash-menu-list"
    PREVIEW_ID = "slash-menu-preview"
    ORB_PREVIEW_ID = "slash-menu-orb-preview"
    ORB_DURATION_SLIDER_ID = "slash-menu-orb-duration-slider"

    def compose(self):
        yield SlashOptionList(id=self.LIST_ID)
        yield Static("", id=self.PREVIEW_ID, markup=False)
        yield OrbPreview(id=self.ORB_PREVIEW_ID, classes="orb-preview")
        yield OrbDurationSlider(id=self.ORB_DURATION_SLIDER_ID, classes="orb-duration-slider")

    def on_mount(self) -> None:
        self.display = False

    def update_view(
        self,
        rows: tuple[MenuRow, ...] | list[MenuRow],
        highlighted: int | None,
        preview: str,
        max_list_rows: int,
        orb_preview_mode: str | None = None,
        orb_preview_rows: int = 0,
        orb_duration: float | None = None,
        on_orb_duration_change=None,
    ) -> None:
        list_widget = self.query_one(f"#{self.LIST_ID}", SlashOptionList)
        options = [
            Option(
                render_row(row),
                id=row.key,
                disabled=not row.selectable or row.kind == "header",
            )
            for row in rows
        ]
        list_widget.set_options(options)
        # Reset scroll when the view actually changes (e.g. switching menu
        # nodes) so the first row is visible instead of scrolled off-screen.
        # Highlight-only moves use update_highlight() and never touch this.
        list_widget.scroll_y = 0
        list_widget.styles.max_height = max(1, max_list_rows)
        list_widget.highlighted = highlighted
        self.query_one(f"#{self.PREVIEW_ID}", Static).update(preview)
        self.display = True
        self.set_orb_preview(orb_preview_mode, orb_preview_rows)
        self.set_orb_duration_slider(orb_duration, on_orb_duration_change)

    def update_highlight(
        self,
        highlighted: int | None,
        preview: str,
        orb_preview_mode: str | None = None,
        orb_preview_rows: int = 0,
        orb_duration: float | None = None,
        on_orb_duration_change=None,
    ) -> None:
        """Move only the highlight, scrolling as little as needed.

        Never rebuilds the options and never resets the scroll position, so
        Up/Down navigation does not flicker. Called on every highlight move.
        """
        if not self.display:
            return
        list_widget = self.query_one(f"#{self.LIST_ID}", SlashOptionList)
        list_widget.highlighted = highlighted
        list_widget.scroll_to_highlight()
        self.query_one(f"#{self.PREVIEW_ID}", Static).update(preview)
        self.set_orb_preview(orb_preview_mode, orb_preview_rows)
        self.set_orb_duration_slider(orb_duration, on_orb_duration_change)

    def set_orb_duration_slider(
        self, seconds: float | None, on_change=None
    ) -> None:
        """Show the orb duration slider when the orb-duration row is active,
        hide it otherwise.  ``seconds`` is the current value to display."""
        try:
            slider = self.query_one(f"#{self.ORB_DURATION_SLIDER_ID}", OrbDurationSlider)
        except Exception:
            return
        if seconds is None:
            slider.display = False
            return
        if on_change is not None:
            slider.set_on_change(on_change)
        slider.set_value(seconds, call_callback=False)
        slider.display = True

    def update_max_rows(self, max_list_rows: int) -> None:
        if not self.display:
            return
        list_widget = self.query_one(f"#{self.LIST_ID}", SlashOptionList)
        list_widget.styles.max_height = max(1, max_list_rows)

    def set_orb_preview(
        self, mode: str | None, rows: int = 0
    ) -> None:
        """Show or hide the live orb preview inside the menu."""
        try:
            preview = self.query_one(
                f"#{self.ORB_PREVIEW_ID}", OrbPreview
            )
        except Exception:
            return
        if not self.display or mode is None or rows <= 0:
            preview.hide_preview()
            preview.display = False
            return
        preview.set_preview_rows(rows)
        preview.display = True
        preview.show_mode(mode)

    def hide(self) -> None:
        try:
            preview = self.query_one(
                f"#{self.ORB_PREVIEW_ID}", OrbPreview
            )
            preview.hide_preview()
            preview.display = False
        except Exception:
            pass
        try:
            slider = self.query_one(
                f"#{self.ORB_DURATION_SLIDER_ID}", OrbDurationSlider
            )
            slider.display = False
        except Exception:
            pass
        if self._press_cleanup_needed():
            list_widget = self.query_one(f"#{self.LIST_ID}", SlashOptionList)
            list_widget._press_y = None
            list_widget._suppress_click = False
            list_widget.release_mouse()
        self.display = False

    def _press_cleanup_needed(self) -> bool:
        try:
            list_widget = self.query_one(f"#{self.LIST_ID}", SlashOptionList)
        except Exception:
            return False
        return list_widget._press_y is not None


class MessengerMenuController:
    """State machine for choosing the messenger after a message request."""

    def __init__(self) -> None:
        self._active = False
        self._query = ""
        self._rows: list[MenuRow] = []
        self._highlight: int | None = None

    @property
    def active(self) -> bool:
        return self._active

    @property
    def rows(self) -> tuple[MenuRow, ...]:
        return tuple(self._rows)

    @property
    def highlighted(self) -> int | None:
        return self._highlight

    @property
    def highlighted_row(self) -> MenuRow | None:
        if self._highlight is None:
            return None
        if not 0 <= self._highlight < len(self._rows):
            return None
        return self._rows[self._highlight]

    @property
    def preview_text(self) -> str:
        return ""

    @staticmethod
    def _all_rows() -> list[MenuRow]:
        return [
            MenuRow(
                key="sms",
                kind="messenger",
                label="SMS",
                payload="sms",
            ),
            MenuRow(
                key="whatsapp",
                kind="messenger",
                label=MESSENGER_WHATSAPP_LABEL,
                payload="whatsapp",
            ),
        ]

    def _rebuild(self) -> None:
        query = self._query.strip().lower()
        if query:
            rows = [
                row
                for row in self._all_rows()
                if query in f"{row.label} {row.key}".lower()
            ]
        else:
            rows = self._all_rows()
        self._rows = rows
        self._highlight = 0 if rows else None

    def open(self) -> None:
        self._active = True
        self._query = ""
        self._rebuild()

    def close(self) -> None:
        self._active = False
        self._query = ""
        self._rows = []
        self._highlight = None

    def set_filter(self, raw_value: str) -> bool:
        if not self._active:
            return False
        query = str(raw_value)
        if query == self._query:
            return False
        self._query = query
        self._rebuild()
        return True

    def move(self, delta: int) -> bool:
        if not self._active:
            return False
        selectable = [
            index
            for index, row in enumerate(self._rows)
            if row.selectable
        ]
        if not selectable:
            return False
        if self._highlight in selectable:
            position = selectable.index(self._highlight)
        else:
            position = 0
        self._highlight = selectable[(position + delta) % len(selectable)]
        return True

    def select_key(self, key: str | None) -> SelectResult:
        if not self._active or key is None:
            return SelectResult(False)
        for index, row in enumerate(self._rows):
            if row.key == key:
                if not row.selectable:
                    return SelectResult(False)
                self._highlight = index
                return self.select_highlighted()
        return SelectResult(False)

    def select_highlighted(self) -> SelectResult:
        if not self._active or self._highlight is None:
            return SelectResult(False)
        if not 0 <= self._highlight < len(self._rows):
            return SelectResult(False)
        row = self._rows[self._highlight]
        if not row.selectable:
            return SelectResult(False)
        self.close()
        return SelectResult(True, "messenger", str(row.payload))


class MessengerMenu(SlashMenu):
    """Messenger chooser panel using the same look and navigation."""

    LIST_ID = "messenger-menu-list"
    PREVIEW_ID = "messenger-menu-preview"
    ORB_PREVIEW_ID = "messenger-menu-orb-preview"


class CommandInput(Input):
    """Input that routes menu navigation keys to the focused screen."""

    BINDINGS = [
        Binding("up", "menu_up", "Menu up", show=False),
        Binding("down", "menu_down", "Menu down", show=False),
        Binding("left", "menu_left", "Menu left", show=False),
        Binding("right", "menu_right", "Menu right", show=False),
        Binding("escape", "menu_escape", "Menu back", show=False),
        *Input.BINDINGS,
    ]

    def _menu_handler(self, name: str):
        try:
            screen = self.screen
        except Exception:
            return None
        return getattr(screen, name, None)

    def action_menu_up(self) -> None:
        handler = self._menu_handler("slash_move")
        if handler is not None:
            handler(-1)

    def action_menu_down(self) -> None:
        handler = self._menu_handler("slash_move")
        if handler is not None:
            handler(1)

    def action_menu_left(self) -> None:
        handler = self._menu_handler("slash_menu_left")
        if handler is not None and handler():
            return
        self.action_cursor_left()

    def action_menu_right(self) -> None:
        handler = self._menu_handler("slash_menu_right")
        if handler is not None and handler():
            return
        self.action_cursor_right()

    def action_menu_escape(self) -> None:
        handler = self._menu_handler("slash_escape")
        if handler is not None:
            handler()

    async def action_submit(self) -> None:
        handler = self._menu_handler("slash_submit")
        if handler is not None and handler():
            return
        await super().action_submit()


__all__ = [
    "CommandInput",
    "MenuRow",
    "MessengerMenu",
    "MessengerMenuController",
    "OrbDurationSlider",
    "SelectResult",
    "SlashMenu",
    "SlashMenuController",
    "SlashOptionList",
    "render_row",
]
