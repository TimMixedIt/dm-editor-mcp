"""Input channel sends against the local DM Editor 2.0.0 file m32-sends."""

from pathlib import Path
import unittest

from dm_editor_mcp import ShowFile, bus_setup, channel_sends as cs, fields as f
from dm_editor_mcp.compare import compare_shows

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "local"
M32 = [{"channel": 1, "target": "MX", "number": 1, "level_db": 0.0}, {"channel": 1, "target": "MX", "number": 2, "level_db": -6.0},
       {"channel": 1, "target": "MX", "number": 3, "pre": True}, {"channel": 1, "target": "MX", "number": 4, "on": False},
       {"channel": 1, "target": "MX", "number": 5, "level_db": -6.0, "pre": True}, {"channel": 1, "target": "MX", "number": 6, "level_db": 3.0},
       {"channel": 1, "target": "MX", "number": 48, "level_db": 0.0}, {"channel": 1, "target": "MT", "number": 1, "level_db": -6.0},
       {"channel": 1, "target": "MT", "number": 3, "pre": True}, {"channel": 1, "target": "MT", "number": 12, "on": False},
       {"channel": 2, "target": "MX", "number": 1, "level_db": -6.0}]


class ValidationTests(unittest.TestCase):
    def test_limits_and_values(self):
        for bad in ({"channel": 0, "target": "MX", "number": 1, "level_db": 0}, {"channel": 1, "target": "MX", "number": 49, "level_db": 0},
                    {"channel": 1, "target": "MT", "number": 13, "level_db": 0}, {"channel": 1, "target": "XX", "number": 1, "level_db": 0},
                    {"channel": 1, "target": "MX", "number": 1, "level_db": 10.5}, {"channel": 1, "target": "MX", "number": 1, "level_db": -138.5},
                    {"channel": 1, "target": "MX", "number": 1, "level_db": True}, {"channel": 1, "target": "MX", "number": 1}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                cs.edits([bad])
        with self.assertRaises(ValueError):
            cs.edits([])
        self.assertEqual([e.value for e in cs.edits([{"channel": 120, "target": "MT", "number": 12, "level_db": "-inf", "pre": False, "on": True}])], [-32768, 0, 1])

    def test_bus_and_stereo_limits(self):
        for source, bad in (("bus", {"channel": 49, "target": "MT", "number": 1, "level_db": 0}), ("bus", {"channel": 0, "target": "MT", "number": 1, "level_db": 0}),
                            ("bus", {"channel": 1, "target": "MX", "number": 1, "level_db": 0}), ("bus", {"channel": 1, "target": "MT", "number": 13, "level_db": 0}),
                            ("stereo", {"channel": 3, "target": "MT", "number": 1, "level_db": 0}), ("stereo", {"channel": 0, "target": "MT", "number": 1, "level_db": 0}),
                            ("stereo", {"channel": 1, "target": "MX", "number": 1, "level_db": 0}), ("stereo", {"channel": 2, "target": "MT", "number": 12, "level_db": 10.5}),
                            ("stereo", {"channel": 2, "target": "MT", "number": 12, "level_db": -139}), ("stereo", {"channel": 2, "target": "MT", "number": 12}),
                            ("bogus", {"channel": 1, "target": "MT", "number": 1, "level_db": 0})):
            with self.subTest(source=source, bad=bad), self.assertRaises(ValueError):
                cs.edits([bad], source)
        with self.assertRaises(ValueError):
            cs._paths("bus", 1, "MX", 1)  # bus sends have no MX target

    def test_bus_and_stereo_paths(self):
        self.assertEqual([e.path for e in cs.edits([{"channel": 48, "target": "MT", "number": 12, "on": True}], "bus")], ["Mix[47]/ToMatrix[11]"])
        st_b = cs.edits([{"channel": 2, "target": "MT", "number": 12, "level_db": 3.0}], "stereo")
        self.assertEqual([(e.path, e.field, e.value) for e in st_b], [("Stereo[2]/ToMatrix[11]", "Level", 300), ("Stereo[3]/ToMatrix[11]", "Level", 300)])
        st_a = cs.edits([{"channel": 1, "target": "MT", "number": 3, "pre": True}], "stereo")
        self.assertEqual([(e.path, e.field, e.value) for e in st_a], [("Stereo[0]/ToMatrix[2]", "Pre", 1), ("Stereo[1]/ToMatrix[2]", "Pre", 1)])


@unittest.skipUnless((FIXTURES / "m32-sends.dmxf").is_file(), "Local m32 sends file is absent")
class FixtureTests(unittest.TestCase):
    def test_typed_sends_reproduce_the_editor_file(self):
        base, m32 = ShowFile.open(FIXTURES / "01-base.dmxf"), ShowFile.open(FIXTURES / "m32-sends.dmxf")
        result, diffs = f.edit_fields(base, cs.edits(M32))
        self.assertTrue(all(d.status == "confirmed" for d in diffs))
        self.assertEqual(len(diffs), 12)
        for d in compare_shows(result, m32):
            if d.part != "save_metadata":
                self.assertIn(d.path, ("/1:Project", "/4:Setup/SetupBackupFile.bup.old/1:Setup", "/5:Setup/SetupBackupFile.bup/1:Setup",
                                       "/4:Setup/SetupBackupFile.bup.old/2:CnsSetup", "/5:Setup/SetupBackupFile.bup/2:CnsSetup"), d)
        rows = {(r["target"], r["number"]): r for r in cs.settings(result, 1)["sends"]}
        self.assertEqual(rows[("MX", 6)]["level_db"], 3.0)
        self.assertEqual((rows[("MX", 4)]["on"], rows[("MX", 3)]["pre"], rows[("MT", 12)]["on"]), (False, True, False))
        self.assertEqual(len(rows), 10)
        self.assertEqual(cs.settings(result, 2, "MX")["sends"], [{"target": "MX", "number": 1, "level_db": -6.0, "pre": False, "on": True}])
        self.assertEqual(cs.settings(base, 1)["sends"], [])


@unittest.skipUnless((FIXTURES / "01-base.dmxf").is_file(), "Local 01-base file is absent")
class StereoMatrixPairTests(unittest.TestCase):
    """m422, m423: the Editor writes level, pre and on of a send to a stereo matrix pair to both matrices."""

    def test_every_source_writes_both_matrices(self):
        base = ShowFile.open(FIXTURES / "01-base.dmxf")
        show, _ = f.edit_fields(base, bus_setup.edits(base, [{"pair": 3, "signal_type": "STEREO"}], "matrix"))
        for source, paths in (("channel", ["InputChannel[10]/ToMatrix"]), ("bus", ["Mix[10]/ToMatrix"]),
                              ("stereo", ["Stereo[0]/ToMatrix", "Stereo[1]/ToMatrix"])):
            with self.subTest(source=source):
                number = 1 if source == "stereo" else 11
                out = cs.edits([{"channel": number, "target": "MT", "number": 4, "level_db": -9.0, "pre": True}], source, show)
                self.assertEqual({(e.path, e.field) for e in out},
                                 {(f"{path}[{bus}]", field) for path in paths for bus in (2, 3) for field in ("Level", "Pre")})
        own = cs.edits([{"channel": 1, "target": "MT", "number": 3, "level_db": -3.0}, {"channel": 1, "target": "MT", "number": 4, "level_db": -9.0}], show=show)
        self.assertEqual([(e.path, e.value) for e in own], [("InputChannel[0]/ToMatrix[2]", -300), ("InputChannel[0]/ToMatrix[3]", -900)])
        self.assertEqual(len(cs.edits([{"channel": 1, "target": "MT", "number": 5, "on": False}], show=show)), 1)

@unittest.skipUnless((FIXTURES / "m34-sends-rt.dmxf").is_file(), "Local m33/m34 sends series is absent")
class RoundtripTests(unittest.TestCase):
    def test_typed_sends_reproduce_m33_and_the_editor_roundtrip_changes_no_mixing_byte(self):
        base, lib, rt = (ShowFile.open(FIXTURES / f"{n}.dmxf") for n in ("01-base", "m33-sends-lib", "m34-sends-rt"))
        items = [{"channel": 3, "target": "MX", "number": 1, "level_db": 10.0}, {"channel": 3, "target": "MX", "number": 2, "level_db": -70.0},
                 {"channel": 3, "target": "MX", "number": 3, "level_db": -12.5, "pre": True, "on": False},
                 {"channel": 3, "target": "MT", "number": 12, "level_db": 10.0, "pre": True},
                 {"channel": 120, "target": "MX", "number": 48, "level_db": -6.0}, {"channel": 3, "target": "MX", "number": 25, "level_db": 0.0},
                 {"channel": 3, "target": "MX", "number": 4, "level_db": -1.25}]
        result, _ = f.edit_fields(base, cs.edits(items))
        self.assertEqual([d for d in compare_shows(result, lib) if d.part == "mms_values" and d.path.endswith("1:Mixing")], [])
        self.assertEqual([d for d in compare_shows(lib, rt) if d.part == "mms_values" and d.path.endswith("1:Mixing")], [])
        self.assertEqual(cs.settings(rt, 3, "MX")["sends"][3], {"target": "MX", "number": 4, "level_db": -1.25, "pre": False, "on": True})


@unittest.skipUnless((FIXTURES / "m56-buss.dmxf").is_file(), "Local m55/m56 series is absent")
class BusStereoRoundtripTests(unittest.TestCase):
    def test_bus_and_stereo_sends_reproduce_m55_and_the_editor_roundtrip_changes_no_mixing_byte(self):
        base, lib, rt = (ShowFile.open(FIXTURES / f"{n}.dmxf") for n in ("01-base", "m55-bussend-lib", "m56-buss"))
        edits = cs.edits([{"channel": 1, "target": "MT", "number": 1, "level_db": 0.0}, {"channel": 1, "target": "MT", "number": 2, "level_db": -6.0, "pre": True},
                          {"channel": 1, "target": "MT", "number": 12, "level_db": 10.0}, {"channel": 2, "target": "MT", "number": 1, "level_db": -70.0, "on": False},
                          {"channel": 48, "target": "MT", "number": 12, "level_db": -12.5, "pre": True}], "bus")
        edits += cs.edits([{"channel": 1, "target": "MT", "number": 1, "level_db": -3.0}, {"channel": 1, "target": "MT", "number": 3, "pre": True, "level_db": -1.25},
                           {"channel": 2, "target": "MT", "number": 12, "level_db": 3.0, "on": False}], "stereo")
        result, diffs = f.edit_fields(base, edits)
        self.assertTrue(all(d.status == "confirmed" for d in diffs))
        mixing = lambda a, b: [d for d in compare_shows(a, b) if d.part == "mms_values" and d.path.endswith("1:Mixing")]
        self.assertEqual(mixing(result, lib), [])
        self.assertEqual(mixing(lib, rt), [])
        self.assertEqual(cs.settings(rt, 2, source="stereo")["sends"], [{"target": "MT", "number": 12, "level_db": 3.0, "pre": False, "on": False}])


if __name__ == "__main__":
    unittest.main()
