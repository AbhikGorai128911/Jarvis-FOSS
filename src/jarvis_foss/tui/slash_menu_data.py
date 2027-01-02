"""Static entries for the interactive slash menu.

All display labels, descriptions, examples, and run/insert behaviour for
the "/" menu live in this single data file.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class AppEntry:
    """An app-level slash command."""

    command: str
    label: str
    description: str
    example: str


APP_GROUP_TITLE = "App"

APP_ENTRIES: tuple[AppEntry, ...] = (
    AppEntry("help", "/help", "Show help", "/help"),
    AppEntry("clear", "/clear", "Clear output log", "/clear"),
    AppEntry("debug", "/debug", "Toggle debug mode", "/debug"),
    AppEntry("customize", "/customize", "Customize app", "/customize"),
    AppEntry("bash", "/bash", "Open a bash shell", "/bash"),
    AppEntry("exit", "/exit", "Quit Jarvis-FOSS", "/exit"),
)

#: Labels used by the nested Customization submenu.
CUSTOMIZE_TITLE = "Customization"
SPINNER_SUBMENU_TITLE = "Spinner animation"
SPEED_SUBMENU_TITLE = "Speed"
BACK_LABEL = "< Back"
SPINNER_ENTRY_LABEL = "Spinner animation"
SPEED_ENTRY_LABEL = "Speed"
ORB_ENTRY_LABEL = "Orb animation"
ORB_SUBMENU_TITLE = "Orb animation"
ORB_DURATION_ENTRY_LABEL = "Orb duration"
ORB_DURATION_SUBMENU_TITLE = "Orb duration"
DEFAULT_MESSENGER_ENTRY_LABEL = "Default messenger"
DEFAULT_MESSENGER_SUBMENU_TITLE = "Default messenger"
MESSENGER_ASK_LABEL = "Ask every time"
MESSENGER_SMS_LABEL = "SMS"
MESSENGER_WHATSAPP_LABEL = "WhatsApp (coming soon)"
LOCAL_MODEL_ENTRY_LABEL = "Local model"
LOCAL_MODEL_SUBMENU_TITLE = "Local model"
LOCAL_MODEL_OFF_LABEL = "Off"
LOCAL_MODEL_ON_LABEL = "On"


__all__ = [
    "APP_ENTRIES",
    "APP_GROUP_TITLE",
    "AppEntry",
    "BACK_LABEL",
    "CUSTOMIZE_TITLE",
    "DEFAULT_MESSENGER_ENTRY_LABEL",
    "DEFAULT_MESSENGER_SUBMENU_TITLE",
    "LOCAL_MODEL_ENTRY_LABEL",
    "LOCAL_MODEL_OFF_LABEL",
    "LOCAL_MODEL_ON_LABEL",
    "LOCAL_MODEL_SUBMENU_TITLE",
    "MESSENGER_ASK_LABEL",
    "MESSENGER_SMS_LABEL",
    "MESSENGER_WHATSAPP_LABEL",
    "ORB_DURATION_ENTRY_LABEL",
    "ORB_DURATION_SUBMENU_TITLE",
    "ORB_ENTRY_LABEL",
    "ORB_SUBMENU_TITLE",
    "SPEED_ENTRY_LABEL",
    "SPEED_SUBMENU_TITLE",
    "SPINNER_ENTRY_LABEL",
    "SPINNER_SUBMENU_TITLE",
]
