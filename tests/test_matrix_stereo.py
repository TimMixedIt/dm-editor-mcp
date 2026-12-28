"""Matrix and stereo master parameters against the local DM Editor 2.0.0 files m38 to m40."""

from pathlib import Path
import unittest

from dm_editor_mcp import ShowFile, bus, channel_eq as eq, fields as f
from dm_editor_mcp.compare import compare_shows

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "local"
META = ("/1:Project", "/4:Setup/SetupBackupFile.bup.old/1:Setup", "/5:Setup/SetupBackupFile.bup/1:Setup",
        "/4:Setup/SetupBackupFile.bup.old/2:CnsSetup", "/5:Setup/SetupBackupFile.bup/2:CnsSetup")
mixing = lambda a, b: [d for d in compare_shows(a, b) if d.part == "mms_values" and d.path.endswith("1:Mixing")]


class ValidationTests(unittest.TestCase):
    def test_limits_and_scopes(self):
        for scope, bad in (("matrix", {"bus": 13, "fader_db": 0}), ("stereo", {"bus": 3, "fader_db": 0}), ("bus", {"bus": 1, "balance": 5}), ("matrix", {"bus": 1, "balance": 5}),
                           ("stereo", {"bus": 1, "balance": 64}), ("stereo", {"bus": 1, "balance": 1.5}), ("stereo", {"bus": 1, "balance": True})):
            with self.subTest(scope=scope, bad=bad), self.assertRaises(ValueError):
                bus.edits([bad], scope)
        with self.assertRaises(ValueError):
            eq.edits([{"kind": "band", "stereo": 3, "band": 1, "gain_db": 0}], "stereo")
        with self.assertRaises(ValueError):
            eq.edits([{"kind": "band", "matrix": 13, "band": 1, "gain_db": 0}], "matrix")
        self.assertEqual([(e.path, e.value) for e in bus.edits([{"bus": 2, "balance": -63}], "stereo")], [("Stereo[2]/Out", -63), ("Stereo[3]/Out", -63)])
        self.assertEqual([e.path for e in eq.edits([{"kind": "attenuator", "stereo": 1, "gain_db": -3.0}], "stereo")],
                         ["Stereo[0]/PEQ/Bank[0]/Attenuator", "Stereo[1]/PEQ/Bank[0]/Attenuator"])


@unittest.skipUnless((FIXTURES / "m38-mtx.dmxf").is_file(), "Local m38 file is absent")
class FixtureTests(unittest.TestCase):
    def test_typed_settings_reproduce_the_editor_file(self):
        base, m38 = ShowFile.open(FIXTURES / "01-base.dmxf"), ShowFile.open(FIXTURES / "m38-mtx.dmxf")
        edits = bus.edits([{"bus": 1, "name": "Mtx A", "eq_order": "DYN1>EQ", "delay_on": True, "delay_ms": 23.28}, {"bus": 2, "fader_on": False}], "matrix")
        edits += eq.edits([{"kind": "band", "matrix": 1, "band": 1, "gain_db": 6.0}, {"kind": "band", "matrix": 1, "band": 4, "gain_db": -3.0},
                           {"kind": "hpf", "matrix": 1, "on": True, "freq_hz": 100.0}], "matrix")
        edits += eq.edits([{"kind": "band", "stereo": 1, "band": 2, "gain_db": -4.0}, {"kind": "band", "stereo": 2, "band": 3, "gain_db": 3.0}], "stereo")
        edits += bus.edits([{"bus": 2, "fader_db": -30.0, "delay_ms": 11.64, "balance": 15}], "stereo")
        result, diffs = f.edit_fields(base, edits)
        self.assertTrue(all(d.status == "confirmed" for d in diffs))
        self.assertEqual(len(diffs), 19)
        for d in compare_shows(result, m38):
            self.assertTrue(d.part == "save_metadata" or d.path in META, d)
        self.assertEqual(bus.settings(result, 2, "stereo")[0] | {}, {"bus": 2, "name": "ST B", "color": "Orange", "icon": "Blank", "fader_db": -30.0, "fader_on": True, "delay_on": False, "delay_ms": 11.64,
                                                               "eq_order": "EQ>DYN1", "balance": 15, "mono": False})
        self.assertEqual(eq.settings(result, 1, "A", "stereo")["bands"][1]["gain_db"], -4.0)


