"""Jarvis-FOSS platform package.

TermuxPlatform is available via ``from jarvis_foss.platforms.termux import TermuxPlatform``.
Core modules must not trigger loading the Termux implementation.
"""

from jarvis_foss.platforms.base import Platform, PlatformError

__all__ = ["Platform", "PlatformError"]
