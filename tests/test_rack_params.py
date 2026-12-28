"""Typed Premium Rack plug-in parameters."""

from pathlib import Path
import unittest

from dm_editor_mcp import ShowFile, fields as f, rack, rack_params as rp
from dm_editor_mcp.compare import compare_shows

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "local"


class CatalogTests(unittest.TestCase):
    def test_every_typed_module_is_in_the_catalog_and_indices_are_unique(self):
        libraries = {t["sides"][0]["library"] for t in rack.load_templates().values()}
        for module, params in rp.MODULES.items():
            self.assertIn(module.removesuffix(" St"), libraries)
            indices = [p.index for p in params.values()]
            self.assertEqual(len(indices), len(set(indices)), module)
            self.assertLess(max(indices), rack.PARAMETERS)

    def test_template_defaults_read_as_the_editor_showed_them(self):
        defaults = {"DynamicEQ": ("DynamicEQ St", {"band_1.freq_hz": 100, "band_2.freq_hz": 5000, "band_1.q": 5.0,
                                                   "band_1.threshold_db": -30.0, "band_2.ratio": "1.00:1", "band_1.type": "bell"}),
                    "DaNSe": ("DaNSe St", {"freq_low_hz": 30.0, "freq_high_hz": 12500.0, "tightness_ms": 650,
                                           "threshold_db": -20.0, "gain_6_db": 0.0}),
                    "DynamicEQ4": ("DynamicEQ4 St", {"band_a.freq_hz": 100, "band_b.freq_hz": 500, "band_d.freq_hz": 5000,
                                                     "band_c.q": 5.0, "band_a.threshold_db": -30.0, "band_b.ratio": "1.00:1"}),
                    "Opt-2A": ("Opt-2A St", {"peak_reduction": 0.0, "gain": 0.0, "ratio": 4.5, "vu_meter": "GR"}),
                    "U76": ("U76 St", {"input": -35.0, "output": -13.0, "attack_ms": 3.51, "release_ms": 175.3, "ratio": "4"}),
                    "Portico5045": ("Portico5045 St", {"time_constant": "C", "threshold_db": -36.0, "depth_db": 0.0}),
                    "BussComp369 St": ("BussComp369 St", {"comp_threshold_dbm": 15.0, "limit_threshold_dbm": 15.0, "link": True, "vu_meter": "gr",
                                                       "comp_ratio": "2:1", "comp_recovery": "a1"}),
                    "Comp276": ("Comp276", {"input_db": -37.19, "output_db": -14.42, "ratio": "4:1", "release_ms": 133.76,
                                            "vu_meter": "GR"}),
                    "EQ-1A": ("EQ-1A St", {"low_freq": "100 Hz", "high_freq": "10 kHz", "bandwidth": 2.5,
                                           "atten_sel": "10 kHz", "eq": "in"}),
                    "Equalizer601": ("Equalizer601", {"low.type": "LSH 2", "low.freq_hz": 80.0, "mid1.q": 1.5,
                                                      "high.freq_hz": 12500.0, "drive": True}),
                    "Portico5033": ("Portico5033 St", {"lf_freq_hz": 80.0, "lmf_freq_hz": 175.0, "lmf_q": 2.0}),
                    "Portico5043": ("Portico5043 St", {"threshold_db": -25.0, "ratio": 2.5, "release_ms": 186,
                                                       "attack_ms": 45, "gain_db": 4.0})}
        defaults["MBC4"] = ("MBC4 St", {"xover_low_hz": 80.0, "xover_mid_hz": 1000.0, "xover_high_hz": 8000.0,
                                        "low.ratio": 3.5, "high_mid.release_ms": 20, "knee": "2", "harmo": "off"})
        defaults["Max100"] = ("Max100", {"mode": "3", "speed_hz": 0.555, "footswitch": True})
        for module, (template, expected) in defaults.items():
            raw = rack.load_templates()[template]["sides"][0]["parameters"]
            for name, value in expected.items():
                p = rp.MODULES[module][name]
                shown = p.shown(raw[p.index])
                if p.kind == "frequency":
                    self.assertAlmostEqual(shown, value, delta=value * 0.006, msg=(module, name))
                else:
                    self.assertEqual(shown, value, (module, name))

    def test_curves_match_the_editor_readouts(self):
        comp = rp.MODULES["Comp276"]
        for raw, db, attack, release in ((5, -96.12, 0.028, 11.22), (96, -19.13, 8.063, 133.76), (200, 0.0, 50.4, 544.22)):
            self.assertEqual(comp["input_db"].shown(raw), db)
            self.assertEqual(comp["output_db"].shown(raw), db)
            self.assertAlmostEqual(comp["attack_ms"].shown(raw), attack, delta=0.0021)
            self.assertEqual(comp["release_ms"].shown(raw), release)
        eq = rp.MODULES["Equalizer601"]
        for raw, hz in ((0, 16.0), (28, 80.0), (50, 280.0), (102, 5600.0), (124, 20000.0)):
            self.assertEqual(eq["low.freq_hz"].shown(raw), hz)
        for raw, q in ((0, 0.5), (19, 1.5), (40, 5.04), (60, 16.0)):
            self.assertEqual(eq["mid1.q"].shown(raw), q)
        self.assertEqual(comp["input_db"].raw("x", -180), 0)
        self.assertEqual(rp.MODULES["Portico5043"]["ratio"].raw("x", "LIMIT"), 102)
        for p, value in ((comp["input_db"], 0.5), (eq["low.freq_hz"], 15), (rp.MODULES["Portico5043"]["ratio"], 3.0),
                         (rp.MODULES["Portico5033"]["lf_freq_hz"], 301), (rp.MODULES["EQ-1A"]["low_boost"], 10.1)):
            with self.subTest(value=value), self.assertRaises(ValueError):
                p.raw("x", value)

    def test_values_and_limits(self):
        opt, u76, dyn = rp.MODULES["Opt-2A"], rp.MODULES["U76"], rp.MODULES["DynamicEQ4"]
        self.assertEqual(opt["peak_reduction"].raw("x", -11.4), 20)
        self.assertEqual(opt["peak_reduction"].raw("x", {"raw": 476}), 476)
        self.assertEqual(u76["input"].raw("x", -20.0), 360)
        self.assertEqual(dyn["band_c.freq_hz"].raw("x", 2000), 320)
        self.assertEqual(dyn["band_c.ratio"].raw("x", "1:1.28"), 78)
        self.assertEqual(dyn["band_c.threshold_db"].raw("x", -30), 500)
        self.assertEqual(rp.MODULES["Portico5045"]["depth_db"].raw("x", -10), 100)
        for p, value in ((opt["peak_reduction"], -10.5), (opt["peak_reduction"], {"raw": 477}), (u76["input"], -40.0),
                         (u76["input"], 1.0), (dyn["band_a.q"], 1.8), (dyn["band_a.freq_hz"], 19), (dyn["band_a.on"], 1),
                         (dyn["band_a.speed"], "medium"), (dyn["band_a.ratio"], 2.0)):
            with self.subTest(value=value), self.assertRaises(ValueError):
                p.raw("x", value)


