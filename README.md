# Jarvis-FOSS

A FOSS phone assistant — fresh start.

## v0.5 Features
- Notifications: `notifications` lists the phone's notifications (app, title, content, when; never logged or saved)
- The "/" menu: interactive slash menu (`/help`, `/clear`, `/debug`, `/customize`, `/exit`) with filtering, submenus, and swipe scrolling
- /customize: customize the app, including spinner animation speed (1–10), saved between runs
- /debug: toggle debug mode to show the raw request envelope
- Activity spinner in the input bar while commands run, with adjustable speed
- Input bar slides down on the first command; key hints follow
- Contacts search (`contacts <name>`, natural phrases) and "not" negation: "can you please not turn off wifi" replies "Okay, doing nothing."; text inside `say`, `toast` and `clip` payloads is left untouched
- Wake lock (`wake on|off`), Wi-Fi toggle (`wifi on|off`), fingerprint (`fingerprint`), `scan <file>`, `pick [name]`
- Read-only info: `camera info`, `audio info`, `wifi scan` (strongest 10, no BSSID), `sensors`, `network`, full lines shown
- Sensor readings: `light level` (lux), `compass` (heading + direction), `accelerometer` (x, y, z), and `magnetometer` (x, y, z, total)
- Termux:API integration with clear errors and timeouts (no crashes or hangs)
- Offline Textual terminal UI (`jarvis`) for narrow portrait phone screens (~40 columns) and resizing
- Backend commands: `battery`, `torch`, `clip`, `volume`, `brightness`, `vibrate`, `photo`, `record`, `play`, `media`, `listen`, `share`, `open`, `dialog`, `location`, `contacts`, and more
- Natural phrases and typo correction with no AI, fully offline (`flash` also works for the torch)

## License
MIT. See LICENSE.

UI inspired by OpenCode.

## Install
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
