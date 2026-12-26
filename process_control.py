"""Cancellable local child processes owned by a single bridge request."""
import os
import re
import signal
import subprocess
import time
from pathlib import Path

import localization


class Cancelled(Exception):
    """The user requested cancellation of the current job."""


def check_cancel(folder):
    if (Path(folder) / "cancel").exists():
        raise Cancelled()


ERROR_LINE = re.compile(r"^[A-Za-z_][\w.]*(Error|Exception):")


def last_log_line(logpath):
    try:
        text = Path(logpath).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    for line in reversed(lines):
        if ERROR_LINE.match(line):
            return line[:300]
    for line in reversed(lines):
        if not (line.startswith("{") and line.endswith("}")):
            return line[:300]
    return ""


def _signal_group(process, sig):
    # start_new_session=True gives our child its own process group (PGID=PID).
    # Never signal the bridge, REAPER, Studio or other separately started jobs.
    try:
        os.killpg(process.pid, sig)
    except ProcessLookupError:
        pass


def _stop_group(process):
    _signal_group(process, signal.SIGTERM)
    try:
        process.wait(timeout=8)
    except subprocess.TimeoutExpired:
        pass
    # The group can still contain worker processes even if its leader exited.
    _signal_group(process, signal.SIGKILL)
    process.wait()


def run_child(cmd, folder, env, logpath, cwd=None, timeout=3600):
    """Run an owned process group, observing cancellation until it exits.

    timeout is wall-clock execution time, in seconds; None means no timeout.
    """
    folder, logpath = Path(folder), Path(logpath)
    check_cancel(folder)
    with logpath.open("ab") as log:
        process = subprocess.Popen(
            [str(arg) for arg in cmd], cwd=cwd, env=env,
            stdin=subprocess.DEVNULL, stdout=log, stderr=log,
            start_new_session=True,
        )
        start = time.monotonic()
        while True:
            if (folder / "cancel").exists():
                _stop_group(process)
                raise Cancelled()
            if process.poll() is not None:
                break
            if timeout is not None and time.monotonic() - start > timeout:
                _stop_group(process)
                check_cancel(folder)
                raise RuntimeError(localization.t("transcribe_timeout"))
            time.sleep(0.4)
        check_cancel(folder)
        if process.returncode:
            detail = last_log_line(logpath)
            if detail:
                raise RuntimeError(localization.t("process_failed_detail", code=process.returncode, detail=detail))
            raise RuntimeError(localization.t("process_failed_log", code=process.returncode, log=logpath.name))