@unittest.skipUnless((FIXTURES / "01-base.dmxf").is_file(), "Local fixtures are absent")
class EditTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        base = ShowFile.open(FIXTURES / "01-base.dmxf")
        edits, _, _ = rack.plan(base, [{"rack": "a", "slot": 1, "module": "DynamicEQ4 St"}, {"rack": "a", "slot": 4, "module": "Opt-2A Dual"}])
        cls.show, _ = f.edit_fields(base, edits, limit=8000)
        cls.base = base

    def test_only_the_named_parameters_change(self):
        edits, summary = rp.edits(self.show, [
            {"rack": "a", "slot": 1, "parameters": {"band_c.freq_hz": 2500, "band_c.mode": "below"}},
            {"rack": "a", "slot": 4, "side": "B", "parameters": {"peak_reduction": -11.4}}])
        result, differences = f.edit_fields(self.show, edits)
        self.assertEqual(len(differences), 3)
        self.assertEqual(summary[0]["parameters"]["band_c.freq_hz"]["raw"], 336)
        self.assertEqual(rp.read(result, "a", 4, "B")["parameters"]["peak_reduction"], {"value": -11.4, "raw": 20})
        self.assertEqual(rp.read(result, "a", 4, "A"), rp.read(self.show, "a", 4, "A"))

    def test_mbc4_crossovers_stay_in_order(self):
        show, _, _ = rack.plan(self.base, [{"rack": "b", "slot": 1, "module": "MBC4 St"}])
        show = f.edit_fields(self.base, show)[0]
        rp.edits(show, [{"rack": "b", "slot": 1, "parameters": {"xover_low_hz": 500, "xover_mid_hz": 500}}])
        for parameters in ({"xover_low_hz": 500, "xover_mid_hz": 200}, {"xover_high_hz": 1000, "xover_mid_hz": 5000}):
            with self.subTest(parameters=parameters), self.assertRaises(ValueError):
                rp.edits(show, [{"rack": "b", "slot": 1, "parameters": parameters}])

    def test_danse_writes_the_fields_the_editor_keeps_equal_and_keeps_the_range_apart(self):
        show, _, _ = rack.plan(self.base, [{"rack": "b", "slot": 1, "module": "DaNSe St"}])
        show = f.edit_fields(self.base, show)[0]
        items = [{"rack": "b", "slot": 1, "parameters": {"threshold_db": -42.5, "gain_2_db": -6}}]
        written = {int(e.path.rsplit("[", 1)[1][:-1]): e.value for e in rp.edits(show, items)[0]}
        self.assertEqual(written, {**{i: 375 for i in (11, *range(12, 18), *range(25, 31))}, 6: 180, 20: 180})
        rp.edits(show, [{"rack": "b", "slot": 1, "parameters": {"freq_low_hz": 5000, "freq_high_hz": 20000}}])
        for parameters in ({"freq_low_hz": 5000, "freq_high_hz": 12500}, {"freq_high_hz": 80}):
            with self.subTest(parameters=parameters), self.assertRaises(ValueError):
                rp.edits(show, [{"rack": "b", "slot": 1, "parameters": parameters}])

    def test_wrong_targets_are_rejected(self):
        one = {"input_adjust_db": 0}
        for item in ({"rack": "a", "slot": 2, "parameters": one}, {"rack": "a", "slot": 1, "side": "B", "parameters": {"band_a.on": True}},
                     {"rack": "a", "slot": 1, "parameters": one}, {"rack": "a", "slot": 1, "parameters": {}},
                     {"rack": "e", "slot": 1, "parameters": one}):
            with self.subTest(item=item), self.assertRaises(ValueError):
                rp.edits(self.show, [item])


