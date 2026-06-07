# Product Decisions

- Use `ScreenTrans` as the user-facing English product name.
- Use the confirmed black crescent-and-dot mark as the only logo direction.
- Build a lightweight Windows screenshot pinning tool with translation.
- Use Python and PySide6 for the MVP desktop client.
- Use FastAPI for the backend translation gateway.
- Keep paid API keys on the backend only.
- Start with mock translation responses before connecting a real provider.
- Use a local OpenAI-compatible vision model API as the first real provider.
- Do not attempt full Snipaste feature parity in the MVP.
- Treat screenshot translation as image translation, not app data translation.
