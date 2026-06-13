from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from typing import Protocol

from PIL import Image, ImageDraw, ImageFont

from client.app.screenshot.capture import CapturedScreenshot
from client.app.translation.client import TranslationResult


_OVERLAY_PADDING = 4
_EDGE_BLEND_RADIUS = 2


class TranslationRenderer(Protocol):
    def render(
        self,
        screenshot: CapturedScreenshot,
        result: TranslationResult,
    ) -> CapturedScreenshot: ...


class TranslationOverlayRenderer:
    def render(
        self,
        screenshot: CapturedScreenshot,
        result: TranslationResult,
    ) -> CapturedScreenshot:
        image = Image.open(BytesIO(screenshot.png_bytes)).convert("RGB")
        draw = ImageDraw.Draw(image)

        for item in _build_render_plan(image, result):
            _fill_overlay_region(
                image,
                item.x,
                item.y,
                item.width,
                item.height,
                item.background,
            )
            text_x = item.x + item.layout.margin
            text_y = item.y + _text_top_offset(item)
            for line in item.layout.lines:
                draw.text(
                    (text_x, text_y),
                    line,
                    fill=item.text_color,
                    font=item.layout.font,
                )
                text_y += item.layout.line_height

        output = BytesIO()
        image.save(output, format="PNG")

        return CapturedScreenshot(
            region=screenshot.region,
            width=image.width,
            height=image.height,
            png_bytes=output.getvalue(),
        )


def _clip_bbox(bbox: list[int], image_width: int, image_height: int) -> tuple[int, int, int, int]:
    x, y, width, height = bbox
    x = max(0, x)
    y = max(0, y)
    right = min(image_width, x + max(0, width))
    bottom = min(image_height, y + max(0, height))
    return x, y, right - x, bottom - y


def _pad_bbox(
    x: int,
    y: int,
    width: int,
    height: int,
    image_width: int,
    image_height: int,
    padding: int,
) -> tuple[int, int, int, int]:
    padded_x = max(0, x - padding)
    padded_y = max(0, y - padding)
    padded_right = min(image_width, x + width + padding)
    padded_bottom = min(image_height, y + height + padding)
    return padded_x, padded_y, padded_right - padded_x, padded_bottom - padded_y


@dataclass(frozen=True)
class _PreparedBlock:
    text: str
    source_text: str
    x: int
    y: int
    width: int
    height: int
    text_height: int
    background: tuple[int, int, int]


@dataclass(frozen=True)
class _RenderPlanItem:
    x: int
    y: int
    width: int
    height: int
    original_height: int
    background: tuple[int, int, int]
    text_color: tuple[int, int, int]
    layout: "_TextLayout"


class _TextLayout:
    def __init__(
        self,
        font: ImageFont.ImageFont,
        font_size: int,
        lines: list[str],
        line_height: int,
        margin: int,
    ) -> None:
        self.font = font
        self.font_size = font_size
        self.lines = lines
        self.line_height = line_height
        self.margin = margin

    @property
    def total_height(self) -> int:
        return len(self.lines) * self.line_height


def _text_top_offset(item: _RenderPlanItem) -> int:
    if item.height > item.original_height + item.layout.margin * 2:
        return item.layout.margin
    if len(item.layout.lines) > 1:
        return item.layout.margin

    return max(
        item.layout.margin,
        (item.height - item.layout.total_height) // 2,
    )


