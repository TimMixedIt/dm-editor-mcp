"""User Defined Keys: catalog, factory state and library edits."""

from pathlib import Path
import unittest

from dm_editor_mcp import ShowFile, fields as f, user_keys as uk

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "local"


class CatalogTests(unittest.TestCase):
    def test_catalog_entries_are_writable(self):
        for kind, lines, width in (("key", uk.LINES, uk.LINE_MAX), ("knob", uk.KNOB_LINES, uk.KNOB_LINE_MAX)):
            for function, entry in uk.catalog(kind).items():
                self.assertLess(len(function), 128)
                self.assertEqual(len(entry["label"]), lines)
                self.assertTrue(all(len(line) <= width for line in entry["label"]), function)
        self.assertIn("TAP TEMPO,1,,", uk.catalog())
        self.assertIn("HPF FREQUENCY", uk.catalog("encoder"))


@unittest.skipUnless((FIXTURES / "01-base.dmxf").is_file(), "Local base show is absent")
class ShowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = ShowFile.open(FIXTURES / "01-base.dmxf")

    def test_factory_state(self):
        self.assertEqual(len(uk.settings(self.base)),
                         (4 * 6 + 4 * 12 + 2 * 6) + 4 * 4 + 5 + (4 * 12 + 3 * 4 + 3 * 2 + 4))
        self.assertEqual(uk.settings(self.base, "keys", "A")[5],
                         {"area": "keys", "bank": "A", "key": 6, "function": "TAP TEMPO,1,,",
                          "label": ["TAP TEMPO", "TEMPO 1", "", "120 BPM"], "color": "Orange"})

    def test_new_function_brings_label_and_color(self):
        item = {"area": "keys", "bank": "D", "key": 1, "function": "SET NOMINAL VALUE,,,"}
        result, differences = f.edit_fields(self.base, uk.edits(self.base, [item]))
        self.assertEqual({d.status for d in differences}, {"confirmed"})
        row = uk.settings(result, "keys", "D")[0]
        self.assertEqual((row["function"], row["label"][0], row["color"]), ("SET NOMINAL VALUE,,,", "TO NOMINAL", "Green"))
        changed = [(a["bank"], a["key"]) for a, b in zip(uk.settings(result), uk.settings(self.base)) if a != b]
        self.assertEqual(changed, [("D", 1)])

    def test_label_only(self):
        result, _ = f.edit_fields(self.base, uk.edits(self.base, [{"area": "keys", "bank": "A", "key": 6, "label": ["TAP"]}]))
        row = uk.settings(result, "keys", "A")[5]
        self.assertEqual((row["function"], row["label"]), ("TAP TEMPO,1,,", ["TAP", "", "", ""]))

    def test_rejects(self):
        key = {"area": "keys", "bank": "A", "key": 1}
        for bad in ({**key, "bank": "E", "color": "Green"}, {**key, "key": 7, "color": "Green"}, key,
                    {**key, "function": "TAP TEMPO,9,,"}, {**key, "label": ["elevenchars"]}, {**key, "color": "Pink"},
                    {**key, "area": "glass", "color": "Green"},
                    {**key, "area": "screen", "color": "Green"}):
            with self.assertRaises(ValueError, msg=bad):
                uk.edits(self.base, [bad])
        with self.assertRaises(ValueError):
            uk.edits(self.base, [{**key, "color": "Green"}] * 2)

    def test_knobs_encoders_and_dm7_control(self):
        items = [{"area": "knobs", "bank": "4", "key": 1, "function": "DYN1,THRESHOLD,SELECTED CH,THIS BAY"},
                 {"area": "encoders", "bank": "1", "key": 2, "function": "PAN/BALANCE"},
                 {"area": "control_keys", "bank": "D", "key": 12, "function": "TAP TEMPO,1,,"},
                 {"area": "control_knobs", "bank": "1", "key": 4, "label": ["Licht"]}]
        result, _ = f.edit_fields(self.base, uk.edits(self.base, items))
        self.assertEqual(uk.settings(result, "knobs", "4")[0]["label"], ["SEL D1 THR", "", ""])
        self.assertEqual(uk.settings(result, "encoders", "1")[1]["function"], "PAN/BALANCE")
        self.assertEqual(uk.settings(result, "control_keys", "D")[11]["label"][0], "TAP TEMPO")
        self.assertEqual(uk.settings(result, "control_knobs")[3]["label"], ["Licht", "", ""])
        self.assertEqual(sum(a != b for a, b in zip(uk.settings(result), uk.settings(self.base))), 4)
        for bad in ({"area": "encoders", "bank": "1", "key": 1, "color": "Red"},
                    {"area": "knobs", "bank": "1", "key": 1, "function": "TAP TEMPO,1,,"},
                    {"area": "keys", "bank": "A", "key": 1, "function": "HPF FREQUENCY"}):
            with self.assertRaises(ValueError, msg=bad):
                uk.edits(self.base, [bad])


@unittest.skipUnless((FIXTURES / "m94-udk-rt.dmxf").is_file(), "Local m92-m94 user key series is absent")
class EditorTests(unittest.TestCase):
    def test_keys_assigned_in_the_editor(self):
        show = ShowFile.open(FIXTURES / "m92-udk-start.dmxf")
        self.assertEqual([r["function"] for r in uk.settings(show, "keys", "D")], [
            "TAP TEMPO,2,,", "TALKBACK,ON,LATCH,CURRENT GROUP", "CH ON,SPECIFIC CH,CH,3",
            "SENDS ON FADER,MIX 3,WITH CUE,BAY B", "CUE,CLEAR CUE,CUE A,", "SCENE,INC RECALL,THIS SIDE,"])

    def test_editor_keeps_the_library_file(self):
        library, editor = (ShowFile.open(FIXTURES / name) for name in ("m93-udk-lib.dmxf", "m94-udk-rt.dmxf"))
        self.assertEqual(uk.settings(library), uk.settings(editor))
        self.assertEqual([r["function"] for r in uk.settings(editor, "screen", "4")][:2],
                         ["TAP TEMPO,1,,", "SCENE,INC RECALL,THIS SIDE,"])
        self.assertEqual(uk.settings(editor, "keys", "C")[5]["label"], ["TAP", "DELAY", "", ""])


@unittest.skipUnless((FIXTURES / "m511-surface-editor.dmxf").is_file(), "Local m510/m511 surface series is absent")
class SurfaceEditorTests(unittest.TestCase):
    def test_editor_keeps_knobs_encoders_and_dm7_control(self):
        library, editor = (ShowFile.open(FIXTURES / name) for name in ("m510-surface-lib.dmxf", "m511-surface-editor.dmxf"))
        self.assertEqual(uk.settings(library), uk.settings(editor))


if __name__ == "__main__":
    unittest.main()
