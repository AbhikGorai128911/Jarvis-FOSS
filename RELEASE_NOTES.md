# Jarvis-FOSS v0.8.0 Release Notes

## Highlights

### Optional offline local model fallback
- Opt-in FunctionGemma 270M GGUF model at
  `~/.local/share/jarvis/models/jarvis-q8_0.gguf`, served locally by
  `llama-server` on `127.0.0.1`. The runtime remains offline.
- Off by default; enable it in `/customize` -> Local model.
- Consulted only after the deterministic parser fails. Every model call is
  validated against the command registry; unknown intents, bad arguments,
  ungrounded text/names/files, negated input, and changing commands on real
  questions are rejected.
- Read-only intents run directly; changing intents ask for confirmation first.
  Existing call, SMS, and messenger confirmations are preserved.
- No `tools` field is sent: the request matches the FunctionGemma text format
  with temperature 0, `max_tokens` 256, prompt caching, and the
  `<end_function_call>` stop token.
- Starts on demand, unloads after 120 seconds idle, and stops on exit.
  Missing model files and `llama-server` errors are reported clearly; Jarvis
  never downloads the model.
- Confirmation prompts describe the action, e.g. `Turn the torch on? (y/n)`.

### Performance and debugging
- While the local model is thinking, orb and spinner repainting is limited to
  at most 8 fps to reduce CPU contention on phones.
- Optional `llama-server` tuning flags `--poll 0` and `-t 4` are added only
  when the installed server's `--help` documents them.
- `/debug` now shows model load time and request time alongside the request
  envelope.

### Parser fixes
- "pick back up with the music" resumes media playback.
- "open the file picker so I can select screenshot" opens the file picker.
- "open a text message to Dad" starts an SMS to Dad.
- Calendar and reminder requests fail safely instead of matching unrelated
  commands.

### Termux installer
Run inside Termux:
```bash
curl -fsSL https://raw.githubusercontent.com/AbhikGorai128911/Jarvis-FOSS/main/install.sh | bash
```
- Checks that it is running in Termux and reports clearly otherwise.
- Installs `python`, `git`, and `termux-api`; installs `llama-cpp` only if the
  optional local model is requested.
- Installs Jarvis-FOSS from the `v0.8.0` git tag. `JARVIS_REF` overrides the
  ref for testing.
- Asks before downloading the optional ~300 MB model from the v0.8.0 release,
  saves it to `~/.local/share/jarvis/models/`, resumes partial downloads,
  verifies SHA256 (`da020dfea33d59080715149338145e68febd18ea62b3aa6dce2dedac2636452f`),
  and deletes corrupt downloads. `JARVIS_MODEL_URL` overrides the model URL.
- Creates Jarvis folders and, when the model is installed, offers to enable
  the Local model setting.
- Checks that the Termux:API Android app responds and explains how to install
  it from the same source as Termux if it does not.
- Reads prompts from `/dev/tty`, is safe to run twice, and prints how to start
  Jarvis with `jarvis`.

### Licensing
- Added `NOTICE` and the unchanged full text of the Gemma Terms of Use in
  `GEMMA_TERMS.txt`.
- Clarified in `MODEL_LICENSE.md` that the fine-tuned FunctionGemma model is
  subject to the binding Gemma Terms of Use and Prohibited Use Policy, not the
  MIT License.
- Added `ACKNOWLEDGEMENTS.md` with licenses for FunctionGemma, llama.cpp,
  Textual, Termux, Termux:API, Hugging Face TRL, and Transformers.
- Updated README license and installation sections.

## Upgrade
Re-run the installer above. Existing package files, folders, and a verified
model download are reused safely.

## Verification

```bash
PYTHONPATH=src:. python3 tests/test_local_model.py -v
PYTHONPATH=src:. python3 tests/test_local_model_tui.py -v
PYTHONPATH=src:. python3 tests/test_orb.py -v
```
