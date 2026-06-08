from __future__ import annotations

from dataclasses import dataclass

from client.app.screenshot.annotation import ScreenshotAnnotation
from client.app.screenshot.capture import ScreenRegion


@dataclass(frozen=True)
class ScreenshotSelection:
    region: ScreenRegion
    annotations: tuple[ScreenshotAnnotation, ...] = ()
    save_requested: bool = False
