# Windows Screenshot Translation MVP Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a Windows desktop tool similar to a lightweight Snipaste, with screenshot selection, pin-to-screen, and image-based screenshot translation.

**Architecture:** The MVP uses a Python desktop client for fast validation and a separate cloud backend for translation. The client captures screenshots, renders pinned images and translated overlays, while the backend owns all translation API keys and returns structured translated text blocks. Users never enter API keys; they only need internet access.

**Tech Stack:** Python 3.11+, PySide6, mss/Pillow, pynput or keyboard, FastAPI, Pydantic, httpx/requests, PyInstaller, pytest.

---

## 1. Product Definition

This product is a Windows screenshot translation and pinboard tool.

The closest reference is Snipaste:

- `F1`: enter screenshot mode.
- `F2`: pin the latest screenshot to the screen.
- `F3`: translate the screenshot content and overlay translated text on top of the captured image.

The product should not translate internal app data. It translates the visible image content captured from the screen.

The MVP target is not to fully clone Snipaste. The first version should prove three core workflows:

- Capture a region reliably.
- Pin the captured image as a floating always-on-top window.
- Translate text inside the image and render the translated result over the original screenshot.

## 2. Core User Workflows

### Workflow A: Manual Screenshot

1. User presses `F1`.
2. The screen becomes a transparent selection layer.
3. User drags a rectangle.
4. Client captures that selected region.
5. The screenshot is stored as the current active capture.

Acceptance standard:

- Region selection feels close to normal screenshot tools.
- The selected image is not blurry on common DPI settings.
- Multi-monitor support does not break basic use.

### Workflow B: Auto-Selected Screenshot Region

1. User presses `F1`.
2. The app tries to auto-select the current window or meaningful UI region under the mouse.
3. User can accept the suggested region or adjust it manually.
4. Client captures the final region.

MVP acceptance standard:

- First MVP may use current foreground window rectangle as the default selection.
- Later versions can add UI element detection or OCR-based text block detection.
- Auto-selection should help, but manual selection must always remain available.

### Workflow C: Pin Screenshot

1. User captures a screenshot.
2. User presses `F2`.
3. The latest screenshot becomes a floating pinned window.
4. User can drag, resize, close, and keep it above other windows.

Acceptance standard:

- Pinned window stays on top.
- Dragging is smooth.
- Closing the pinned image does not close the whole app.
- Multiple pinned screenshots can be supported later; MVP may start with one pinned window.

### Workflow D: Translate Latest Screenshot

1. User captures a screenshot.
2. User presses `F3`.
3. Client uploads the screenshot image to the backend.
4. Backend performs OCR plus translation, or uses a vision-capable model.
5. Backend returns text blocks with bounding boxes and translated text.
6. Client covers the original text areas and draws translated text in those areas.

Acceptance standard:

- User does not enter API keys.
- Translation result appears on top of the original screenshot.
- Original text is visually covered enough that translated text is readable.
- Translation layout can be imperfect at first, but it must be usable.

### Workflow E: Hotkey Box Select And Translate

1. User presses a dedicated hotkey, initially `F3` when no active screenshot exists or later `Ctrl+F3`.
2. App enters selection mode.
3. User selects a region.
4. App immediately sends the selected screenshot for translation.
5. Translated overlay appears as a pinned translated image.

Acceptance standard:

- One hotkey can complete capture plus translation.
- Manual selection remains available when auto-detection is wrong.

## 3. MVP Scope

### Included In MVP

- Windows desktop client.
- Global hotkeys: `F1`, `F2`, `F3`.
- Manual rectangular screenshot selection.
- Basic auto-default region, preferably foreground window or mouse window.
- Latest screenshot state.
- Pin latest screenshot as always-on-top draggable window.
- Backend API for image translation.
- Mock backend provider for development without paid API.
- Real backend provider interface for later API key integration.
- Client-side translated overlay rendering.
- Basic settings file for server URL and target language.
- Packaging path for a Windows executable.

### Excluded From MVP

- Full Snipaste feature parity.
- Advanced image annotation tools.
- Screenshot history library.
- User login and payment.
- Offline translation.
- Perfect typography reconstruction.
- Complex UI automation recognition.
- Enterprise deployment features.

### Product Principle

The MVP should be small, usable, and testable. Do not chase full Snipaste parity before validating whether screenshot translation is valuable.

## 4. Recommended Technical Direction

