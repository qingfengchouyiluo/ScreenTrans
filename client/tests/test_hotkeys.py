from __future__ import annotations

from client.app.hotkeys import (
    HotkeyAction,
    HotkeyMap,
    HotkeyRegistry,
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

    registry.start()

    listener = listeners[0]
    assert listener.start_count == 1
    assert set(listener.mapping) == {"<f1>", "<f2>", "<f3>"}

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


def test_describe_hotkey_action_returns_visible_status_text():
    assert "F1" in describe_hotkey_action(HotkeyAction.CAPTURE)
    assert "F2" in describe_hotkey_action(HotkeyAction.PIN)
    assert "F3" in describe_hotkey_action(HotkeyAction.TRANSLATE)

