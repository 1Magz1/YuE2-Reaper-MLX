"""Regression tests for unique stem exports, using inert file fixtures."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import bridge
import stem_separation
from process_control import Cancelled


class StemExportTests(unittest.TestCase):
    def test_model_modes_and_two_stem_targets(self):
        from unittest.mock import Mock
        for model in stem_separation.MODELS:
            native = ("vocals", "drums", "bass", "other")
            if model == "htdemucs_6s":
                native += ("piano", "guitar")
            # Legacy mismatched counts are normalized to the actual model output.
            for count in (4, 6):
                self.assertEqual(stem_separation.stem_names(model, count), native)
            for target in (*native, "no_vocals"):
                with self.subTest(model=model, target=target), tempfile.TemporaryDirectory() as td:
                    root = Path(td)
                    output = root / "out"
                    actual = "vocals" if target == "no_vocals" else target
                    expected = (actual, "no_" + actual)
                    def fake_demucs(cmd, *args, **kwargs):
                        self.assertEqual(cmd[cmd.index("--two-stems") + 1], actual)
                        stem_dir = output / model / "source"
                        stem_dir.mkdir(parents=True)
                        for name in expected:
                            (stem_dir / f"{name}.wav").touch()
                    with patch.object(stem_separation, "find_demucs", return_value=["demucs"]), \
                         patch.object(stem_separation, "run_child", side_effect=fake_demucs):
                        result = stem_separation.separate_mix(root / "source.wav", output,
                            model, 2, target, 7, {}, root, Mock())
                    self.assertEqual(tuple(result), expected)
        with self.assertRaisesRegex(ValueError, "not available"):
            stem_separation.stem_names("htdemucs", 2, "guitar")

    def test_incomplete_split_is_not_reported_as_success(self):
        from unittest.mock import Mock
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            output = root / "out"
            def partial(*args, **kwargs):
                path = output / "htdemucs" / "source"
                path.mkdir(parents=True)
                (path / "bass.wav").touch()
            with patch.object(stem_separation, "find_demucs", return_value=["demucs"]), \
                 patch.object(stem_separation, "run_child", side_effect=partial):
                with self.assertRaisesRegex(RuntimeError, "no_bass"):
                    stem_separation.separate_mix(root / "source.wav", output,
                        "htdemucs", 2, "bass", 7, {}, root, Mock())

    def test_repeated_and_same_named_sources_never_overwrite_wavs(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            media = root / "media"
            filename = "Микс.wav"
            sources = [root / "album-a" / filename, root / "album-b" / filename]
            for source in sources:
                source.parent.mkdir()
                source.touch()
            legacy = media / "Stems_Микс" / "htdemucs" / "Микс" / "bass.wav"
            legacy.parent.mkdir(parents=True)
            legacy.write_bytes(b"legacy")
            runs = []

            def fake_demucs(cmd, folder, env, logpath, **kwargs):
                output = Path(cmd[cmd.index("--out") + 1])
                model = cmd[cmd.index("-n") + 1]
                stem_dir = output / model / Path(cmd[-1]).stem
                stem_dir.mkdir(parents=True)
                runs.append(output)
                for name in ("vocals", "drums", "bass", "other"):
                    (stem_dir / f"{name}.wav").write_bytes(f"run {len(runs)} {name}".encode())
                    if len(runs) == 4:
                        (folder / "cancel").touch()
                        raise Cancelled()

            snapshots = []
            with patch.object(bridge, "ROOT", root), patch.object(bridge, "MEDIA", media), \
                 patch.object(bridge, "STUDIO", root / "Studio"), \
                 patch.object(stem_separation, "find_demucs", return_value=["demucs"]), \
                 patch.object(stem_separation, "run_child", side_effect=fake_demucs):
                for index, source in enumerate((sources[0], sources[0], sources[1], sources[0]), 1):
                    request = root / f"request-{index}"
                    request.mkdir()
                    for key, value in {
                        "source": str(source), "model": "htdemucs", "n_stems": "4",
                        "two_stems": "vocals", "segment": "7",
                    }.items():
                        (request / f"{key}.txt").write_text(value)
                    bridge.run(request, "split_stems")
                    state = dict(line.split("=", 1) for line in
                                 (request / "state.txt").read_text().splitlines())
                    output = Path(state["export_dir"])
                    self.assertEqual(output, runs[-1])
                    self.assertEqual(output.parent, media)
                    self.assertTrue(output.name.startswith("Stems_Микс_"))
                    if index == 4:
                        self.assertEqual(state["state"], "cancelled")
                        self.assertNotIn("stems_json", state)
                        self.assertTrue(any(output.rglob("*.wav")))
                    else:
                        self.assertEqual(state["state"], "done")
                        stems = json.loads(state["stems_json"])
                        self.assertEqual(len(stems), 4)
                        for name, path in stems.items():
                            path = Path(path)
                            self.assertTrue(path.is_relative_to(output))
                            content = f"run {index} {name}".encode()
                            self.assertEqual(path.read_bytes(), content)
                            snapshots.append((path, content))
                    for path, content in snapshots:
                        self.assertEqual(path.read_bytes(), content)
                    self.assertEqual(legacy.read_bytes(), b"legacy")
            self.assertEqual(len(set(runs)), 4)

    def test_long_unicode_folder_names_are_valid_and_unique(self):
        with tempfile.TemporaryDirectory() as td:
            media = Path(td) / "media"
            source = "🎵" * 100 + ".wav"
            first = bridge.new_stem_output(media, source)
            second = bridge.new_stem_output(media, source)
            self.assertNotEqual(first, second)
            for path in (first, second):
                self.assertTrue(path.is_dir())
                self.assertTrue(path.name.startswith("Stems_🎵"))
                self.assertLessEqual(len(path.name.encode("utf-8")), 255)
