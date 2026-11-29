import datetime as dt
import random
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import world  # noqa: E402

NOW = dt.datetime(2026, 11, 29, 12, 0, 0)


def state_with(**needs):
    s = world.new_state(NOW)
    s["needs"].update(needs)
    return s


class DecayTest(unittest.TestCase):
    def test_needs_drift_with_time(self):
        s = state_with(energy=50, boredom=10, loneliness=10, curiosity=10)
        s["last_seen"] = (NOW - dt.timedelta(hours=5)).isoformat()
        hours = world.decay(s, NOW)
        self.assertAlmostEqual(hours, 5)
        self.assertEqual(s["needs"], {"energy": 70, "boredom": 25, "loneliness": 20, "curiosity": 15})
        self.assertEqual(s["last_seen"], NOW.isoformat(timespec="seconds"))

    def test_needs_are_clamped(self):
        s = state_with(boredom=95)
        s["last_seen"] = (NOW - dt.timedelta(days=60)).isoformat()
        world.decay(s, NOW)
        self.assertTrue(all(0 <= v <= 100 for v in s["needs"].values()))
        self.assertEqual(s["needs"]["boredom"], 100)

    def test_clock_going_backwards_changes_nothing(self):
        s = state_with()
        s["last_seen"] = (NOW + dt.timedelta(hours=3)).isoformat()
        before = dict(s["needs"])
        self.assertEqual(world.decay(s, NOW), 0)
        self.assertEqual(s["needs"], before)


class EventTest(unittest.TestCase):
    def setUp(self):
        self.events = world.load_events(ROOT / "Universe" / "world" / "events.json")

    def test_catalog_is_valid(self):
        self.assertGreater(len(self.events), 10)
        ids = [e["id"] for e in self.events]
        self.assertEqual(len(ids), len(set(ids)))
        for e in self.events:
            self.assertIn(e.get("phase", "any"), ("boot", "session", "any", "observer"))
            self.assertTrue(set(e.get("llm", {})) <= {"temperature"}, e["id"])
            for need in list(e.get("effects", {})) + list(e.get("requires", {})):
                self.assertIn(need, world.NEEDS, e["id"])

    def test_requires_filters_events(self):
        ev = {"id": "x", "text": "x", "requires": {"energy": [0, 40]}}
        self.assertTrue(world.eligible(ev, state_with(energy=30), "session"))
        self.assertFalse(world.eligible(ev, state_with(energy=60), "session"))
        self.assertFalse(world.eligible({**ev, "phase": "boot"}, state_with(energy=30), "session"))

    def test_weight_by_need_makes_event_likelier(self):
        a = {"id": "a", "text": "a", "weight": 1}
        b = {"id": "b", "text": "b", "weight": 1, "weight_by": "loneliness"}
        rng = random.Random(1)
        lonely = state_with(loneliness=100)
        picks = [world.roll_event([a, b], lonely, "session", rng)["id"] for _ in range(3000)]
        self.assertGreater(picks.count("b"), picks.count("a") * 2)

    def test_happen_applies_effects_and_logs(self):
        s = state_with(energy=50)
        text = world.happen({"id": "dip", "text": "Dip.", "effects": {"energy": -8}}, s, NOW)
        self.assertEqual(s["needs"]["energy"], 42)
        self.assertEqual(text, "Dip. (energy -8)")
        self.assertEqual(s["history"][-1]["event"], "dip")

    def test_boot_events_are_distinct_and_seeded(self):
        out1 = world.boot_events(self.events, state_with(), 100, NOW, random.Random(7))
        out2 = world.boot_events(self.events, state_with(), 100, NOW, random.Random(7))
        self.assertEqual(out1, out2)
        self.assertEqual(len(out1), len(set(out1)))
        self.assertTrue(1 <= len(out1) <= 3)


class StateFileTest(unittest.TestCase):
    def test_roundtrip_and_history_limit(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "world" / "state.json"
            s = world.load_state(path, NOW)
            s["history"] = [{"at": "t", "event": str(i)} for i in range(100)]
            world.save_state(path, s)
            again = world.load_state(path, NOW)
            self.assertEqual(again["needs"], world.DEFAULT_NEEDS)
            self.assertEqual(len(again["history"]), world.MAX_HISTORY)


if __name__ == "__main__":
    unittest.main()
