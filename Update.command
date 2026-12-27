#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
ROOT="$HOME/Library/Application Support/YuE2 REAPER"
TARGET="$HOME/Library/Application Support/REAPER/Scripts/YuE2 REAPER"
echo "YuE2 REAPER MLX v1.00 | update"
[[ "$(uname -s)" == Darwin && "$(uname -m)" == arm64 ]] || { echo "Requires native Apple Silicon macOS"; exit 1; }
[[ -x "$ROOT/Studio/.venv/bin/python" ]] || { echo "v0.1 Studio is missing. Run Install.command instead."; exit 1; }
command -v brew >/dev/null || { echo "Homebrew not found"; exit 1; }
echo "Close REAPER and wait for existing YuE2 jobs to finish before updating."
read -r -p "Press Enter to continue, or Ctrl+C to stop... " _
brew install abcmidi
"$ROOT/Studio/.venv/bin/python" - "$PWD" "$ROOT" "$TARGET" <<'PY'
import sys, shutil, fcntl, datetime
from pathlib import Path
src,root,target=map(Path,sys.argv[1:])
with (root/"bridge.lock").open("a") as lock:
    try: fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    except BlockingIOError: raise SystemExit("Bridge running: wait for completion, then retry.")
    target.mkdir(parents=True,exist_ok=True)
    backup=root/"backups"/datetime.datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    backup.mkdir(parents=True)
    for name,dst in (("process_control.py",root),("bridge.py",root),("localization.py",root),("localization.lua",root),("midi_export.py",root),("presets.lua",root),("prompt_wrap.lua",root),("section_tags.lua",root),("stem_separation.py",root),("basic_pitch_transcribe.py",root),("transcription.py",root),("transcribe_runner.py",root),("YuE2 REAPER.lua",target)):
        old=dst/name
        if old.exists(): shutil.copy2(old,backup/name)
        tmp=dst/(name+".new")
        shutil.copy2(src/name,tmp); tmp.replace(old)
    print("Backup:",backup)
    print("Updated existing script:",target/"YuE2 REAPER.lua")
PY
echo "Done. Restart REAPER and run the existing YuE2 REAPER action."
echo "Existing Studio and ReaImGui unchanged."
echo "Install transcription weights (if not installed): /bin/bash Install_Transcription.command"
echo "Optional Basic Pitch: /bin/bash Install_Basic_Pitch.command"
echo "Optional automatic mix separation: /bin/bash Install_Separator.command"
read -r -p "Press Enter to close..." _ || true