### Client

Use Python 3.11+ and PySide6 first.

Reasoning:

- Fastest path for Codex to build and iterate.
- Good enough for Windows desktop MVP.
- PySide6 supports transparent windows, always-on-top windows, frameless overlays, custom painting, and tray apps.
- Python packaging is acceptable for early validation.

Concern:

- Python may not feel as native as C# WPF/WinUI.
- Packaging size may be larger.
- Some low-level Windows behaviors require careful handling.

Decision:

- Start with Python for MVP.
- If the product proves valuable, rewrite the client in C# WPF/WinUI later.
- The backend API and product logic should be designed so a future C# client can reuse the same server.

### Backend

Use FastAPI.

Reasoning:

- Simple API server.
- Easy file upload handling.
- Easy environment variable configuration.
- Good fit for a translation gateway.

Backend owns the paid model or translation API key.

Users do not see or configure API keys.

### Translation Strategy

Selected MVP strategy: built-in unified cloud translation.

Meaning:

- The desktop client only uploads screenshots to your backend.
- Your backend calls the paid provider.
- The user only needs network access.
- You can switch providers later without forcing users to update API keys.

Possible provider routes:

- Vision LLM route: send the image to a vision-capable model and ask it to return text blocks, bounding boxes, and translations.
- OCR plus translation route: use OCR to extract text and coordinates, then use a translation API or LLM for translation.
- Hybrid route: cheap OCR plus translation for ordinary text-heavy screenshots, vision LLM only for complex screenshots.

Recommended production direction:

- MVP starts with a mock provider and one real provider.
- Commercial version uses hybrid routing to control cost.

## 5. Proposed Project Directory

```text
screenshot-translator/
  client/
    app/
      main.py
      config.py
      hotkeys.py
      state.py
      screenshot/
        selector.py
        capture.py
        window_detection.py
      pinboard/
        pin_window.py
        pin_manager.py
      translation/
        client.py
        overlay_model.py
        renderer.py
      settings/
        store.py
        defaults.py
      ui/
        tray.py
        settings_dialog.py
      assets/
    tests/
    requirements.txt
    pyproject.toml
  server/
    app/
      main.py
      config.py
      api/
        translate.py
      schemas/
        translate.py
      services/
        image_validation.py
        translation_service.py
      providers/
        base.py
        mock_provider.py
        llm_provider.py
        ocr_translate_provider.py
    tests/
    requirements.txt
    .env.example
  docs/
    api-contract.md
    user-guide.md
    product-decisions.md
  scripts/
    run-client.ps1
    run-server.ps1
    build-client.ps1
```

This structure keeps the client and server independent. That matters because the client may later be rewritten in C# while the backend remains unchanged.

## 6. Client Module Responsibilities

### `client/app/main.py`

Starts the desktop app, initializes settings, registers hotkeys, starts tray UI, and owns app lifecycle.

### `client/app/config.py`

Defines local defaults:

- Backend URL.
- Target language.
- Hotkey mapping.
- Screenshot image limits.
- App version.

### `client/app/hotkeys.py`

Registers global hotkeys:

- `F1`: screenshot selection.
- `F2`: pin latest capture.
- `F3`: translate latest capture or start capture-and-translate flow.

### `client/app/state.py`

Stores runtime state:

- Latest screenshot image.
- Latest selected region.
- Latest translation result.
- Current target language.

### `client/app/screenshot/selector.py`

Displays fullscreen transparent selection overlay and returns selected rectangle.

### `client/app/screenshot/capture.py`

Captures screen image by rectangle.

### `client/app/screenshot/window_detection.py`

Finds default region for `F1`, starting with foreground window or mouse window.

### `client/app/pinboard/pin_window.py`

Displays one pinned screenshot window.

### `client/app/pinboard/pin_manager.py`

Creates, tracks, and closes pinned windows.

### `client/app/translation/client.py`

Uploads screenshot images to backend and parses translation response.

### `client/app/translation/overlay_model.py`

Defines client-side translation block data:

- Bounding box.
- Source text.
- Translated text.
- Confidence.

### `client/app/translation/renderer.py`

Renders translated text over the screenshot:

- Cover original text area.
- Draw translated text.
- Fit font size to bounding box.
- Preserve screenshot dimensions.

### `client/app/settings/store.py`

Reads and writes local user settings.

### `client/app/ui/tray.py`

