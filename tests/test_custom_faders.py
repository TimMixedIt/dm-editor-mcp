"""Custom Fader Banks: channel codes, library edits and the DM Editor series m89-m91."""

from pathlib import Path
import unittest

from dm_editor_mcp import ShowFile, custom_faders as cf, fields as f

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "local"


def kinds(row):
    return [(c["kind"], c.get("number")) for c in row["faders"] if c["kind"] != "none"]


class CodeTests(unittest.TestCase):
    def test_codes(self):
        for channel, code in (({"kind": "none"}, 0), ({"kind": "channel", "number": 13}, 0x0C0C0000),
                              ({"kind": "mix", "number": 4}, 0x10030000), ({"kind": "matrix", "number": 12}, 0x140B0000),
                              ({"kind": "stereo", "number": 2}, 0x18010001), ({"kind": "dca", "number": 24}, 0x1C170000),
                              ({"kind": "monitor", "number": 1}, 0x20000000), ({"kind": "cue", "number": 1}, 0x24000000)):
            self.assertEqual((cf.encode(channel), cf.decode(code)), (code, channel))
        self.assertEqual(cf.decode(0x28000000), {"kind": "raw", "code": 0x28000000})
        for kind, code in (("send_main", 0x04000000), ("selected_ch", 0x30000000), ("surround_monitor", 0x3C000000),
                           ("immersive_main", 0x40000000), ("immersive_reverb", 0x44000000)):
            self.assertEqual((cf.encode({"kind": kind}), cf.decode(code)), (code, {"kind": kind}))

    def test_rejects(self):
        row = {"bay": "L", "layer": 1, "row": "A"}
        for bad in ({**row, "bay": "R", "name": "x"}, {**row, "layer": 5, "name": "x"}, {**row, "row": "F", "name": "x"},
                    {**row, "name": "ninechars"}, row, {**row, "faders": [{"position": 13, "kind": "none"}]},
                    {**row, "faders": [{"position": 1, "kind": "channel", "number": 121}]},
                    {**row, "faders": [{"position": 1, "kind": "none"}] * 2}):
            with self.assertRaises(ValueError, msg=bad):
                cf.edits([bad])


@unittest.skipUnless((FIXTURES / "01-base.dmxf").is_file(), "Local base show is absent")
class ShowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = ShowFile.open(FIXTURES / "01-base.dmxf")

    def test_factory_state(self):
        got = cf.settings(self.base)
        self.assertEqual([r["name"] for r in got["banks"][:6]],
                         ["Custom1A", "Custom1B", "Custom1C", "Custom1D", "Custom1E", "Custom2A"])
        self.assertTrue(all(c == {"kind": "none"} for r in got["banks"] for c in r["faders"]))
        self.assertEqual(got["plus_one"], {"L": {"kind": "none"}, "C": {"kind": "stereo", "number": 1}})
        self.assertEqual((got["main"]["C"], got["main"]["D"]), ({"kind": "stereo", "number": 1}, {"kind": "stereo", "number": 3}))

    def test_edit_changes_only_the_bank(self):
        item = {"bay": "C", "layer": 2, "row": "C", "name": "Drums", "faders": [
            {"position": 1, "kind": "channel", "number": 1}, {"position": 12, "kind": "mix", "number": 48}]}
        result, differences = f.edit_fields(self.base, cf.edits([item]))
        self.assertEqual(len(differences), 3)
        self.assertEqual({d.status for d in differences}, {"confirmed"})
        row = cf.settings(result, "C", 2, "C")["banks"][0]
        self.assertEqual((row["name"], kinds(row)), ("Drums", [("channel", 1), ("mix", 48)]))
        changed = [(r["bay"], r["layer"], r["row"]) for r, old in zip(cf.settings(result)["banks"], cf.settings(self.base)["banks"]) if r != old]
        self.assertEqual(changed, [("C", 2, "C")])

    def test_main_and_plus_one(self):
        edits = cf.edits([], {"A": {"kind": "dca", "number": 1}}, {"L": {"kind": "mix", "number": 3}})
        result, _ = f.edit_fields(self.base, edits)
        got, old = cf.settings(result), cf.settings(self.base)
        self.assertEqual((got["main"]["A"], got["plus_one"]["L"]), ({"kind": "dca", "number": 1}, {"kind": "mix", "number": 3}))
        self.assertEqual((got["banks"], got["main"]["B"], got["plus_one"]["C"]), (old["banks"], old["main"]["B"], old["plus_one"]["C"]))
        with self.assertRaises(ValueError):
            cf.edits([], {"G": {"kind": "none"}})


@unittest.skipUnless((FIXTURES / "m91-cfb-rt.dmxf").is_file(), "Local m89-m91 custom fader series is absent")
class EditorTests(unittest.TestCase):
    def test_assignments_made_in_the_editor(self):
        show = ShowFile.open(FIXTURES / "m89-cfb-probe.dmxf")
        self.assertEqual(kinds(cf.settings(show, "L", 1, "A")["banks"][0]), [
            ("dca", 1), ("channel", 13), ("mix", 4), ("matrix", 12), ("stereo", 1), ("mix", 18), ("stereo", 2),
            ("stereo", 3), ("dca", 24)])
        self.assertEqual(kinds(cf.settings(show, "L", 1, "B")["banks"][0]), [("monitor", 1)])
        self.assertEqual(kinds(cf.settings(show, "C", 1, "B")["banks"][0]), [("cue", 1)])

    def test_editor_keeps_the_library_file(self):
        library, editor = (ShowFile.open(FIXTURES / name) for name in ("m90-cfb-lib.dmxf", "m91-cfb-rt.dmxf"))
        self.assertEqual(cf.settings(library), cf.settings(editor))
        self.assertEqual(kinds(cf.settings(editor, "L", 1, "A")["banks"][0]), [
            ("channel", 1), ("channel", 120), ("mix", 48), ("matrix", 1), ("stereo", 1), ("stereo", 2), ("stereo", 3),
            ("stereo", 4), ("dca", 13), ("monitor", 2), ("cue", 1), ("cue", 2)])
