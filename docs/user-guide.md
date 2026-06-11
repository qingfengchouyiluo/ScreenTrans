# ScreenTrans User Guide

This file tracks end-user usage notes for ScreenTrans as the MVP features are implemented.

Current stage:

- The desktop client can start and show a basic window.
- The desktop client intercepts `F1`, `F2`, and `F3` on Windows when possible.
- `F1` opens screenshot selection, keeps the selected region in a confirm state, supports basic annotations, and copies the confirmed screenshot to the clipboard.
- `F2` pins the latest screenshot as a frameless always-on-top window.
- `F3` uploads the latest screenshot to the backend translation endpoint in a background task, shows `正在翻译...`, renders translated text over the screenshot, and pins the translated image.
- The client can choose and save the target language: Simplified Chinese, English, Japanese, or Korean.
- The client window uses Chinese labels and shows backend connection status, provider, real API status, active Base URL, active model, and the latest translation request ID.
- The client can save OpenAI-compatible API configuration to the local ignored backend config file.
- Triggered actions are shown in the client window status area and event log.
- The backend can start and respond to `/health`.
- If the backend is not running or the request fails, the client event log shows a clear translation failure message.

## Manual Hotkey Check

1. Start the client with `.\scripts\run-client.ps1`, or start both backend and client with `.\scripts\start-all.ps1`.
2. Keep the client running.
3. Press `F1`.
4. Confirm the window shows `已识别 F1：准备截图。`
5. Press `F2`.
6. Confirm the window shows `已识别 F2：准备贴图。`
7. Press `F3`.
8. Confirm the window shows `已识别 F3：准备翻译。`
9. With Chrome focused, press `F1`.
10. Confirm Chrome does not open its help page.
11. Quit the app from the tray menu to release the hotkeys.

## Manual Screenshot Check

1. Start the client with `.\scripts\run-client.ps1`.
2. Press `F1`.
3. Drag a rectangle on the fullscreen translucent overlay.
4. Release the mouse.
5. Confirm the selected area stays visible with a green border, size label, confirm button, save button, and annotation tools.
6. Click the confirm button, or press `Enter`.
7. Confirm the client event log shows a message like `截图完成：640 x 360 px。`
8. Confirm the event log shows `已复制截图到剪贴板。按 F2 贴图，或按 F3 翻译。`
9. Paste into another app, such as Paint, Word, or WeChat, and confirm the screenshot is on the clipboard.
10. Press `F1` again.
11. Press `Esc` while the selection overlay is visible.
12. Confirm the client event log shows `已取消截图选区。`
13. Quit the app from the tray menu to release the hotkeys.

## Manual Annotation And Save Check

1. Start the client with `.\scripts\run-client.ps1`.
2. Press `F1`, drag a rectangle, and release the mouse.
3. Pick rectangle, ellipse, arrow, or pen from the toolbar, then draw inside the selected area.
4. Change between green, red, yellow, and blue, and confirm new annotations use the selected color.
5. Click the undo button, or press `Ctrl+Z`, after drawing an annotation.
6. Confirm the latest annotation is undone and the selected area is still visible.
7. Right-click after drawing another annotation.
8. Confirm right-click also undoes one annotation at a time; when no annotations remain, right-click cancels the selection.
9. Click the save button.
10. Confirm a save dialog opens; if you cancel it, confirm the event log shows `已取消保存截图。`
11. Repeat the capture and click the confirm button instead of save.
12. Confirm no save dialog opens and the screenshot is only copied to the clipboard.

## Manual Pin Check

1. Start the client with `.\scripts\run-client.ps1`.
2. Press `F2` before taking a screenshot.
3. Confirm the client event log shows `还没有可贴图的截图，请先按 F1 截图。`
4. Press `F1`.
5. Drag a rectangle, release the mouse, then click the confirm button or press `Enter`.
6. Confirm the screenshot is copied to the clipboard and no pinned window appears yet.
7. Press `F2`.
8. Confirm a frameless pinned screenshot window appears on top of other windows.
9. Drag the pinned screenshot with the left mouse button.
10. Right-click the pinned screenshot, or focus it and press `Esc`, to close it.

