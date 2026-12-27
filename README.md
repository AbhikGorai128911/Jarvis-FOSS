# Jarvis-FOSS

A FOSS phone assistant — fresh start.

## v0.3 Features
- Natural phrases, typo checks, /debug (no AI)
- Offline Textual terminal UI (`jarvis`) designed for narrow portrait phone screens (~40 columns) and resizing
- App commands: `/help`, `/clear`, `/exit`
- Backend commands: `battery`, `torch on|off`, `clip get`, `clip set <t>`, `volume`, `volume <l>`, `volume <stream> <l>`, `brightness <0-255>`, `vibrate [s]`, `photo front|back`, `record start|stop`, `play <file>`, `media pause`, `media resume`, `media stop`, `listen`, `share <file>`, `open <file>`, `dialog <question>`, `wifi`, `wifi on|off`, `wifi scan`, `wake on|off`, `fingerprint`, `scan <file>`, `pick [name]`, `camera info`, `audio info`, `sensors`, `network`, `location`
- Read-only info commands: `camera info`, `audio info`, `wifi scan` (strongest 10, no BSSID), `sensors`, `network` (operator, type, roaming, data, SIM state only)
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
