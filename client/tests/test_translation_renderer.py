from __future__ import annotations

from io import BytesIO

from PIL import Image

from client.app.screenshot.capture import CapturedScreenshot, ScreenRegion
from client.app.translation.client import TranslationBlock, TranslationResult
from client.app.translation.renderer import TranslationOverlayRenderer
from client.app.translation import renderer as renderer_module


def make_screenshot(
    width: int = 100,
    height: int = 60,
    color: tuple[int, int, int] = (220, 40, 40),
) -> CapturedScreenshot:
    image = Image.new("RGB", (width, height), color=color)
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    return CapturedScreenshot(
        region=ScreenRegion(x=5, y=10, width=width, height=height),
        width=width,
        height=height,
        png_bytes=buffer.getvalue(),
    )


def make_result() -> TranslationResult:
    return TranslationResult(
        request_id="mock_123",
        source_language="auto",
        target_language="zh-CN",
        image_width=100,
        image_height=60,
        blocks=[
            TranslationBlock(
                id="block-1",
                bbox=[10, 12, 50, 24],
                source_text="source",
                translated_text="Translated",
                confidence=0.99,
            )
        ],
    )


def test_renderer_covers_bbox_and_keeps_screenshot_geometry():
    screenshot = make_screenshot()
    rendered = TranslationOverlayRenderer().render(screenshot, make_result())

    assert rendered.region == screenshot.region
    assert rendered.width == screenshot.width
    assert rendered.height == screenshot.height
    assert rendered.png_bytes != screenshot.png_bytes

    output = Image.open(BytesIO(rendered.png_bytes)).convert("RGB")
    assert output.getpixel((58, 34)) == (220, 40, 40)
    assert output.getpixel((2, 2)) == (220, 40, 40)


def test_renderer_clips_bbox_to_image_bounds():
    screenshot = make_screenshot(40, 30)
    result = TranslationResult(
        request_id="mock_123",
        source_language="auto",
        target_language="zh-CN",
        image_width=40,
        image_height=30,
        blocks=[
            TranslationBlock(
                id="block-1",
                bbox=[30, 20, 50, 50],
                source_text="source",
                translated_text="",
                confidence=0.99,
            )
        ],
    )

    rendered = TranslationOverlayRenderer().render(screenshot, result)

    output = Image.open(BytesIO(rendered.png_bytes)).convert("RGB")
    assert output.size == (40, 30)
    assert output.getpixel((39, 29)) == (220, 40, 40)


def test_renderer_wraps_long_text_without_drawing_outside_bbox():
    screenshot = make_screenshot(180, 80, color=(240, 240, 240))
    result = TranslationResult(
        request_id="mock_123",
        source_language="auto",
        target_language="en",
        image_width=180,
        image_height=80,
        blocks=[
            TranslationBlock(
                id="block-1",
                bbox=[8, 8, 58, 42],
                source_text="source",
                translated_text="This is a long translated sentence that must wrap cleanly.",
                confidence=0.99,
            )
        ],
    )

    rendered = TranslationOverlayRenderer().render(screenshot, result)

    output = Image.open(BytesIO(rendered.png_bytes)).convert("RGB")
    original = Image.open(BytesIO(screenshot.png_bytes)).convert("RGB")
    changed_outside_bbox = [
        (x, y)
        for x in range(66, 175)
        for y in range(8, 50)
        if output.getpixel((x, y)) != original.getpixel((x, y))
    ]
    changed_inside_bbox = [
        (x, y)
        for x in range(8, 66)
        for y in range(8, 50)
        if output.getpixel((x, y)) != original.getpixel((x, y))
    ]

    assert changed_outside_bbox == []
    assert changed_inside_bbox


def test_renderer_uses_average_bbox_background_color():
    screenshot = make_screenshot(80, 50, color=(12, 34, 56))
    result = TranslationResult(
        request_id="mock_123",
        source_language="auto",
        target_language="zh-CN",
        image_width=80,
        image_height=50,
        blocks=[
            TranslationBlock(
                id="block-1",
                bbox=[10, 10, 40, 20],
                source_text="source",
                translated_text="",
                confidence=0.99,
            )
        ],
    )

    rendered = TranslationOverlayRenderer().render(screenshot, result)

    output = Image.open(BytesIO(rendered.png_bytes)).convert("RGB")
    assert output.getpixel((20, 20)) == (12, 34, 56)


