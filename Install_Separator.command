#!/bin/bash
set -euo pipefail
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
ROOT="$HOME/Library/Application Support/YuE2 REAPER"
ENV="$ROOT/separation"
[[ "$(uname -s)" == Darwin && "$(uname -m)" == arm64 ]] || { echo "Native Apple Silicon required."; exit 1; }
command -v uv >/dev/null || { echo "Install uv through Homebrew first."; exit 1; }
echo "Optional CPU stem separation using Demucs. Installs into a separate Python environment."
echo "Requires several GB of disk including PyTorch and may be slow on M1."
echo "Weights download on first separation; Studio environment is not changed."
if [[ ! -x "$ENV/bin/python" ]]; then uv venv --python 3.11 "$ENV"; fi
uv pip install --python "$ENV/bin/python" "torch==2.5.1" "torchaudio==2.5.1" "demucs==4.0.1" "numpy<2" "diffq" "soundfile"
"$ENV/bin/python" -m demucs --help >/dev/null
echo "Demucs CLI installed. The first separation downloads the htdemucs model."
