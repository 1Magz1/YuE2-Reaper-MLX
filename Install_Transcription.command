#!/bin/bash
set -euo pipefail
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
export MLX_ENABLE_TF32=0
ROOT="$HOME/Library/Application Support/YuE2 REAPER"
STUDIO="$ROOT/Studio"
[[ "$(uname -s)" == Darwin && "$(uname -m)" == arm64 ]] || { echo "Native Apple Silicon required."; exit 1; }
[[ -x "$STUDIO/.venv/bin/python" ]] || { echo "Install YuE2 Studio first."; exit 1; }
echo "Install/verify SheetSage2 and MERT weights (about 2.7 GB additional)."
echo "Finish Studio jobs before proceeding. Existing models are kept."
read -r -p "Press Enter to continue... " _
cd "$STUDIO"
"$STUDIO/.venv/bin/python" scripts/setup.py --with-cover
echo "Installing Basic Pitch (Spotify CPU audio-to-MIDI) into Studio venv..."
"$STUDIO/.venv/bin/pip" install --quiet "basic-pitch" || { echo "basic-pitch install failed (check Internet)."; exit 1; }
echo "Transcription setup completed. Do not reinstall Studio."
read -r -p "Press Enter to close... " _ || true
