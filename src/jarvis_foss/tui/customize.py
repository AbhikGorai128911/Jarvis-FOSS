"""Data-driven /customize menu for the Jarvis-FOSS TUI."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Mapping

from jarvis_foss.tui.settings import MAX_SPINNER_SPEED, MIN_SPINNER_SPEED


@dataclass(frozen=True)
class MenuOption:
    """A numbered menu entry leading to another node."""

    label: str
    node: str


@dataclass(frozen=True)
class MenuInput:
    """A numeric setting prompt attached to a menu node."""

    key: str
    minimum: int
    maximum: int


@dataclass(frozen=True)
class MenuNode:
    """A menu screen with either numbered options or a value prompt."""

    title: str
    options: tuple[MenuOption, ...] = ()
    value_input: MenuInput | None = None


@dataclass(frozen=True)
class MenuTree:
    """Declarative menu tree."""

    nodes: Mapping[str, MenuNode]
    root: str


#: Customization menu tree. Add nodes/options here to extend the menu.
CUSTOMIZE_MENU = MenuTree(
    root="root",
    nodes={
        "root": MenuNode(
            title="Customization",
            options=(MenuOption("Spinner animation", "spinner"),),
        ),
        "spinner": MenuNode(
            title="Spinner animation",
            options=(MenuOption("Speed", "speed"),),
        ),
        "speed": MenuNode(
            title=(
                "Speed "
                f"{MIN_SPINNER_SPEED}-{MAX_SPINNER_SPEED}"
                " (current: {spinner_speed})"
            ),
            value_input=MenuInput(
                key="spinner_speed",
                minimum=MIN_SPINNER_SPEED,
                maximum=MAX_SPINNER_SPEED,
            ),
        ),
    },
)


class CustomizeMenu:
    """Stateful controller for a declarative :class:`MenuTree`."""

    def __init__(
        self,
        tree: MenuTree,
        values: Callable[[], Mapping[str, object]],
        apply_value: Callable[[str, int], list[str]],
    ) -> None:
        self._tree = tree
        self._values = values
        self._apply_value = apply_value
        self._stack: list[str] = []
        self._active = False

    @property
    def active(self) -> bool:
        return self._active

    @property
    def current_node(self) -> str | None:
        return self._stack[-1] if self._stack else None

    def open(self) -> list[str]:
        """Open at the root and return the lines to display."""
        self._active = True
        self._stack = [self._tree.root]
        return self._render_current()

    def close(self) -> None:
        """Close the menu."""
        self._active = False
        self._stack = []

    def _render_current(self) -> list[str]:
        node = self._tree.nodes[self._stack[-1]]
        values = self._values()
        lines = [f"  {node.title.format(**values)}"]
        for index, option in enumerate(node.options, start=1):
            lines.append(f"  {index}. {option.label}")
        lines.append("  b Back  q Close")
        return lines

    def handle(self, raw: str) -> list[str]:
        """Handle one menu input and return lines to display."""
        if not self._active:
            return []
        text = raw.strip()
        lowered = text.lower()

        if lowered == "q":
            self.close()
            return ["  Menu closed."]

        if lowered == "b":
            if len(self._stack) <= 1:
                self.close()
                return ["  Menu closed."]
            self._stack.pop()
            return self._render_current()

        node = self._tree.nodes[self._stack[-1]]
        if node.value_input is not None:
            return self._handle_value(node, text)
        return self._handle_options(node, text)

    def _handle_options(self, node: MenuNode, text: str) -> list[str]:
        error = [
            "  Invalid choice. Enter a menu number.",
            *self._render_current(),
        ]
        if not text.isdigit():
            return error
        index = int(text)
        if not 1 <= index <= len(node.options):
            return error
        self._stack.append(node.options[index - 1].node)
        return self._render_current()

    def _handle_value(self, node: MenuNode, text: str) -> list[str]:
        spec = node.value_input
        assert spec is not None
        error = [
            "  Invalid speed. Enter a number "
            f"{spec.minimum}-{spec.maximum}.",
            *self._render_current(),
        ]
        try:
            value = int(text)
        except ValueError:
            return error
        if not spec.minimum <= value <= spec.maximum:
            return error
        result = self._apply_value(spec.key, value)
        return [*result, *self._render_current()]


def build_customize_menu(
    values: Callable[[], Mapping[str, object]],
    apply_value: Callable[[str, int], list[str]],
) -> CustomizeMenu:
    """Build the default customization menu."""
    return CustomizeMenu(CUSTOMIZE_MENU, values, apply_value)


__all__ = [
    "CUSTOMIZE_MENU",
    "CustomizeMenu",
    "MenuInput",
    "MenuNode",
    "MenuOption",
    "MenuTree",
    "build_customize_menu",
]
