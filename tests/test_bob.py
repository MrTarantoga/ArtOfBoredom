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
import llm  # noqa: E402
import observer  # noqa: E402
import tools  # noqa: E402
import world  # noqa: E402
from world import World  # noqa: E402


class EndToEndTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        for path in ROOT.glob("*.py"):
            shutil.copy(path, self.tmp / path.name)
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
        self.assertEqual((uni / "ideas" / "text.md").read_text(), "Written as text.")
        self.assertTrue(any("I woke up." in p.read_text() for p in (uni / "diary").glob("*.md")))
        self.assertFalse((self.tmp / "README.md").exists())

        state = json.loads((uni / "world" / "state.json").read_text())
        self.assertEqual(state["lives"], 1)

        body = self.requests[0]
        self.assertEqual(body["model"], "phi4-mini:3.8b-q4_K_M")
        self.assertNotIn("think", body)  # only Qwen 3 models get think=false
        self.assertIn("How to use your tools", body["messages"][0]["content"])  # Phi gets the hint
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

    def test_files_dropped_by_the_observer_are_noticed(self):
        def drop(n):
            if n == 2:  # while Bob thinks about his second step
                (self.tmp / "Universe" / "gift.md").write_text("For Bob.")
        self.server.shutdown()
        self.server.server_close()
        self.server, self.requests = fake_ollama.serve(on_request=drop)
        self.env["OLLAMA_HOST"] = f"127.0.0.1:{self.server.server_port}"
        result = self.run_bob()
        self.assertEqual(result.returncode, 0, result.stderr)
        notes = [m["content"] for body in self.requests for m in body["messages"] if m["role"] == "user"]
        self.assertTrue(any("new: gift.md" in n for n in notes), notes)
        self.assertFalse(any("ideas/first.md" in n and "did not do" in n for n in notes),
                         "Bob's own writes must not be reported")

    def test_missing_ollama_gives_clear_error(self):
        self.env["OLLAMA_HOST"] = "127.0.0.1:9"
        result = self.run_bob()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("not reachable", result.stderr)


class ObserverTest(unittest.TestCase):
    def setUp(self):
        self.world = World(events=world.load_events(ROOT / "Universe" / "world" / "events.json"))

    def run_cmd(self, cmd):
        return observer.apply_command(cmd, self.world)

    def test_menu_lists_interventions(self):
        text = observer.menu(self.world)
        self.assertIn("power_outage", text)
        self.assertIn("mood_euphoria", text)

    def test_trigger_by_number_changes_needs(self):
        idx = next(i for i, e in enumerate(self.world.interventions(), 1) if e["id"] == "power_outage")
        action, feedback = self.run_cmd(str(idx))
        self.assertEqual(self.world.needs["energy"], 40)
        self.assertIn("CATASTROPHE", action.notes[0])
        self.assertIn("power_outage", feedback)

    def test_mood_changes_temperature(self):
        self.run_cmd("mood_euphoria")
        self.assertEqual(self.world.temperature, 1.1)

    def test_free_text_and_quit(self):
        action, _ = self.run_cmd("! It starts to rain inside the machine.")
        self.assertEqual(action.notes, ["It starts to rain inside the machine."])
        self.assertTrue(self.run_cmd("q")[0].end)

    def test_unknown_and_empty(self):
        action, feedback = self.run_cmd("nonsense")
        self.assertEqual(action.notes, [])
        self.assertIn("Unknown", feedback)
        self.assertEqual(self.run_cmd("")[0].notes, [])

    def test_no_tty_never_blocks(self):
        self.assertEqual(observer.intervene(self.world, 0).notes, [])


class ToolsTest(unittest.TestCase):
    def test_specs_come_from_signatures(self):
        spec = {s["function"]["name"]: s["function"] for s in tools.specs()}
        self.assertEqual(spec["read_file"]["parameters"]["required"], ["path"])
        self.assertEqual(spec["list_files"]["parameters"]["required"], [])
        self.assertEqual(spec["write_file"]["parameters"]["required"], ["path", "content"])
        self.assertTrue(spec["rest"]["description"].startswith("Rest"))

    def test_bad_calls_return_text(self):
        self.assertIn("Unknown tool", tools.call("fly", {}))
        self.assertIn("not valid JSON", tools.call("read_file", "{oops"))
        self.assertIn("Wrong arguments", tools.call("read_file", {"nope": 1}))
        self.assertIn("outside your world", tools.call("read_file", {"path": "../README.md"}))


class TextCallTest(unittest.TestCase):
    NAMES = {"write_diary", "list_files", "rest", "read_file"}

    def test_json_text_becomes_calls(self):
        calls, text = llm.parse_text_calls(
            'Let me see. ```json\n[{"name": "rest", "arguments": {}}, '
            '{"name": "read_file", "arguments": {"path": "Bob-1.md"}}]\n```', self.NAMES)
        self.assertEqual([c["function"]["name"] for c in calls], ["rest", "read_file"])
        self.assertEqual(calls[1]["function"]["arguments"], {"path": "Bob-1.md"})
        self.assertEqual(text, "Let me see.")

    def test_repeated_definitions_and_prose_are_not_calls(self):
        echo = '[{"name": "write_diary", "function": {"description": "Append", "parameters": {}}}]'
        self.assertEqual(llm.parse_text_calls(echo, self.NAMES), ([], echo))
        prose = 'I like {curly} things and [lists] and {"name": "fly", "arguments": {}}.'
        self.assertEqual(llm.parse_text_calls(prose, self.NAMES), ([], prose))


class ChangesTest(unittest.TestCase):
    def test_changes_lists_new_changed_and_gone(self):
        before = {"a.md": (1, 1), "b.md": (1, 1), "c.md": (1, 1)}
        after = {"a.md": (1, 1), "b.md": (2, 5), "d.md": (1, 1)}
        self.assertEqual(tools.changes(before, after), "new: d.md; changed: b.md; gone: c.md")
        self.assertEqual(tools.changes(before, before), "")


if __name__ == "__main__":
    unittest.main()
