"""End-to-end and observer tests. Bob runs against a fake Ollama server
in a temporary copy of the repository, so nothing real is touched."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

import fake_ollama  # noqa: E402
import observer  # noqa: E402
import world  # noqa: E402


class EndToEndTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        for name in ("bob.py", "world.py", "observer.py"):
            shutil.copy(ROOT / name, self.tmp / name)
        shutil.copytree(ROOT / "Universe", self.tmp / "Universe",
                        ignore=shutil.ignore_patterns("diary", "state.json"))
        self.server, self.requests = fake_ollama.serve()
        self.env = {**os.environ, "OLLAMA_HOST": f"127.0.0.1:{self.server.server_port}",
                    "BOB_WAIT": "0", "BOB_STEPS": "12", "BOB_SEED": "1"}

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        shutil.rmtree(self.tmp)

    def run_bob(self, *args):
        return subprocess.run([sys.executable, "bob.py", *args], cwd=self.tmp, env=self.env,
                              capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)

    def test_two_lives(self):
        original = (self.tmp / "Universe" / "Bob-1.md").read_text()
        first = self.run_bob()
        self.assertEqual(first.returncode, 0, first.stderr)
        self.assertIn("Bob ended the session.", first.stdout)

        uni = self.tmp / "Universe"
        self.assertEqual((uni / "Bob-1.md").read_text(), original, "protected file was changed")
        self.assertEqual((uni / "ideas" / "first.md").read_text(), "An idea.")
        self.assertTrue(any("I woke up." in p.read_text() for p in (uni / "diary").glob("*.md")))
        self.assertFalse((self.tmp / "README.md").exists())

        state = json.loads((uni / "world" / "state.json").read_text())
        self.assertEqual(state["lives"], 1)

        body = self.requests[0]
        self.assertEqual(body["model"], "qwen3:0.6b")
        self.assertIs(body["think"], False)
        self.assertEqual(body["messages"][0]["role"], "system")
        self.assertIn("life", body["messages"][1]["content"])
        self.assertEqual({t["function"]["name"] for t in body["tools"]},
                         {"list_files", "read_file", "write_file", "write_diary", "rest", "end_session"})

        second = self.run_bob()
        self.assertEqual(second.returncode, 0, second.stderr)
        state = json.loads((uni / "world" / "state.json").read_text())
        self.assertEqual(state["lives"], 2)

        status = self.run_bob("status")
        self.assertEqual(status.returncode, 0, status.stderr)
        self.assertIn("Lives so far: 2", status.stdout)
        self.assertIn("energy", status.stdout)

    def test_missing_ollama_gives_clear_error(self):
        self.env["OLLAMA_HOST"] = "127.0.0.1:9"
        result = self.run_bob()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("not reachable", result.stderr)


class ObserverTest(unittest.TestCase):
    def setUp(self):
        self.events = world.load_events(ROOT / "Universe" / "world" / "events.json")
        self.state = world.new_state(world.dt.datetime(2026, 1, 1))
        self.llm = {"temperature": 0.7}

    def test_menu_lists_interventions(self):
        text = observer.menu(self.events)
        self.assertIn("power_outage", text)
        self.assertIn("mood_euphoria", text)

    def test_trigger_by_number_changes_needs(self):
        pool = observer.interventions(self.events)
        idx = next(i for i, e in enumerate(pool, 1) if e["id"] == "power_outage")
        action, feedback = observer.apply_command(str(idx), self.events, self.state, self.llm)
        self.assertEqual(self.state["needs"]["energy"], 40)
        self.assertIn("CATASTROPHE", action.notes[0])
        self.assertIn("power_outage", feedback)

    def test_mood_changes_llm(self):
        observer.apply_command("mood_euphoria", self.events, self.state, self.llm)
        self.assertEqual(self.llm["temperature"], 1.1)

    def test_free_text_and_quit(self):
        action, _ = observer.apply_command("! It starts to rain inside the machine.",
                                           self.events, self.state, self.llm)
        self.assertEqual(action.notes, ["It starts to rain inside the machine."])
        self.assertTrue(observer.apply_command("q", self.events, self.state, self.llm)[0].end)

    def test_unknown_and_empty(self):
        action, feedback = observer.apply_command("nonsense", self.events, self.state, self.llm)
        self.assertEqual(action.notes, [])
        self.assertIn("Unknown", feedback)
        self.assertEqual(observer.apply_command("", self.events, self.state, self.llm)[0].notes, [])

    def test_no_tty_never_blocks(self):
        self.assertEqual(observer.intervene(0, self.events, self.state, self.llm).notes, [])


if __name__ == "__main__":
    unittest.main()
