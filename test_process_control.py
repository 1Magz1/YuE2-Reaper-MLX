"""Cancellation tests for owned workers; no models or audio are executed."""
import fcntl
import signal
import subprocess
import sys
import tempfile
import threading
import types
import unittest
from pathlib import Path
from unittest.mock import Mock, call, patch

import basic_pitch_transcribe as bp
import bridge
import process_control as pc
import stem_separation
import transcription as tr


class ProcessControlTests(unittest.TestCase):
    def test_running_child_is_cancelled_and_reaped(self):
        with tempfile.TemporaryDirectory() as td:
            folder = Path(td)
            launched = []
            real_popen = subprocess.Popen
            def launch(*args, **kwargs):
                child = real_popen(*args, **kwargs)
                launched.append(child)
                return child
            # The worker has a short natural lifetime if the test runner
            # disallows signaling children; never leave a long-lived test job.
            timer = threading.Timer(0.4, lambda: (folder / "cancel").touch())
            timer.start()
            try:
                with patch.object(pc.subprocess, "Popen", side_effect=launch) as popen:
                    with self.assertRaises(pc.Cancelled):
                        pc.run_child([sys.executable, "-c", "import time; time.sleep(5)"],
                                     folder, None, folder / "worker.log", timeout=10)
                    self.assertTrue(popen.call_args.kwargs["start_new_session"])
                self.assertEqual(len(launched), 1)
                self.assertIsNotNone(launched[0].poll())
                self.assertLess(launched[0].returncode, 0)
            finally:
                timer.cancel()
                timer.join()
                for child in launched:
                    child.wait(timeout=6)

    def test_worker_group_escalates_when_term_is_ignored(self):
        child = Mock(pid=4321)
        child.wait.side_effect = [subprocess.TimeoutExpired("worker", 8), -9]
        with patch.object(pc.os, "killpg") as killpg:
            pc._stop_group(child)
        self.assertEqual(killpg.call_args_list, [call(4321, signal.SIGTERM), call(4321, signal.SIGKILL)])
        self.assertEqual(child.wait.call_args_list, [call(timeout=8), call()])

    def test_split_cancellation_publishes_terminal_state_and_releases_lock(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            folder = root / "request"; folder.mkdir()
            media = root / "media"; media.mkdir()
            source = root / "source.wav"; source.touch()
            for key, value in {
                "source": str(source), "model": "htdemucs", "n_stems": "4",
                "segment": "7", "two_stems": "vocals",
            }.items():
                (folder / f"{key}.txt").write_text(value)
            def cancel(cmd, request, env, logpath, **kwargs):
                self.assertEqual(request, folder)
                self.assertIsNone(kwargs["timeout"])
                self.assertIn("htdemucs", cmd)
                (folder / "cancel").touch()
                raise pc.Cancelled()
            with patch.object(bridge, "ROOT", root), patch.object(bridge, "MEDIA", media), \
                 patch.object(bridge, "STUDIO", root / "Studio"), \
                 patch.object(stem_separation, "find_demucs", return_value=["demucs"]), \
                 patch.object(stem_separation, "run_child", side_effect=cancel), \
                 patch.object(sys, "argv", ["bridge.py", str(folder), "split_stems"]):
                bridge.main()
            state = (folder / "state.txt").read_text()
            self.assertIn("state=cancelled", state)
            self.assertNotIn("stems_json=", state)
            output = Path(next(line.split("=", 1)[1] for line in state.splitlines()
                               if line.startswith("export_dir=")))
            self.assertEqual(output.parent, media)
            self.assertTrue(output.name.startswith("Stems_source_"))
            self.assertTrue(output.is_dir())
            with (root / "bridge.lock").open("a") as lock:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                fcntl.flock(lock, fcntl.LOCK_UN)

    def test_basic_pitch_cancellation_is_not_a_recognition_error(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            folder = root / "request"; folder.mkdir()
            media = root / "media"; media.mkdir()
            source = root / "source.wav"; source.touch()
            for key, value in {
                "sources": f"Source\t{source}\t0\t5\t0",
                "task": "full", "budget": "8", "transcribe_mode": "files",
                "engine": "basic_pitch",
            }.items():
                (folder / f"{key}.txt").write_text(value)
            scripts = []
            def cancel(cmd, request, env, logpath, **kwargs):
                self.assertEqual(request, folder)
                self.assertEqual(kwargs["timeout"], 3600)
                scripts.append(Path(cmd[1]))
                self.assertTrue(scripts[-1].is_file())
                (folder / "cancel").touch()
                raise pc.Cancelled()
            mock_bridge = types.SimpleNamespace(STUDIO=root, MEDIA=media, ROOT=root, write_state=bridge.write_state)
            with patch.object(tr, "stop_idle_studio"), patch.object(tr, "clip_audio", return_value=5), \
                 patch.object(bp, "basic_pitch_python", return_value=sys.executable), \
                 patch.object(bp, "run_child", side_effect=cancel):
                tr.run(folder, mock_bridge)
            state = (folder / "state.txt").read_text()
            self.assertIn("state=cancelled", state)
            self.assertNotIn("notes=", state)
            self.assertFalse(list(media.glob("*/combined.notes.tsv")))
            self.assertEqual(len(scripts), 1)
            self.assertFalse(scripts[0].exists())

    def test_pre_cancelled_jobs_do_not_start_studio_or_workers(self):
        for action in ("transcribe", "split_stems"):
            with self.subTest(action=action), tempfile.TemporaryDirectory() as td:
                folder = Path(td); (folder / "cancel").touch()
                with patch.object(tr, "run") as transcribe, patch.object(bridge, "_run_split_stems") as split:
                    bridge.run(folder, action)
                    transcribe.assert_not_called()
                    split.assert_not_called()
                self.assertIn("state=cancelled", (folder / "state.txt").read_text())
