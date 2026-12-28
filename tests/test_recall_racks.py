"""Focus and Recall Safe on racks and other objects, against DM Editor 2.0.0.

m330 ... m334 were written by the library (scene 2.00 with Focus, or Recall Safe in Setup, Current changed everywhere);
m342, m343, m351, m354, m355 and m356 are the Editor's saves after a recall."""

import unittest
from pathlib import Path

from dm_editor_mcp import recall_filter, scene_recall, scenes
from dm_editor_mcp.showfile import ShowFile

LOCAL = Path(__file__).resolve().parent.parent / "fixtures" / "local"
RUNS = (("m330-base", "2.00", "m356-base-recall2"), ("m330-base", "1.00", "m351-base-recall1"),
        ("m331-focus-a", "2.00", "m342-focus-a-rt"), ("m332-focus-b", "2.00", "m343-focus-b-rt"),
        ("m333-safe-a", "1.00", "m354-safe-a"), ("m334-safe-b", "1.00", "m355-safe-b"))
NAMES = {name for before, _, after in RUNS for name in (before, after)}
UNVERIFIED = ("custom_fader_bank", "port_patch", "port_ha")  # switched in m331 ... m334, nothing to observe


def load(name):
    return ShowFile.open(LOCAL / f"{name}.dmxf")


def switch_off_unverified(show, number):
    """The shows without the switches that recall refuses; in these files they had nothing to protect or recall."""
    items = [{"target": target, "on": False} for target in UNVERIFIED]
    show, _ = recall_filter.set_safe(show, items)
    return recall_filter.set_focus(show, number, items)[0]


def payloads(show):
    _, inner, sections = next(e for e in scenes._entries(show, "Current"))
    return {name: inner.data[scenes._payload(sections[name])] for name in scene_recall.COPIED}


@unittest.skipUnless(all((LOCAL / f"{n}.dmxf").exists() for n in NAMES), "editor fixtures m330-m356 missing")
class RacksAgainstEditor(unittest.TestCase):
    def test_recall(self):
        for before, number, after in RUNS:
            show = switch_off_unverified(load(before), "2.00")
            result, summary = scenes.recall(show, number)
            got, want = payloads(result), payloads(load(after))
            for name in want:
                with self.subTest(before=before, scene=number, section=name):
                    self.assertTrue(got[name] == want[name])

    def test_unverified_objects_are_refused(self):
        with self.assertRaisesRegex(ValueError, "port_patch"):
            scenes.recall(load("m331-focus-a"), "2.00")
        with self.assertRaisesRegex(ValueError, "port_ha"):
            scenes.recall(load("m334-safe-b"), "1.00")

    def test_one_side_is_refused(self):
        show, _ = recall_filter.set_safe(load("m330-base"), [{"target": "geq_rack", "number": 1, "side": "A", "on": True}])
        with self.assertRaisesRegex(ValueError, "one side"):
            scenes.recall(show, "1.00")


if __name__ == "__main__":
    unittest.main()
