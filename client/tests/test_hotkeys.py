from __future__ import annotations

from client.app.hotkeys import (
    HotkeyAction,
    HotkeyMap,
    HotkeyRegistry,
    WindowsLowLevelHotkeyListener,
    _create_default_listener,
    describe_hotkey_action,
)


class FakeListener:
    def __init__(self, mapping):
        self.mapping = mapping
        self.start_count = 0
        self.stop_count = 0

    def start(self):
        self.start_count += 1

    def stop(self):
        self.stop_count += 1


class FailingListener(FakeListener):
    def __init__(self, mapping, message: str = "hotkey conflict"):
        super().__init__(mapping)
        self.message = message

    def start(self):
        raise RuntimeError(self.message)


def test_registry_maps_function_keys_and_dispatches_distinct_actions():
    dispatched: list[HotkeyAction] = []
    listeners: list[FakeListener] = []

    def listener_factory(mapping):
        listener = FakeListener(mapping)
        listeners.append(listener)
        return listener

    registry = HotkeyRegistry(
        on_action=dispatched.append,
        hotkeys=HotkeyMap(capture="F1", pin="F2", translate="F3"),
        listener_factory=listener_factory,
    )

    result = registry.start()

    listener = listeners[0]
    assert listener.start_count == 1
    assert set(listener.mapping) == {"<f1>", "<f2>", "<f3>"}
    assert result.registered == {
        HotkeyAction.CAPTURE: "F1",
        HotkeyAction.PIN: "F2",
        HotkeyAction.TRANSLATE: "F3",
    }
    assert result.errors == ()

    listener.mapping["<f1>"]()
    listener.mapping["<f2>"]()
    listener.mapping["<f3>"]()

    assert dispatched == [
        HotkeyAction.CAPTURE,
        HotkeyAction.PIN,
        HotkeyAction.TRANSLATE,
    ]


def test_registry_start_and_stop_are_idempotent():
    listeners: list[FakeListener] = []

    def listener_factory(mapping):
        listener = FakeListener(mapping)
        listeners.append(listener)
        return listener

    registry = HotkeyRegistry(
        on_action=lambda action: None,
        listener_factory=listener_factory,
    )

    registry.start()
    registry.start()
    registry.stop()
    registry.stop()

    assert registry.is_running is False
    assert len(listeners) == 1
    assert listeners[0].start_count == 1
    assert listeners[0].stop_count == 1


def test_registry_skips_invalid_hotkey_and_keeps_valid_actions():
    listeners: list[FakeListener] = []

    def listener_factory(mapping):
        listener = FakeListener(mapping)
        listeners.append(listener)
        return listener

    registry = HotkeyRegistry(
        on_action=lambda action: None,
        hotkeys=HotkeyMap(capture="F5", pin="Ctrl+Alt+T", translate="F6"),
        listener_factory=listener_factory,
    )

    result = registry.start()

    assert len(listeners) == 1
    assert set(listeners[0].mapping) == {"<f5>", "<f6>"}
    assert result.registered == {
        HotkeyAction.CAPTURE: "F5",
        HotkeyAction.TRANSLATE: "F6",
    }
    assert len(result.errors) == 1
    assert result.errors[0].action is HotkeyAction.PIN
    assert result.errors[0].hotkey == "Ctrl+Alt+T"
    assert "目前仅支持 F1 到 F24" in result.errors[0].message


def test_registry_rejects_duplicate_hotkey_and_keeps_first_action():
    listeners: list[FakeListener] = []

    def listener_factory(mapping):
        listener = FakeListener(mapping)
        listeners.append(listener)
        return listener

    registry = HotkeyRegistry(
        on_action=lambda action: None,
        hotkeys=HotkeyMap(capture="F1", pin="F1", translate="F3"),
        listener_factory=listener_factory,
    )

    result = registry.start()

    assert set(listeners[0].mapping) == {"<f1>", "<f3>"}
    assert result.registered == {
        HotkeyAction.CAPTURE: "F1",
        HotkeyAction.TRANSLATE: "F3",
    }
    assert len(result.errors) == 1
    assert result.errors[0].action is HotkeyAction.PIN
    assert "已经被截图占用" in result.errors[0].message


def test_registry_falls_back_to_per_action_registration_when_one_hotkey_fails():
    listeners: list[FakeListener] = []

    def listener_factory(mapping):
        if len(mapping) > 1:
            return FailingListener(mapping, "combined registration failed")
        if "<f2>" in mapping:
            return FailingListener(mapping, "F2 is already taken")
        listener = FakeListener(mapping)
        listeners.append(listener)
        return listener

    registry = HotkeyRegistry(
        on_action=lambda action: None,
        hotkeys=HotkeyMap(capture="F1", pin="F2", translate="F3"),
        listener_factory=listener_factory,
    )

    result = registry.start()

    assert [set(listener.mapping) for listener in listeners] == [
        {"<f1>"},
        {"<f3>"},
    ]
    assert result.registered == {
        HotkeyAction.CAPTURE: "F1",
        HotkeyAction.TRANSLATE: "F3",
    }
    assert len(result.errors) == 1
    assert result.errors[0].action is HotkeyAction.PIN
    assert "F2 is already taken" in result.errors[0].message


def test_describe_hotkey_action_returns_visible_status_text():
    assert "F1" in describe_hotkey_action(HotkeyAction.CAPTURE)
    assert "F2" in describe_hotkey_action(HotkeyAction.PIN)
    assert "F3" in describe_hotkey_action(HotkeyAction.TRANSLATE)


def test_windows_low_level_listener_dispatches_and_swallows_function_key():
    dispatched: list[str] = []
    listener = WindowsLowLevelHotkeyListener({"<f1>": lambda: dispatched.append("f1")})

    swallowed = listener.dispatch_key_event(0x70, listener.WM_KEYDOWN)
    repeated = listener.dispatch_key_event(0x70, listener.WM_KEYDOWN)
    released = listener.dispatch_key_event(0x70, listener.WM_KEYUP)

    assert swallowed is True
    assert repeated is True
    assert released is True
    assert dispatched == ["f1"]


def test_windows_low_level_listener_ignores_unmapped_keys():
    listener = WindowsLowLevelHotkeyListener({"<f1>": lambda: None})

    assert listener.dispatch_key_event(0x41, listener.WM_KEYDOWN) is False


def test_default_listener_prefers_windows_intercepting_listener_for_function_keys(monkeypatch):
    monkeypatch.setattr("client.app.hotkeys.sys.platform", "win32")

    listener = _create_default_listener({"<f1>": lambda: None})

    assert isinstance(listener, WindowsLowLevelHotkeyListener)
