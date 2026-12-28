"""Dynamics against the local DM Editor 2.0.0 files m44 to m48."""

from pathlib import Path
import unittest

from dm_editor_mcp import ShowFile, dynamics as d, fields as f
from dm_editor_mcp.compare import compare_shows

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "local"
mixing = lambda a, b: [x for x in compare_shows(a, b) if x.part == "mms_values" and x.path.endswith("1:Mixing")]
I = lambda n, typ, params, **k: {"number": n, "type": typ, "params": params, **k}
MODERATE = [I(1, "Gate", {"threshold_db": -30, "attack_ms": 5, "range_db": -40, "hold_ms": 100, "decay_ms": 500}, on=True, mix_balance=50),
            I(2, "Legacy Comp", {"threshold_db": -20, "attack_ms": 50, "release_ms": 500, "ratio": 3.0, "knee": 3, "out_gain_db": 6}, on=True),
            I(3, "Comp 260", {"threshold_db": -15, "attack_ms": 5, "release_ms": 500, "ratio": 4.0, "knee": 3, "out_gain_db": 3}),
            I(4, "Expander", {"threshold_db": -35, "attack_ms": 20, "release_ms": 400, "ratio": 3.0, "knee": 3, "out_gain_db": 5}),
            I(5, "Ducking", {"threshold_db": -25, "attack_ms": 40, "range_db": -30, "hold_ms": 500, "decay_ms": 2000}),
            I(6, "De-Esser", {"threshold_db": -30, "freq_hz": 8000, "q": 5.0, "filter": "H.SHELF"}),
            I(7, "Comp 260", {"ratio": 50.0}, bank="A"), I(7, "Comp 260", {"ratio": 100.0}, bank="B", active_bank="B"),
            I(8, "Legacy Comp", {"ratio": 25.4}, bank="A"), I(8, "Legacy Comp", {"ratio": 25.0}, bank="B"),
            {"number": 1, "dyn": 2, "bank": "A", "type": "Gate", "params": {"range_db": -72.0, "threshold_db": -72.0}}]


class ValidationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.show = ShowFile.open(FIXTURES / "01-base.dmxf") if (FIXTURES / "01-base.dmxf").is_file() else None

    @unittest.skipUnless((FIXTURES / "01-base.dmxf").is_file(), "Local base file is absent")
    def test_limits(self):
        for scope, bad in (("channel", {"number": 0, "type": "Gate"}), ("channel", {"number": 121, "type": "Gate"}), ("channel", {"number": 1, "dyn": 3, "type": "Gate"}),
                           ("bus", {"number": 1, "dyn": 2, "type": "Gate"}), ("stereo", {"number": 3, "type": "Gate"}), ("channel", {"number": 1, "bank": "C", "type": "Gate"}),
                           ("channel", {"number": 1}), ("channel", {"number": 1, "type": "Gate", "params": {"ratio": 2.0}}),
                           ("channel", {"number": 1, "type": "FET Limiter", "params": {"input_db": -55.0}}), ("channel", {"number": 1, "type": "FET Limiter", "params": {"ratio": 5}}),
                           ("channel", {"number": 1, "type": "FET Limiter", "params": {"attack_ms": 0.81}}), ("channel", {"number": 1, "type": "FET Limiter", "params": {"release_ms": 49.0}}),
                           ("channel", {"number": 1, "type": "FET Limiter", "params": {"io_link": 1}}), ("channel", {"number": 1, "type": "Diode Bridge Comp", "params": {"ratio": 5}}),
                           ("channel", {"number": 1, "type": "Diode Bridge Comp", "params": {"recovery": "auto3"}}), ("channel", {"number": 1, "type": "Diode Bridge Comp", "params": {"gain_db": 21.0}}),
                           ("channel", {"number": 1, "type": "Gate", "key_in": {"source": "OTHER_PRE_DYN1"}}), ("channel", {"number": 1, "type": "Gate", "key_in": {"source": "OTHER_PRE_DYN1", "channel": 25}}),
                           ("channel", {"number": 1, "type": "Gate", "key_in": {"source": "MIX_OUT", "mix": 49}}), ("channel", {"number": 1, "type": "Gate", "key_in": {"source": "EXT5"}}),
                           ("channel", {"number": 1, "type": "Gate", "key_in": {"filter": "BAND"}}), ("channel", {"number": 1, "type": "Gate", "key_in": {"freq_hz": 19.0}}),
                           ("channel", {"number": 1, "type": "Gate", "key_in": {"q": 10.5}}), ("channel", {"number": 1, "type": "Gate", "ext_patch": {"ext": 5, "source": {"kind": "unpatched"}}}),
                           ("channel", {"number": 1, "type": "Gate", "params": {"threshold_db": 1.0}}), ("channel", {"number": 1, "type": "Gate", "params": {"threshold_db": -73.0}}),
                           ("channel", {"number": 1, "type": "Gate", "params": {"hold_ms": 1871.0}}), ("channel", {"number": 1, "type": "Gate", "params": {"range_db": "inf"}}),
                           ("channel", {"number": 1, "type": "Comp 260", "params": {"ratio": 101.0}}), ("channel", {"number": 1, "type": "Comp 260", "params": {"attack_ms": 81.0}}),
                           ("channel", {"number": 1, "type": "Legacy Comp", "params": {"ratio": 26.0}}), ("channel", {"number": 1, "type": "Legacy Comp", "params": {"knee": 6}}),
                           ("channel", {"number": 1, "type": "Legacy Comp", "params": {"out_gain_db": 41.0}}), ("channel", {"number": 1, "type": "De-Esser", "params": {"filter": "HPF"}}),
                           ("channel", {"number": 1, "type": "De-Esser", "params": {"freq_hz": 799.0}}), ("channel", {"number": 1, "type": "Gate", "mix_balance": 101}),
                           ("channel", {"number": 1, "type": "Gate", "params": {"threshold_db": True}}), ("channel", {"number": 1, "type": "Gate", "active_bank": "C"})):
            with self.subTest(scope=scope, bad=bad), self.assertRaises(ValueError):
                d.edits(self.show, [bad], scope)
        with self.assertRaises(ValueError):
            d.edits(self.show, [], "channel")
        edits = d.edits(self.show, [{"number": 1, "type": "Gate", "params": {"threshold_db": -72.0, "range_db": "-inf", "hold_ms": 0.02, "decay_ms": 42700.0}}])
        values = {(e.path, e.field): e.value for e in edits}
        self.assertEqual([values[(f"InputChannel[0]/Dynamics[0]/Bank[0]/Parameter[{i}]", "Value")] for i in range(5)], [-7200, 0, -32768, 20, 42700000])
        self.assertEqual(values[("InputChannel[0]/Dynamics[0]/Bank[0]", "Type")], "GATE")
        stereo = d.edits(self.show, [{"number": 2, "type": "Expander", "on": True}], "stereo")
        self.assertEqual(sorted({e.path.split("/Dynamics")[0] for e in stereo}), ["Stereo[2]", "Stereo[3]"])