Provides tray menu:

- Open settings.
- Change target language.
- Quit app.

### `client/app/ui/settings_dialog.py`

Provides a basic settings window:

- Backend URL.
- Target language.
- Hotkey display.
- Version info.

## 7. Backend Module Responsibilities

### `server/app/main.py`

Creates FastAPI app and mounts routes.

### `server/app/config.py`

Reads environment variables:

- API provider type.
- Provider API key.
- Max image size.
- Request timeout.
- Rate limit settings.

### `server/app/api/translate.py`

Defines HTTP API endpoints for translation.

### `server/app/schemas/translate.py`

Defines request and response models.

### `server/app/services/image_validation.py`

Validates uploaded screenshot:

- File type.
- File size.
- Image dimensions.
- Corrupt image handling.

### `server/app/services/translation_service.py`

Coordinates the provider call and normalizes provider output into the app's standard response format.

### `server/app/providers/base.py`

Defines provider interface.

### `server/app/providers/mock_provider.py`

Returns deterministic fake translation blocks for development.

### `server/app/providers/llm_provider.py`

Calls a vision-capable model provider.

### `server/app/providers/ocr_translate_provider.py`

Optional later provider using OCR plus translation.

## 8. Backend API Contract

### Endpoint

```text
POST /v1/translate-image
```

### Request

Use `multipart/form-data`.

Fields:

- `image`: screenshot image file, PNG preferred.
- `target_language`: target language code, such as `zh-CN`, `en`, `ja`, `ko`.
- `source_language`: optional source language, default `auto`.
- `render_mode`: initially `overlay`.
- `client_version`: desktop client version string.

### Response

```json
{
  "request_id": "req_20260607_000001",
  "source_language": "auto",
  "target_language": "zh-CN",
  "image_width": 1200,
  "image_height": 800,
  "blocks": [
    {
      "id": "block-1",
      "bbox": [100, 80, 300, 60],
      "source_text": "Original text",
      "translated_text": "翻译后的文字",
      "confidence": 0.95
    }
  ]
}
```

### Bounding Box Format

`bbox` uses:

```text
[x, y, width, height]
```

Coordinates are relative to the uploaded screenshot image.

### Error Codes

- `400`: invalid request or unsupported image.
- `413`: image too large.
- `429`: rate limited.
- `500`: backend or provider error.
- `504`: translation timeout.

### Important API Decision

The backend should return structured blocks first, not a fully rendered translated image.

Reasoning:

- Client can control overlay rendering.
- Client can later support bilingual view, editable translations, copy text, and style changes.
- Server cost and response size stay lower.

## 9. Development Order

### Phase 0: Product And Repository Setup

Goal:

Create a clean monorepo structure and lock the MVP decision document.

Tasks:

- [ ] Create project folders for `client`, `server`, `docs`, and `scripts`.
- [ ] Add dependency files for client and server.
- [ ] Add a root README describing how to run the MVP.
- [ ] Add this context document to the repo.

Acceptance standard:

- A new Codex session can understand the project by reading docs.
- Client and server can be developed independently.

### Phase 1: Desktop App Skeleton

Goal:

Start a Windows desktop app with no screenshot behavior yet.

Tasks:

- [ ] Create PySide6 app entrypoint.
- [ ] Add app lifecycle.
- [ ] Add tray icon placeholder or minimal tray menu.
- [ ] Add settings loading defaults.

Acceptance standard:

- App starts without crashing.
- App can be closed from tray or window.
- Local configuration can be read.

### Phase 2: Global Hotkeys

Goal:

Register `F1`, `F2`, and `F3`.

Tasks:

- [ ] Add hotkey registration module.
- [ ] Route hotkey events into app state/actions.
- [ ] Add visible debug behavior for each hotkey during development.

Acceptance standard:

- Pressing `F1`, `F2`, `F3` triggers distinct app actions.
- Hotkeys do not freeze the UI.
- App can release hotkeys on exit.

### Phase 3: Manual Screenshot Selection

Goal:

Implement `F1` manual rectangular screenshot capture.

Tasks:

- [ ] Add transparent fullscreen selection overlay.
- [ ] Add mouse drag selection rectangle.
- [ ] Capture selected screen region.
- [ ] Store latest screenshot in runtime state.

Acceptance standard:

- User can press `F1`, drag, release, and capture a region.
- Cancel behavior works, such as right click or Escape.
- Captured image dimensions match the selected rectangle.

