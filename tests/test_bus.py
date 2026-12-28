"""Mix bus parameters against the local DM Editor 2.0.0 files m35 to m37."""

from pathlib import Path
import unittest

from dm_editor_mcp import ShowFile, bus, channel_eq as eq, fields as f
from dm_editor_mcp.compare import compare_shows

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "local"
META = ("/1:Project", "/4:Setup/SetupBackupFile.bup.old/1:Setup", "/5:Setup/SetupBackupFile.bup/1:Setup",
        "/4:Setup/SetupBackupFile.bup.old/2:CnsSetup", "/5:Setup/SetupBackupFile.bup/2:CnsSetup")
M35_EQ = [{"kind": "band", "bus": 1, "band": 1, "freq_hz": 106.0, "gain_db": 6.0}, {"kind": "band", "bus": 1, "band": 2, "gain_db": -4.0},
          {"kind": "band", "bus": 1, "band": 3, "q": 2.8}, {"kind": "band", "bus": 1, "band": 4, "gain_db": 3.0},
          {"kind": "band", "bus": 1, "band": 5, "gain_db": -2.0}, {"kind": "band", "bus": 1, "band": 6, "q": 5.0},
          {"kind": "band", "bus": 1, "band": 8, "freq_hz": 8500.0, "gain_db": 5.0}, {"kind": "attenuator", "bus": 1, "gain_db": -3.0},
          {"kind": "hpf", "bus": 1, "on": True, "freq_hz": 100.0}, {"kind": "lpf", "bus": 1, "on": True, "freq_hz": 13200.0},
          {"kind": "type", "bus": 1, "bank": "B", "eq_type": "SMOOTH"}, {"kind": "band", "bus": 1, "bank": "B", "band": 8, "gain_db": -3.0},
          {"kind": "active_bank", "bus": 1, "bank": "B"}]
M35_BUS = [{"bus": 1, "eq_order": "DYN1>EQ", "fader_db": -6.0, "delay_ms": 23.28}, {"bus": 2, "name": "Wedge 1"}]


