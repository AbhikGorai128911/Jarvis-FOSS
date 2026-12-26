"""Shared data models for Jarvis-FOSS (single source of truth)."""

from dataclasses import dataclass


@dataclass(frozen=True)
class BatteryInfo:
    """Battery state returned by a platform implementation."""

    percentage: int
    status: str = "UNKNOWN"
    temperature: float | None = None
    health: str | None = None

    def format_short(self) -> str:
        """Compact label for narrow status bars."""
        return f"{self.percentage}% {self.status.lower()}"

    def format_detail(self) -> str:
        """Detailed single/multi-line summary for command output."""
        parts = [f"Battery: {self.percentage}% ({self.status})"]
        if self.temperature is not None:
            parts.append(f"Temp: {self.temperature:.1f}°C")
        if self.health:
            parts.append(f"Health: {self.health}")
        return " | ".join(parts)


@dataclass(frozen=True)
class ParsedCommand:
    """Normalized command parsed from user input."""

    name: str
    args: tuple[str, ...] = ()
    raw: str = ""


@dataclass(frozen=True)
class CommandResult:
    """Result returned by the command router to the UI."""

    ok: bool
    message: str = ""
    action: str | None = None
    battery: BatteryInfo | None = None