def _build_render_plan(
    image: Image.Image,
    result: TranslationResult,
) -> list[_RenderPlanItem]:
    prepared_blocks: list[_PreparedBlock] = []
    for block in result.blocks:
        x, y, width, height = _clip_bbox(block.bbox, image.width, image.height)
        if width <= 0 or height <= 0:
            continue

        text_height = height
        x, y, width, height = _pad_bbox(
            x,
            y,
            width,
            height,
            image.width,
            image.height,
            _OVERLAY_PADDING,
        )
        prepared_blocks.append(
            _PreparedBlock(
                text=block.translated_text,
                source_text=block.source_text,
                x=x,
                y=y,
                width=width,
                height=height,
                text_height=text_height,
                background=_sample_background_color(image, x, y, width, height),
            )
        )

    prepared_blocks.sort(key=lambda block: (block.y, block.x))
    prepared_blocks = _merge_adjacent_blocks(prepared_blocks)
    body_font_size = _choose_body_font_size(prepared_blocks)
    plan: list[_RenderPlanItem] = []
    for index, block in enumerate(prepared_blocks):
        max_height = _max_expanded_block_height(prepared_blocks, index, image.height)
        layout = _fit_text_layout(
            block.text,
            block.width,
            max_height,
            _choose_block_font_size(block, body_font_size),
        )
        item_height = max(
            block.height,
            min(max_height, layout.total_height + layout.margin * 2),
        )
        plan.append(
            _RenderPlanItem(
                x=block.x,
                y=block.y,
                width=block.width,
                height=item_height,
                original_height=block.height,
                background=block.background,
                text_color=_text_color_for_block(block.background, block.source_text),
                layout=layout,
            )
        )
    return plan


def _merge_adjacent_blocks(blocks: list[_PreparedBlock]) -> list[_PreparedBlock]:
    if len(blocks) < 2:
        return blocks

    horizontally_merged = _merge_blocks_by_predicate(blocks, _can_merge_horizontally)
    return _merge_blocks_by_predicate(horizontally_merged, _can_merge_vertically)


def _merge_blocks_by_predicate(
    blocks: Sequence[_PreparedBlock],
    predicate,
) -> list[_PreparedBlock]:
    merged: list[_PreparedBlock] = []
    for block in blocks:
        if merged and predicate(merged[-1], block):
            merged[-1] = _merge_two_blocks(merged[-1], block)
            continue

        merged.append(block)
    return merged


def _can_merge_horizontally(left: _PreparedBlock, right: _PreparedBlock) -> bool:
    if not _similar_background(left.background, right.background):
        return False

    vertical_overlap = _overlap_1d(
        left.y,
        left.y + left.height,
        right.y,
        right.y + right.height,
    )
    if vertical_overlap < min(left.height, right.height) * 0.55:
        return False

    horizontal_gap = right.x - (left.x + left.width)
    return 0 <= horizontal_gap <= max(10, min(left.height, right.height))


def _can_merge_vertically(top: _PreparedBlock, bottom: _PreparedBlock) -> bool:
    if not _similar_background(top.background, bottom.background):
        return False

    horizontal_overlap = _overlap_1d(
        top.x,
        top.x + top.width,
        bottom.x,
        bottom.x + bottom.width,
    )
    if horizontal_overlap < min(top.width, bottom.width) * 0.55:
        return False

    vertical_gap = bottom.y - (top.y + top.height)
    max_gap = max(4, min(8, round(min(top.height, bottom.height) * 0.35)))
    max_overlap = max(2, round(min(top.height, bottom.height) * 0.5))
    return -max_overlap <= vertical_gap <= max_gap


def _merge_two_blocks(first: _PreparedBlock, second: _PreparedBlock) -> _PreparedBlock:
    x = min(first.x, second.x)
    y = min(first.y, second.y)
    right = max(first.x + first.width, second.x + second.width)
    bottom = max(first.y + first.height, second.y + second.height)
    joiner = "\n" if second.y > first.y + first.height * 0.45 else " "
    text_height = (
        first.text_height + second.text_height
        if joiner == "\n"
        else max(first.text_height, second.text_height)
    )
    return _PreparedBlock(
        text=_join_text(first.text, second.text, joiner),
        source_text=_join_text(first.source_text, second.source_text, joiner),
        x=x,
        y=y,
        width=right - x,
        height=bottom - y,
        text_height=text_height,
        background=_average_color(first.background, second.background),
    )


def _join_text(first: str, second: str, joiner: str) -> str:
    left = first.strip()
    right = second.strip()
    if not left:
        return right
    if not right:
        return left
    return f"{left}{joiner}{right}"


def _overlap_1d(left_start: int, left_end: int, right_start: int, right_end: int) -> int:
    return max(0, min(left_end, right_end) - max(left_start, right_start))


def _similar_background(
    first: tuple[int, int, int],
    second: tuple[int, int, int],
) -> bool:
    return sum(abs(first[index] - second[index]) for index in range(3)) <= 42