def test_renderer_handles_chinese_english_japanese_and_korean_text():
    screenshot = make_screenshot(240, 120, color=(235, 235, 230))
    result = TranslationResult(
        request_id="mock_123",
        source_language="auto",
        target_language="ko",
        image_width=240,
        image_height=120,
        blocks=[
            TranslationBlock(
                id="block-1",
                bbox=[8, 8, 224, 80],
                source_text="source",
                translated_text="简体中文 English 日本語 한국어",
                confidence=0.99,
            )
        ],
    )

    rendered = TranslationOverlayRenderer().render(screenshot, result)

    output = Image.open(BytesIO(rendered.png_bytes)).convert("RGB")
    original = Image.open(BytesIO(screenshot.png_bytes)).convert("RGB")
    changed_pixels = [
        (x, y)
        for x in range(8, 232)
        for y in range(8, 88)
        if output.getpixel((x, y)) != original.getpixel((x, y))
    ]

    assert changed_pixels


def test_render_plan_keeps_body_font_sizes_consistent():
    screenshot = make_screenshot(500, 180, color=(245, 245, 245))
    image = Image.open(BytesIO(screenshot.png_bytes)).convert("RGB")
    result = TranslationResult(
        request_id="mock_123",
        source_language="auto",
        target_language="zh-CN",
        image_width=500,
        image_height=180,
        blocks=[
            TranslationBlock(
                id="block-1",
                bbox=[20, 20, 420, 80],
                source_text="source",
                translated_text=(
                    "这是一个社区驱动的项目，汇集了多个可访问的提供商和接口，"
                    "让现代 LLM 和媒体生成模型的使用更简单、更灵活。"
                ),
                confidence=0.99,
            ),
            TranslationBlock(
                id="block-2",
                bbox=[20, 118, 420, 42],
                source_text="source",
                translated_text="目录",
                confidence=0.99,
            ),
        ],
    )

    plan = renderer_module._build_render_plan(image, result)
    font_sizes = [item.layout.font_size for item in plan]

    assert max(font_sizes) - min(font_sizes) <= 4
    assert max(font_sizes) <= 22
    assert min(font_sizes) >= 12


def test_render_plan_expands_short_body_blocks_before_shrinking_font():
    screenshot = make_screenshot(560, 220, color=(248, 248, 248))
    image = Image.open(BytesIO(screenshot.png_bytes)).convert("RGB")
    result = TranslationResult(
        request_id="mock_123",
        source_language="auto",
        target_language="zh-CN",
        image_width=560,
        image_height=220,
        blocks=[
            TranslationBlock(
                id="block-1",
                bbox=[24, 24, 500, 78],
                source_text="source",
                translated_text=(
                    "GPT4Free 是一个社区驱动的项目，它聚合了多个可访问的"
                    "提供商和接口，让现代 LLM 和媒体生成模型的使用更简单。"
                ),
                confidence=0.99,
            ),
            TranslationBlock(
                id="block-2",
                bbox=[24, 128, 500, 20],
                source_text="source",
                translated_text=(
                    "本 README 是一份整合、改进且完整的指南，用于安装、"
                    "运行 GPT4Free 并为其做出贡献。"
                ),
                confidence=0.99,
            ),
        ],
    )

    plan = renderer_module._build_render_plan(image, result)

    assert plan[1].layout.font_size >= plan[0].layout.font_size - 1
    assert plan[1].height > 20


def test_render_plan_keeps_terminal_line_font_near_source_height():
    screenshot = make_screenshot(420, 120, color=(12, 12, 12))
    image = Image.open(BytesIO(screenshot.png_bytes)).convert("RGB")
    result = TranslationResult(
        request_id="mock_123",
        source_language="auto",
        target_language="zh-CN",
        image_width=420,
        image_height=120,
        blocks=[
            TranslationBlock(
                id="block-1",
                bbox=[20, 20, 360, 18],
                source_text="PS C:\\Users\\demo>",
                translated_text="命令提示符路径",
                confidence=0.99,
            ),
            TranslationBlock(
                id="block-2",
                bbox=[20, 46, 360, 18],
                source_text="Restart mode stopped 2 processes.",
                translated_text="重启模式已停止 2 个进程。",
                confidence=0.99,
            ),
        ],
    )

    plan = renderer_module._build_render_plan(image, result)
    font_sizes = [item.layout.font_size for item in plan]

    assert min(font_sizes) >= 13
    assert max(font_sizes) <= 16