@unittest.skipUnless((FIXTURES / "m88-prm-all-rt.dmxf").is_file(), "Local m84-m88 parameter series is absent")
class RoundtripTests(unittest.TestCase):
    def test_editor_roundtrips_of_library_set_parameters_change_only_the_timestamp(self):
        for lib, editor in (("m84-prm-lib", "m85-prm-rt"), ("m87-prm-all", "m88-prm-all-rt")):
            a, b = (ShowFile.open(FIXTURES / f"{n}.dmxf") for n in (lib, editor))
            for d in compare_shows(a, b):
                if d.part != "save_metadata":
                    self.assertEqual((d.path, d.part), ("/1:Project", "mms_values"), lib)

    def test_values_read_back_as_the_editor_showed_them(self):
        show = ShowFile.open(FIXTURES / "m88-prm-all-rt.dmxf")
        value = lambda rack, slot, side, name: rp.read(show, rack, slot, side)["parameters"][name]["value"]
        self.assertEqual(value("a", 1, "A", "peak_reduction"), -4.4)
        self.assertEqual(value("a", 5, "A", "vu_meter"), "out")
        self.assertEqual(value("a", 5, "A", "comp_threshold_dbm"), 2.0)
        self.assertEqual(value("a", 11, "B", "band_c.ratio"), "1:1.10")
        self.assertEqual(value("a", 14, "A", "release_ms"), 95.8)
        self.assertEqual(value("b", 1, "B", "threshold_db"), -40.0)