### Phase 4: Auto Default Selection

Goal:

Make `F1` smarter by suggesting a default selection.

Tasks:

- [ ] Detect foreground window rectangle.
- [ ] Use that rectangle as initial selection.
- [ ] Allow user to adjust the selection manually.

Acceptance standard:

- When a normal window is active, `F1` highlights that window by default.
- Manual drag still overrides the suggested region.
- If detection fails, screenshot mode still opens normally.

### Phase 5: Pinboard Window

Goal:

Implement `F2` pin latest screenshot.

Tasks:

- [ ] Create frameless always-on-top image window.
- [ ] Add drag support.
- [ ] Add close support.
- [ ] Add resize support if feasible in MVP.

Acceptance standard:

- Pressing `F2` pins the latest screenshot.
- Pinned screenshot stays above normal windows.
- User can move and close the pinned window.

### Phase 6: Mock Translation Backend

Goal:

Create backend API that returns fake translated blocks.

Tasks:

- [ ] Create FastAPI server skeleton.
- [ ] Add `/v1/translate-image`.
- [ ] Validate uploaded image.
- [ ] Return deterministic mock blocks.

Acceptance standard:

- Client or API tool can upload an image.
- Server returns image dimensions and translation blocks.
- No paid API is required for development.

### Phase 7: Client Translation Request

Goal:

Connect `F3` to backend translation.

Tasks:

- [ ] Convert latest screenshot to uploadable PNG.
- [ ] Send request to backend.
- [ ] Parse structured translation response.
- [ ] Store latest translation result.

Acceptance standard:

- Pressing `F3` after screenshot sends image to backend.
- Client handles success and common failure states.
- Translation response is available to renderer.

### Phase 8: Overlay Rendering

Goal:

Render translated text over screenshot.

Tasks:

- [ ] Cover original text bounding boxes.
- [ ] Draw translated text in the same regions.
- [ ] Fit font size to box.
- [ ] Create translated pinned image or update existing pinned image.

Acceptance standard:

- Mock translation visually appears over the screenshot.
- Text does not overflow badly for common short translations.
- Original text is covered enough for translated text to be readable.

### Phase 9: Real Translation Provider

Goal:

Add first real backend provider.

Tasks:

- [ ] Add provider interface.
- [ ] Add environment variable configuration.
- [ ] Add one real provider implementation.
- [ ] Normalize provider output into the standard response format.

Acceptance standard:

- API key exists only on backend.
- Client does not contain any paid provider key.
- Provider can be switched back to mock mode for development.

### Phase 10: Settings And Packaging

Goal:

Make the MVP usable by non-developers.

Tasks:

- [ ] Add settings UI for backend URL and target language.
- [ ] Add scripts to run client and server locally.
- [ ] Add PyInstaller packaging script.
- [ ] Add user guide.

Acceptance standard:

- User can run a packaged Windows executable.
- App can point to the backend server.
- Basic usage is documented.

## 10. Testing Strategy

### Client Tests

Focus areas:

- Settings read/write.
- Translation response parsing.
- Overlay block scaling.
- Screenshot state management.

Manual tests are required for:

- Global hotkeys.
- Fullscreen screenshot overlay.
- Multi-monitor behavior.
- DPI scaling.
- Pinned window behavior.

### Server Tests

Focus areas:

- Image upload validation.
- API response schema.
- Mock provider output.
- Error handling.
- Provider selection from environment variables.

### End-To-End MVP Test

Minimum complete flow:

1. Start backend in mock mode.
2. Start desktop client.
3. Press `F1` and capture a region.
4. Press `F2` and pin it.
5. Press `F3` and translate it.
6. Confirm translated text appears over the screenshot.

## 11. Key Risks And Mitigations

### Risk: Recreating Snipaste Fully Is Hard

Snipaste has years of polish. Full parity is not a good MVP target.

Mitigation:

- Build only screenshot, pin, translate.
- Avoid annotation, history, advanced editing, and plugin systems in MVP.

### Risk: Overlay Translation May Look Imperfect

Translated text length often differs from source text length.

Mitigation:

- Start with readable overlay, not perfect layout.
- Use font auto-fit and background cover rectangles.
- Later add editable text blocks and manual adjustment.

### Risk: OCR And Bounding Boxes Are Provider-Dependent

Some providers return weak coordinates or no coordinates.

