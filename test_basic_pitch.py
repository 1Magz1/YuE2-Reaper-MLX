"""Offline tests of the Basic Pitch 0.4.0 adapter, without model inference."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import basic_pitch_transcribe as bp


class BasicPitchTests(unittest.TestCase):
    def test_missing_environment_has_install_instruction(self):
        with tempfile.TemporaryDirectory() as td:
            with patch.object(bp, "__file__", str(Path(td) / "basic_pitch_transcribe.py")):
                with self.assertRaisesRegex(RuntimeError, "Install_Basic_Pitch.command"):
                    bp.basic_pitch_python()
                self.assertFalse(bp.is_available({}))

    def test_python_selected_from_dedicated_environment(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td).resolve()
            python = root / "basic_pitch_env/bin/python"
            python.parent.mkdir(parents=True)
            python.symlink_to(sys.executable)
            with patch.object(bp, "__file__", str(root / "basic_pitch_transcribe.py")):
                self.assertEqual(bp.basic_pitch_python(), str(python))

    def test_probe_rejects_failed_import(self):
        with patch.object(bp, "basic_pitch_python", return_value=sys.executable):
            with patch.object(bp.subprocess, "run", side_effect=subprocess.CalledProcessError(1, "python")) as run:
                self.assertFalse(bp.is_available({}))
                self.assertTrue(run.call_args.kwargs["check"])

    def test_predict_compatibility_and_pitch_bend_toggle(self):
        # Fake package with the real 0.4.0 predict signature. Its output is
        # diagnostic JSON, not musical material or a model.
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            package = root / "basic_pitch"
            package.mkdir()
            (package / "__init__.py").write_text("ICASSP_2022_MODEL_PATH = 'mock-model'\n")
            (package / "inference.py").write_text(
                "import json\n"
                "class Instrument:\n"
                "    def __init__(self): self.pitch_bends = [1]\n"
                "class Midi:\n"
                "    def __init__(self, params):\n"
                "        self.instruments = [Instrument()]\n"
                "        self.params = params\n"
                "    def write(self, path):\n"
                "        with open(path, 'w') as f:\n"
                "            json.dump(dict(self.params, bends=self.instruments[0].pitch_bends), f)\n"
                "def predict(audio_path, model_or_model_path, onset_threshold, frame_threshold,\n"
                "            minimum_note_length, minimum_frequency, maximum_frequency,\n"
                "            multiple_pitch_bends, melodia_trick, midi_tempo):\n"
                "    return None, Midi(locals()), []\n"
            )
            env = dict(os.environ, PYTHONPATH=str(root), PYTHONDONTWRITEBYTECODE="1")
            with patch.object(bp, "basic_pitch_python", return_value=sys.executable):
                for enabled in (False, True):
                    with self.subTest(pitch_bends=enabled):
                        path = bp.transcribe_with_basic_pitch(
                            root / "input.wav", root / str(enabled), env,
                            min_note_length_ms=127.7, min_freq=40.0, max_freq=1200.0,
                            include_pitch_bends=enabled, multiple_pitch_bends=True,
                            midi_tempo=110.0,
                        )
                        data = json.loads(path.read_text())
                        self.assertEqual(data["minimum_note_length"], 127.7)
                        self.assertEqual(data["minimum_frequency"], 40.0)
                        self.assertEqual(data["maximum_frequency"], 1200.0)
                        self.assertEqual(data["midi_tempo"], 110.0)
                        self.assertEqual(data["multiple_pitch_bends"], enabled)
                        self.assertEqual(data["bends"], [1] if enabled else [])


if __name__ == "__main__":
    unittest.main()
