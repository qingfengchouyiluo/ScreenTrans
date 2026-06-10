from __future__ import annotations

from server.app.providers.ocr import _windows_ocr_result_to_blocks


class FakeRect:
    def __init__(self, x: float, y: float, width: float, height: float) -> None:
        self.x = x
        self.y = y
        self.width = width
        self.height = height


class FakeWord:
    def __init__(self, rect: FakeRect) -> None:
        self.bounding_rect = rect


class FakeLine:
    def __init__(self, text: str, words: list[FakeWord]) -> None:
        self.text = text
        self.words = words


class FakeOcrResult:
    def __init__(self, lines: list[FakeLine]) -> None:
        self.lines = lines


def test_windows_ocr_result_to_blocks_unions_word_rectangles():
    result = FakeOcrResult(
        [
            FakeLine(
                "Hello OCR",
                [
                    FakeWord(FakeRect(10.2, 20.4, 30.0, 12.0)),
                    FakeWord(FakeRect(45.1, 19.6, 50.2, 13.2)),
                ],
            )
        ]
    )

    blocks = _windows_ocr_result_to_blocks(result)

    assert len(blocks) == 1
    assert blocks[0].id == "ocr-block-1"
    assert blocks[0].text == "Hello OCR"
    assert blocks[0].bbox == [10, 20, 85, 13]
    assert blocks[0].confidence == 0.9