@unittest.skipUnless((FIXTURES / "m40-mtx-rt.dmxf").is_file(), "Local m39/m40 series is absent")
class RoundtripTests(unittest.TestCase):
    def test_typed_settings_reproduce_m39_and_the_editor_roundtrip_changes_no_mixing_byte(self):
        base, lib, rt = (ShowFile.open(FIXTURES / f"{n}.dmxf") for n in ("01-base", "m39-mtx-lib", "m40-mtx-rt"))
        E = lambda p, fl, v: f.FieldEdit("Mixing", p, fl, v)
        edits = bus.edits([{"bus": 3, "fader_db": 10.0}, {"bus": 4, "fader_db": -12.5}, {"bus": 5, "fader_db": "-inf", "fader_on": False}, {"bus": 6, "name": "ABCDEFGH"},
                           {"bus": 7, "delay_on": True, "delay_ms": 1000}, {"bus": 9, "eq_order": "DYN1>EQ"}], "matrix")
        edits += eq.edits([{"kind": "type", "matrix": 8, "eq_type": "LEGACY"}, {"kind": "band", "matrix": 8, "band": 1, "freq_hz": 20.0, "gain_db": 18.0, "shelf": True, "shelf_q": 10.0},
                           {"kind": "band", "matrix": 8, "band": 8, "freq_hz": 20000.0, "gain_db": -18.0, "shelf": True}, {"kind": "band", "matrix": 8, "band": 5, "q": 16.0, "gain_db": -18.0},
                           {"kind": "attenuator", "matrix": 8, "gain_db": -30.0}, {"kind": "lpf", "matrix": 8, "on": True, "freq_hz": 20000.0},
                           {"kind": "type", "matrix": 9, "bank": "B", "eq_type": "AGGRESSIVE"}, {"kind": "active_bank", "matrix": 9, "bank": "B"}], "matrix")
        edits += bus.edits([{"bus": 1, "name": "Main", "fader_db": 10.0, "delay_on": True, "delay_ms": 500.0, "eq_order": "DYN1>EQ"}, {"bus": 2, "fader_db": -70.0, "fader_on": False}], "stereo")
        edits += eq.edits([{"kind": "band", "stereo": 1, "band": 1, "freq_hz": 20.0, "gain_db": 18.0, "shelf": True, "shelf_q": 10.0},
                           {"kind": "band", "stereo": 1, "band": 8, "freq_hz": 20000.0, "gain_db": -18.0, "shelf": True}, {"kind": "attenuator", "stereo": 1, "gain_db": -30.0},
                           {"kind": "hpf", "stereo": 1, "on": True, "freq_hz": 20.0}, {"kind": "type", "stereo": 2, "bank": "B", "eq_type": "SMOOTH"},
                           {"kind": "active_bank", "stereo": 2, "bank": "B"}], "stereo")
        edits += [E("Stereo[0]/Out", "Balance", -15), E("Stereo[1]/Out", "Balance", -15), E("Stereo[2]/Out", "Balance", 100), E("Stereo[3]/Out", "Balance", 100),
                  E("Matrix[10]/Out", "Balance", 30), E("Mix[0]/Out", "Balance", 30)]  # raw only: the Editor shows no balance on matrices and buses, so the tools do not offer it
        result, _ = f.edit_fields(base, edits)
        # the Editor saves the out of range balance 100 unchanged (it only shows R63), like every other value outside its limits
        self.assertEqual(mixing(result, lib), [])
        self.assertEqual(len(mixing(lib, rt)), 0)
        self.assertEqual(bus.settings(rt, 1, "stereo")[0]["name"], "Main")
        self.assertEqual(bus.settings(rt, 2, "stereo")[0]["balance"], 100)
        self.assertEqual(bus.settings(rt, 4, "matrix")[0]["fader_db"], -12.5)
        self.assertEqual(eq.settings(rt, 8, "A", "matrix")["bands"][4]["q"], 16.0)


if __name__ == "__main__":
    unittest.main()