@unittest.skipUnless((FIXTURES / "m46-dyn-lim.dmxf").is_file(), "Local m44 to m46 files are absent")
class FixtureTests(unittest.TestCase):
    def test_decoding_matches_the_editor_displays_and_limits(self):
        m44, m46 = ShowFile.open(FIXTURES / "m44-dyn.dmxf"), ShowFile.open(FIXTURES / "m46-dyn-lim.dmxf")
        self.assertEqual(d.settings(m44, 1)["params"], {"threshold_db": -26.0, "attack_ms": 0.0, "range_db": -56.0, "hold_ms": 2.54, "decay_ms": 323.0})
        self.assertEqual(d.settings(m44, 3)["params"], {"threshold_db": 0.0, "attack_ms": 3.148, "release_ms": 290.6, "ratio": 8.0, "knee": 2, "out_gain_db": 0.0})
        self.assertEqual(d.settings(m44, 6)["params"], {"threshold_db": -19.0, "attack_ms": 93.0, "range_db": -22.0, "hold_ms": 1290.0, "decay_ms": 5980.0})
        self.assertEqual(d.settings(m44, 7)["params"], {"input_db": -34.0, "output_db": -20.0, "ratio": 4, "attack_ms": 0.55, "release_ms": 50.0, "io_link": True})
        self.assertEqual(d.settings(m44, 8)["params"], {"threshold_db": 0.0, "ratio": 2, "recovery": "auto1", "gain_db": 0.0})
        with self.assertRaises(ValueError):  # parameters of another type are refused
            d.edits(m44, [{"number": 7, "params": {"threshold_db": 0.0}}])
        self.assertEqual(d.edits(m44, [{"number": 7, "type": "Gate", "on": True}])[0].value, "GATE")
        self.assertEqual(d.settings(m46, 1)["params"], {"threshold_db": 0.0, "attack_ms": 120.0, "range_db": 0.0, "hold_ms": 1870.0, "decay_ms": 42700.0})
        self.assertEqual(d.settings(m46, 1, 1, "B")["params"]["range_db"], "-inf")
        self.assertEqual(d.settings(m46, 2)["params"]["ratio"], "inf")
        m50 = ShowFile.open(FIXTURES / "m50-fet-lib.dmxf")  # samples: raw index s on CH1 to CH8, banks A and B, FET on DYN1 and Diode on DYN2
        self.assertEqual(d.settings(m50, 1, 1, "B")["params"], {"input_db": -0.5, "output_db": -0.5, "ratio": 8, "attack_ms": 0.79, "release_ms": 1090.0, "io_link": True})
        self.assertEqual(d.settings(m50, 3, 1, "A")["params"]["ratio"], "ALL")
        self.assertEqual(d.settings(m50, 3, 2, "B")["params"], {"threshold_db": -2.5, "ratio": 12, "recovery": "auto2", "gain_db": 2.5})
        self.assertEqual(d.settings(m50, 2, 2, "A")["params"], {"threshold_db": -1.0, "ratio": 3, "recovery": "800ms", "gain_db": 1.0})
        key = d.settings(m50, 9, 1, "B")["key_in"]
        self.assertEqual((key["filter"], key["freq_hz"]), ("HPF", 8000.0))
        self.assertEqual(d.settings(m50, 9, 1, "A")["key_in"]["q"], 2.0)
        self.assertEqual((d.settings(m50, 11, 1, "A")["key_in"]["source"], d.settings(m50, 11, 1, "A")["key_in"]["channel"]), ("OTHER_PRE_DYN1", 24))
        self.assertEqual(d.settings(m50, 12, 1, "A")["key_in"]["mix"], 48)
        self.assertEqual(d.settings(m50, 13, 1, "A")["key_in"]["source"], "EXT3")
        self.assertEqual(d.settings(m50, 13, 1, "A")["ext_patches"][2], {"kind": "omni_in", "port": 32, "raw": 0x140101F, "hex": "0x140101f"})
        self.assertEqual(d.settings(m46, 3, 1, "B")["params"], {"threshold_db": -60.0, "attack_ms": 0.01, "release_ms": 6.2, "ratio": 1.0, "knee": 0, "out_gain_db": -20.0})


@unittest.skipUnless((FIXTURES / "m48-dyn-rt.dmxf").is_file(), "Local m47/m48 series is absent")
class RoundtripTests(unittest.TestCase):
    def test_typed_settings_reproduce_m47_and_the_editor_roundtrip_changes_only_the_active_bank(self):
        base, lib, rt = (ShowFile.open(FIXTURES / f"{n}.dmxf") for n in ("01-base", "m47-dyn-lib", "m48-dyn-rt"))
        edits = d.edits(base, MODERATE, "channel")
        edits += d.edits(base, [I(1, "Gate", {"threshold_db": -40, "hold_ms": 50}), I(2, "Ducking", {"range_db": -20}, on=True)], "bus")
        edits += d.edits(base, [I(1, "Legacy Comp", {"threshold_db": -10, "ratio": 4.0})], "matrix")
        edits += d.edits(base, [I(1, "Expander", {"threshold_db": -45, "ratio": 2.0, "out_gain_db": -5}), I(2, "Comp 260", {"threshold_db": -6, "ratio": 10.0}, on=True)], "stereo")
        result, diffs = f.edit_fields(base, edits, limit=2000)
        self.assertTrue(all(x.status == "confirmed" for x in diffs))
        self.assertEqual(mixing(result, lib), [])
        self.assertEqual([(x.differing_bytes, x.first_offset) for x in mixing(lib, rt)], [(1, 12972)] * 2)  # CH 8 DYN1 active bank, clicked in the Editor
        self.assertEqual(d.settings(rt, 8)["active_bank"], "B")
        self.assertEqual(d.settings(rt, 1)["params"]["hold_ms"], 100.0)  # the Editor shows 99 ms but keeps the raw value
        self.assertEqual(d.settings(rt, 2, scope="stereo")["params"]["ratio"], 10.0)


