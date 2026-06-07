from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from io import BytesIO
from typing import Protocol

from PIL import Image


@dataclass(frozen=True)
class ScreenRegion:
    x: int
    y: int
    width: int
    height: int


@dataclass(frozen=True)
class CapturedScreenshot:
    region: ScreenRegion
    width: int
    height: int
    png_bytes: bytes


class ScreenCapture(Protocol):
    def capture(self, region: ScreenRegion) -> CapturedScreenshot: ...


def normalize_region(
    start_x: int,
    start_y: int,
    end_x: int,
    end_y: int,
    min_size: int = 2,
) -> ScreenRegion:
    x = min(start_x, end_x)
    y = min(start_y, end_y)
    width = abs(end_x - start_x)
    height = abs(end_y - start_y)

    if width < min_size or height < min_size:
        raise ValueError("Screenshot selection is too small.")

    return ScreenRegion(x=x, y=y, width=width, height=height)


class MssScreenCapture:
    def __init__(self, mss_factory: Callable[[], object] | None = None) -> None:
        if mss_factory is None:
            from mss import mss

            self._mss_factory = mss
        else:
            self._mss_factory = mss_factory

    def capture(self, region: ScreenRegion) -> CapturedScreenshot:
        monitor = {
            "left": region.x,
            "top": region.y,
            "width": region.width,
            "height": region.height,
        }

        with self._mss_factory() as screen:
            shot = screen.grab(monitor)

        image = Image.frombytes("RGB", shot.size, shot.rgb)
        png = BytesIO()
        image.save(png, format="PNG")

        return CapturedScreenshot(
            region=region,
            width=image.width,
            height=image.height,
            png_bytes=png.getvalue(),
        )

