# Jarvis-FOSS

A FOSS phone assistant — fresh start.

## v0.1 Features
- Offline Textual terminal UI (`jarvis`) designed for narrow portrait phone screens (~40 columns) and resizing
- Commands: `help`, `clear`, `exit`, `battery`, `torch on`, `torch off`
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