@unittest.skipUnless((FIXTURES / "m52-dyn2-rt.dmxf").is_file(), "Local m51/m52 series is absent")
class FetKeyInRoundtripTests(unittest.TestCase):
    def test_typed_fet_diode_and_key_in_reproduce_m51_and_the_editor_roundtrip_changes_only_active_banks(self):
        base, lib, rt = (ShowFile.open(FIXTURES / f"{n}.dmxf") for n in ("01-base", "m51-dyn2-lib", "m52-dyn2-rt"))
        ch = [{"number": 1, "type": "FET Limiter", "params": {"input_db": -10.0, "output_db": -6.0, "ratio": 12, "attack_ms": 0.5, "release_ms": 400.0, "io_link": True}, "on": True},
              {"number": 1, "bank": "B", "type": "FET Limiter", "params": {"input_db": -54.0, "output_db": 0.0, "ratio": "ALL", "attack_ms": 0.02, "release_ms": 50.0, "io_link": False}},
              {"number": 2, "type": "Diode Bridge Comp", "params": {"threshold_db": -12.5, "ratio": 6, "recovery": "800ms", "gain_db": 7.5}, "on": True},
              {"number": 2, "bank": "B", "type": "Diode Bridge Comp", "params": {"threshold_db": -50.0, "ratio": 20, "recovery": "auto2", "gain_db": 20.0}},
              {"number": 3, "type": "Gate", "key_in": {"source": "OTHER_PRE_DYN1", "channel": 24, "filter": "BPF", "freq_hz": 1000.0, "q": 3.0}},
              {"number": 3, "bank": "B", "type": "Gate", "key_in": {"source": "SELF", "filter": "HPF", "freq_hz": 80.0}},
              {"number": 4, "type": "Gate", "key_in": {"source": "MIX_OUT", "mix": 48, "filter": "LPF", "freq_hz": 20000.0}},
              {"number": 5, "type": "Gate", "key_in": {"source": "EXT2", "filter": "BPF", "freq_hz": 20.0, "q": 10.0}, "ext_patch": {"ext": 2, "source": {"kind": "omni_in", "port": 3}}},
              {"number": 6, "type": "Gate", "key_in": {"source": "OTHER_PRE_DYN1", "channel": 1}}]
        edits = d.edits(base, ch, "channel")
        edits += d.edits(base, [{"number": 1, "type": "Gate", "key_in": {"source": "SELF", "filter": "HPF", "freq_hz": 100.0}}], "bus")
        edits += d.edits(base, [{"number": 1, "type": "Legacy Comp", "key_in": {"filter": "LPF", "freq_hz": 5000.0}}], "stereo")
        result, diffs = f.edit_fields(base, edits, limit=3000)
        self.assertTrue(all(x.status == "confirmed" for x in diffs))
        self.assertEqual(mixing(result, lib), [])
        self.assertEqual(len(mixing(lib, rt)), 2)  # the two backups; only the active banks of CH1 to CH3 differ, switched by clicking in the Editor
        self.assertEqual(d.settings(rt, 3, 1, "A")["key_in"], {"source": "OTHER_PRE_DYN1", "channel": 24, "filter": "BPF", "freq_hz": 1000.0, "q": 3.0})
        self.assertEqual(d.settings(rt, 5)["ext_patches"][1]["port"], 3)
        self.assertEqual(d.settings(rt, 1, scope="stereo")["key_in"]["filter"], "LPF")


if __name__ == "__main__":
    unittest.main()
