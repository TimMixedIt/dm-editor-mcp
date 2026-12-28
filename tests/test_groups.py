"""DCA and mute groups against the local DM Editor 2.0.0 files m41 to m43."""

from pathlib import Path
import unittest

from dm_editor_mcp import ShowFile, fields as f, groups as g
from dm_editor_mcp.compare import compare_shows

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "local"
META = ("/1:Project", "/4:Setup/SetupBackupFile.bup.old/1:Setup", "/5:Setup/SetupBackupFile.bup/1:Setup",
        "/4:Setup/SetupBackupFile.bup.old/2:CnsSetup", "/5:Setup/SetupBackupFile.bup/2:CnsSetup")
mixing = lambda a, b: [d for d in compare_shows(a, b) if d.part == "mms_values" and d.path.endswith("1:Mixing")]
A = lambda grp, n, mem, i, on=True: {"kind": "assign", "group": grp, "number": n, "member": mem, "index": i, "assigned": on}


class ValidationTests(unittest.TestCase):
    def test_limits(self):
        for bad in ({"kind": "dca", "number": 0, "name": "x"}, {"kind": "dca", "number": 25, "name": "x"}, {"kind": "dca", "number": 1}, {"kind": "dca", "number": 1, "name": ""},
                    {"kind": "dca", "number": 1, "name": "123456789"}, {"kind": "dca", "number": 1, "fader_db": 10.5}, {"kind": "dca", "number": 1, "mute_target": "X"},
                    {"kind": "mute", "number": 13, "name": "x"}, {"kind": "mute", "number": 1}, A("dca", 1, "CH", 121), A("dca", 1, "ST", 3), A("mute", 13, "CH", 1), A("dca", 25, "CH", 1),
                    A("x", 1, "CH", 1), A("dca", 1, "XX", 1), {"kind": "nope"}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                g.edits([bad])
        with self.assertRaises(ValueError):
            g.edits([])
        edits = g.edits([A("dca", 24, "ST", 2), A("mute", 12, "CH", 120, False)])
        self.assertEqual([(e.path, e.element, e.value) for e in edits], [("Stereo[2]/DCA", 23, 1), ("Stereo[3]/DCA", 23, 1), ("InputChannel[119]/MuteGroup", 11, 0)])


@unittest.skipUnless((FIXTURES / "m41-dca.dmxf").is_file(), "Local m41 file is absent")
class FixtureTests(unittest.TestCase):
    def test_typed_settings_reproduce_the_editor_file(self):
        base, m41 = ShowFile.open(FIXTURES / "01-base.dmxf"), ShowFile.open(FIXTURES / "m41-dca.dmxf")
        items = [{"kind": "dca", "number": 1, "name": "Drums"}, {"kind": "dca", "number": 2, "name": "Bass", "mute_target": "PRE_POST"}, {"kind": "mute", "number": 2, "name": "Vocals"},
                 A("dca", 1, "CH", 1), A("dca", 1, "CH", 2), A("dca", 1, "CH", 13), A("dca", 1, "MX", 1), A("dca", 1, "MT", 1), A("dca", 1, "ST", 1), A("dca", 2, "CH", 1), A("dca", 2, "CH", 120),
                 A("mute", 1, "CH", 1), A("mute", 1, "CH", 3), A("mute", 1, "MX", 2)]
        result, diffs = f.edit_fields(base, g.edits(items))
        self.assertTrue(all(d.status == "confirmed" for d in diffs))
        self.assertEqual(len(diffs), 16)
        for d in compare_shows(result, m41):
            self.assertTrue(d.part == "save_metadata" or d.path in META, d)
        self.assertEqual(g.settings(result)[0]["members"], ["CH1", "CH2", "CH13", "MX1", "MT1", "ST A"])
        self.assertEqual(g.settings(result)[1]["members"], ["CH1", "CH120"])
        self.assertEqual(g.settings(result, "mute")[0]["members"], ["CH1", "CH3", "MX2"])


@unittest.skipUnless((FIXTURES / "m43-dca-rt.dmxf").is_file(), "Local m42/m43 series is absent")
class RoundtripTests(unittest.TestCase):
    def test_typed_settings_reproduce_m42_and_the_editor_roundtrip_changes_no_mixing_byte(self):
        base, lib, rt = (ShowFile.open(FIXTURES / f"{n}.dmxf") for n in ("01-base", "m42-dca-lib", "m43-dca-rt"))
        items = [{"kind": "dca", "number": 3, "fader_db": 10.0}, {"kind": "dca", "number": 4, "fader_db": -12.5}, {"kind": "dca", "number": 5, "fader_db": "-inf"},
                 {"kind": "dca", "number": 6, "fader_db": -70.0}, {"kind": "dca", "number": 24, "name": "ABCDEFGH", "mute_target": "PRE_POST"}, {"kind": "mute", "number": 12, "name": "ABCDEFGH"},
                 A("dca", 24, "CH", 120), A("dca", 24, "MX", 48), A("dca", 24, "MT", 12), A("dca", 24, "ST", 2), A("mute", 12, "CH", 120), A("mute", 12, "MX", 48), A("mute", 12, "MT", 12), A("mute", 12, "ST", 2)]
        result, _ = f.edit_fields(base, g.edits(items))
        self.assertEqual(mixing(result, lib), [])
        self.assertEqual(mixing(lib, rt), [])
        self.assertEqual([r["fader_db"] for r in g.settings(rt)[2:6]], [10.0, -12.5, "-inf", -70.0])
        self.assertEqual(g.settings(rt)[23]["members"], ["CH120", "MX48", "MT12", "ST B"])
        self.assertEqual(g.settings(rt, "mute")[11]["name"], "ABCDEFGH")


if __name__ == "__main__":
    unittest.main()