@unittest.skipUnless((FIXTURES / "m115-prm2-rt.dmxf").is_file(), "Local m114/m115 parameter series is absent")
class SecondBatchRoundtripTests(unittest.TestCase):
    def test_roundtrip_changes_only_the_timestamp(self):
        a, b = (ShowFile.open(FIXTURES / f"{n}.dmxf") for n in ("m114-prm2-lib", "m115-prm2-rt"))
        for d in compare_shows(a, b):
            if d.part != "save_metadata":
                self.assertEqual((d.path, d.part), ("/1:Project", "mms_values"))

    def test_values_read_back_as_the_editor_showed_them(self):
        show = ShowFile.open(FIXTURES / "m115-prm2-rt.dmxf")
        value = lambda rack, slot, side, name: rp.read(show, rack, slot, side)["parameters"][name]["value"]
        self.assertEqual(value("a", 1, "A", "input_db"), -30.1)
        self.assertEqual(value("a", 3, "A", "release_ms"), 100.54)
        self.assertEqual(value("a", 5, "B", "eq"), "out")
        self.assertEqual(value("a", 11, "A", "low.type"), "LSH 1")
        self.assertIs(value("a", 13, "B", "all_bypass"), True)
        self.assertEqual(value("b", 1, "B", "ratio"), "LIMIT")


@unittest.skipUnless((FIXTURES / "m120-prm3-rt.dmxf").is_file(), "Local m119/m120 parameter series is absent")
class ThirdBatchRoundtripTests(unittest.TestCase):
    def test_roundtrip_changes_only_the_timestamp(self):
        a, b = (ShowFile.open(FIXTURES / f"{n}.dmxf") for n in ("m119-prm3-lib", "m120-prm3-rt"))
        for d in compare_shows(a, b):
            if d.part != "save_metadata":
                self.assertEqual((d.path, d.part), ("/1:Project", "mms_values"))

    def test_values_read_back_as_the_editor_showed_them(self):
        show = ShowFile.open(FIXTURES / "m120-prm3-rt.dmxf")
        value = lambda rack, slot, side, name: rp.read(show, rack, slot, side)["parameters"][name]["value"]
        self.assertEqual(value("a", 1, "A", "band_1.type"), "low_shelf")
        self.assertEqual(value("a", 1, "B", "band_2.ratio"), "1:1.20")
        self.assertEqual(value("a", 3, "A", "band_2.threshold_db"), -7.5)
        self.assertEqual(value("b", 1, "A", "threshold_db"), -42.5)
        self.assertEqual(value("b", 1, "B", "freq_high_hz"), 80.0)
        self.assertEqual(value("b", 9, "A", "tightness_ms"), 50)


@unittest.skipUnless((FIXTURES / "m131-prm4-rt.dmxf").is_file(), "Local m130/m131 parameter series is absent")
class FourthBatchRoundtripTests(unittest.TestCase):
    def test_roundtrip_changes_only_the_timestamp(self):
        a, b = (ShowFile.open(FIXTURES / f"{n}.dmxf") for n in ("m130-prm4-lib", "m131-prm4-rt"))
        for d in compare_shows(a, b):
            if d.part != "save_metadata":
                self.assertEqual((d.path, d.part), ("/1:Project", "mms_values"))

    def test_values_read_back_as_the_editor_showed_them(self):
        show = ShowFile.open(FIXTURES / "m131-prm4-rt.dmxf")
        value = lambda rack, slot, side, name: rp.read(show, rack, slot, side)["parameters"][name]["value"]
        self.assertEqual(value("a", 1, "A", "xover_low_hz"), 124.0)
        self.assertEqual(value("a", 1, "A", "low_mid.band"), "out")
        self.assertEqual(value("a", 1, "A", "high_mid.ratio"), 20.0)
        self.assertEqual(value("a", 4, "A", "xover_mid_hz"), 500.0)
        self.assertEqual(value("a", 4, "B", "xover_low_hz"), 35.5)
        self.assertEqual(value("a", 4, "B", "low.attack_ms"), 120.0)
        self.assertEqual(value("b", 1, "A", "speed_hz"), 0.497)
        self.assertEqual(value("b", 1, "A", "footswitch"), False)
        self.assertEqual(value("b", 2, "A", "mode"), "4")