class ValidationTests(unittest.TestCase):
    def test_limits(self):
        for bad in ({"bus": 0, "fader_db": 0}, {"bus": 49, "fader_db": 0}, {"bus": 1, "fader_db": 10.5}, {"bus": 1, "fader_db": -71}, {"bus": 1, "fader_db": True},
                    {"bus": 1, "delay_ms": 1000.5}, {"bus": 1, "delay_ms": -1}, {"bus": 1, "name": ""}, {"bus": 1, "name": "123456789"}, {"bus": 1, "name": "\u00e4"},
                    {"bus": 1, "eq_order": "X"}, {"bus": 1}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                bus.edits([bad])
        self.assertEqual([e.value for e in bus.edits([{"bus": 48, "name": "ABCDEFGH", "fader_db": "-inf", "fader_on": False, "delay_on": True, "delay_ms": 1000, "eq_order": "EQ>DYN1"}])],
                        ["ABCDEFGH", -32768, 0, 1, 1000000, 0])
        with self.assertRaises(ValueError):
            eq.edits([{"kind": "band", "bus": 1, "band": 9, "gain_db": 0}], "bus")
        with self.assertRaises(ValueError):
            eq.edits([{"kind": "band", "bus": 1, "band": 4, "shelf": True}], "bus")  # only bands 1 and 8 shelve on a bus
        with self.assertRaises(ValueError):
            eq.edits([{"kind": "band", "bus": 49, "band": 1, "gain_db": 0}], "bus")


@unittest.skipUnless((FIXTURES / "m35-bus.dmxf").is_file(), "Local m35 bus file is absent")
class FixtureTests(unittest.TestCase):
    def test_typed_settings_reproduce_the_editor_file(self):
        base, m35 = ShowFile.open(FIXTURES / "01-base.dmxf"), ShowFile.open(FIXTURES / "m35-bus.dmxf")
        result, diffs = f.edit_fields(base, eq.edits(M35_EQ, "bus") + bus.edits(M35_BUS))
        self.assertTrue(all(d.status == "confirmed" for d in diffs))
        self.assertEqual(len(diffs), 21)
        for d in compare_shows(result, m35):
            self.assertTrue(d.part == "save_metadata" or d.path in META, d)
        row = bus.settings(result, 1)[0]
        self.assertEqual((row["fader_db"], row["delay_ms"], row["eq_order"], row["delay_on"]), (-6.0, 23.28, "DYN1>EQ", False))
        self.assertEqual(bus.settings(result)[1]["name"], "Wedge 1")
        self.assertEqual(len(bus.settings(result)), 48)
        self.assertEqual(eq.settings(result, 1, "A", "bus")["bands"][7]["gain_db"], 5.0)


@unittest.skipUnless((FIXTURES / "m37-bus-rt.dmxf").is_file(), "Local m36/m37 bus series is absent")
class RoundtripTests(unittest.TestCase):
    def test_typed_settings_reproduce_m36_and_the_editor_roundtrip_changes_no_mixing_byte(self):
        base, lib, rt = (ShowFile.open(FIXTURES / f"{n}.dmxf") for n in ("01-base", "m36-bus-lib", "m37-bus-rt"))
        edits = eq.edits([{"kind": "type", "bus": 3, "eq_type": "LEGACY"}, {"kind": "band", "bus": 3, "band": 1, "freq_hz": 20.0, "gain_db": 18.0, "shelf": True, "shelf_q": 10.0},
                          {"kind": "band", "bus": 3, "band": 2, "freq_hz": 20000.0, "gain_db": -18.0, "q": 16.0}, {"kind": "band", "bus": 3, "band": 3, "q": 0.1, "bypass": True},
                          {"kind": "band", "bus": 3, "band": 8, "freq_hz": 20000.0, "gain_db": 18.0, "shelf": True, "shelf_q": 0.1},
                          {"kind": "attenuator", "bus": 3, "gain_db": -30.0}, {"kind": "hpf", "bus": 3, "on": True, "freq_hz": 20.0}, {"kind": "lpf", "bus": 3, "on": True, "freq_hz": 20000.0},
                          {"kind": "type", "bus": 12, "bank": "B", "eq_type": "AGGRESSIVE"}, {"kind": "active_bank", "bus": 12, "bank": "B"}, {"kind": "eq_on", "bus": 12, "on": False}], "bus")
        edits += bus.edits([{"bus": 4, "delay_on": True, "delay_ms": 100.0}, {"bus": 5, "delay_on": True, "delay_ms": 1000.0}, {"bus": 6, "delay_on": True, "delay_ms": 1000.0},
                            {"bus": 7, "fader_db": 10.0}, {"bus": 8, "fader_db": "-inf"}, {"bus": 9, "fader_db": -12.5, "fader_on": False}, {"bus": 10, "name": "ABCDEFGH"},
                            {"bus": 12, "eq_order": "DYN1>EQ"}])
        result, _ = f.edit_fields(base, edits)
        mixing = lambda a, b: [d for d in compare_shows(a, b) if d.part == "mms_values" and d.path.endswith("1:Mixing")]
        # the Editor shows delays above 1000 ms clamped but saves the raw value unchanged, so the tools enforce the limit themselves
        self.assertEqual(len(mixing(lib, rt)), 0)
        self.assertEqual(bus.settings(rt, 9)[0]["fader_on"], False)
        self.assertEqual((bus.settings(rt, 4)[0]["delay_ms"], bus.settings(rt, 4)[0]["delay_on"]), (100.0, True))
        self.assertEqual(eq.settings(rt, 3, "A", "bus")["bands"][0]["shelf_q"], 10.0)
        self.assertEqual(bus.settings(rt, 6)[0]["delay_ms"], 5000.0)
        self.assertEqual(bus.settings(result, 10)[0]["name"], "ABCDEFGH")


if __name__ == "__main__":
    unittest.main()
