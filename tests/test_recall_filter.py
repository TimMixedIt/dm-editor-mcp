"""Recall Safe and Focus. The editor states m210 ... m213 (DM Editor 2.0.0) are the references; m214 was written by the
library, loaded in the Editor and saved back as m215."""

import unittest
from pathlib import Path

from dm_editor_mcp import recall_filter, scenes
from dm_editor_mcp.showfile import ShowFile

LOCAL = Path(__file__).resolve().parent.parent / "fixtures" / "local"
NAMES = ("m210-base", "m210-recallsafe", "m211-focus", "m212-focus-all", "m213-focus-dca")


def load(name):
    return ShowFile.open(LOCAL / f"{name}.dmxf")


def scene_info(show, number):
    file = next(s["file"] for s in scenes.settings(show)["scenes"] if s["number"] == number)
    return scenes._scene_info(show, file)[1]


def channel_items(objects):
    return [o for o in objects if o["target"] in recall_filter.COLUMNS]


@unittest.skipUnless(all((LOCAL / f"{n}.dmxf").exists() for n in NAMES), "editor fixtures m210-m213 missing")
class EditorStates(unittest.TestCase):
    def test_factory(self):
        base = load("m210-base")
        self.assertFalse(recall_filter.safe_beyond_factory(base))
        self.assertEqual([o["target"] for o in recall_filter.safe_settings(base)["objects"]],
                         ["rack_allocation", "fader_bank"])
        self.assertEqual(recall_filter.focus_settings(base, "1.00")["objects"],
                         [{"target": "fader_bank", "on": True}])

    def test_recall_safe_matches_editor(self):
        base, editor = load("m210-base"), load("m210-recallsafe")
        wanted = recall_filter.safe_settings(editor)["objects"]
        items = [{k: v for k, v in o.items() if k != "partly"} for o in wanted]
        self.assertFalse([o for o in wanted if "partly" in o])
        result, summary = recall_filter.set_safe(base, items)
        self.assertEqual(recall_filter.safe_settings(result)["objects"], wanted)
        self.assertEqual(summary["status"], "confirmed")
        self.assertTrue(recall_filter.safe_beyond_factory(result))

    def test_focus_matches_editor_bytes(self):
        for name in ("m211-focus", "m213-focus-dca"):
            editor, result = load(name), load("m210-base")
            for number in ("1.00", "5.00"):
                read = recall_filter.focus_settings(editor, number)
                items = channel_items(read["objects"])
                result, _ = recall_filter.set_focus(result, number, items, read["focus_on"])
                with self.subTest(name=name, scene=number):
                    self.assertEqual(scene_info(result, number), scene_info(editor, number))

    @unittest.skipUnless((LOCAL / "m215-recall-focus-rt.dmxf").exists(), "roundtrip fixture m215 missing")
    def test_library_output_survives_the_editor(self):
        base, saved = load("m210-base"), load("m215-recall-focus-rt")
        result, _ = recall_filter.set_safe(base, [
            {"target": "input", "number": 2, "on": True, "parameters": ["eq", "fader", "name"]},
            {"target": "mix", "number": 2, "on": True}, {"target": "dca", "number": 2, "on": True, "parameters": ["fader"]},
            {"target": "premium_rack", "rack": "a", "number": 1, "side": "A", "on": True},
            {"target": "stereo", "number": 1, "on": True, "parameters": ["eq"]}])
        result, _ = recall_filter.set_focus(result, "1.00", [
            {"target": "input", "number": 1, "parameters": ["ha", "eq", "to_mix_1_12"]},
            {"target": "matrix", "number": 1, "parameters": ["patch", "fader"]},
            {"target": "dca", "number": 1, "parameters": "all"}], True)
        result, _ = recall_filter.set_focus(result, "5.00", [
            {"target": "input", "number": 3, "parameters": ["name"]},
            {"target": "stereo", "number": 1, "parameters": "all"}], True)
        self.assertEqual(recall_filter.safe_settings(result), recall_filter.safe_settings(saved))
        for number in ("1.00", "5.00"):
            self.assertEqual(scene_info(result, number), scene_info(saved, number))

    def test_focus_all_is_read(self):
        read = recall_filter.focus_settings(load("m212-focus-all"), "5.00")
        self.assertEqual(set(read["indicators"].values()), {"all"})
        self.assertEqual(sum(o.get("parameters") == "all" for o in read["objects"]), 120 + 48 + 12 + 2 + 24)

    def test_removing_restores_factory(self):
        base = load("m210-base")
        item = {"target": "input", "number": 1, "parameters": ["eq", "fader"]}
        set_, _ = recall_filter.set_focus(base, "1.00", [item], True)
        self.assertEqual(recall_filter.focus_settings(set_, "1.00")["indicators"]["in"], "partly")
        cleared, _ = recall_filter.set_focus(set_, "1.00", [{**item, "parameters": []}], False)
        self.assertEqual(scene_info(cleared, "1.00"), scene_info(base, "1.00"))

    def test_focus_switch_of_racks_and_other_objects(self):
        base = load("m210-base")
        items = [{"target": "premium_rack", "rack": "a", "number": 1, "on": True},
                 {"target": "geq_rack", "number": 2, "side": "B", "on": True}, {"target": "automixer", "on": True}]
        result, summary = recall_filter.set_focus(base, "1.00", items, True)
        self.assertEqual(summary["status"], "confirmed")
        read = recall_filter.focus_settings(result, "1.00")
        self.assertEqual([(o["target"], o.get("side")) for o in read["objects"] if o["on"]],
                         [("geq_rack", "B"), ("premium_rack", "A"), ("premium_rack", "B"), ("automixer", None), ("fader_bank", None)])
        self.assertEqual(read["indicators"]["rack"], "partly")
        cleared, _ = recall_filter.set_focus(result, "1.00", [{**item, "on": False} for item in items], False)
        self.assertEqual(recall_filter.focus_settings(cleared, "1.00")["objects"],
                         recall_filter.focus_settings(base, "1.00")["objects"])

    def test_recall_leaves_a_safe_channel(self):
        show, _ = recall_filter.set_safe(load("m210-base"), [{"target": "input", "number": 3, "on": True}])
        self.assertEqual(scenes.recall(show, "1.00")[1]["recall_safe"], 1)

    def test_bad_input(self):
        base = load("m210-base")
        for items in ([], [{"target": "input", "number": 121, "on": True}], [{"target": "input", "number": 1}],
                      [{"target": "premium_rack", "number": 1, "on": True}],
                      [{"target": "matrix", "number": 1, "parameters": ["to_matrix"]}],
                      [{"target": "automixer", "parameters": "all"}]):
            with self.subTest(items=items), self.assertRaises(ValueError):
                recall_filter.set_safe(base, items)
        with self.assertRaises(ValueError):
            recall_filter.set_focus(base, "1.00", [{"target": "premium_rack", "rack": "a", "number": 1,
                                                    "parameters": []}])


if __name__ == "__main__":
    unittest.main()
