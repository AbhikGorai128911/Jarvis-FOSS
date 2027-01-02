#!/usr/bin/env bash
# Jarvis-FOSS installer for Termux on Android (bash).
#
# Usage:
#   curl -fsSL https://raw.githubusercontent.com/AbhikGorai128911/Jarvis-FOSS/main/install.sh | bash
#
# Optional overrides (mainly for testing):
#   JARVIS_REF       git tag/branch/commit to install (default: v0.8.0)
#   JARVIS_MODEL_URL URL of the optional GGUF model

set -euo pipefail

REPO_URL="https://github.com/AbhikGorai128911/Jarvis-FOSS.git"
JARVIS_REF="${JARVIS_REF:-v0.8.0}"
MODEL_URL="${JARVIS_MODEL_URL:-https://github.com/AbhikGorai128911/Jarvis-FOSS/releases/download/v0.8.0/jarvis-q8_0.gguf}"
MODEL_FILENAME="jarvis-q8_0.gguf"
# SHA256 of the released jarvis-q8_0.gguf (about 300 MB).
MODEL_SHA256="da020dfea33d59080715149338145e68febd18ea62b3aa6dce2dedac2636452f"

MODEL_DIR="$HOME/.local/share/jarvis/models"
MODEL_PATH="$MODEL_DIR/$MODEL_FILENAME"
SETTINGS_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/jarvis-foss"
MEDIA_DIR="$HOME/jarvis-media"
# Entry point from pyproject.toml [project.scripts]:
#   jarvis = "jarvis_foss.tui.app:main"
JARVIS_COMMAND="jarvis"

WANT_MODEL=0
MODEL_READY=0

fail() {
    printf 'Error: %s\n' "$*" >&2
    exit 1
}

info() {
    printf '%s\n' "$*"
}

warn() {
    printf 'Warning: %s\n' "$*" >&2
}

check_termux() {
    if [[ -z "${TERMUX_VERSION:-}" && "${PREFIX:-}" != *"/com.termux/"* ]]; then
        cat >&2 <<'EOF'
Error: Jarvis-FOSS installer must be run inside Termux on Android.

Install Termux (from F-Droid or GitHub), open it, and run this script there:
  curl -fsSL https://raw.githubusercontent.com/AbhikGorai128911/Jarvis-FOSS/main/install.sh | bash
EOF
        exit 1
    fi
    if ! command -v pkg >/dev/null 2>&1; then
        fail "'pkg' was not found. Please run this installer inside Termux."
    fi
}

ask_yes_no() {
    local prompt="$1"
    local default="${2:-n}"
    local reply

    while true; do
        if [[ "$default" == "y" ]]; then
            printf '%s [Y/n] ' "$prompt" >/dev/tty || return 1
        else
            printf '%s [y/N] ' "$prompt" >/dev/tty || return 1
        fi
        if ! IFS= read -r reply < /dev/tty; then
            printf '\n' >/dev/tty || true
            return 1
        fi
        case "${reply:-$default}" in
            y|Y|yes|YES|Yes) return 0 ;;
            n|N|no|NO|No) return 1 ;;
            *) printf 'Please answer y or n.\n' >/dev/tty || true ;;
        esac
    done
}

sha256_of() {
    local file="$1"
    local actual=""
    if command -v sha256sum >/dev/null 2>&1; then
        actual="$(sha256sum "$file" | awk '{print $1}')" || return 1
    else
        actual="$(python3 - "$file" <<'PY'
import hashlib
import sys

digest = hashlib.sha256()
with open(sys.argv[1], "rb") as handle:
    for chunk in iter(lambda: handle.read(1024 * 1024), b""):
        digest.update(chunk)
print(digest.hexdigest())
PY
)" || return 1
    fi
    printf '%s' "$actual"
}

verify_sha256() {
    local file="$1"
    local expected="$2"
    local actual
    [[ -f "$file" ]] || return 1
    actual="$(sha256_of "$file")" || return 1
    [[ "${actual,,}" == "${expected,,}" ]]
}

