"""Recall of the custom fader banks, port patch, port HA, one GEQ side, mix bus type, tap tempo, fader bank and
without Rack Allocation, against DM Editor 2.0.2.

m710 ... m715 were written by the library (scene 3.00 "REST", Current changed), m720 and m721 too (fader bank not
safe, Fader Bank Select in Focus); the -rt files are the Editor's saves after a recall."""

import unittest
from pathlib import Path

from dm_editor_mcp import recall_filter, scene_recall, scenes
from dm_editor_mcp.showfile import ShowFile

LOCAL = Path(__file__).resolve().parent.parent / "fixtures" / "local"
RUNS = (("m710-rest-plain", "3.00"), ("m711-rest-focus1", "3.00"), ("m712-rest-focus2", "3.00"),
        ("m713-rest-safe1", "3.00"), ("m714-rest-safe2", "3.00"), ("m715-rest-alloc", "1.00"),
        ("m720-rest-bank-off", "3.00"), ("m721-rest-bank-focus-off", "3.00"))


def payloads(show):
    _, inner, sections = next(e for e in scenes._entries(show, "Current"))
    return {name: inner.data[scenes._payload(sections[name])] for name in scene_recall.COPIED}


@unittest.skipUnless(all((LOCAL / f"{n}{end}.dmxf").exists() for n, _ in RUNS for end in ("", "-rt")),
                     "editor fixtures m710-m721 missing")
class RestAgainstEditor(unittest.TestCase):
    def test_recall(self):
        for name, number in RUNS:
            result, summary = scenes.recall(ShowFile.open(LOCAL / f"{name}.dmxf"), number)
            got, want = payloads(result), payloads(ShowFile.open(LOCAL / f"{name}-rt.dmxf"))
            for section in want:
                with self.subTest(run=name, section=section):
                    self.assertTrue(got[section] == want[section])

    def test_focus_without_rack_allocation_is_refused(self):
        show = ShowFile.open(LOCAL / "m711-rest-focus1.dmxf")
        show, _ = recall_filter.set_safe(show, [{"target": "rack_allocation", "on": False}])
        with self.assertRaisesRegex(ValueError, "Rack Allocation"):
            scenes.recall(show, "3.00")


if __name__ == "__main__":
    unittest.main()
