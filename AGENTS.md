# AGENTS.md

## Target Environment
- Termux on Android `aarch64` (Redmi 15C 5G)
- No root access
- Shizuku / `rish` is available

## Working Rules
- Make small, incremental changes.
- Provide a test command for every feature.
- Never report done until the headless tests pass (`python -m unittest discover -v`).
- Only the user commits and pushes; the agent never commits or pushes.
- Never commit secrets, API keys, tokens, or `.env` files.
- Ask before adding any new dependencies.
- Do not reuse old code from legacy history (`archive/legacy` / `legacy-v0`).

## Architecture & Structure Rules
- `src/jarvis_foss/core/`: command parsing, routing, and shared models (`BatteryInfo`, `ParsedCommand`, `CommandResult`). Pure Python stdlib only — no Termux or UI (`textual`) imports.
- `src/jarvis_foss/platforms/`: platform interface (`base.py`) and implementations (`termux.py`; Linux later). Missing or hanging `Termux:API` calls must raise clear errors without crashing or hanging the app.
- `src/jarvis_foss/tui/`: Textual screens, widgets, and theme. Keep the UI responsive by running commands asynchronously.
- Shared types live in `src/jarvis_foss/core/models.py` only, with no circular imports.
- Runtime must stay fully offline: no LLM, SMS, or phone calls in v0.1.
- The "/" menu is for slash commands only (`/help`, `/clear`, `/debug`, `/customize`, `/exit`
  and the customize submenus). Natural-language requests are never listed or run from the
  slash menu; they stay in `/help` and are handled by the parser/router only.
