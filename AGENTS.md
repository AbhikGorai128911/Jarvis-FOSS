# AGENTS.md

## Target Environment
- Termux on Android `aarch64` (Redmi 15C 5G)
- No root access
- Shizuku / `rish` is available

## Working Rules
- Make small, incremental changes.
- Provide a test command for every feature.
- Do not run the test suite. Write the tests; the user runs them.
- Only the user commits and pushes; the agent never commits or pushes.
- Never commit secrets, API keys, tokens, or `.env` files.
- Ask before adding any new dependencies.
- Do not reuse old code from legacy history (`archive/legacy` / `legacy-v0`).

## Architecture & Structure Rules
- `src/jarvis_foss/core/`: command parsing, routing, and shared models (`BatteryInfo`, `ParsedCommand`, `CommandResult`). Pure Python stdlib only — no Termux or UI (`textual`) imports.
- `src/jarvis_foss/platforms/`: platform interface (`base.py`) and implementations (`termux.py`; Linux later). Missing or hanging `Termux:API` calls must raise clear errors without crashing or hanging the app.
- `src/jarvis_foss/tui/`: Textual screens, widgets, and theme. Keep the UI responsive by running commands asynchronously.
- Shared types live in `src/jarvis_foss/core/models.py` only, with no circular imports.
- Runtime must stay fully offline: no cloud LLM or internet calls. In v0.8 the only allowed local model is the opt-in FunctionGemma 270M GGUF served by offline `llama-server` on `127.0.0.1`, used only as a fallback after the deterministic parser fails. Never download the model, never commit it (path: `~/.local/share/jarvis/models/jarvis-q8_0.gguf`), and never send model output anywhere. Local model calls are validated against the registry; unknown intents, bad arguments, ungrounded text/names/files, or changing commands on question input do nothing. Read-only model intents run directly; changing intents ask y/n first. The local model setting is off by default and lives under `/customize`. Stop the server when idle and on exit.
- The "/" menu is for slash commands only (`/help`, `/clear`, `/debug`, `/customize`, `/exit`
  and the customize submenus). Natural-language requests are never listed or run from the
  slash menu; they stay in `/help` and are handled by the parser/router only.
