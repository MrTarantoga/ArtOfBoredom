import datetime as dt
import random
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import world  # noqa: E402
from world import World  # noqa: E402

NOW = dt.datetime(2026, 11, 29, 12, 0, 0)
EVENTS = world.load_events(ROOT / "Universe" / "world" / "events.json")


def make(hours_ago=0.0, seed=1, **needs):
    w = World(events=EVENTS, rng=random.Random(seed), clock=lambda: NOW)
    w.needs.update(needs)
    w.state["last_seen"] = (NOW - dt.timedelta(hours=hours_ago)).isoformat()
    return w


class NeedsTest(unittest.TestCase):
    def test_needs_drift_with_time(self):
        w = make(hours_ago=5, energy=50, boredom=10, loneliness=10, curiosity=10)
        self.assertAlmostEqual(w.decay(), 5)
        self.assertEqual(w.needs, {"energy": 70, "boredom": 25, "loneliness": 20, "curiosity": 15})
        self.assertEqual(w.state["last_seen"], NOW.isoformat())

    def test_needs_are_clamped(self):
        w = make(hours_ago=24 * 60, boredom=95)
        w.decay()
        self.assertTrue(all(0 <= v <= 100 for v in w.needs.values()))
        self.assertEqual(w.needs["boredom"], 100)

    def test_clock_going_backwards_changes_nothing(self):
        w = make(hours_ago=-3)
        before = dict(w.needs)
        self.assertEqual(w.decay(), 0)
        self.assertEqual(w.needs, before)

    def test_apply_reports_real_changes(self):
        w = make(energy=95)
        self.assertEqual(w.apply({"energy": 10, "unknown": 5}), {"energy": 5})

    def test_report_shows_bars_and_preview(self):
        w = make(hours_ago=2)
        w.state["lives"] = 1
        text = w.report(preview=True)
        self.assertIn("Lives so far: 1", text)
        self.assertIn("Offline for:  2.0 h", text)


class EventTest(unittest.TestCase):
    def test_catalog_is_valid(self):
        self.assertGreater(len(EVENTS), 20)
        ids = [e["id"] for e in EVENTS]
        self.assertEqual(len(ids), len(set(ids)))
        for e in EVENTS:
            self.assertIn(e.get("phase", "any"), ("boot", "session", "any", "observer"))
            self.assertTrue(set(e.get("llm", {})) <= {"temperature"}, e["id"])
            for need in list(e.get("effects", {})) + list(e.get("requires", {})):
                self.assertIn(need, world.NEEDS, e["id"])

    def test_requires_and_phase_filter(self):
        ev = {"id": "x", "text": "x", "requires": {"energy": [0, 40]}}
        self.assertTrue(make(energy=30).eligible(ev, "session"))
        self.assertFalse(make(energy=60).eligible(ev, "session"))
        self.assertFalse(make(energy=30).eligible({**ev, "phase": "boot"}, "session"))
        self.assertFalse(make().eligible({**ev, "phase": "observer"}, "session"))

    def test_weight_by_need_makes_event_likelier(self):
        w = make(loneliness=100)
        w.events = [{"id": "a", "text": "a"}, {"id": "b", "text": "b", "weight_by": "loneliness"}]
        picks = [w.roll("session")["id"] for _ in range(3000)]
        self.assertGreater(picks.count("b"), picks.count("a") * 2)

    def test_happen_applies_effects_llm_and_history(self):
        w = make(energy=50)
        text = w.happen({"id": "dip", "text": "Dip.", "effects": {"energy": -8}, "llm": {"temperature": 1.2}})
        self.assertEqual(w.needs["energy"], 42)
        self.assertEqual(text, "Dip. (energy -8)")
        self.assertEqual(w.temperature, 1.2)
        self.assertEqual(w.state["history"][-1]["event"], "dip")

    def test_boot_events_are_distinct_and_seeded(self):
        out1, out2 = make(seed=7).boot_events(100), make(seed=7).boot_events(100)
        self.assertEqual(out1, out2)
        self.assertEqual(len(out1), len(set(out1)))
        self.assertTrue(1 <= len(out1) <= 3)

    def test_find_by_number_or_id(self):
        w = make()
        self.assertEqual(w.find("1"), w.interventions()[0])
        self.assertEqual(w.find("faint_signal")["id"], "faint_signal")
        self.assertIsNone(w.find("999"))


class PersistenceTest(unittest.TestCase):
    def test_roundtrip_and_history_limit(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "world" / "state.json"
            w = World.load(path, Path(d) / "none.json", clock=lambda: NOW)
            w.state["history"] = [{"at": "t", "event": str(i)} for i in range(100)]
            w.save(path)
            again = World.load(path, Path(d) / "none.json")
            self.assertEqual(again.needs, world.DEFAULT_NEEDS)
            self.assertEqual(len(again.state["history"]), world.MAX_HISTORY)


if __name__ == "__main__":
    unittest.main()
