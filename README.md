# Jarvis-FOSS

A FOSS phone assistant — fresh start.

## v0.8 Features
- Optional local model fallback: an opt-in FunctionGemma 270M GGUF model (`~/.local/share/jarvis/models/jarvis-q8_0.gguf`) run by offline `llama-server` on `127.0.0.1`, consulted only after the deterministic parser fails. It is off by default (`/customize` -> Local model), starts on demand, stops when idle and on exit, validates every call against the registry/grounding rules, executes read-only intents directly, and asks y/n before changing commands. Missing model files are reported clearly; Jarvis never downloads the model.
- Parser fixes: "pick back up with the music" resumes media, "open the file picker so I can select screenshot" opens the file picker, "open a text message to Dad" starts an SMS to Dad, and calendar/reminder requests fail safely instead of matching unrelated commands.

## v0.7 Features
- Notifications: `notifications` lists the phone's notifications (app, title, content, when; never logged or saved)
- The "/" menu: interactive slash menu (`/help`, `/clear`, `/debug`, `/customize`, `/bash`, `/exit`) with filtering, submenus, and swipe scrolling
- /customize: customize the app, including spinner animation speed (1–10), orb animation (10 modes with live preview), orb play duration (0.1, 0.3, 0.5, 1, 2, 3 or 5 seconds, default 1s), and default messenger (Ask every time or SMS), saved in `settings.json` between runs
- /debug: toggle debug mode to show the raw request envelope
- Activity spinner in the input bar while commands run, with adjustable speed
- Status bar: fixed one-row top bar with a live `HH.MM` clock and centred JARVIS-FOSS wordmark, revealed after the home transition and hidden on the home screen
- Orb transition: the JARVIS-FOSS banner pixels shrink into a half-block orb, the chosen orb animation plays where the banner was, then the orb flies into the status bar while the input bar slides down and the key hints follow
- /bash: persistent bash shell with command history and working-directory header; preserves ANSI colours (16, 256 and 24-bit true colour) and text styles; full-screen programs suspend Jarvis, take over the real terminal, and return to `/bash` when they exit; nested Jarvis is blocked (`jarvis` inside `/bash` prints "already running. Type exit to go back."); Ctrl+C interrupts, Ctrl+D returns home
- Contacts search (`contacts <name>`, natural phrases) and "not" negation: "can you please not turn off wifi" replies "Okay, doing nothing."; text inside `say`, `toast` and `clip` payloads is left untouched
- Phone calls: `call <name>`, `phone <name>`, `ring <name>`, and `call <number>`; case-insensitive contact lookup (exact names win), numbered choice for multiple matches, and a `Call <name> (<number>)?` confirmation that dials only on `yes` or `y`; negation and call-state questions do nothing
- SMS: `sms <name|number> [message]`, `text ...`, or `send sms to ...` (e.g. `sms <name> that i will be late`); drops a leading `that`/`saying`, asks `What should I say?` when no message is given, asks `Send SMS to <name> (<number>) saying "..."?` and sends only on `yes` or `y`; hands the message to `termux-sms-send` via stdin (SMS delivery is not confirmed), then says `SMS to <name> handed to phone. Check Messages.` and posts a notification; negation and message questions do nothing
- Messenger menu: `message <name> ...`, `msg <name> ...`, `send a message to ...`, and `tell <name> that ...` open an SMS / WhatsApp choice (arrows, touch, or typing `sms` / `whatsapp`); WhatsApp is a placeholder only ("WhatsApp isn't available yet. It needs internet.") and never sends; `/customize` -> Default messenger saves Ask every time or SMS in `settings.json` (SMS as default skips the menu)
- Wake lock (`wake on|off`), Wi-Fi toggle (`wifi on|off`), fingerprint (`fingerprint`), `scan <file>`, `pick [name]`
- Read-only info: `camera info`, `audio info`, `wifi scan` (strongest 10, no BSSID), `sensors`, `network`, full lines shown
- Sensor readings: `light level` (lux), `compass` (heading + direction), `accelerometer` (x, y, z), and `magnetometer` (x, y, z, total)
- Termux:API integration with clear errors and timeouts (no crashes or hangs)
- Offline Textual terminal UI (`jarvis`) for narrow portrait phone screens (~40 columns) and resizing
- Backend commands: `battery`, `torch`, `clip`, `volume`, `brightness`, `vibrate`, `photo`, `record`, `play`, `media`, `listen`, `share`, `open`, `dialog`, `location`, `contacts`, and more
- Natural phrases and typo correction with no AI, fully offline (`flash` also works for the torch)

