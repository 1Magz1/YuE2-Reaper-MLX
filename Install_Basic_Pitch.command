#!/bin/bash
set -euo pipefail
SRC="$(cd "$(dirname "$0")" && pwd)"
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
ROOT="$HOME/Library/Application Support/YuE2 REAPER"
STUDIO="$ROOT/Studio"
[[ "$(uname -s)" == Darwin && "$(uname -m)" == arm64 ]] || { echo "Native Apple Silicon required."; exit 1; }
[[ -x "$STUDIO/.venv/bin/python" ]] || { echo "Install YuE2 Studio first."; exit 1; }
command -v uv >/dev/null || { echo "Install uv through Homebrew first."; exit 1; }
echo "Basic Pitch 0.4.0 / Python 3.10 / CoreML (separate environment)."
echo "Close REAPER and finish any YuE2 jobs before installing."
echo "Internet is required; Studio and the REAPER UI will not be updated."
"$STUDIO/.venv/bin/python" - "$SRC" "$ROOT" <<'PY'
import datetime
import fcntl
import shutil
import subprocess
import sys
from pathlib import Path

src, root = map(Path, sys.argv[1:])
venv = root / "basic_pitch_env"
python = venv / "bin/python"
with (root / "bridge.lock").open("a") as lock:
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        raise SystemExit("Bridge running: wait for completion, then retry.")
    if not python.exists():
        subprocess.run(["uv", "venv", "--python", "3.10", str(venv)], check=True)
    subprocess.run([str(python), "-c",
                    "import sys; assert sys.version_info[:2] == (3, 10), 'Expected Python 3.10'"], check=True)
    # Basic Pitch requires resampy<0.4.3, whose filters import pkg_resources.
    # uv does not seed setuptools, and newer setuptools can lack that module.
    subprocess.run(["uv", "pip", "install", "--python", str(python),
                    "basic-pitch==0.4.0", "numpy<2", "librosa>=0.10.2,<0.12",
                    "setuptools==80.9.0"], check=True)
    print("Checking Basic Pitch imports (first import may take a minute)...", flush=True)
    subprocess.run([str(python), "-c",
                    "from basic_pitch import ICASSP_2022_MODEL_PATH; "
                    "from basic_pitch.inference import predict; "
                    "assert ICASSP_2022_MODEL_PATH.exists(); "
                    "print('Basic Pitch import and model path OK')"], check=True)
    backup = root / "backups" / ("basic-pitch-" + datetime.datetime.now().strftime("%Y%m%d-%H%M%S-%f"))
    backup.mkdir(parents=True)
    for name in ("process_control.py", "basic_pitch_transcribe.py", "localization.py"):
        target = root / name
        if target.exists():
            shutil.copy2(target, backup / name)
        pending = root / (name + ".new")
        shutil.copy2(src / name, pending)
        pending.replace(target)
    print("Backup:", backup)
print("Basic Pitch installed. Existing Studio and REAPER UI unchanged.")
PY
