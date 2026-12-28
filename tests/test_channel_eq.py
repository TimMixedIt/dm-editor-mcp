"""Input channel EQ against the local DM Editor 2.0.0 file m29-ch-eq."""

from pathlib import Path
import unittest

from dm_editor_mcp import ShowFile, channel_eq as eq, fields as f
from dm_editor_mcp.compare import compare_shows

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "local"
CH1_A = [{"kind": "band", "channel": 1, "band": 1, "freq_hz": 170.0, "gain_db": 6.0, "shelf_q": 5.0},
         {"kind": "band", "channel": 1, "band": 2, "gain_db": -4.0}, {"kind": "band", "channel": 1, "band": 3, "q": 1.0},
         {"kind": "band", "channel": 1, "band": 4, "gain_db": 3.0}, {"kind": "attenuator", "channel": 1, "gain_db": -3.0},
         {"kind": "hpf", "channel": 1, "on": True, "freq_hz": 100.0}, {"kind": "lpf", "channel": 1, "on": True, "freq_hz": 12500.0}]
CH1_B = [{"kind": "band", "channel": 1, "bank": "B", "band": 1, "gain_db": 2.0}, {"kind": "type", "channel": 1, "bank": "B", "eq_type": "AGGRESSIVE"},
         {"kind": "active_bank", "channel": 1, "bank": "B"}]
CH2 = [{"kind": "band", "channel": 2, "band": 2, "gain_db": -2.0}]


class ValidationTests(unittest.TestCase):
    def test_limits(self):
        bad = ({"kind": "band", "channel": 1, "band": 1, "gain_db": 18.5}, {"kind": "band", "channel": 1, "band": 1, "q": 0.05},
               {"kind": "band", "channel": 1, "band": 5, "gain_db": 0}, {"kind": "band", "channel": 0, "band": 1, "gain_db": 0},
               {"kind": "band", "channel": 1, "bank": "C", "band": 1, "gain_db": 0}, {"kind": "band", "channel": 1, "band": 2, "shelf": True},
               {"kind": "band", "channel": 1, "band": 1, "freq_hz": 19.0}, {"kind": "attenuator", "channel": 1, "gain_db": 1.0}, {"kind": "attenuator", "channel": 1, "gain_db": -30.5},
               {"kind": "band", "channel": 1, "band": 1, "shelf_q": 10.5},
               {"kind": "hpf", "channel": 1, "freq_hz": 20001}, {"kind": "type", "channel": 1, "eq_type": "NOPE"}, {"kind": "nope", "channel": 1},
               {"kind": "band", "channel": 1, "band": 1})
        for item in bad[:-1]:
            with self.subTest(item=item), self.assertRaises(ValueError):
                eq.edits([item])
        with self.assertRaises(ValueError):
            eq.edits([bad[-1]])
        ok = eq.edits([{"kind": "attenuator", "channel": 1, "gain_db": -30.0}, {"kind": "band", "channel": 1, "band": 4, "shelf_q": 10.0},
                       {"kind": "type", "channel": 1, "eq_type": "LEGACY"}, {"kind": "eq_on", "channel": 1, "on": False}])
        self.assertEqual([e.value for e in ok], [-3000, 10000, "LEGACY", 0])
        edge = eq.edits([{"kind": "band", "channel": 120, "band": 3, "freq_hz": 20000.0, "gain_db": -18.0, "q": 16.0}])
        self.assertEqual([e.value for e in edge], [200000, -1800, 16000])


@unittest.skipUnless((FIXTURES / "m29-ch-eq.dmxf").is_file(), "Local m29 channel EQ file is absent")
class FixtureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = ShowFile.open(FIXTURES / "01-base.dmxf")
        cls.m29 = ShowFile.open(FIXTURES / "m29-ch-eq.dmxf")

    def test_typed_settings_reproduce_the_values_set_in_the_editor(self):
        result, diffs = f.edit_fields(self.base, eq.edits(CH1_A + CH1_B + CH2))
        self.assertEqual(len(diffs), 15)
        for d in compare_shows(result, self.m29):
            if d.part != "save_metadata":
                self.assertIn(d.path, ("/1:Project", "/4:Setup/SetupBackupFile.bup.old/1:Setup", "/5:Setup/SetupBackupFile.bup/1:Setup",
                                       "/4:Setup/SetupBackupFile.bup.old/2:CnsSetup", "/5:Setup/SetupBackupFile.bup/2:CnsSetup"), d)
        a = eq.settings(result, 1, "A")
        self.assertEqual((a["bands"][0]["freq_hz"], a["bands"][0]["gain_db"], a["bands"][0]["shelf_q"]), (170.0, 6.0, 5.0))
        self.assertEqual((a["hpf"]["on"], a["hpf"]["freq_hz"], a["lpf"]["freq_hz"], a["attenuator_db"], a["active_bank"]), (True, 100.0, 12500.0, -3.0, "B"))
        self.assertEqual((eq.settings(result, 1, "B")["type"], eq.settings(result, 2, "A")["bands"][1]["gain_db"]), ("AGGRESSIVE", -2.0))


@unittest.skipUnless((FIXTURES / "m31-ch-eq-rt.dmxf").is_file(), "Local m30/m31 channel EQ series is absent")
class RoundtripTests(unittest.TestCase):
    def test_typed_tools_reproduce_m30_and_the_editor_roundtrip_keeps_every_value(self):
        base, lib, rt = (ShowFile.open(FIXTURES / f"{n}.dmxf") for n in ("01-base", "m30-ch-eq-lib", "m31-ch-eq-rt"))
        typed = [{"kind": "band", "channel": 3, "band": 1, "freq_hz": 20.0, "gain_db": 18.0, "shelf_q": 10.0},
                 {"kind": "band", "channel": 3, "band": 2, "freq_hz": 20000.0, "gain_db": -18.0, "q": 16.0},
                 {"kind": "band", "channel": 3, "band": 3, "freq_hz": 1000.0, "gain_db": 6.5, "q": 0.1},
                 {"kind": "band", "channel": 3, "band": 4, "freq_hz": 12000.0, "gain_db": -12.0, "shelf_q": 0.1, "bypass": True},
                 {"kind": "attenuator", "channel": 3, "gain_db": -18.0}, {"kind": "hpf", "channel": 3, "on": True, "freq_hz": 20.0},
                 {"kind": "lpf", "channel": 3, "on": True, "freq_hz": 20000.0}, {"kind": "type", "channel": 4, "eq_type": "SMOOTH"},
                 {"kind": "type", "channel": 4, "bank": "B", "eq_type": "LEGACY"}, {"kind": "eq_on", "channel": 5, "on": False}]
        result, diffs = f.edit_fields(base, eq.edits(typed))
        self.assertTrue(all(d.status == "confirmed" for d in diffs))
        self.assertEqual(eq.settings(result, 3)["bands"][0]["shelf_q"], 10.0)
        self.assertEqual((eq.settings(lib, 4)["type"], eq.settings(lib, 4, "B")["type"], eq.settings(lib, 5)["eq_on"]), ("SMOOTH", "LEGACY", False))
        mixing = [d for d in compare_shows(lib, rt) if d.part == "mms_values" and d.path.endswith("1:Mixing")]
        self.assertEqual([(d.differing_bytes, d.first_offset) for d in mixing], [(1, 5537)] * 2)  # only CH 4's active bank (clicked in the Editor)
        self.assertEqual(eq.settings(rt, 4)["active_bank"], "B")
        self.assertEqual(eq.settings(rt, 3), eq.settings(lib, 3))


if __name__ == "__main__":
    unittest.main()
