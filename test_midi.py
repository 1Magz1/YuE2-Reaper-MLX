"""Transport/parser tests with mock API and isolated test events; no music generation."""
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch
import bridge
import midi_export
import transcription

def control_fixture():
    # Two isolated note events and diagnostic CC/bend values on two channels.
    track=(b"\x00\xb0\x01\x50\x00\xe0\x00\x40"
           b"\x00\x90\x3c\x40\x00\x91\x3d\x40\x00\xb1\x02\x21"
           b"\x81\x70\xff\x51\x03\x0f\x42\x40"
           b"\x81\x70\xe0\x7f\x7f\x00\x00\x40"
           b"\x81\x70\x80\x3c\x00\x00\x81\x3d\x00"
           b"\x00\xe0\x00\x00\x00\xff\x2f\x00")
    return b"MThd"+struct.pack(">IHHH",6,0,1,480)+b"MTrk"+struct.pack(">I",len(track))+track

class MidiTests(unittest.TestCase):
    def test_final_event_only(self):
        self.assertIsNone(bridge.final_abc({"type":"abc","partial":True,"text":"incomplete"}))
        self.assertEqual(bridge.final_abc({"type":"abc","partial":False,"text":"score"}),"score")
        self.assertIsNone(bridge.final_abc({"type":"stage","partial":False,"text":"score"}))

    def test_smf_note_timing(self):
        # One isolated note test event (not a melody). No file distributed.
        track=b"\x00\xff\x03\x04Test"+b"\x00\x90\x3c\x40"+b"\x83\x60\x80\x3c\x00"+b"\x00\xff\x2f\x00"
        raw=b"MThd"+struct.pack(">IHHH",6,0,1,480)+b"MTrk"+struct.pack(">I",len(track))+track
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/"fixture.mid"
            path.write_bytes(raw)
            div,rows=midi_export.note_tracks(path)
            self.assertEqual(div,480)
            self.assertEqual(rows,[("Test",[(0,480,0,60,64)],480)])

    def test_no_notes_rejected(self):
        track=b"\x00\xff\x2f\x00"
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/"fixture.mid"
            path.write_bytes(b"MThd"+struct.pack(">IHHH",6,0,1,480)+b"MTrk"+struct.pack(">I",len(track))+track)
            with self.assertRaisesRegex(ValueError,"no explicit"):
                midi_export.note_tracks(path)

    def test_control_events_keep_channel_bytes_and_time(self):
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/"fixture.mid";path.write_bytes(control_fixture())
            div,rows,tempos=midi_export.note_tracks(path,include_tempo=True,include_controls=True)
            self.assertEqual(div,480)
            self.assertEqual(tempos,[(240,1000000)])
            self.assertEqual(rows[0][3],[(0,176,0,1,80),(0,224,0,0,64),
                                        (480,224,0,127,127),(480,224,0,0,64),(720,224,0,0,0)])
            self.assertEqual(rows[1][3],[(0,176,1,2,33)])
            timed=transcription.timed_rows(path,"Source",2.5,1.0)
            self.assertEqual(timed[0][3],[(0.0,1.0,0,60,64)])
            self.assertEqual(timed[0][4],[(0.0,176,0,1,80),(0.0,224,0,0,64),
                                         (0.75,224,0,127,127),(0.75,224,0,0,64)])
            manifest=Path(td)/"manifest.tsv"
            transcription.write_manifest(manifest,timed)
            self.assertIn("C\t0.750000000\t224\t0\t127\t127\n",manifest.read_text())
            self.assertNotIn("C\t1.250000000",manifest.read_text())

    def test_ppq_export_contains_controls(self):
        with tempfile.TemporaryDirectory() as td:
            folder=Path(td);out=folder/"out"
            def fake_converter(args,**kwargs):
                Path(args[-1]).write_bytes(control_fixture())
                return type("Result",(),{"returncode":0,"stdout":"","stderr":""})()
            with patch.object(midi_export,"converter",return_value="abc2midi"), \
                 patch.object(midi_export.subprocess,"run",side_effect=fake_converter):
                result=midi_export.export("K:C\n",out,"a"*32,folder)
            manifest=Path(result["notes"]).read_text()
            self.assertIn("PPQ\t480\n",manifest)
            self.assertIn("C\t480\t224\t0\t127\t127\n",manifest)
            self.assertIn("C\t0\t176\t1\t2\t33\n",manifest)
            self.assertEqual(Path(result["midi"]).read_bytes(),control_fixture())

    def test_early_midi_saves_before_cancel(self):
        ID="c"*32
        with tempfile.TemporaryDirectory() as td:
            folder=Path(td)
            for k,v in dict(output="midi",style="test",lyrics="[Intro]",title="test",preset="fast",cot="full",budget="8",low="on",seed="").items():
                (folder/(k+".txt")).write_text(v)
            calls=[]
            score={"type":"abc","partial":False,"text":"mock-complete-score"}
            def req(path,method="GET",payload=None):
                if path=="/api/jobs":
                    return {"job":{"id":ID,"status":"running","progress":score}}
                if path.endswith("/cancel"):
                    calls.append("cancel"); return {}
                return {"job":{"id":ID,"status":"cancelled"}}
            def exp(*args):
                calls.append("export")
                return {"midi":"mock.mid","notes":"mock.tsv","abc":"mock.abc","tracks":1}
            with patch.object(bridge,"ensure_server",return_value={"models":{"present":True}}), patch.object(bridge,"configure"),patch.object(bridge,"request",side_effect=req),patch.object(bridge,"watch_score"),patch.object(bridge.time,"sleep"),patch.object(midi_export,"converter"),patch.object(midi_export,"export",side_effect=exp):
                bridge.run(folder,"generate")
            self.assertEqual(calls,["export","cancel"])
            self.assertIn("state=done",(folder/"state.txt").read_text())
            self.assertIn("midi=mock.mid",(folder/"state.txt").read_text())

    def test_midi_final_fallback(self):
        ID="d"*32
        with tempfile.TemporaryDirectory() as td:
            folder=Path(td)
            (folder/"output.txt").write_text("midi")
            (folder/"job.txt").write_text(ID)
            job={"job":{"id":ID,"status":"done"}}
            with patch.object(bridge,"ensure_server",return_value={}),patch.object(bridge,"request",return_value=job),patch.object(bridge,"fetch_score",return_value="mock-score"),patch.object(midi_export,"converter"),patch.object(midi_export,"export",return_value={"midi":"ok.mid","notes":"ok.tsv","abc":"ok.abc","tracks":2}),patch.object(bridge,"download") as download:
                bridge.run(folder,"recover"); download.assert_not_called()
            self.assertIn("state=done",(folder/"state.txt").read_text())

if __name__=="__main__": unittest.main()