## Manual Mock Translation API Check

1. Start the backend with `.\scripts\run-server.ps1`.
2. Open `http://127.0.0.1:8000/docs` in a browser.
3. Open `POST /v1/translate-image`.
4. Click `Try it out`.
5. Upload any PNG screenshot file.
6. Set `target_language` to `zh-CN`.
7. Click `Execute`.
8. Confirm the response contains `request_id`, `image_width`, `image_height`, and one mock block with `translated_text`.

## Manual Client Translation Check

1. Start both backend and client with `.\scripts\start-all.ps1`.
2. Press `F3` before taking a screenshot.
3. Confirm the client event log shows `还没有可翻译的截图，请先按 F1 截图。`
4. Press `F1`.
5. Drag a rectangle, release the mouse, then click the confirm button or press `Enter`.
6. Press `F3`.
7. Confirm the client event log immediately shows `正在翻译...`.
8. Confirm the client window stays usable while the request is running.
9. Confirm the client event log shows `翻译结果：...`, a `文本块 ... bbox=...` line, `已贴出翻译截图：...`, and `翻译请求完成。`
10. Confirm the client `请求 ID` field updates to the latest request ID, such as `mock_...` or `openai_compatible_...`.
11. Confirm a new pinned screenshot appears with translated text drawn over the original screenshot.

## Manual One-Click Startup Check

1. Make sure the project folder is open in PowerShell.
2. Run `.\scripts\start-all.ps1`.
3. If the backend is not running, confirm the script says it is preparing to start the backend.
4. If the backend is already running, run the script again and confirm it says the backend is already running.
5. Confirm the client opens and still shows `连接状态`, `服务类型`, `真实 API`, and `请求 ID`.
6. Confirm `.\scripts\run-client.ps1` and `.\scripts\run-server.ps1` still work if you want to start them separately.

## Manual Client Settings Check

1. Start the backend with `.\scripts\run-server.ps1`.
2. Start the client with `.\scripts\run-client.ps1`.
3. Confirm the client window shows `连接状态：已连接`.
4. Confirm the client window shows the current backend provider, such as `mock` or `openai_compatible`.
5. Change `目标语言` to `English (en)`.
6. Quit and restart the client.
7. Confirm `目标语言` is still `English (en)`.
8. Press `F1`, capture a region, then press `F3`.
9. Confirm the backend receives the selected target language and the client updates `请求 ID`.
10. Change `目标语言` back to `简体中文 (zh-CN)` if you want Chinese translation by default.

## Manual API Configuration Check

1. Start the client with `.\scripts\run-client.ps1`.
2. In `API 配置`, set `服务类型` to `OpenAI 兼容 (openai_compatible)`.
3. Fill `Base URL`, `API Key`, `视觉模型`, and optionally `文本翻译模型`.
4. Confirm the API Key field is hidden by default.
5. Check `显示 API Key`, confirm the field becomes visible, then uncheck it.
6. Click `保存 API 配置`.
7. Confirm the event log says the API configuration was saved and the backend is reloading the config.
8. Click `测试后端` and `测试 API` in the client.
9. Confirm `连接状态` shows `已连接`, `真实 API` shows `是`, and the active Base URL/model/text model match the saved configuration.
10. If automatic reload fails, restart with `.\scripts\start-all.ps1` and test again.

## Manual Client Translation Failure Check

1. Make sure the backend is not running.
2. Start the client with `.\scripts\run-client.ps1`.
3. Press `F1`.
4. Drag a rectangle and release the mouse.
5. Press `F3`.
6. Confirm the client event log first shows `正在翻译...`.
7. Confirm the client event log then shows `翻译请求失败：无法连接翻译后端...`.
8. Start the backend with `.\scripts\run-server.ps1`.
9. Press `F3` again.
10. Confirm translation can run again after the earlier failure.
