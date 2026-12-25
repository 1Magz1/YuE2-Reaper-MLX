"""Transport/parser tests with mock API and isolated test events; no music generation."""
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch
import bridge
import midi_export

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