def _average_color(
    first: tuple[int, int, int],
    second: tuple[int, int, int],
) -> tuple[int, int, int]:
    return (
        round((first[0] + second[0]) / 2),
        round((first[1] + second[1]) / 2),
        round((first[2] + second[2]) / 2),
    )


def _choose_body_font_size(blocks: list[_PreparedBlock]) -> int:
    if not blocks:
        return 16

    line_heights = sorted(_estimated_source_line_height(block) for block in blocks)
    middle = len(line_heights) // 2
    if len(line_heights) % 2 == 0:
        median_height = (line_heights[middle - 1] + line_heights[middle]) / 2
    else:
        median_height = float(line_heights[middle])

    return max(12, min(20, round(median_height * 0.78)))


def _choose_block_font_size(block: _PreparedBlock, body_font_size: int) -> int:
    if _looks_like_short_heading(block):
        source_line_height = _estimated_source_line_height(block)
        heading_size = min(30, round(source_line_height * 0.68))
        return max(body_font_size + 4, heading_size)

    return body_font_size


def _looks_like_short_heading(block: _PreparedBlock) -> bool:
    source_line_height = _estimated_source_line_height(block)
    source_text = " ".join(block.source_text.split())
    translated_text = " ".join(block.text.split())
    return (
        source_line_height >= 30
        and source_line_height <= 56
        and block.width >= 120
        and source_text.casefold() not in {"source", "text", "title"}
        and 1 <= len(source_text) <= 90
        and 1 <= len(translated_text) <= 60
        and "\n" not in block.source_text.strip()
        and "\n" not in block.text.strip()
    )


def _estimated_source_line_height(block: _PreparedBlock) -> float:
    line_count = max(
        _explicit_line_count(block.source_text),
        _explicit_line_count(block.text),
        1,
    )
    return max(1.0, block.text_height / line_count)


def _explicit_line_count(text: str) -> int:
    stripped = text.strip()
    if not stripped:
        return 1
    return max(1, len(stripped.splitlines()))


def _max_expanded_block_height(
    blocks: list[_PreparedBlock],
    index: int,
    image_height: int,
) -> int:
    block = blocks[index]
    image_limit = max(block.height, image_height - block.y)
    next_top = image_height
    for next_block in blocks[index + 1 :]:
        if _horizontally_overlaps(block, next_block):
            next_top = next_block.y
            break

    gap_limit = max(block.height, next_top - block.y - 4)
    expansion_limit = max(
        block.height,
        min(block.height * 6, block.height + 180),
    )
    return min(image_limit, gap_limit, expansion_limit)


def _horizontally_overlaps(left: _PreparedBlock, right: _PreparedBlock) -> bool:
    left_end = left.x + left.width
    right_end = right.x + right.width
    overlap = max(0, min(left_end, right_end) - max(left.x, right.x))
    return overlap >= min(left.width, right.width) * 0.25