def test_render_plan_merges_tightly_adjacent_paragraph_lines():
    screenshot = make_screenshot(520, 160, color=(248, 248, 248))
    image = Image.open(BytesIO(screenshot.png_bytes)).convert("RGB")
    result = TranslationResult(
        request_id="mock_123",
        source_language="auto",
        target_language="zh-CN",
        image_width=520,
        image_height=160,
        blocks=[
            TranslationBlock(
                id="block-1",
                bbox=[24, 24, 420, 18],
                source_text="This is the first source line.",
                translated_text="这是第一行译文",
                confidence=0.99,
            ),
            TranslationBlock(
                id="block-2",
                bbox=[24, 43, 420, 18],
                source_text="This is the second source line.",
                translated_text="这是第二行译文",
                confidence=0.99,
            ),
        ],
    )

    plan = renderer_module._build_render_plan(image, result)

    assert len(plan) == 1
    assert len(plan[0].layout.lines) >= 2


def test_text_layout_uses_readable_body_line_height():
    font_size = 16
    font = renderer_module._load_font(font_size)

    assert renderer_module._line_height(font, font_size) >= 21


def test_renderer_softens_overlay_edges():
    image = Image.new("RGB", (80, 50), color=(245, 245, 245))
    for y in range(10, 30):
        for x in range(10, 50):
            image.putpixel((x, y), (180, 40, 40))
    for y in range(10, 30):
        image.putpixel((9, y), (180, 40, 40))
        image.putpixel((7, y), (180, 40, 40))
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    screenshot = CapturedScreenshot(
        region=ScreenRegion(x=0, y=0, width=80, height=50),
        width=80,
        height=50,
        png_bytes=buffer.getvalue(),
    )
    result = TranslationResult(
        request_id="mock_123",
        source_language="auto",
        target_language="zh-CN",
        image_width=80,
        image_height=50,
        blocks=[
            TranslationBlock(
                id="block-1",
                bbox=[10, 10, 40, 20],
                source_text="source",
                translated_text="",
                confidence=0.99,
            )
        ],
    )

    rendered = TranslationOverlayRenderer().render(screenshot, result)

    output = Image.open(BytesIO(rendered.png_bytes)).convert("RGB")
    cleaned_residue_pixel = output.getpixel((7, 20))
    inner_edge_pixel = output.getpixel((8, 20))
    center_pixel = output.getpixel((25, 20))
    assert cleaned_residue_pixel == center_pixel
    assert inner_edge_pixel == center_pixel
    assert center_pixel[0] > 240
    assert center_pixel[1] > 240
    assert center_pixel[2] > 240


def test_renderer_pads_overlay_to_clean_near_bbox_antialiasing():
    image = Image.new("RGB", (80, 50), color=(248, 248, 248))
    for y in range(10, 30):
        image.putpixel((9, y), (32, 32, 32))
        image.putpixel((50, y), (32, 32, 32))
    for x in range(10, 50):
        image.putpixel((x, 9), (32, 32, 32))
        image.putpixel((x, 30), (32, 32, 32))
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    screenshot = CapturedScreenshot(
        region=ScreenRegion(x=0, y=0, width=80, height=50),
        width=80,
        height=50,
        png_bytes=buffer.getvalue(),
    )
    result = TranslationResult(
        request_id="mock_123",
        source_language="auto",
        target_language="zh-CN",
        image_width=80,
        image_height=50,
        blocks=[
            TranslationBlock(
                id="block-1",
                bbox=[10, 10, 40, 20],
                source_text="source",
                translated_text="",
                confidence=0.99,
            )
        ],
    )

    rendered = TranslationOverlayRenderer().render(screenshot, result)

    output = Image.open(BytesIO(rendered.png_bytes)).convert("RGB")
    near_bbox_residue = [
        output.getpixel((9, 20))[0],
        output.getpixel((50, 20))[0],
        output.getpixel((20, 9))[0],
        output.getpixel((20, 30))[0],
    ]
    assert all(value > 180 for value in near_bbox_residue)


def test_renderer_fully_cleans_original_text_inside_bbox():
    image = Image.new("RGB", (180, 60), color=(248, 248, 248))
    for y in range(10, 14):
        for x in range(12, 165):
            image.putpixel((x, y), (32, 32, 32))
    for y in range(10, 28):
        for x in range(10, 14):
            image.putpixel((x, y), (32, 32, 32))
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    screenshot = CapturedScreenshot(
        region=ScreenRegion(x=0, y=0, width=180, height=60),
        width=180,
        height=60,
        png_bytes=buffer.getvalue(),
    )
    result = TranslationResult(
        request_id="mock_123",
        source_language="auto",
        target_language="zh-CN",
        image_width=180,
        image_height=60,
        blocks=[
            TranslationBlock(
                id="block-1",
                bbox=[10, 10, 160, 18],
                source_text="source",
                translated_text="",
                confidence=0.99,
            )
        ],
    )

    rendered = TranslationOverlayRenderer().render(screenshot, result)

    output = Image.open(BytesIO(rendered.png_bytes)).convert("RGB")
    dark_residue = [
        (x, y)
        for x in range(10, 170)
        for y in range(10, 28)
        if output.getpixel((x, y))[0] < 180
    ]
    assert dark_residue == []


