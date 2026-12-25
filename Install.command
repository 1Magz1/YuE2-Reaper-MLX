#!/bin/bash
set -euo pipefail
trap 'echo; echo "Installation stopped. See error above."; read -r -p "Press Enter to close..." _ || true' ERR
cd "$(dirname "$0")"
SRC="$PWD"
ROOT="$HOME/Library/Application Support/YuE2 REAPER"
STUDIO="$ROOT/Studio"
REAPER_DIR="$HOME/Library/Application Support/REAPER"
echo "YuE2 REAPER MLX | installation"
[[ "$(uname -s)" == Darwin && "$(uname -m)" == arm64 ]] || { echo "Requires native Apple Silicon macOS (not Rosetta)."; exit 1; }
ver="$(sw_vers -productVersion)"
major="${ver%%.*}"; rest="${ver#*.}"; minor="${rest%%.*}"
if (( major < 14 || (major == 14 && minor < 2) )); then echo "Requires macOS 14.2+."; exit 1; fi
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
export MLX_ENABLE_TF32=0
if ! command -v brew >/dev/null; then
  echo "Install Homebrew from https://brew.sh, then retry this installer."; exit 1
fi
if ! xcode-select -p >/dev/null 2>&1; then
  echo "Install Command Line Tools using: xcode-select --install"; exit 1
fi
echo "Requires Internet and roughly 25 GB free during setup (13 GB model weights)."
brew install uv ffmpeg git abcmidi
mkdir -p "$ROOT" "$REAPER_DIR/Scripts/YuE2 REAPER"
if [[ ! -d "$STUDIO/.git" ]]; then
  git clone https://github.com/ianiv/YuE2.git "$STUDIO"
else
  echo "Keeping existing Studio checkout (no updates or reset)."
  [[ "$(git -C "$STUDIO" remote get-url origin)" == "https://github.com/ianiv/YuE2.git" ]] || { echo "Unexpected Studio checkout origin."; exit 1; }
fi
cd "$STUDIO"
uv sync
uv run python scripts/setup.py --with-cover
git rev-parse HEAD > "$ROOT/studio-revision.txt"
# Validate venv entry points before copying UI.
test -x "$STUDIO/.venv/bin/python"
test -x "$STUDIO/.venv/bin/yue2-studio"
cp "$SRC/bridge.py" "$ROOT/bridge.py"
cp "$SRC/localization.py" "$ROOT/localization.py"
cp "$SRC/localization.lua" "$ROOT/localization.lua"
cp "$SRC/midi_export.py" "$ROOT/midi_export.py"
cp "$SRC/presets.lua" "$ROOT/presets.lua"
cp "$SRC/prompt_wrap.lua" "$ROOT/prompt_wrap.lua"
cp "$SRC/section_tags.lua" "$ROOT/section_tags.lua"
cp "$SRC/transcription.py" "$ROOT/transcription.py"
cp "$SRC/transcribe_runner.py" "$ROOT/transcribe_runner.py"
cp "$SRC/stem_separation.py" "$ROOT/stem_separation.py"
cp "$SRC/basic_pitch_transcribe.py" "$ROOT/basic_pitch_transcribe.py"
cp "$SRC/YuE2 REAPER.lua" "$REAPER_DIR/Scripts/YuE2 REAPER/YuE2 REAPER.lua"
echo
echo "Installing Basic Pitch (Spotify CPU audio-to-MIDI) into Studio venv..."
"$STUDIO/.venv/bin/pip" install --quiet "basic-pitch" || { echo "basic-pitch install failed (check Internet)."; exit 1; }
echo
echo "Installed. In REAPER install ReaImGui through ReaPack, restart, then:"
echo "Actions > Show action list > New action > Load ReaScript"
echo "$REAPER_DIR/Scripts/YuE2 REAPER/YuE2 REAPER.lua"
echo "Use Check / start Studio in the script."
read -r -p "Press Enter to close..." _ || true