Mitigation:

- Keep backend response format stable.
- Normalize provider output on server.
- Choose providers that can return layout data, or combine OCR with translation.

### Risk: API Cost Can Grow Quickly

Vision models can be expensive.

Mitigation:

- Add image size limits.
- Add request limits.
- Use mock provider in development.
- Later use OCR plus cheaper translation for ordinary screenshots.

### Risk: User Privacy

Screenshots can contain sensitive information.

Mitigation:

- Make upload behavior clear in user guide.
- Use HTTPS in production.
- Avoid storing screenshots unless explicitly needed.
- Add retention controls before commercial launch.

### Risk: Python Desktop Packaging

Python desktop apps can have packaging quirks on Windows.

Mitigation:

- Package early, not at the end.
- Test on a clean Windows machine or Windows sandbox.
- Keep dependencies limited.

## 12. Commercial Upgrade Roadmap

### Stage 1: Internal MVP

Audience:

- You and a few testers.

Features:

- Screenshot.
- Pin.
- Translation with mock or limited real API.
- Basic settings.

Goal:

- Confirm the core workflow is useful.

### Stage 2: Public Free Version

Audience:

- Early public users.

Features:

- Daily free translation quota.
- Basic language selection.
- Anonymous device-level limits.
- Error reporting.

Goal:

- Test demand and provider cost.

### Stage 3: Account And Paid Quotas

Features:

- Login.
- User quota.
- Paid tiers.
- Usage dashboard.
- Device binding.

Goal:

- Turn API cost into controllable paid usage.

### Stage 4: Power Features

Features:

- Translation history.
- Copy original text.
- Copy translated text.
- Edit translated overlay.
- Bilingual display.
- Favorite pinned screenshots.
- Batch screenshot translation.

Goal:

- Increase retention and justify paid plans.

### Stage 5: Enterprise Version

Features:

- Team admin.
- Central billing.
- Private deployment.
- Proxy support.
- Data retention controls.
- Custom glossary.

Goal:

- Serve companies with privacy and control requirements.

## 13. Recommended Codex Workflow

Use one main Codex thread for continuity.

Do not open ten windows and paste ten tasks at once. That creates duplicated work and inconsistent decisions.

Recommended flow:

1. Ask Codex to implement one phase at a time.
2. After each phase, ask Codex to run tests or manual verification where possible.
3. Ask Codex to update docs when behavior changes.
4. Keep API keys out of the client.
5. When you provide a real API key, put it in backend `.env`, not in desktop code.

Recommended first implementation prompt:

```text
开始第一阶段开发。请先检查当前项目目录，然后创建 Windows 截图翻译贴图工具的 Python + PySide6 客户端和 FastAPI 后端项目骨架。先不要实现截图和翻译，只创建目录、依赖文件、入口文件、配置文件、运行脚本和 README，并确保客户端和后端都能启动。
```

Recommended second prompt:

```text
继续第二阶段。请实现客户端全局热键 F1、F2、F3 的注册和分发，先用日志或界面提示验证每个热键都能触发，不要实现真正截图。
```

Recommended third prompt:

```text
继续第三阶段。请实现 F1 手动框选截图，支持 Esc 取消，并把截图保存到运行时状态。完成后运行可行的自动测试，并说明需要我手动验证的步骤。
```

## 14. Current Decisions To Preserve

- Product direction: lightweight Snipaste plus screenshot translation.
- Initial platform: Windows desktop.
- MVP client: Python plus PySide6.
- Backend: FastAPI.
- Translation model: unified cloud backend owned by product owner.
- User API key: never required.
- Screenshot translation input: image content only.
- Translation output: overlay translated text on top of original screenshot.
- `F1`: screenshot selection, with auto default region later.
- `F2`: pin screenshot.
- `F3`: translate screenshot.
- First translation backend mode: mock provider.
- First real provider: selected later after API purchase.
- Long-term client rewrite: possible C# WPF/WinUI after validation, not required now.

## 15. Definition Of MVP Done

The MVP is done when:

- User can run the Windows desktop app.
- User can press `F1` to select and capture a screen region.
- User can press `F2` to pin the captured region.
- User can press `F3` to translate the captured image through backend.
- Translation appears over the original screenshot image.
- Backend API key is not exposed in the client.
- Basic README explains how to run client and server.
- A packaged Windows executable can be produced for testing.

