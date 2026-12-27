# Jarvis-FOSS

A FOSS phone assistant — fresh start.

## v0.3 Features
- Natural phrases, typo checks, /debug (no AI)
- Offline Textual terminal UI (`jarvis`) designed for narrow portrait phone screens (~40 columns) and resizing
- App commands: `/help`, `/clear`, `/exit`
- Backend commands: `battery`, `torch on|off`, `clip get`, `clip set <t>`, `volume`, `volume <l>`, `volume <stream> <l>`, `brightness <0-255>`, `vibrate [s]`, `photo front|back`, `record start|stop`, `play <file>`, `media pause`, `media resume`, `media stop`, `listen`, `share <file>`, `open <file>`, `dialog <question>`, `wifi`, `wifi on|off`, `wifi scan`, `wake on|off`, `fingerprint`, `scan <file>`, `pick [name]`, `camera info`, `audio info`, `sensors`, `network`, `location`, `contacts`, `contacts <name>`
- Read-only info commands: `camera info`, `audio info`, `wifi scan` (strongest 10, no BSSID), `sensors`, `network` (operator, type, roaming, data, SIM state only), `contacts` (names only), `contacts <name>` (matches, max 10; contacts stay on screen and are never logged, saved, or shown in `/debug`)
- Contacts natural phrases: `show my contacts`, `find <name> in my contacts`, `what is <name>'s number`, `<name>'s phone number`
- Negation: requests containing "not" (for example "can you please not turn off wifi") reply "Okay, doing nothing."; text inside `say`/`toast`/`clip` payloads is left untouched
- Termux:API integration with clear errors and timeouts (no crashes or hangs)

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
