"""Dugan automixer: limits and assignment rules, and the typed settings against the Editor files m600-m605."""

from pathlib import Path
import unittest
from unittest import mock

from dm_editor_mcp import ShowFile, automixer, fields as f, models

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "local"
EDITOR = ("m600-am-base", "m601-am-probe", "m602-am-preset", "m603-am-lib", "m604-am-rt", "m605-am-rt2")
# (before, Editor file after, the same steps as typed settings); m603 is written by the library, see LIBRARY
STEPS = (
    ("m600-am-base", "m601-am-probe", {"slots": [
        {"channel": 1, "slot": 1, "group": "b", "override": True},
        {"channel": 5, "slot": 2, "mode": "mute", "preset": "manual", "weight_db": -100},
        {"channel": 11, "slot": 3, "mode": "manual", "preset": "mute", "weight_db": 15}],
        "groups": [{"group": "a", "mute": True}, {"group": "b", "override": True}], "meter": "input"}),
    ("m601-am-probe", "m602-am-preset", {"slots": [{"slot": 5, "group": "e"}, {"slot": 6, "weight_db": -9}],
                                         "groups": [{"group": "a", "recall_preset": True}]}),
    ("m603-am-lib", "m604-am-rt", {"slots": [{"slot": 6, "channel": 8}, {"slot": 5, "channel": 6}]}),
    ("m604-am-rt", "m605-am-rt2", {"slots": [{"slot": 5, "channel": 0}], "groups": [{"group": "c", "recall_preset": True}]}),
)
LIBRARY = {"slots": [
    {"slot": 1, "channel": 1, "group": "c", "mode": "manual", "preset": "mute", "weight_db": -99.5, "override": True},
    {"slot": 2, "channel": 2, "weight_db": -50.5},
    {"slot": 3, "channel": 3, "group": "d", "weight_db": 0.5, "mode": "mute"},
    {"slot": 4, "channel": 4, "group": "e", "weight_db": 14.5, "preset": "manual"},
    {"slot": 5, "channel": 7},
    {"slot": 13, "channel": 9, "weight_db": -6, "group": "b"},
    {"slot": 64, "channel": 120, "weight_db": 3}],
    "groups": [{"group": "c", "override": True, "mute": True}, {"group": "d", "mute": True}, {"group": "e", "override": True}],
    "meter": "output"}


def load(name):
    return ShowFile.open(FIXTURES / f"{name}.dmxf")


def apply(show, step):
    return f.edit_fields(show, automixer.edits(show, **step))


@unittest.skipUnless(all((FIXTURES / f"{name}.dmxf").is_file() for name in EDITOR), "Local automixer files are absent")
class EditorTests(unittest.TestCase):
    def test_steps_match_the_editor(self):
        for before, after, step in STEPS:
            with self.subTest(after=after):
                result, differences = apply(load(before), step)
                self.assertEqual(automixer.settings(result, True), automixer.settings(load(after), True))
                self.assertEqual({d.status for d in differences}, {"confirmed"})

    def test_library_file_was_built_from_these_settings(self):
        paired, _ = load("m600-am-base").edit_stereo_pair(7, 8)
        result, _ = apply(paired, LIBRARY)
        self.assertEqual(automixer.settings(result, True), automixer.settings(load("m603-am-lib"), True))


@unittest.skipUnless((FIXTURES / "m600-am-base.dmxf").is_file(), "Local automixer base is absent")
class RuleTests(unittest.TestCase):
    def setUp(self):
        self.show = load("m600-am-base")

    def test_limits(self):
        for bad in ({"slot": 0, "group": "a"}, {"slot": 65, "group": "a"}, {"slot": 1}, {"group": "a"}, {"slot": 1, "group": "f"},
                    {"slot": 1, "mode": "on"}, {"slot": 1, "weight_db": 15.5}, {"slot": 1, "weight_db": -100.5},
                    {"slot": 1, "weight_db": 0.2}, {"slot": 1, "override": 1}, {"channel": 121}, {"channel": 1, "foo": 1}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                automixer.edits(self.show, [bad])
        for bad in ({"group": "f", "mute": True}, {"group": "a"}, {"group": "a", "recall_preset": True, "mute": False}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                automixer.edits(self.show, groups=[bad])
        for slots in ([{"slot": 1, "group": "b"}, {"slot": 1, "group": "c"}], [{"slot": 1, "channel": 2}, {"slot": 3, "channel": 2}]):
            with self.assertRaises(ValueError):
                automixer.edits(self.show, slots)
        with self.assertRaises(ValueError):
            automixer.edits(self.show)

    def test_free_slot_and_one_slot_per_channel(self):
        result, _ = apply(self.show, {"slots": [{"slot": 1, "channel": 3}]})
        result, _ = apply(result, {"slots": [{"channel": 4}, {"slot": 2, "channel": 5}]})
        taken = lambda show: {row["slot"]: row["channel"] for row in automixer.settings(show)["slots"]}
        self.assertEqual(taken(result), {1: 3, 2: 5, 3: 4})
        moved, _ = apply(result, {"slots": [{"slot": 2, "channel": 3}]})
        self.assertEqual(taken(moved), {2: 3, 3: 4})
        self.assertEqual(automixer.edits(moved, [{"slot": 2, "channel": 3}]), [])


    def test_dm5_has_12_slots(self):
        stored, _ = apply(self.show, {"slots": [{"slot": 13, "channel": 3}]})
        for model in ("DM5", "DM5C"):
            with self.subTest(model=model), mock.patch.object(ShowFile, "model", new_callable=mock.PropertyMock, return_value=model):
                for bad in ({"slot": 13, "channel": 1}, {"slot": 64, "group": "b"}, {"slot": 13, "channel": 0, "group": "b"}):
                    with self.assertRaisesRegex(ValueError, "slot must be 1-12"):
                        automixer.edits(self.show, [bad])
                full = [{"slot": slot, "channel": slot} for slot in range(1, 13)]
                with self.assertRaisesRegex(ValueError, "All 12"):
                    automixer.edits(self.show, full + [{"channel": 13}])
                self.assertEqual(len(automixer.settings(self.show, True)["slots"]), 12)
                self.assertTrue(automixer.settings(stored)["slots"][0]["hidden"])
                emptied, _ = apply(stored, {"slots": [{"slot": 13, "channel": 0}]})
                self.assertEqual(automixer.settings(emptied)["slots"], [])
                moved, _ = apply(stored, {"slots": [{"channel": 3}]})
                self.assertEqual([(row["slot"], row["channel"]) for row in automixer.settings(moved)["slots"]], [(1, 3)])


class ModelTests(unittest.TestCase):
    def test_field_writes_beyond_the_slots_are_refused(self):
        for path, field, value in (("DuganAutomixer/Channel[12]", "Group", 1), ("InputChannel[0]/Automixer", "Assign", 13)):
            with self.subTest(path=path):
                models.check_edits("DM7C", [f.FieldEdit("Mixing", path, field, value)])
                with self.assertRaisesRegex(ValueError, "automixer slots 1-12"):
                    models.check_edits("DM5", [f.FieldEdit("Mixing", path, field, value)])


if __name__ == "__main__":
    unittest.main()
