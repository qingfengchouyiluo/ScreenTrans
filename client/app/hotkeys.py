from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class HotkeyMap:
    capture: str = "F1"
    pin: str = "F2"
    translate: str = "F3"


class HotkeyRegistry:
    """Phase 1 placeholder that defines the future hotkey surface."""

    def __init__(self, hotkeys: HotkeyMap | None = None) -> None:
        self.hotkeys = hotkeys or HotkeyMap()
        self.is_running = False

    def start(self) -> None:
        self.is_running = True

    def stop(self) -> None:
        self.is_running = False

