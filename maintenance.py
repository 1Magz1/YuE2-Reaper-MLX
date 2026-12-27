#!/usr/bin/env python3
"""Explicit, reversible maintenance for the local YuE2 MLX installation."""
import argparse
import contextlib
import fcntl
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

# Only exact output names emitted by the MLX bridge and MIDI exporter.
GENERATED = re.compile(r"YuE2_[0-9a-f]{32}\.(?:flac(?:\.reapeaks)?|abc|mid(?:\.reapeaks)?|notes\.tsv)\Z")


def paths(home):
    home = home.resolve()
    return (home / "Library/Application Support/YuE2 REAPER",
            home / "Library/Application Support/REAPER/Scripts/YuE2 REAPER/YuE2 REAPER.lua",
            home / "Music/YuE2 REAPER")


def exists(path):
    return os.path.lexists(path)


def verify_path(path):
    # Never follow a renamed install/media directory or a symbolic link.
    if path.resolve() != path:
        raise RuntimeError(f"Symbolic or redirected path: {path}")


def plan(home, action):
    root, script, media = paths(home)
    result = []
    if action == "uninstall":
        if exists(root):
            verify_path(root)
            if not root.is_dir() or not ((root / "bridge.py").is_file() or
                                         (root / "Studio/.venv/bin/yue2-studio").is_file()):
                raise RuntimeError(f"Unrecognized YuE2 installation: {root}")
            result.append(root)
        if exists(script):
            verify_path(script)
            if not script.is_file():
                raise RuntimeError(f"Not a regular script: {script}")
            result.append(script)
    elif action == "clean":
        if exists(media):
            verify_path(media)
            if not media.is_dir():
                raise RuntimeError(f"Not a media folder: {media}")
            result.extend(p for p in sorted(media.iterdir())
                          if GENERATED.fullmatch(p.name) and p.is_file() and not p.is_symlink())
    else:
        raise ValueError(action)
    return result


def process_commands():
    proc = subprocess.run(["/bin/ps", "-axo", "pid=,command="],
                          check=True, capture_output=True, text=True, timeout=10)
    commands = []
    for line in proc.stdout.splitlines():
        match = re.match(r"^\s*(\d+)\s+(.*)$", line)
        if match and int(match[1]) != os.getpid():
            commands.append(match[2])
    if not commands:
        raise RuntimeError("Could not verify running processes.")
    return commands


def reaper_running(commands):
    return any(re.search(r"(?:^|/)REAPER(?:\.app/Contents/MacOS/REAPER)?(?:\s|$)",
                         cmd, re.IGNORECASE) for cmd in commands)


@contextlib.contextmanager
def maintenance_lock(root):
    if not root.exists():
        yield
        return
    verify_path(root)
    lock_path = root / "bridge.lock"
    verify_path(lock_path)
    # Same lock as bridge.py and Update.command; never lock another target.
    fd = os.open(lock_path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise RuntimeError("YuE2 request is running; wait for completion.") from exc
        yield
    finally:
        os.close(fd)


def prepare_idle(root, action):
    """Refuse changes while the DAW uses media; stop only our idle MLX server."""
    commands = process_commands()
    if reaper_running(commands):
        raise RuntimeError("Quit REAPER (Cmd+Q) before continuing.")
    if root.exists():
        # Existing MLX guard verifies port, queue, PID and exact executable
        # before requesting SIGTERM. It never stops UMS or a remote service.
        import bridge
        import transcription
        if bridge.ROOT.resolve() != root:
            raise RuntimeError("Unexpected Studio path.")
        transcription.stop_idle_studio(bridge)
    commands = process_commands()
    if reaper_running(commands) or any(str(root) + "/" in cmd for cmd in commands):
        raise RuntimeError("REAPER or a YuE2 MLX process is still running. Close it and retry.")


def move_to_trash(home, items):
    """Atomic same-volume moves, with a restore map and rollback on failure."""
    trash = home.resolve() / ".Trash"
    verify_path(trash)
    if not trash.is_dir():
        raise RuntimeError(f"Trash unavailable: {trash}")
    # Verify every source before making any changes.
    for path in items:
        verify_path(path)
        if not exists(path):
            raise RuntimeError(f"File disappeared: {path}")
        if path.stat().st_dev != trash.stat().st_dev:
            raise RuntimeError(f"Cannot move across volumes safely: {path}")
    bundle = Path(tempfile.mkdtemp(prefix="YuE2-MLX-", dir=trash))
    moves = [(path, bundle / f"{index:03d}-{path.name}") for index, path in enumerate(items, 1)]
    manifest = bundle / "restore-map.json"
    moved = []
    try:
        manifest.write_text(json.dumps(
            [{"original": str(src), "in_trash": dst.name} for src, dst in moves],
            ensure_ascii=False, indent=2), encoding="utf-8")
        for src, dst in moves:
            os.rename(src, dst)
            moved.append((src, dst))
    except BaseException:
        failures = []
        for src, dst in reversed(moved):
            try:
                if exists(src):
                    raise RuntimeError("Original path is occupied")
                os.rename(dst, src)
            except Exception as exc:
                failures.append(f"{dst}: {exc}")
        if failures:
            raise RuntimeError(f"Rollback incomplete; recover using {manifest}: {failures}")
        manifest.unlink(missing_ok=True)
        bundle.rmdir()
        raise
    return bundle


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("uninstall", "clean"))
    parser.add_argument("--preview", action="store_true", help="List only; do not move or stop anything.")
    args = parser.parse_args()
    if sys.platform != "darwin":
        raise RuntimeError("This maintenance tool is for macOS.")
    home = Path.home().resolve()
    root, _, media = paths(home)
    items = plan(home, args.action)
    print("YuE2 REAPER MLX v1.00 —", "uninstall" if args.action == "uninstall" else "clean generated exports")
    if args.action == "uninstall":
        print("Moves the installed plugin, private Studio models/environments, internal library, uploads, logs and backups.")
        print(f"Exported tracks in {media}, source project, UMS, global caches and REAPER itself are kept.")
        print("Afterward remove the old YuE2 ReaScript action manually in REAPER if it is still listed.")
    else:
        print("Only MLX-generated exports (FLAC, MIDI, ABC, note maps and matching peaks) are moved.")
        print("Studio library, UMS tracks, stems, transcriptions and other files remain untouched.")
        print("WARNING: old REAPER projects referencing these exports may show offline media.")
    for path in items:
        print("  ", path)
    if not items:
        print("Nothing to move.")
        return
    print(f"{len(items)} item(s). Files remain recoverable in Trash until it is emptied.")
    print("An idle MLX server launched by this plugin may be stopped safely; active jobs block the operation.")
    if args.preview:
        print("Preview only. No changes made.")
        return
    if input("Quit REAPER, finish all jobs, then type TRASH to confirm: ").strip() != "TRASH":
        print("Cancelled. No changes made.")
        return
    with maintenance_lock(root):
        prepare_idle(root, args.action)
        if plan(home, args.action) != items:
            raise RuntimeError("The list changed. Run a new preview and confirm again.")
        bundle = move_to_trash(home, items)
    print(f"Done. Trash folder: {bundle}")
    print("Use restore-map.json to move files back if necessary. Empty Trash separately to free disk space.")


if __name__ == "__main__":
    try:
        main()
    except (Exception, KeyboardInterrupt) as exc:
        print(f"Stopped: {exc}", file=sys.stderr)
        sys.exit(1)
