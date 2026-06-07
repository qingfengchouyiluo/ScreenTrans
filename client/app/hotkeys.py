from __future__ import annotations

import ctypes
import logging
import sys
import threading
from collections.abc import Callable
from ctypes import wintypes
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


_FUNCTION_KEY_VK_CODES = {
    f"<f{index}>": 0x6F + index
    for index in range(1, 25)
}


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


def _create_default_listener(mapping: dict[str, Callable[[], None]]) -> HotkeyListener:
    if sys.platform == "win32" and WindowsLowLevelHotkeyListener.supports(mapping):
        return WindowsLowLevelHotkeyListener(mapping)

    return _create_pynput_listener(mapping)


class WindowsLowLevelHotkeyListener:
    WH_KEYBOARD_LL = 13
    WM_KEYDOWN = 0x0100
    WM_KEYUP = 0x0101
    WM_SYSKEYDOWN = 0x0104
    WM_SYSKEYUP = 0x0105
    WM_QUIT = 0x0012

    def __init__(self, mapping: dict[str, Callable[[], None]]) -> None:
        if sys.platform != "win32":
            raise RuntimeError("Windows low-level hotkeys require Windows.")

        self._callbacks = {
            _FUNCTION_KEY_VK_CODES[hotkey]: callback
            for hotkey, callback in mapping.items()
        }
        self._pressed_vk_codes: set[int] = set()
        self._thread: threading.Thread | None = None
        self._thread_id: int | None = None
        self._hook_handle = None
        self._hook_proc = None
        self._started = threading.Event()
        self._start_error: BaseException | None = None
        self._lock = threading.Lock()

    @classmethod
    def supports(cls, mapping: dict[str, Callable[[], None]]) -> bool:
        return all(hotkey in _FUNCTION_KEY_VK_CODES for hotkey in mapping)

    def start(self) -> None:
        with self._lock:
            if self._thread is not None:
                return

            self._started.clear()
            self._start_error = None
            self._thread = threading.Thread(
                target=self._run_message_loop,
                name="ScreenshotTranslatorHotkeyHook",
                daemon=True,
            )
            self._thread.start()

        self._started.wait(timeout=5)
        if self._start_error is not None:
            self._thread = None
            raise RuntimeError("Unable to install Windows keyboard hook.") from self._start_error

        if self._hook_handle is None:
            self._thread = None
            raise RuntimeError("Timed out while installing Windows keyboard hook.")

    def stop(self) -> None:
        thread = self._thread
        thread_id = self._thread_id
        if thread is None:
            return

        if thread_id is not None:
            ctypes.windll.user32.PostThreadMessageW(
                thread_id,
                self.WM_QUIT,
                0,
                0,
            )
        thread.join(timeout=3)

        self._thread = None
        self._thread_id = None
        self._hook_handle = None
        self._hook_proc = None
        self._pressed_vk_codes.clear()

    def dispatch_key_event(self, vk_code: int, message: int) -> bool:
        callback = self._callbacks.get(vk_code)
        if callback is None:
            return False

        if message in {self.WM_KEYDOWN, self.WM_SYSKEYDOWN}:
            if vk_code not in self._pressed_vk_codes:
                self._pressed_vk_codes.add(vk_code)
                callback()
            return True

        if message in {self.WM_KEYUP, self.WM_SYSKEYUP}:
            self._pressed_vk_codes.discard(vk_code)
            return True

        return False

    def _run_message_loop(self) -> None:
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        self._thread_id = kernel32.GetCurrentThreadId()

        try:
            self._install_hook(user32, kernel32)
        except BaseException as exc:
            self._start_error = exc
            self._started.set()
            return

        self._started.set()

        message = wintypes.MSG()
        while user32.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
            user32.TranslateMessage(ctypes.byref(message))
            user32.DispatchMessageW(ctypes.byref(message))

        if self._hook_handle is not None:
            user32.UnhookWindowsHookEx(self._hook_handle)

    def _install_hook(self, user32, kernel32) -> None:
        keyboard_proc_type = ctypes.WINFUNCTYPE(
            ctypes.c_long,
            ctypes.c_int,
            wintypes.WPARAM,
            wintypes.LPARAM,
        )

        def hook_proc(n_code, w_param, l_param):
            if n_code == 0:
                event = ctypes.cast(
                    l_param,
                    ctypes.POINTER(_KbdLlHookStruct),
                ).contents
                if self.dispatch_key_event(event.vkCode, int(w_param)):
                    return 1

            return user32.CallNextHookEx(self._hook_handle, n_code, w_param, l_param)

        user32.SetWindowsHookExW.restype = wintypes.HHOOK
        user32.SetWindowsHookExW.argtypes = [
            ctypes.c_int,
            keyboard_proc_type,
            wintypes.HINSTANCE,
            wintypes.DWORD,
        ]
        user32.CallNextHookEx.restype = ctypes.c_long
        user32.CallNextHookEx.argtypes = [
            wintypes.HHOOK,
            ctypes.c_int,
            wintypes.WPARAM,
            wintypes.LPARAM,
        ]
        user32.UnhookWindowsHookEx.argtypes = [wintypes.HHOOK]
        kernel32.GetModuleHandleW.restype = wintypes.HMODULE
        kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]

        self._hook_proc = keyboard_proc_type(hook_proc)
        module_handle = kernel32.GetModuleHandleW(None)
        self._hook_handle = user32.SetWindowsHookExW(
            self.WH_KEYBOARD_LL,
            self._hook_proc,
            module_handle,
            0,
        )
        if not self._hook_handle:
            raise ctypes.WinError()


class _KbdLlHookStruct(ctypes.Structure):
    _fields_ = [
        ("vkCode", wintypes.DWORD),
        ("scanCode", wintypes.DWORD),
        ("flags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_void_p),
    ]


class HotkeyRegistry:
    def __init__(
        self,
        on_action: Callable[[HotkeyAction], None],
        hotkeys: HotkeyMap | None = None,
        listener_factory: ListenerFactory = _create_default_listener,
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
