"""Offline integration contract tests with mocked subprocesses and isolated MIDI events."""
import fcntl
import json
import os
from pathlib import Path
import struct
import sys
import tempfile
import types
import unittest
from unittest.mock import patch
import bridge
import transcription as tr

def midi_fixture(path):
    # Single isolated note + tempo; no composed music, only a parser fixture.
    meta=b"\x00\xff\x51\x03\x0f\x42\x40" # 1 second per quarter
    notes=b"\x00\x90\x3c\x40\x83\x60\x80\x3c\x00"
    chunk=meta+notes+b"\x00\xff\x2f\x00"
    path.write_bytes(b"MThd"+struct.pack(">IHHH",6,0,1,480)+b"MTrk"+struct.pack(">I",len(chunk))+chunk)

class TranscriptionTests(unittest.TestCase):
    def test_tempo_map(self):
        fn=tr.tick_converter(480,[(0,500000),(480,1000000)])
        self.assertEqual(fn(480),.5)
        self.assertEqual(fn(960),1.5)

    def test_timed_rows(self):
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/"note.mid"; midi_fixture(path)
            rows=tr.timed_rows(path,"Bass",2.5,.75)
            self.assertEqual(len(rows),1)
            self.assertEqual(rows[0][1:3],(2.5,.75))
            self.assertEqual(rows[0][3],[(0,.75,0,60,64)])
            manifest=Path(td)/"manifest.tsv";tr.write_manifest(manifest,rows)
            self.assertIn("SECONDS\nTRACK\tBass | Voice 1\t0.750000000\t2.500000000",manifest.read_text())

    def test_cli_args(self):
        args=tr.build_cli(Path("mlx-yue"),"--cache-dir --offline",Path("input.wav"),Path("out"),"full",8,Path("studio"))
        self.assertIn("--offline",args)
        self.assertIn("--memory-budget-gib",args)
        self.assertIn(Path("studio/models/hf-cache"),args)
        self.assertNotIn("generate",args)

    def test_build_cli_uses_relaxed_runner(self):
        studio=Path("/Users/example/Library/Application Support/YuE2 REAPER/Studio")
        exe=studio/".venv/bin/mlx-yue"
        args=tr.build_cli(exe,"--cache-dir",Path("in.wav"),Path("out"),"melody-full",8,studio)
        self.assertEqual(args[0],studio/".venv/bin/python")
        self.assertEqual(args[1],studio.parent/"transcribe_runner.py")
        self.assertEqual(args[args.index("--task")+1],"melody-full")
        self.assertIn("--offline",args)

    def test_gpu_lock_detection(self):
        with tempfile.TemporaryDirectory() as td:
            lock=Path(td)/"lyra-gpu.lock"
            with patch.object(tr,"gpu_lock_path",return_value=lock):
                self.assertTrue(tr.gpu_lock_free())
                fd=os.open(lock,os.O_CREAT|os.O_RDWR,0o600)
                try:
                    fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
                    self.assertFalse(tr.gpu_lock_free())
                    with patch.object(tr.time,"sleep"):
                        self.assertFalse(tr.wait_for_gpu(.05))
                finally:
                    os.close(fd)
                self.assertTrue(tr.wait_for_gpu(1))

    def test_stopped_server_waits_for_gpu_lock(self):
        with patch.object(tr,"available_port",return_value=True),patch.object(tr,"wait_for_gpu",return_value=False):
            with self.assertRaisesRegex(RuntimeError,"GPU process"):
                tr.stop_idle_studio(types.SimpleNamespace())

    def test_child_error_includes_last_log_line(self):
        with tempfile.TemporaryDirectory() as td:
            folder=Path(td);log=folder/"child.log"
            with self.assertRaisesRegex(RuntimeError,"MemoryError: simulated pressure"):
                tr.run_child([sys.executable,"-c","import sys; print('progress'); print('MemoryError: simulated pressure', file=sys.stderr); sys.exit(2)"],folder,None,log)

    def test_transient_failure_retried_once(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);folder=root/"req";folder.mkdir();media=root/"media";media.mkdir()
            src=root/"lead.wav";src.touch()
            (folder/"sources.txt").write_text(f"Lead\t{src}\t0\t8\t0")
            (folder/"task.txt").write_text("melody-full");(folder/"budget.txt").write_text("8");(folder/"transcribe_mode.txt").write_text("files")
            mock_bridge=types.SimpleNamespace(STUDIO=root,MEDIA=media,ROOT=root,write_state=bridge.write_state)
            calls=[]
            def child(args,*a,**kw):
                calls.append(args);out=Path(args[args.index("--output")+1])
                if len(calls)==1:
                    raise RuntimeError("Process failed (2): RuntimeError: Another Lyra process owns the GPU; run workloads serially")
                midi_fixture(out/"score.mid")
            with patch.object(tr,"check_cli",return_value=(Path("mlx-yue"),"--cache-dir")),patch.object(tr,"stop_idle_studio"),patch.object(tr,"wait_for_gpu",return_value=True),patch.object(tr,"clip_audio",return_value=8),patch.object(tr.time,"sleep"),patch.object(tr,"run_child",side_effect=child):
                tr.run(folder,mock_bridge)
            self.assertEqual(len(calls),2)
            self.assertIn("state=done",(folder/"state.txt").read_text())

    def test_two_sources_sequential(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);folder=root/"req";folder.mkdir()
            media=root/"media";media.mkdir()
            for n in ("bass.wav","lead.wav"): (root/n).touch()
            (folder/"sources.txt").write_text(f"Bass\t{root/'bass.wav'}\t0\t8\t0\nLead\t{root/'lead.wav'}\t0\t8\t4")
            (folder/"task.txt").write_text("full")
            (folder/"budget.txt").write_text("8")
            (folder/"transcribe_mode.txt").write_text("files")
            mock_bridge=types.SimpleNamespace(STUDIO=root,MEDIA=media,ROOT=root,write_state=bridge.write_state)
            calls=[]
            def child(args,*a,**kw):
                out=Path(args[args.index("--output")+1]);calls.append(out.name);midi_fixture(out/"score.mid")
            with patch.object(tr,"check_cli",return_value=(Path("mlx-yue"),"--cache-dir")),patch.object(tr,"stop_idle_studio"),patch.object(tr,"wait_for_gpu",return_value=True),patch.object(tr,"clip_audio",return_value=8),patch.object(tr,"run_child",side_effect=child):
                tr.run(folder,mock_bridge)
            self.assertEqual(len(calls),2)
            state=(folder/"state.txt").read_text()
            self.assertIn("state=done",state);self.assertIn("tracks=2",state)
            manifest=next(media.glob("*/combined.notes.tsv")).read_text()
            self.assertIn("Bass | Voice 1\t8.000000000\t0.000000000",manifest)
            self.assertIn("Lead | Voice 1\t8.000000000\t4.000000000",manifest)

    def test_long_sources_reach_transcription_in_all_modes(self):
        # Mock external programs, but exercise the actual crop/dispatch code
        # with lengths above both of the former media-duration limits.
        for mode in ("files", "items", "split"):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as td:
                root=Path(td);folder=root/"req";folder.mkdir()
                media=root/"media";media.mkdir()
                src=root/"source.wav";src.touch()
                offset,length,anchor=(0,0,0) if mode=="files" else (15,480,6)
                expected=900 if mode=="files" else length
                (folder/"sources.txt").write_text(f"Source\t{src}\t{offset}\t{length}\t{anchor}")
                (folder/"task.txt").write_text("full")
                (folder/"budget.txt").write_text("8")
                (folder/"transcribe_mode.txt").write_text(mode)
                mock_bridge=types.SimpleNamespace(STUDIO=root,MEDIA=media,ROOT=root,write_state=bridge.write_state)
                crops=[]
                def child(args,*a,**kw):
                    if args[0]=="ffmpeg":
                        crops.append((args,kw))
                        Path(args[-1]).touch()
                    else:
                        midi_fixture(Path(args[args.index("--output")+1])/"score.mid")
                def separate(source,clip,folder,out,env,bridge,budget):
                    dest=out/"htdemucs"/clip.stem;dest.mkdir(parents=True)
                    for name in ("bass","vocals","other","drums"):
                        (dest/f"{name}.wav").touch()
                    return dest
                with patch.object(tr,"check_cli",return_value=(Path("mlx-yue"),"--cache-dir")), \
                     patch.object(tr,"stop_idle_studio"),patch.object(tr,"wait_for_gpu",return_value=True), \
                     patch.object(tr,"find_tool",side_effect=lambda name,env:name), \
                     patch.object(tr.subprocess,"run",return_value=types.SimpleNamespace(stdout='{"format":{"duration":"900"}}')), \
                     patch.object(tr,"run_child",side_effect=child),patch.object(tr,"separate",side_effect=separate) as separator:
                    tr.run(folder,mock_bridge)
                self.assertEqual(len(crops),1)
                cmd,kwargs=crops[0]
                self.assertEqual(float(cmd[cmd.index("-ss")+1]),offset)
                self.assertEqual(float(cmd[cmd.index("-t")+1]),expected)
                self.assertEqual(kwargs["timeout"],180)  # process timeout, not audio duration
                self.assertEqual(separator.call_count,1 if mode=="split" else 0)
                self.assertIn("state=done",(folder/"state.txt").read_text())
                manifest=next(media.glob("*/combined.notes.tsv")).read_text()
                label="bass" if mode=="split" else "Source"
                self.assertIn(f"TRACK\t{label} | Voice 1\t{expected:.9f}\t{anchor:.9f}",manifest)

    def test_long_crop_outside_source_is_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            folder=Path(td)
            src=tr.Source(folder/"source.wav","Source",200,800,0)
            with patch.object(tr,"find_tool",side_effect=lambda name,env:name), \
                 patch.object(tr.subprocess,"run",return_value=types.SimpleNamespace(stdout='{"format":{"duration":"900"}}')), \
                 patch.object(tr,"run_child") as child:
                with self.assertRaisesRegex(RuntimeError,"Invalid crop"):
                    tr.clip_audio(src,folder/"clip.wav",folder,{},folder/"log")
                child.assert_not_called()

    def test_sources_reject_negative_crop(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/"manifest.txt"
            p.write_text("bad\t/tmp/foo.wav\t-1\t0\t0")
            with self.assertRaisesRegex(ValueError,"Invalid source time"): tr.sources_from_file(p)

    def test_cancel_before_child(self):
        with tempfile.TemporaryDirectory() as td:
            folder=Path(td);(folder/"cancel").touch()
            with patch.object(tr.subprocess,"Popen") as popen:
                with self.assertRaises(tr.Cancelled):tr.run_child(["no-execution"],folder,{},folder/"log")
                popen.assert_not_called()

if __name__=="__main__": unittest.main()