class FifthBatchTests(unittest.TestCase):
    """Analog Delay, HQ.Pitch, Dual and Vintage Phaser."""

    def test_delay_time_maps_to_range_and_knob_position(self):
        writes = rp.MODULES["Analog Delay"]["delay_ms"].writes
        self.assertEqual(writes(123), [(3, 123), (2, 246), (0, 0)])
        self.assertEqual(writes(201), [(3, 201), (2, 1), (0, 1)])
        self.assertEqual(writes(777), [(3, 777), (2, 177), (0, 2)])

    def test_scales_match_the_editor_readouts(self):
        delay, phaser = rp.MODULES["Analog Delay"], rp.MODULES["Dual Phaser"]
        self.assertEqual([delay["mod_frequency_hz"].shown(r) for r in (1, 40, 50, 100, 115, 124)],
                         [0.05, 2.0, 3.0, 8.0, 15.5, 20.0])
        self.assertEqual(phaser["lfo1_rate_hz"].shown(100), 1.547)
        self.assertEqual(phaser["lfo2_rate_hz"].raw("lfo2_rate_hz", 4.611), 150)
        self.assertEqual(rp.MODULES["Vintage Phaser"]["speed_hz"].writes(183), [(0, 183), (10, 183)])


@unittest.skipUnless((FIXTURES / "m141-prm5-rt.dmxf").is_file(), "Local m140/m141 parameter series is absent")
class FifthBatchRoundtripTests(unittest.TestCase):
    def test_roundtrip_changes_only_the_timestamp(self):
        a, b = (ShowFile.open(FIXTURES / f"{n}.dmxf") for n in ("m140-prm5-lib", "m141-prm5-rt"))
        for d in compare_shows(a, b):
            if d.part != "save_metadata":
                self.assertEqual((d.path, d.part), ("/1:Project", "mms_values"))

    def test_values_read_back_as_the_editor_showed_them(self):
        show = ShowFile.open(FIXTURES / "m141-prm5-rt.dmxf")
        value = lambda rack, slot, side, name: rp.read(show, rack, slot, side)["parameters"][name]["value"]
        self.assertEqual(value("a", 1, "A", "delay_ms"), 57.0)
        self.assertEqual(value("a", 1, "A", "bass"), -4.5)
        self.assertEqual(value("a", 9, "B", "delay_ms"), 875.0)
        self.assertEqual(value("b", 1, "A", "delay_ms"), 345.6)
        self.assertEqual(value("b", 9, "A", "lfo2_rate_hz"), 4.611)
        self.assertEqual(value("b", 11, "A", "speed_hz"), 2.512)
        self.assertEqual(value("b", 11, "A", "stages"), "12")

    def test_times_and_rates_are_refused_while_tempo_sync_is_on(self):
        show = ShowFile.open(FIXTURES / "m141-prm5-rt.dmxf")
        for slot, name, index, synced in ((1, "delay_ms", 13, 0), (11, "speed_hz", 0, -1)):
            letter = "a" if slot == 1 else "b"
            path = f"{rack._block(letter, slot)}/LR[0]/Parameter[{index}]"
            on = f.edit_fields(show, [f.FieldEdit("PremiumRack", path, "Value", synced)])[0]
            with self.assertRaisesRegex(ValueError, "sync"):
                rp.edits(on, [{"rack": letter, "slot": slot, "parameters": {name: 1}}])


if __name__ == "__main__":
    unittest.main()
