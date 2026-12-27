import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import maintenance


class MaintenanceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name).resolve()
        self.root, self.script, self.media = maintenance.paths(self.home)
        self.root.mkdir(parents=True)
        (self.root / "bridge.py").write_text("fixture")
        (self.root / "Studio/models").mkdir(parents=True)
        (self.root / "Studio/models/model.gguf").write_text("fixture")
        self.script.parent.mkdir(parents=True)
        self.script.write_text("fixture")
        self.media.mkdir(parents=True)
        (self.home / ".Trash").mkdir()
        self.generated = self.media / ("YuE2_" + "a" * 32 + ".flac")
        self.generated.write_text("fixture, not audio")

    def test_plan_cleans_only_exact_generated_outputs(self):
        midi = self.media / ("YuE2_" + "a" * 32 + ".mid")
        midi.touch()
        for name in ("UMS_001.flac", "my track.wav", "YuE2_original.flac", "YuE2_" + "b" * 32 + ".wav"):
            (self.media / name).touch()
        (self.media / "Transcription_abc").mkdir()
        (self.media / "Stems_abc").mkdir()
        (self.media / ("YuE2_" + "c" * 32 + ".flac")).symlink_to(self.generated)
        self.assertEqual(maintenance.plan(self.home, "clean"), [self.generated, midi])
        self.assertTrue(self.generated.exists())

    def test_uninstall_includes_private_weights_not_exports_or_ums(self):
        ums = self.home / "Library/Application Support/YuE2 Studio"
        ums.mkdir()
        other_script = self.script.parent / "another.lua"
        other_script.touch()
        self.assertEqual(maintenance.plan(self.home, "uninstall"), [self.root, self.script])
        bundle = maintenance.move_to_trash(self.home, maintenance.plan(self.home, "uninstall"))
        self.assertFalse(self.root.exists())
        self.assertFalse(self.script.exists())
        self.assertTrue(self.generated.exists())
        self.assertTrue(ums.exists())
        self.assertTrue(other_script.exists())
        records = json.loads((bundle / "restore-map.json").read_text())
        self.assertEqual(records[0]["original"], str(self.root))
        self.assertTrue((bundle / records[0]["in_trash"] / "Studio/models/model.gguf").exists())

    def test_cleanup_rollback_if_second_move_fails(self):
        midi = self.media / ("YuE2_" + "a" * 32 + ".mid")
        midi.touch()
        import os
        real_rename = os.rename
        def fail_second(src, dst):
            if src == midi:
                raise PermissionError("fixture")
            real_rename(src, dst)
        with patch.object(maintenance.os, "rename", side_effect=fail_second):
            with self.assertRaises(PermissionError):
                maintenance.move_to_trash(self.home, [self.generated, midi])
        self.assertTrue(self.generated.exists())
        self.assertTrue(midi.exists())
        self.assertEqual(list((self.home / ".Trash").iterdir()), [])

    def test_clean_moves_actual_file_and_maps_origin(self):
        bundle = maintenance.move_to_trash(self.home, [self.generated])
        self.assertFalse(self.generated.exists())
        entry = json.loads((bundle / "restore-map.json").read_text())[0]
        self.assertEqual(entry["original"], str(self.generated))
        self.assertEqual((bundle / entry["in_trash"]).read_text(), "fixture, not audio")

    def test_rejects_redirected_installation(self):
        self.root.rename(self.home / "other")
        self.root.symlink_to(self.home / "other", target_is_directory=True)
        with self.assertRaises(RuntimeError):
            maintenance.plan(self.home, "uninstall")

    def test_active_request_lock_blocks(self):
        with maintenance.maintenance_lock(self.root):
            with self.assertRaises(RuntimeError):
                with maintenance.maintenance_lock(self.root):
                    self.fail("must not obtain second lock")

    def test_reaper_running_blocks_before_stopping_studio(self):
        with patch.object(maintenance, "process_commands", return_value=[
                "/Applications/Audio/REAPER.app/Contents/MacOS/REAPER"]):
            with self.assertRaisesRegex(RuntimeError, "Quit REAPER"):
                maintenance.prepare_idle(self.root, "uninstall")

    def test_ums_process_not_a_match(self):
        self.assertFalse(maintenance.reaper_running(["/Applications/AI/YuE2 Studio.app/Contents/MacOS/YuE2-Studio"]))


if __name__ == "__main__":
    unittest.main()