def test_renderer_background_sampling_ignores_sparse_text_pixels():
    image = Image.new("RGB", (120, 50), color=(248, 248, 248))
    for x in range(8, 112, 8):
        image.putpixel((x, 20), (20, 20, 20))
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    screenshot = CapturedScreenshot(
        region=ScreenRegion(x=0, y=0, width=120, height=50),
        width=120,
        height=50,
        png_bytes=buffer.getvalue(),
    )
    result = TranslationResult(
        request_id="mock_123",
        source_language="auto",
        target_language="zh-CN",
        image_width=120,
        image_height=50,
        blocks=[
            TranslationBlock(
                id="block-1",
                bbox=[10, 10, 90, 24],
                source_text="source",
                translated_text="",
                confidence=0.99,
            )
        ],
    )

    rendered = TranslationOverlayRenderer().render(screenshot, result)

    output = Image.open(BytesIO(rendered.png_bytes)).convert("RGB")
    center_pixel = output.getpixel((50, 20))
    assert center_pixel == (248, 248, 248)


def test_render_plan_uses_larger_font_for_short_web_heading():
    screenshot = make_screenshot(640, 220, color=(248, 248, 248))
    image = Image.open(BytesIO(screenshot.png_bytes)).convert("RGB")
    result = TranslationResult(
        request_id="mock_123",
        source_language="auto",
        target_language="zh-CN",
        image_width=640,
        image_height=220,
        blocks=[
            TranslationBlock(
                id="heading",
                bbox=[32, 24, 460, 44],
                source_text="Translation Quality",
                translated_text="翻译质量",
                confidence=0.99,
            ),
            TranslationBlock(
                id="body",
                bbox=[32, 88, 520, 22],
                source_text="This section explains how the renderer balances readability.",
                translated_text="本节说明渲染器如何平衡可读性。",
                confidence=0.99,
            ),
        ],
    )

    plan = renderer_module._build_render_plan(image, result)

    assert len(plan) == 2
    assert plan[0].layout.font_size >= 24
    assert plan[0].layout.font_size >= plan[1].layout.font_size + 4


def test_render_plan_uses_terminal_tinted_text_on_dark_console():
    screenshot = make_screenshot(520, 140, color=(12, 12, 12))
    image = Image.open(BytesIO(screenshot.png_bytes)).convert("RGB")
    result = TranslationResult(
        request_id="mock_123",
        source_language="auto",
        target_language="zh-CN",
        image_width=520,
        image_height=140,
        blocks=[
            TranslationBlock(
                id="terminal",
                bbox=[24, 24, 420, 22],
                source_text="PS C:\\Users\\demo> python -m pytest",
                translated_text="运行测试命令",
                confidence=0.99,
            )
        ],
    )

    plan = renderer_module._build_render_plan(image, result)
    red, green, blue = plan[0].text_color

    assert green >= 225
    assert green > red
    assert green > blue


def test_render_plan_expands_long_web_paragraph_without_ellipsis():
    screenshot = make_screenshot(640, 360, color=(248, 248, 248))
    image = Image.open(BytesIO(screenshot.png_bytes)).convert("RGB")
    result = TranslationResult(
        request_id="mock_123",
        source_language="auto",
        target_language="zh-CN",
        image_width=640,
        image_height=360,
        blocks=[
            TranslationBlock(
                id="paragraph",
                bbox=[32, 40, 480, 22],
                source_text="A compact paragraph with several clauses.",
                translated_text=(
                    "这是一个较长的网页正文段落，用来验证翻译覆盖层在下方仍有安全空间时，"
                    "应该优先向下扩展排版区域，而不是过早缩小字号或用省略号截断内容。"
                ),
                confidence=0.99,
            )
        ],
    )

    plan = renderer_module._build_render_plan(image, result)

    assert plan[0].height > 80
    assert not any(line.endswith("...") for line in plan[0].layout.lines)
    assert plan[0].layout.font_size >= 14