download_model() {
    local url="$1"
    local dest="$2"
    local rc=0

    mkdir -p "$(dirname "$dest")"
    if ! command -v curl >/dev/null 2>&1; then
        fail "curl is required to download the local model."
    fi

    if [[ -s "$dest" ]]; then
        info "Resuming existing model download: $dest"
    else
        info "Downloading model (about 300 MB): $url"
    fi

    # -C - resumes a partial file where the previous download stopped.
    if curl -fL --retry 3 --retry-delay 2 -C - -o "$dest" "$url"; then
        return 0
    else
        rc=$?
    fi

    # A corrupt/complete leftover can make a range request fail (e.g. 416).
    # Retry once from scratch; partial files from network errors are kept.
    if [[ -s "$dest" && ( "$rc" -eq 22 || "$rc" -eq 33 || "$rc" -eq 36 ) ]]; then
        warning="Resume failed (curl exit $rc); retrying download from scratch."
        warn "$warning"
        rm -f "$dest"
        if curl -fL --retry 3 --retry-delay 2 -o "$dest" "$url"; then
            return 0
        fi
    fi
    return 1
}

install_model_if_requested() {
    if [[ -f "$MODEL_PATH" ]] && verify_sha256 "$MODEL_PATH" "$MODEL_SHA256"; then
        info "Local model already installed and verified: $MODEL_PATH"
        MODEL_READY=1
        return 0
    fi

    if [[ "$WANT_MODEL" -ne 1 ]]; then
        return 0
    fi

    if [[ -f "$MODEL_PATH" ]]; then
        info "Existing model file is incomplete or failed verification; resuming download."
    fi

    if ! download_model "$MODEL_URL" "$MODEL_PATH"; then
        fail "model download failed. Any partial file was kept so you can rerun the installer to resume."
    fi

    if verify_sha256 "$MODEL_PATH" "$MODEL_SHA256"; then
        info "Local model verified: $MODEL_PATH"
        MODEL_READY=1
    else
        rm -f "$MODEL_PATH"
        fail "downloaded model failed SHA256 verification and was deleted."
    fi
}

check_termux_api() {
    if ! command -v termux-battery-status >/dev/null 2>&1; then
        return 1
    fi
    if command -v timeout >/dev/null 2>&1; then
        timeout 10 termux-battery-status >/dev/null 2>&1
    else
        termux-battery-status >/dev/null 2>&1
    fi
}

enable_local_model() {
    python3 - <<'PY'
from jarvis_foss.tui.settings import save_local_model

error = save_local_model(True)
if error:
    raise SystemExit(error)
PY
}

main() {
    check_termux

    info "Jarvis-FOSS installer"
    info ""

    if ask_yes_no "Download and install the optional local model? It is about 300 MB and requires llama-cpp." n; then
        WANT_MODEL=1
    fi

    local packages=(python git termux-api)
    if [[ "$WANT_MODEL" -eq 1 ]]; then
        packages+=(llama-cpp)
    fi
    info "Installing packages: ${packages[*]}"
    pkg install -y "${packages[@]}"

    info "Installing Jarvis-FOSS from git ref: $JARVIS_REF"
    python3 -m pip install --upgrade --no-input "git+${REPO_URL}@${JARVIS_REF}"

    mkdir -p "$MODEL_DIR" "$SETTINGS_DIR" "$MEDIA_DIR"

    install_model_if_requested

    if [[ "$MODEL_READY" -eq 1 ]]; then
        if ask_yes_no "Turn the local model on in Jarvis settings?" n; then
            enable_local_model
            info "Local model enabled in Jarvis settings."
        else
            info "Local model left off. You can enable it later in /customize -> Local model."
        fi
    else
        info "Local model not installed. You can add it later via /customize -> Local model."
    fi

    if check_termux_api; then
        info "Termux:API app check passed."
    else
        cat >&2 <<'EOF'
Warning: Termux:API app check failed (termux-battery-status did not respond).

Jarvis needs the Termux:API Android app to control your phone.
Install Termux:API from the same source as your Termux app:
  - F-Droid: https://f-droid.org/packages/com.termux.api/
  - GitHub:  https://github.com/termux/termux-api/releases
Open Termux:API once and allow its permissions, then check with:
  termux-battery-status
EOF
    fi

    info ""
    info "Jarvis-FOSS is installed."
    info "Start it by typing: $JARVIS_COMMAND"
    info "Type /help inside Jarvis for commands, or /customize for settings."
}

main "$@"