def _fit_text_layout(
    text: str,
    width: int,
    height: int,
    preferred_font_size: int,
) -> _TextLayout:
    margin = _text_margin(width, height)
    content_width = max(1, width - margin * 2)
    content_height = max(1, height - margin * 2)
    max_size = max(10, min(preferred_font_size + 2, height - margin * 2))
    min_size = _minimum_font_size(width, height, preferred_font_size)

    for size in range(max_size, min_size - 1, -1):
        font = _load_font(size)
        lines = _wrap_text(text, font, content_width)
        line_height = _line_height(font, size)
        if lines and len(lines) * line_height <= content_height:
            return _TextLayout(font, size, lines, line_height, margin)

    font = _load_font(min_size)
    line_height = _line_height(font, min_size)
    lines = _truncate_lines(
        _wrap_text(text, font, content_width),
        font,
        content_width,
        max(1, content_height // line_height),
    )
    return _TextLayout(font, min_size, lines, line_height, margin)


def _minimum_font_size(width: int, height: int, preferred_font_size: int) -> int:
    if width >= 160 and height >= 24:
        return max(12, preferred_font_size - 2)
    return 8


def _text_margin(width: int, height: int) -> int:
    if width < 24 or height < 18:
        return 2
    return 4


def _load_font(size: int) -> ImageFont.ImageFont:
    for path in _font_candidates():
        if path.exists():
            try:
                return ImageFont.truetype(str(path), size)
            except OSError:
                continue

    try:
        return ImageFont.truetype("arial.ttf", size)
    except OSError:
        return ImageFont.load_default()


def _font_candidates() -> list[Path]:
    windows_fonts = Path("C:/Windows/Fonts")
    return [
        windows_fonts / "msyh.ttc",
        windows_fonts / "msyhbd.ttc",
        windows_fonts / "simhei.ttf",
        windows_fonts / "simsun.ttc",
        windows_fonts / "YuGothM.ttc",
        windows_fonts / "meiryo.ttc",
        windows_fonts / "malgun.ttf",
        windows_fonts / "gulim.ttc",
        windows_fonts / "arial.ttf",
    ]


def _text_width(text: str, font: ImageFont.ImageFont) -> int:
    bbox = font.getbbox(_safe_text(text, font))
    return bbox[2] - bbox[0]


def _line_height(font: ImageFont.ImageFont, font_size: int) -> int:
    bbox = font.getbbox("Ag")
    return max(1, bbox[3] - bbox[1] + 4, round(font_size * 1.35))


def _safe_text(text: str, font: ImageFont.ImageFont) -> str:
    try:
        font.getbbox(text)
        return text
    except UnicodeEncodeError:
        return text.encode("ascii", errors="replace").decode("ascii")


def _wrap_text(text: str, font: ImageFont.ImageFont, max_width: int) -> list[str]:
    safe_text = _safe_text(text.strip(), font)
    if not safe_text:
        return []

    lines: list[str] = []
    for paragraph in safe_text.splitlines():
        lines.extend(_wrap_paragraph(paragraph, font, max_width))
    return lines


def _wrap_paragraph(
    paragraph: str,
    font: ImageFont.ImageFont,
    max_width: int,
) -> list[str]:
    if not paragraph:
        return []

    if " " in paragraph:
        return _wrap_words(paragraph.split(), font, max_width)

    return _wrap_characters(paragraph, font, max_width)


def _wrap_words(
    words: list[str],
    font: ImageFont.ImageFont,
    max_width: int,
) -> list[str]:
    lines: list[str] = []
    current = ""
    for word in words:
        candidate = word if not current else f"{current} {word}"
        if _text_width(candidate, font) <= max_width:
            current = candidate
            continue

        if current:
            lines.append(current)
        if _text_width(word, font) <= max_width:
            current = word
        else:
            split_word = _wrap_characters(word, font, max_width)
            lines.extend(split_word[:-1])
            current = split_word[-1] if split_word else ""

    if current:
        lines.append(current)
    return lines


def _wrap_characters(
    text: str,
    font: ImageFont.ImageFont,
    max_width: int,
) -> list[str]:
    lines: list[str] = []
    current = ""
    for char in text:
        candidate = current + char
        if _text_width(candidate, font) <= max_width:
            current = candidate
            continue

        if current:
            lines.append(current)
        current = char

    if current:
        lines.append(current)
    return lines


def _truncate_lines(
    lines: list[str],
    font: ImageFont.ImageFont,
    max_width: int,
    max_lines: int,
) -> list[str]:
    if len(lines) <= max_lines:
        return lines

    visible = lines[:max_lines]
    if not visible:
        return []

    visible[-1] = _ellipsize(visible[-1], font, max_width)
    return visible


def _ellipsize(text: str, font: ImageFont.ImageFont, max_width: int) -> str:
    ellipsis = "..."
    if _text_width(text, font) <= max_width:
        return text

    while text and _text_width(text + ellipsis, font) > max_width:
        text = text[:-1]

    return text + ellipsis if text else ellipsis


def _sample_background_color(
    image: Image.Image,
    x: int,
    y: int,
    width: int,
    height: int,
) -> tuple[int, int, int]:
    margin = 2
    left = max(0, x - margin)
    top = max(0, y - margin)
    right = min(image.width, x + width + margin)
    bottom = min(image.height, y + height + margin)
    outside_samples: list[tuple[int, int, int]] = []
    inside_samples: list[tuple[int, int, int]] = []

    for sample_y in range(top, bottom):
        for sample_x in range(left, right):
            inside_bbox = x <= sample_x < x + width and y <= sample_y < y + height
            pixel = image.getpixel((sample_x, sample_y))
            sample = (int(pixel[0]), int(pixel[1]), int(pixel[2]))
            if inside_bbox:
                inside_samples.append(sample)
            else:
                outside_samples.append(sample)

    samples = outside_samples or inside_samples
    if not samples:
        return (255, 255, 245)

    return (
        _median_channel(pixel[0] for pixel in samples),
        _median_channel(pixel[1] for pixel in samples),
        _median_channel(pixel[2] for pixel in samples),
    )


def _median_channel(values: Iterable[int]) -> int:
    sorted_values = sorted(int(value) for value in values)
    return sorted_values[len(sorted_values) // 2]


def _fill_overlay_region(
    image: Image.Image,
    x: int,
    y: int,
    width: int,
    height: int,
    background: tuple[int, int, int],
) -> None:
    if width <= 0 or height <= 0:
        return

    _blend_outer_overlay_edge(image, x, y, width, height, background)
    for offset_y in range(height):
        for offset_x in range(width):
            image.putpixel((x + offset_x, y + offset_y), background)


def _blend_outer_overlay_edge(
    image: Image.Image,
    x: int,
    y: int,
    width: int,
    height: int,
    background: tuple[int, int, int],
) -> None:
    left = max(0, x - _EDGE_BLEND_RADIUS)
    top = max(0, y - _EDGE_BLEND_RADIUS)
    right = min(image.width, x + width + _EDGE_BLEND_RADIUS)
    bottom = min(image.height, y + height + _EDGE_BLEND_RADIUS)

    for sample_y in range(top, bottom):
        for sample_x in range(left, right):
            inside_bbox = x <= sample_x < x + width and y <= sample_y < y + height
            if inside_bbox:
                continue

            distance = _distance_to_rect(sample_x, sample_y, x, y, width, height)
            if distance > _EDGE_BLEND_RADIUS:
                continue

            original = image.getpixel((sample_x, sample_y))
            alpha = max(0.18, 0.48 * (1 - (distance - 1) / _EDGE_BLEND_RADIUS))
            blended = _blend_color(
                (int(original[0]), int(original[1]), int(original[2])),
                background,
                alpha,
            )
            image.putpixel((sample_x, sample_y), blended)


def _distance_to_rect(
    point_x: int,
    point_y: int,
    x: int,
    y: int,
    width: int,
    height: int,
) -> int:
    if x <= point_x < x + width:
        dx = 0
    else:
        dx = min(abs(point_x - x), abs(point_x - (x + width - 1)))

    if y <= point_y < y + height:
        dy = 0
    else:
        dy = min(abs(point_y - y), abs(point_y - (y + height - 1)))

    return max(dx, dy)


def _blend_color(
    original: tuple[int, int, int],
    fill: tuple[int, int, int],
    alpha: float,
) -> tuple[int, int, int]:
    return (
        round(original[0] * (1 - alpha) + fill[0] * alpha),
        round(original[1] * (1 - alpha) + fill[1] * alpha),
        round(original[2] * (1 - alpha) + fill[2] * alpha),
    )


def _text_color_for_block(
    background: tuple[int, int, int],
    source_text: str,
) -> tuple[int, int, int]:
    if _looks_like_terminal_text(source_text) and _relative_luminance(background) < 90:
        return (176, 244, 190)

    return _contrast_text_color(background)


def _looks_like_terminal_text(text: str) -> bool:
    normalized = text.strip().lower()
    terminal_markers = (
        "ps ",
        "> ",
        "$ ",
        "c:\\",
        "powershell",
        "cmd.exe",
        "python ",
        "pytest",
        "npm ",
        "pnpm ",
        "node ",
        "traceback",
    )
    return any(marker in normalized for marker in terminal_markers)


def _contrast_text_color(background: tuple[int, int, int]) -> tuple[int, int, int]:
    luminance = _relative_luminance(background)
    if luminance < 140:
        return (245, 247, 250)
    return (20, 24, 32)


def _relative_luminance(background: tuple[int, int, int]) -> float:
    red, green, blue = background
    return 0.299 * red + 0.587 * green + 0.114 * blue
