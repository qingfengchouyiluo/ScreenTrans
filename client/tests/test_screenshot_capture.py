from __future__ import annotations

from client.app.screenshot.capture import (
    MssScreenCapture,
    ScreenRegion,
    normalize_region,
)


class FakeShot:
    size = (3, 2)
    rgb = bytes(
        [
            255,
            0,
            0,
            0,
            255,
            0,
            0,
            0,
            255,
            255,
            255,
            255,
            0,
            0,
            0,
            128,
            128,
            128,
        ]
    )


class FakeMss:
    def __init__(self) -> None:
        self.last_monitor = None

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, traceback) -> None:
        return None

    def grab(self, monitor):
        self.last_monitor = monitor
        return FakeShot()


def test_normalize_region_keeps_positive_dimensions_from_reverse_drag():
    region = normalize_region(30, 40, 10, 15)

    assert region == ScreenRegion(x=10, y=15, width=20, height=25)


def test_normalize_region_rejects_tiny_selection():
    try:
        normalize_region(10, 10, 10, 12)
    except ValueError as exc:
        assert "too small" in str(exc)
    else:
        raise AssertionError("Expected tiny selection to be rejected")


def test_mss_screen_capture_returns_png_bytes_and_dimensions():
    fake_mss = FakeMss()
    capture = MssScreenCapture(mss_factory=lambda: fake_mss)

    screenshot = capture.capture(ScreenRegion(x=4, y=5, width=3, height=2))

    assert fake_mss.last_monitor == {"left": 4, "top": 5, "width": 3, "height": 2}
    assert screenshot.width == 3
    assert screenshot.height == 2
    assert screenshot.region == ScreenRegion(x=4, y=5, width=3, height=2)
    assert screenshot.png_bytes.startswith(b"\x89PNG")

