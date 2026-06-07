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


@dataclass(frozen=True)
class HotkeyRegistrationError:
    action: HotkeyAction
    hotkey: str
    message: str


@dataclass(frozen=True)
class HotkeyRegistrationResult:
    registered: dict[HotkeyAction, str]
    errors: tuple[HotkeyRegistrationError, ...] = ()


class HotkeyListener(Protocol):
    def start(self) -> None: ...

    def stop(self) -> None: ...


ListenerFactory = Callable[[dict[str, Callable[[], None]]], HotkeyListener]


_FUNCTION_KEY_VK_CODES = {
    f"<f{index}>": 0x6F + index
    for index in range(1, 25)
}
SUPPORTED_FUNCTION_HOTKEYS = tuple(f"F{index}" for index in range(1, 25))

_HOTKEY_ACTION_LABELS = {
    HotkeyAction.CAPTURE: "截图",
    HotkeyAction.PIN: "贴图",
    HotkeyAction.TRANSLATE: "翻译",
}


def describe_hotkey_action(action: HotkeyAction) -> str:
    messages = {
        HotkeyAction.CAPTURE: "已识别 F1：准备截图。",
        HotkeyAction.PIN: "已识别 F2：准备贴图。",
        HotkeyAction.TRANSLATE: "已识别 F3：准备翻译。",
    }
    return messages[action]


def _to_pynput_hotkey(hotkey: str) -> str:
    compact = hotkey.strip().lower().replace(" ", "")
    if compact.startswith("<") and compact.endswith(">"):
        return compact

    if compact.startswith("f") and compact[1:].isdigit():
        return f"<{compact}>"

    return compact


def normalize_function_hotkey(hotkey: object) -> str | None:
    if not isinstance(hotkey, str):
        return None

    compact = hotkey.strip().upper().replace(" ", "")
    if compact.startswith("<") and compact.endswith(">"):
        compact = compact[1:-1].upper()

    if not compact.startswith("F") or not compact[1:].isdigit():
        return None

    index = int(compact[1:])
    if index < 1 or index > 24:
        return None

    return f"F{index}"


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
        self._listeners: list[HotkeyListener] = []
        self._last_result = HotkeyRegistrationResult(registered={})
        self.is_running = False

    def start(self) -> HotkeyRegistrationResult:
        if self.is_running:
            return self._last_result

        entries, errors = self._build_valid_entries()
        if not entries:
            result = HotkeyRegistrationResult(registered={}, errors=tuple(errors))
            self._last_result = result
            return result

        mapping = {
            entry["pynput_hotkey"]: self._make_callback(entry["action"])
            for entry in entries
        }

        try:
            listener = self._listener_factory(mapping)
            listener.start()
        except Exception:
            logger.exception("Combined global hotkey registration failed")
            result = self._start_individual_listeners(entries, errors)
            self._last_result = result
            self.is_running = bool(result.registered)
            return result

        self._listeners = [listener]
        self.is_running = True
        result = HotkeyRegistrationResult(
            registered={
                entry["action"]: entry["display_hotkey"]
                for entry in entries
            },
            errors=tuple(errors),
        )
        self._last_result = result
        logger.info("Global hotkeys registered: %s", result.registered)
        return result

    def stop(self) -> None:
        if not self.is_running:
            return

        for listener in self._listeners:
            listener.stop()

        self._listeners = []
        self.is_running = False
        logger.info("Global hotkeys released")

    def _build_valid_entries(self) -> tuple[list[dict], list[HotkeyRegistrationError]]:
        entries: list[dict] = []
        errors: list[HotkeyRegistrationError] = []
        used_hotkeys: dict[str, HotkeyAction] = {}

        for action, raw_hotkey in (
            (HotkeyAction.CAPTURE, self.hotkeys.capture),
            (HotkeyAction.PIN, self.hotkeys.pin),
            (HotkeyAction.TRANSLATE, self.hotkeys.translate),
        ):
            display_hotkey = normalize_function_hotkey(raw_hotkey)
            if display_hotkey is None:
                errors.append(
                    HotkeyRegistrationError(
                        action=action,
                        hotkey=str(raw_hotkey),
                        message="目前仅支持 F1 到 F24 作为全局热键。",
                    )
                )
                continue

            owner = used_hotkeys.get(display_hotkey)
            if owner is not None:
                owner_label = _HOTKEY_ACTION_LABELS[owner]
                errors.append(
                    HotkeyRegistrationError(
                        action=action,
                        hotkey=display_hotkey,
                        message=f"{display_hotkey} 已经被{owner_label}占用。",
                    )
                )
                continue

            used_hotkeys[display_hotkey] = action
            entries.append(
                {
                    "action": action,
                    "display_hotkey": display_hotkey,
                    "pynput_hotkey": _to_pynput_hotkey(display_hotkey),
                }
            )

        return entries, errors

    def _start_individual_listeners(
        self,
        entries: list[dict],
        errors: list[HotkeyRegistrationError],
    ) -> HotkeyRegistrationResult:
        registered: dict[HotkeyAction, str] = {}
        listeners: list[HotkeyListener] = []
        registration_errors = list(errors)

        for entry in entries:
            mapping = {
                entry["pynput_hotkey"]: self._make_callback(entry["action"]),
            }
            try:
                listener = self._listener_factory(mapping)
                listener.start()
            except Exception as exc:
                registration_errors.append(
                    HotkeyRegistrationError(
                        action=entry["action"],
                        hotkey=entry["display_hotkey"],
                        message=(
                            "注册失败，可能被其他软件占用。"
                            f"详情：{self._format_exception(exc)}"
                        ),
                    )
                )
                continue

            listeners.append(listener)
            registered[entry["action"]] = entry["display_hotkey"]

        self._listeners = listeners
        return HotkeyRegistrationResult(
            registered=registered,
            errors=tuple(registration_errors),
        )

    def _make_callback(self, action: HotkeyAction) -> Callable[[], None]:
        def callback() -> None:
            logger.info("Global hotkey triggered: %s", action.value)
            self._on_action(action)

        return callback

    @staticmethod
    def _format_exception(exc: Exception) -> str:
        message = str(exc).strip()
        if message:
            return message
        return exc.__class__.__name__
