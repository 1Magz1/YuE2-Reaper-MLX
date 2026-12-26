"""Regression tests for unique stem exports, using inert file fixtures."""
import json
import os
import shutil
import struct
import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import patch

import bridge
import stem_separation
import transcription
from process_control import Cancelled


class StemExportTests(unittest.TestCase):
    def test_both_workflows_reuse_the_same_checkpoint_cache(self):
        from types import SimpleNamespace
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            home=root/"home"; home.mkdir()
            legacy=root/"separation-cache/hub/checkpoints"; legacy.mkdir(parents=True)
            cache=home/".cache/torch"
            checkpoints=cache/"hub/checkpoints"; checkpoints.mkdir(parents=True)
            reused=legacy/"955717e8-8726e21a.th"; reused.write_bytes(b"legacy checkpoint fixture")
            existing=legacy/"5c90dfd2-34c22ccb.th"; existing.write_bytes(b"old fixture")
            (checkpoints/existing.name).write_bytes(b"existing canonical fixture")
            (legacy/"unrelated.th").touch()
            requested_env={"HOME":str(home),"PATH":"/usr/bin","HF_HUB_OFFLINE":"1"}
            request=root/"request"; request.mkdir()
            source=root/"source.wav"; source.touch()
            exe=root/"separation/bin/python"; exe.parent.mkdir(parents=True); exe.touch()
            for key,value in {"source":str(source),"model":"htdemucs","n_stems":"2",
                              "two_stems":"bass","segment":"7"}.items():
                (request/f"{key}.txt").write_text(value)
            def fake_separator(input_path, output, model, count, target, segment, env, *args):
                self.assertEqual(env["TORCH_HOME"],str(cache.resolve()))
                self.assertNotIn("HF_HUB_OFFLINE",env)
                return {"bass":output/"bass.wav","no_bass":output/"no_bass.wav"}
            with patch.dict(os.environ,requested_env,clear=True), patch.object(bridge,"ROOT",root), \
                 patch.object(bridge,"MEDIA",root/"media"), \
                 patch.object(stem_separation,"separate_mix",side_effect=fake_separator) as split:
                bridge.run(request,"split_stems")
                split.assert_called_once()
            fake_bridge=SimpleNamespace(ROOT=root,write_state=bridge.write_state)
            with patch.object(transcription,"run_child") as child:
                transcription.separate(None,source,request,root/"out",requested_env,fake_bridge,8)
                env=child.call_args.args[2]
                self.assertEqual(env["TORCH_HOME"],str(cache.resolve()))
                self.assertNotIn("HF_HUB_OFFLINE",env)
            self.assertTrue(os.path.samefile(reused,checkpoints/reused.name))
            self.assertEqual(existing.read_bytes(),b"old fixture")
            self.assertEqual((checkpoints/existing.name).read_bytes(),b"existing canonical fixture")
            self.assertFalse((checkpoints/"unrelated.th").exists())
            self.assertEqual(requested_env["HF_HUB_OFFLINE"],"1","input env not mutated")

    def test_custom_torch_cache_settings_are_respected(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            env={"HOME":str(root),"XDG_CACHE_HOME":str(root/"xdg")}
            self.assertEqual(stem_separation.separator_environment(env,root)["TORCH_HOME"],str((root/"xdg/torch").resolve()))
            env["TORCH_HOME"]=str(root/"custom")
            self.assertEqual(stem_separation.separator_environment(env,root)["TORCH_HOME"],str((root/"custom").resolve()))

    def test_segment_limits_are_applied_to_demucs_arguments(self):
        from unittest.mock import Mock
        for model,maximum in (("htdemucs",7),("htdemucs_ft",7),("htdemucs_6s",7),
                              ("mdx_q",30),("mdx_extra_q",30)):
            for requested,expected in ((1,1),(5,5),(7,7),(30,maximum),(999,maximum),(0,7),(-3,7),(None,7)):
                with self.subTest(model=model,requested=requested), tempfile.TemporaryDirectory() as td:
                    root=Path(td)
                    output=root/"out"
                    def fake_demucs(cmd,*args,**kwargs):
                        self.assertEqual(cmd[cmd.index("--segment")+1],str(expected))
                        self.assertIsNone(kwargs["timeout"],"segment does not set a duration timeout")
                        path=output/model/"source"; path.mkdir(parents=True)
                        for name in ("bass","no_bass"):
                            (path/f"{name}.wav").touch()
                    with patch.object(stem_separation,"find_demucs",return_value=["demucs"]), \
                         patch.object(stem_separation,"run_child",side_effect=fake_demucs):
                        stem_separation.separate_mix(root/"source.wav",output,model,2,"bass",
                            requested,{},root,Mock())

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg unavailable")
    def test_selected_item_uses_only_its_audio_region(self):
        # Non-musical PCM fixture: three constant sample blocks, middle block selected.
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            request=root/"request"; request.mkdir()
            source=root/"whole mix.wav"
            with wave.open(str(source),"wb") as wav:
                wav.setparams((1,2,8000,0,"NONE","not compressed"))
                wav.writeframes(struct.pack("<8000h", *([0]*2000+[1234]*4000+[-1000]*2000)))
            for key,value in {"sources":f"Selected\t{source}\t0.25\t0.5\t4.0",
                    "model":"htdemucs", "n_stems":"2", "two_stems":"bass", "segment":"7"}.items():
                (request/f"{key}.txt").write_text(value)
            original=source.read_bytes()
            def fake_separator(input_path, output, *args):
                self.assertEqual(Path(input_path),request/"selected_clip.wav")
                self.assertTrue(output.name.startswith("Stems_whole mix_"))
                with wave.open(input_path,"rb") as wav:
                    self.assertEqual(wav.getnframes(),4000)
                    self.assertEqual(wav.getframerate(),8000)
                    self.assertEqual(wav.readframes(4000),struct.pack("<h",1234)*4000)
                result={}
                for name in ("bass","no_bass"):
                    result[name]=output/f"{name}.wav"
                    result[name].touch()
                return result
            with patch.object(bridge,"ROOT",root), patch.object(bridge,"MEDIA",root/"media"), \
                 patch.object(stem_separation,"separate_mix",side_effect=fake_separator) as separate:
                bridge.run(request,"split_stems")
                separate.assert_called_once()
            state=dict(line.split("=",1) for line in (request/"state.txt").read_text().splitlines())
            self.assertEqual(state["state"],"done")
            self.assertEqual(set(json.loads(state["stems_json"])),{"bass","no_bass"})
            self.assertEqual(source.read_bytes(),original)

    def test_cancel_during_item_crop_never_launches_separator(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            request=root/"request"; request.mkdir()
            source=root/"source.wav"; source.touch()
            for key,value in {"sources":f"Selected\t{source}\t1\t2\t0", "model":"htdemucs",
                    "n_stems":"4", "two_stems":"vocals", "segment":"7"}.items():
                (request/f"{key}.txt").write_text(value)
            with patch.object(bridge,"ROOT",root), patch.object(bridge,"MEDIA",root/"media"), \
                 patch.object(transcription,"clip_audio",side_effect=Cancelled), \
                 patch.object(stem_separation,"separate_mix") as separate:
                bridge.run(request,"split_stems")
                separate.assert_not_called()
            self.assertIn("state=cancelled",(request/"state.txt").read_text())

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
