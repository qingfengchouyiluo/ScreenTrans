from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum
from typing import Protocol


logger = logging.getLogger(__name__)


class HotkeyAction(str, Enum):
    CAPTURE = "capture"
    PIN = "pin"
    TRANSLATE = "translate"


@dataclass(frozen=True)
class HotkeyMap:
    capture: str = "F1"
    pin: str = "F2"
    translate: str = "F3"


class HotkeyListener(Protocol):
    def start(self) -> None: ...

    def stop(self) -> None: ...


ListenerFactory = Callable[[dict[str, Callable[[], None]]], HotkeyListener]


def describe_hotkey_action(action: HotkeyAction) -> str:
    messages = {
        HotkeyAction.CAPTURE: "F1 detected: capture action queued.",
        HotkeyAction.PIN: "F2 detected: pin action queued.",
        HotkeyAction.TRANSLATE: "F3 detected: translate action queued.",
    }
    return messages[action]


def _to_pynput_hotkey(hotkey: str) -> str:
    compact = hotkey.strip().lower().replace(" ", "")
    if compact.startswith("<") and compact.endswith(">"):
        return compact

    if compact.startswith("f") and compact[1:].isdigit():
        return f"<{compact}>"

    return compact


def _create_pynput_listener(mapping: dict[str, Callable[[], None]]) -> HotkeyListener:
    from pynput import keyboard

    return keyboard.GlobalHotKeys(mapping)


class HotkeyRegistry:
    def __init__(
        self,
        on_action: Callable[[HotkeyAction], None],
        hotkeys: HotkeyMap | None = None,
        listener_factory: ListenerFactory = _create_pynput_listener,
    ) -> None:
        self.hotkeys = hotkeys or HotkeyMap()
        self._on_action = on_action
        self._listener_factory = listener_factory
        self._listener: HotkeyListener | None = None
        self.is_running = False

    def start(self) -> None:
        if self.is_running:
            return

        self._listener = self._listener_factory(self._build_mapping())
        self._listener.start()
        self.is_running = True
        logger.info("Global hotkeys registered: %s", self.hotkeys)

    def stop(self) -> None:
        if not self.is_running:
            return

        if self._listener is not None:
            self._listener.stop()
            self._listener = None

        self.is_running = False
        logger.info("Global hotkeys released")

    def _build_mapping(self) -> dict[str, Callable[[], None]]:
        return {
            _to_pynput_hotkey(self.hotkeys.capture): self._make_callback(
                HotkeyAction.CAPTURE
            ),
            _to_pynput_hotkey(self.hotkeys.pin): self._make_callback(HotkeyAction.PIN),
            _to_pynput_hotkey(self.hotkeys.translate): self._make_callback(
                HotkeyAction.TRANSLATE
            ),
        }

    def _make_callback(self, action: HotkeyAction) -> Callable[[], None]:
        def callback() -> None:
            logger.info("Global hotkey triggered: %s", action.value)
            self._on_action(action)

        return callback
