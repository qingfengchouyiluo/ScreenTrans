# User Guide

This file will become the end-user guide as the MVP features are implemented.

Current stage:

- The desktop client can start and show a basic window.
- The desktop client listens for `F1`, `F2`, and `F3`.
- `F1` opens manual screenshot selection.
- `F2` and `F3` still show placeholder actions only.
- Triggered actions are shown in the client window status area and event log.
- The backend can start and respond to `/health`.
- Pinning and translation are not available yet.

## Manual Hotkey Check

1. Start the client with `.\scripts\run-client.ps1`.
2. Keep the client running.
3. Press `F1`.
4. Confirm the window shows `F1 detected: capture action queued.`
5. Press `F2`.
6. Confirm the window shows `F2 detected: pin action queued.`
7. Press `F3`.
8. Confirm the window shows `F3 detected: translate action queued.`
9. Quit the app from the tray menu to release the hotkeys.

## Manual Screenshot Check

1. Start the client with `.\scripts\run-client.ps1`.
2. Press `F1`.
3. Drag a rectangle on the fullscreen translucent overlay.
4. Release the mouse.
5. Confirm the client event log shows a message like `Screenshot captured: 640 x 360 px.`
6. Press `F1` again.
7. Press `Esc` while the selection overlay is visible.
8. Confirm the client event log shows `Screenshot selection cancelled.`
9. Quit the app from the tray menu to release the hotkeys.
