"""Recall with Focus and Recall Safe, and update of a focused scene, against DM Editor 2.0.0.

m251/m255/m261 are the Editor's saves of shows written by the library; the files after them are its saves after Recall or
Update."""

import unittest
from pathlib import Path

from dm_editor_mcp import fields, recall_filter, scenes
from dm_editor_mcp.compare import compare_shows
from dm_editor_mcp.mbdf import Budget, FILE_TAG, MMS_TAGS, Section
from dm_editor_mcp.showfile import ShowFile

LOCAL = Path(__file__).resolve().parent.parent / "fixtures" / "local"
NAMES = ("m251-focus-before", "m252-focus-recalled", "m253-focus-updated", "m255-safe-before", "m256-plain-recalled",
         "m257-safe-recalled", "m261-full-before", "m262-full-focus-recalled", "m263-full-plain-recalled")


def load(name):
    return ShowFile.open(LOCAL / f"{name}.dmxf")


def current(show):
    """Payloads of the Current sections."""
    _, inner, sections = next(e for e in scenes._entries(show, "Current"))
    return {name: inner.data[scenes._payload(section)] for name, section in sections.items()}


def state(show):
    got = scenes.settings(show)
    return got["last_recalled"]["A"], got["edited_since_recall"]


@unittest.skipUnless(all((LOCAL / f"{n}.dmxf").exists() for n in NAMES), "editor fixtures m251-m263 missing")
class RecallAgainstEditor(unittest.TestCase):
    def assert_recall(self, before, number, after):
        result, summary = scenes.recall(load(before), number)
        editor = load(after)
        got, want = current(result), current(editor)
        for name in want:
            with self.subTest(before=before, section=name):
                self.assertEqual(got[name] == want[name], True)
        self.assertEqual(state(result), state(editor))
        return result, summary

    def test_focus(self):
        _, summary = self.assert_recall("m251-focus-before", "2.00", "m252-focus-recalled")
        self.assertEqual((summary["focus"], summary["recall_safe"], summary["status"]), (True, 0, "confirmed"))

    def test_recall_safe(self):
        _, summary = self.assert_recall("m255-safe-before", "1.00", "m257-safe-recalled")
        self.assertEqual((summary["focus"], summary["recall_safe"] > 0), (False, True))

    def test_factory_state_keeps_rack_allocation(self):
        result, _ = self.assert_recall("m253-focus-updated", "1.00", "m256-plain-recalled")
        _, inner, sections = next(e for e in scenes._entries(result, "Current"))
        module = sections["FX"].locate_field((("FX", 0), ("Param", 0)), "PluginName")[0].read(inner.data)
        self.assertEqual(module, "Chorus")  # the scene has an empty slot there

    def test_focus_with_safe_and_full_selection(self):
        self.assert_recall("m261-full-before", "2.00", "m262-full-focus-recalled")
        self.assert_recall("m262-full-focus-recalled", "1.00", "m263-full-plain-recalled")

    def test_update_keeps_focus(self):
        result, _ = scenes.update(load("m252-focus-recalled"), "2.00")
        editor = load("m253-focus-updated")

        def content(show):
            scene = next(s for s in scenes.settings(show)["scenes"] if s["number"] == "2.00")
            _, inner, sections = next(e for e in scenes._entries(show, "Scn/UserA") if e[0].name == scene["file"])
            time = sections["SceneInfo"].locate_block((("Info", 0), ("TimeStamp", 0)))
            out = {}
            for name, section in sections.items():
                data = bytearray(inner.data)
                if name == "SceneInfo":
                    data[time[0]:time[0] + time[1]] = bytes(time[1])
                out[name] = bytes(data[scenes._payload(section)])
            return out

        got, want = content(result), content(editor)
        for name in want:
            with self.subTest(section=name):
                self.assertEqual(got[name] == want[name], True)
        self.assertEqual(recall_filter.focus_settings(result, "2.00"), recall_filter.focus_settings(editor, "2.00"))


@unittest.skipUnless((LOCAL / "m261-full-before.dmxf").exists(), "editor fixture m261 missing")
class Refusals(unittest.TestCase):
    """What no Editor recall has shown is refused."""

    def refused(self, show, number, text):
        with self.assertRaisesRegex(ValueError, text):
            scenes.recall(show, number)

    def test_other_objects_safe_or_focused(self):
        base = load("m210-base") if (LOCAL / "m210-base.dmxf").exists() else self.skipTest("m210-base missing")
        for item in ({"target": "port_patch", "on": True}, {"target": "custom_fader_bank", "on": True},
                     {"target": "rack_allocation", "on": False}):
            with self.subTest(target=item["target"]):
                show, _ = recall_filter.set_safe(base, [item])
                self.refused(show, "1.00", "Recall Safe of " + item["target"])

    def test_partial_selection_with_virtual_soundcheck_difference(self):
        show, _ = recall_filter.set_safe(load("m261-full-before"),
                                         [{"target": "input", "number": 1, "on": True, "parameters": ["patch"]}])
        self.refused(show, "1.00", "virtual soundcheck")

    def test_paired_channel_needs_the_same_selection(self):
        base = load("m261-full-before")
        paired, _ = fields.edit_fields(base, [fields.FieldEdit("Mixing", "InputChannel[4]/Signal", "Relation", 1)])
        show, _ = recall_filter.set_safe(paired, [{"target": "input", "number": 5, "on": True, "parameters": ["eq"]}])
        self.refused(show, "1.00", "paired")


if __name__ == "__main__":
    unittest.main()