## License

### Code
Jarvis-FOSS source code is released under the MIT License. See
[LICENSE](LICENSE).

### Local model
The optional local model (`jarvis-q8_0.gguf`) is a fine-tuned FunctionGemma
270M model. It is **not** covered by the MIT License. It is provided under and
subject to the Gemma Terms of Use; users must comply with those terms and the
Gemma Prohibited Use Policy. See [NOTICE](NOTICE),
[GEMMA_TERMS.txt](GEMMA_TERMS.txt), and
[MODEL_LICENSE.md](MODEL_LICENSE.md).

### Third-party projects
Acknowledgements and license details for FunctionGemma, llama.cpp, Textual,
Termux, Termux:API, Hugging Face TRL, and Transformers are in
[ACKNOWLEDGEMENTS.md](ACKNOWLEDGEMENTS.md).

UI inspired by OpenCode.

## Release notes
See [RELEASE_NOTES.md](RELEASE_NOTES.md) for v0.8.0 changes.

## Install (Termux)
Run this inside Termux on Android:
```bash
curl -fsSL https://raw.githubusercontent.com/AbhikGorai128911/Jarvis-FOSS/main/install.sh | bash
```

The installer:
- exits with a message if it is not run inside Termux
- installs `python`, `git`, `termux-api`, and optionally `llama-cpp`
- installs Jarvis-FOSS v0.8.0 from the git tag (`JARVIS_REF` overrides the ref)
- optionally downloads the ~300 MB local model with resumable download and
  SHA256 verification (`JARVIS_MODEL_URL` overrides the model URL)
- creates Jarvis's folders and offers to enable the Local model setting
- checks that the Termux:API Android app responds, and explains how to install
  it from the same source as Termux if it does not
- reads prompts from `/dev/tty` and is safe to run more than once

The optional model is subject to the Gemma Terms of Use, not the MIT license.
See [MODEL_LICENSE.md](MODEL_LICENSE.md).

For development from a checkout:
```bash
pip install -e .
```

## Run
```bash
jarvis
```

## Test
```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

## Credits
Jarvis-FOSS would never have started without these projects. Thank you to their authors and contributors.

### Platform
- [termux/termux-app](https://github.com/termux/termux-app) — Android terminal emulator
- [termux/termux-api](https://github.com/termux/termux-api) — Termux:API Android app
- [termux/termux-api-package](https://github.com/termux/termux-api-package) — Termux:API command-line tools
- [termux/termux-packages](https://github.com/termux/termux-packages) — Termux package recipes and builds
- [PickleHik3/Termux-Launcher](https://github.com/PickleHik3/Termux-Launcher) — Termux launcher environment

### Tools
- [anomalyco/opencode](https://github.com/anomalyco/opencode) — built with it; UI inspiration
- [fish-shell/fish-shell](https://github.com/fish-shell/fish-shell) — shell
- [git/git](https://github.com/git/git) — version control
- [Julow/Unexpected-Keyboard](https://github.com/Julow/Unexpected-Keyboard) — on-screen keyboard

### Language and packaging
- [python/cpython](https://github.com/python/cpython) — Python language runtime
- [pypa/pip](https://github.com/pypa/pip) — Python package installer
- [pypa/setuptools](https://github.com/pypa/setuptools) — Python build and packaging

### Libraries
- [Textualize/textual](https://github.com/Textualize/textual) — terminal UI framework
- [Textualize/rich](https://github.com/Textualize/rich) — terminal rendering
- [executablebooks/markdown-it-py](https://github.com/executablebooks/markdown-it-py) — Markdown parsing
- [executablebooks/mdit-py-plugins](https://github.com/executablebooks/mdit-py-plugins) — Markdown plugins
- [tox-dev/platformdirs](https://github.com/tox-dev/platformdirs) — platform-specific directories
- [pygments/pygments](https://github.com/pygments/pygments) — syntax highlighting
- [python/typing_extensions](https://github.com/python/typing_extensions) — typing backports
