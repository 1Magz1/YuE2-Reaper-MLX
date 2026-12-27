"""UMS catalogue and installation contract tests; no real downloads or model execution."""
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import bridge


class CatalogueTests(unittest.TestCase):
    def test_catalogue_keeps_mlx_untouched(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            replies = [{"serverInfo": {"name": "UMS"}},
                       {"structuredContent": {"ready": True}},
                       {"content": [{"type": "text", "text": json.dumps({"profiles": [
                           {"engine": "native", "model": "test", "family": "test_family",
                            "title": "Test", "engine_title": "Native", "variant": "Q8",
                            "ready": False, "installable": True, "missing_bytes": 123}
                       ]})}]}]
            with patch.object(bridge, "ROOT", folder), \
                 patch.object(bridge, "ums_rpc", side_effect=replies) as rpc, \
                 patch.object(bridge, "ums_read_extra_catalogues", return_value=([], [])), \
                 patch.object(bridge, "ensure_server", side_effect=AssertionError("MLX called")):
                bridge.run(folder, "ums_catalogue")
            self.assertEqual([c.args[0] for c in rpc.call_args_list],
                             ["initialize", "tools/call", "tools/call"])
            self.assertEqual(rpc.call_args_list[2].args[1]["name"], "music_recipe_list")
            catalogue = json.loads((folder / "model_catalog.json").read_text())
            self.assertEqual(catalogue["catalogue"]["profiles"][0]["model"], "test")
            self.assertIn("state=done", (folder / "state.txt").read_text())
            self.assertEqual((folder / "ums_profiles.tsv").read_text(),
                             "native\ttest\ttest_family\tTest\tNative\tQ8\t0\t1\t123\n")
            self.assertIn("ums_catalogue=1", (folder / "state.txt").read_text())

    def test_invalid_refresh_keeps_snapshot(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            cache = folder / "ums_profiles.tsv"
            cache.write_text("previous")
            replies = [{"serverInfo": {}}, {"structuredContent": {}},
                       {"structuredContent": {"profiles": [{"engine": "missing"}]}}]
            with patch.object(bridge, "ROOT", folder), \
                 patch.object(bridge, "ums_rpc", side_effect=replies):
                with self.assertRaises(RuntimeError):
                    bridge.run(folder, "ums_catalogue")
            self.assertEqual(cache.read_text(), "previous")

    def test_tool_error_is_not_success(self):
        with patch.object(bridge, "ums_rpc", return_value={"isError": True, "content": []}):
            with self.assertRaises(RuntimeError):
                bridge.ums_read_tool("music_recipe_list", 3)

    def test_no_mutating_tool_allowed(self):
        with patch.object(bridge, "ums_rpc") as rpc:
            with self.assertRaises(ValueError):
                bridge.ums_read_tool("music_recipe_install", 3)
            rpc.assert_not_called()

    def test_cancel_does_not_contact_ums(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "cancel").touch()
            with patch.object(bridge, "ums_rpc") as rpc:
                bridge.run(folder, "ums_catalogue")
            rpc.assert_not_called()
            self.assertIn("state=cancelled", (folder / "state.txt").read_text())


class ClassicCatalogueTests(unittest.TestCase):
    def test_native_and_audio_cpp_profiles(self):
        ace = bridge.ums_classic_rows("acestep-cpp", {"profiles": [
            {"id": "turbo-q8", "label": "Turbo Q8", "ready": True},
            {"id": "unknown", "installed": True}
        ]}, "ace_step", "ACE-Step")
        self.assertEqual(len(ace), 1)
        self.assertEqual(ace[0]["family"], "ace_step")
        self.assertTrue(ace[0]["ready"])
        audio = bridge.ums_classic_rows("audio.cpp", {"models": [
            {"id": "stable_audio", "label": "Small Music", "ready": False,
             "installable": True, "missing_bytes": 100},
            {"id": "ace_music_q8_0", "ready": True}
        ]})
        self.assertEqual(len(audio), 1)
        self.assertEqual(audio[0]["title"], "Stable Audio 3")
        self.assertTrue(audio[0]["catalogue_only"])

    def test_catalogue_reads_continue_on_individual_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            def fetch(req, timeout):
                self.assertEqual(req.get_method(), "GET")
                self.assertTrue(req.full_url.startswith("http://127.0.0.1:8791/"))
                if "minimaxmusic-cpp" in req.full_url:
                    raise OSError("unavailable")
                if "acestep-cpp" in req.full_url:
                    data = {"profiles": [{"id": "turbo", "ready": True}]}
                elif "audio-cpp" in req.full_url:
                    data = {"models": [{"id": "stable_audio", "ready": False}]}
                else:
                    data = {"profiles": []}
                return io.BytesIO(json.dumps(data).encode())
            with patch.object(bridge.OPENER, "open", side_effect=fetch) as call:
                profiles, failed = bridge.ums_read_extra_catalogues(folder)
            self.assertEqual(call.call_count, 4)
            self.assertEqual(failed, ["minimaxmusic-cpp"])
            self.assertEqual([p["model"] for p in profiles], ["turbo", "stable_audio"])
            log = json.loads((folder / "ums_extra_catalogues.json").read_text())
            self.assertEqual(log["minimaxmusic-cpp"]["error"], "unavailable")

    def test_classic_rows_survive_flash_install_refresh_and_failed_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            flash = {"profiles": [{
                "engine": "hotstep", "model": "flash-q4", "family": "ace_music",
                "ready": False, "installable": True}]}
            extras = bridge.ums_classic_rows("audio.cpp", {"models": [
                {"id": "stable_audio", "ready": True}
            ]})
            with patch.object(bridge, "ROOT", folder):
                bridge.ums_publish_catalogue(folder, {}, flash, extras)
                old = (folder / "ums_profiles.tsv").read_text()
                self.assertIn("audio.cpp\tstable_audio", old)
                self.assertIn("\tcatalogue\n", old)
                bridge.ums_publish_catalogue(folder, {}, flash)
                self.assertEqual((folder / "ums_profiles.tsv").read_text(), old)
                bridge.ums_publish_catalogue(folder, {}, flash, [], ["audio.cpp"])
                self.assertEqual((folder / "ums_profiles.tsv").read_text(), old)
                bridge.ums_publish_catalogue(folder, {}, flash, [])
                self.assertNotIn("stable_audio", (folder / "ums_profiles.tsv").read_text())



class InstallTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.folder = Path(self.tmp.name)
        self.addCleanup(self.tmp.cleanup)
        self.pair = {"engine": "audio.cpp", "model": "test-q8"}
        (self.folder / "ums_engine.txt").write_text(self.pair["engine"])
        (self.folder / "ums_model.txt").write_text(self.pair["model"])
        self.row = dict(self.pair, family="test", title="Test", ready=False,
                        installable=True, missing_bytes=100)
        self.calls = []
        self.states = []
        self.responses = []
        self.compact_profile = False
        self.compact_ack = False
        self.final_ready = True
        self.cancel_after_poll = False

    def rpc(self, method, params, request_id):
        if method == "initialize":
            return {"serverInfo": {"name": "UMS"}}
        name, args = params["name"], params["arguments"]
        self.calls.append((name, args))
        if name == "music_recipe_list":
            row = dict(self.row)
            if len([c for c in self.calls if c[0] == name]) > 1:
                row["ready"] = self.final_ready
            return {"structuredContent": {"profiles": [row]}}
        if name == "music_recipe_get":
            self.assertEqual(args, dict(self.pair, response_format="detailed"))
            if self.compact_profile == "rejected":
                return {"isError": True, "content": [{"type": "text", "text": "Invalid response_format"}]}
            if self.compact_profile:
                return {"content": [{"type": "text", "text": "Profile summary (not JSON)"}]}
            return {"structuredContent": self.responses.pop(0)}
        self.assertEqual(args, self.pair)
        if name == "music_recipe_install" and self.cancel_after_poll:
            (self.folder / "cancel").touch()
        if self.compact_ack:
            return {"content": [{"type": "text", "text": "Install started"}]}
        return {"structuredContent": {"ok": True}}

    def run_install(self):
        original_write = bridge.write_state
        def capture(folder, state, message="", **fields):
            self.states.append((state, message, fields))
            original_write(folder, state, message, **fields)
        with patch.object(bridge, "ROOT", self.folder), \
             patch.object(bridge, "ums_rpc", side_effect=self.rpc), \
             patch.object(bridge, "write_state", side_effect=capture), \
             patch.object(bridge.time, "sleep", return_value=None):
            bridge.run(self.folder, "ums_install")

    def test_progress_and_ready(self):
        self.responses = [
            {"ready": False, "installable": True},
            {"ready": False, "installing": True,
             "download": {"downloaded_bytes": 25, "total_bytes": 100}},
            {"ready": True}]
        self.run_install()
        self.assertIn(("music_recipe_install", self.pair), self.calls)
        self.assertTrue(any(fields.get("fraction") == .25 for _, _, fields in self.states))
        self.assertEqual(self.states[-1][0], "done")
        self.assertIn("\t1\t1\t", (self.folder / "ums_profiles.tsv").read_text())

    def test_compact_mcp_falls_back_to_rest_without_resubmitting(self):
        self.compact_profile = True
        self.compact_ack = True
        profiles = [{"ready": False, "installable": True},
                    {"ready": False, "installing": True},
                    {"ready": True}]
        with patch.object(bridge, "ums_rest_profile", side_effect=profiles) as rest:
            self.run_install()
        self.assertEqual(rest.call_count, 3)
        self.assertEqual(sum(name == "music_recipe_get" for name, _ in self.calls), 1)
        self.assertEqual(sum(name == "music_recipe_install" for name, _ in self.calls), 1)
        self.assertTrue((self.folder / "ums_profile_mcp.json").exists())
        self.assertEqual(self.states[-1][0], "done")

    def test_rejected_detailed_read_falls_back(self):
        self.compact_profile = "rejected"
        with patch.object(bridge, "ums_rest_profile",
                          side_effect=[{"ready": False, "installable": True}, {"ready": True}]):
            self.run_install()
        self.assertEqual(self.states[-1][0], "done")
        self.assertTrue((self.folder / "ums_profile_mcp.json").exists())

    def test_failed_profile_fallback_never_installs(self):
        self.compact_profile = True
        with patch.object(bridge, "ums_rest_profile", return_value={"unexpected": True}):
            with self.assertRaises(RuntimeError):
                self.run_install()
        self.assertTrue((self.folder / "ums_profile_rest.json").exists())
        self.assertNotIn(("music_recipe_install", self.pair), self.calls)

    def test_detailed_profile_wrapped(self):
        self.responses = [{"profile": {"ready": False, "installable": True}},
                          {"profile": {"ready": True}}]
        self.run_install()
        self.assertEqual(self.states[-1][0], "done")

    def test_cancel_confirmed_and_cache_updated(self):
        self.final_ready = False
        self.cancel_after_poll = True
        self.responses = [{"ready": False, "installable": True},
                          {"ready": False, "installing": True},
                          {"ready": False, "installing": False}]
        self.run_install()
        self.assertIn(("music_recipe_install_cancel", self.pair), self.calls)
        self.assertEqual(self.states[-1][0], "cancelled")
        self.assertEqual(self.states[-1][2]["ums_catalogue"], 1)

    def test_ready_before_cancel_never_cancels(self):
        self.cancel_after_poll = True
        self.responses = [{"ready": False, "installable": True}, {"ready": True}]
        self.run_install()
        self.assertNotIn(("music_recipe_install_cancel", self.pair), self.calls)
        self.assertEqual(self.states[-1][0], "done")

    def test_installed_profile_never_installs_again(self):
        self.responses = [{"ready": True}]
        self.run_install()
        self.assertNotIn(("music_recipe_install", self.pair), self.calls)

    def test_existing_download_not_cancelled_or_restarted(self):
        self.responses = [{"ready": False, "installable": True, "installing": True}]
        with self.assertRaises(RuntimeError):
            self.run_install()
        self.assertNotIn(("music_recipe_install", self.pair), self.calls)
        self.assertNotIn(("music_recipe_install_cancel", self.pair), self.calls)

    def test_unavailable_profile_never_installs(self):
        self.responses = [{"ready": False, "installable": False}]
        with self.assertRaises(RuntimeError):
            self.run_install()
        self.assertNotIn(("music_recipe_install", self.pair), self.calls)

    def test_download_error_not_success(self):
        self.responses = [{"ready": False, "installable": True},
                          {"ready": False, "installing": False,
                           "download": {"error": "test failure"}}]
        with self.assertRaisesRegex(RuntimeError, "test failure"):
            self.run_install()
        self.assertFalse(any(state == "done" for state, _, _ in self.states))


if __name__ == "__main__":
    unittest.main()
