"""Typed FX plug-in parameters."""

from pathlib import Path
import unittest

from dm_editor_mcp import ShowFile, fields as f, fx_params as fp, rack

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "local"


class CatalogTests(unittest.TestCase):
    # Stored values whose scale is not typed yet.
    UNTYPED = {"Classic Flanger": {2}, "Vintage Flanger": {0, 10}, "Dyna. Phaser": {3, 4}}

    def test_template_defaults_read_as_the_editor_showed_them(self):
        expected = {
            "HD Hall": {"reverb_time_s": 2.2, "room_size": 3, "pre_delay_ms": 50.5, "high_damp_hz": 11200, "high_ratio": 0.8,
                        "hpf_hz": 150, "lpf_hz": "Thru", "low_ratio": 1.1, "mix_percent": 100},
            "HD Plate": {"reverb_time_s": 2.4, "plate_type": 0, "pre_delay_ms": 20.6, "high_damp_hz": 4500, "hpf_hz": 50,
                         "lpf_hz": 5000},
            "HD Room": {"reverb_time_s": 1.2, "pre_delay_ms": 4.8, "high_damp_hz": 6300, "hpf_hz": 60, "lpf_hz": 6000},
            "Mono Delay": {"delay_ms": 500, "feedback_percent": 20, "high_ratio": 0.6, "hpf_hz": 150, "lpf_hz": 8500,
                           "sync": False, "tempo_bpm": 120},
            "Stereo Delay": {"delay_l_ms": 270, "delay_r_ms": 375, "feedback_l_percent": 40, "feedback_r_percent": 25,
                             "hpf_hz": "Thru", "lpf_hz": 15000, "sync": False},
            "R3 Hall": {"reverb_time_s": 1.8, "pre_delay_ms": 39.5, "er_balance": "E8>R", "low_ratio": 1.2},
            "R3 Plate": {"er_balance": "E<R63", "hpf_hz": 160},
            "N2 Hall": {"reverb_time_s": 2.4, "pre_delay_ms": 45.7, "er_balance": "E<R9", "low_ratio": 1.0},
            "Early Ref.": {"type": "Spring", "room_size_m": 7.0, "initial_delay_ms": 11.1},
            "Gate Reverb": {"type": "Type-A", "room_size_m": 1.5},
            "Reverse Gate": {"room_size_m": 2.8, "hpf_hz": "Thru"},
            "Space Simulator": {"width_m": 9.1, "height_m": 14.2, "depth_m": 19.4, "space_type": "Canyon"},
            "Delay LCR": {"delay_l_ms": 189.0, "fb_delay_ms": 377.0, "level_c_percent": 95, "hpf_hz": 118, "sync": False},
            "Ping Pong": {"delay_ms": 500.0, "fb_gain_percent": 14, "hpf_hz": "Thru", "lpf_hz": 15000},
            "Cross Delay": {"delay_l_to_r_ms": 580.0, "type": "L cross R", "fb_gain_percent": 50},
            "Echo": {"delay_r_ms": 119.3, "fb_gain_r_percent": -30, "cross_fb_gain_percent": 25, "lpf_hz": 11800},
            "Chorus": {"frequency_hz": 0.59, "mod_delay_ms": 7.0, "am_depth_percent": 30, "pm_depth_percent": 60},
            "G Chorus": {"mod_delay_ms": 23.3, "low_shelf_hz": 100, "eq_hz": 280, "eq_q": 3.2, "high_shelf_hz": 280},
            "Symphonic": {"frequency_hz": 0.67, "mod_delay_ms": 5.0, "depth_percent": 70},
            "Flanger": {"frequency_hz": 0.25, "mod_delay_ms": 7.5, "fb_gain_percent": -70},
            "Classic Flanger": {"mod_phase_deg": 180, "high_ratio": 0.9, "analog_feel": 0, "wave": "Triangle"},
            "Vintage Flanger": {"manual_percent": 21, "depth_percent": 79, "type": 1, "spread": 100, "on": True},
            "Phaser": {"frequency_hz": 0.8, "stage": 9, "hpf_hz": 50, "lpf_hz": "Thru"},
            "Dyna. Phaser": {"sensitivity": 70, "fb_gain_percent": -75, "stage": 6, "direction": "Up"},
            "Dual Pitch": {"delay_1_ms": 3.2, "delay_2_ms": 6.4, "pan_1": -63, "pan_2": 63, "fine_2": -5},
            "Tremolo": {"frequency_hz": 2.52, "lfo_diff_deg": 0, "eq_hz": 200, "high_shelf_hz": 2500},
            "Auto Pan": {"frequency_hz": 1.26, "pan_direction": "L/R", "pan_curve": 15, "high_shelf_hz": 2360},
            "Rotary Speaker": {"rotor_slow_hz": 0.63, "horn_slow_hz": 0.76, "rotor_fast_hz": 6.06, "horn_fast_hz": 6.73,
                               "mic_angle_deg": 180, "speed": "Slow", "rotor_horn_balance": 0},
            "Analog Delay Modern": {"delay_ms": 242.9, "feedback_percent": -33, "style": "URBAN", "note": "1/4"},
            "Analog Delay Retro": {"delay_ms": 240.8, "style": "MELLOW", "mix_percent": 100},
            "MBC3": {"low_attack_ms": 30, "high_attack_ms": 2, "release_ms": 15, "low_gain_db": 2, "main_gain_db": 0,
                     "crossover_low_hz": 315, "crossover_high_hz": 4000},
            "Isolator": {"mid_mute": True, "crossover_low_hz": 400, "crossover_high_hz": 3750},
            "Amp Simulator": {"drive": 22, "type": "Transistor", "speaker": "Combo", "presence": 6, "output": 48},
            "Comp Distortion": {"attack_ms": 7, "release_ms": 25, "ratio": 5.0, "lpf_hz": 6300, "low_shelf_hz": 63, "eq_hz": 236},
            "Dyna. Filter": {"type": "HPF", "resonance": 99, "release_ms": 369.0},
            "Ring Mod.": {"osc_coarse_hz": 1000, "frequency_hz": 2.69, "lpf_hz": 11200, "hpf_hz": "Thru"},
            "Dyna. Ring Mod.": {"attack_ms": 0.3, "release_ms": 369.0, "lpf_hz": "Thru"},
            "Vintage Wah": {"speed_hz": 1.808, "bottom": 0, "top": 100, "wave": "Tri"},
        }
        templates = rack.load_fx_templates()
        for name, values in expected.items():
            key = next((k for k in templates if k == name), None) or next(k for k in templates if k.lower().startswith(name.lower()))
            params = fp.MODULES[templates[key]["library"]]
            indices = sorted(p.index for p in params.values())
            self.assertEqual(len(indices), len(set(indices)), name)
            missing = set(range(indices[-1] + 1)) - set(indices)
            self.assertEqual(missing, self.UNTYPED.get(name, set()), name)
            for parameter, value in values.items():
                p = params[parameter]
                self.assertEqual(p.shown(templates[key]["bank"][p.index]), value, (name, parameter))

    def test_values_read_off_the_editor(self):
        hall, mono = fp.MODULES["Rev. HD Hall"], fp.MODULES["Mono Delay"]
        for name, raw, shown in (("reverb_time_s", 47, 5.0), ("reverb_time_s", 48, 5.5), ("reverb_time_s", 58, 11.0),
                                 ("reverb_time_s", 68, 25.0), ("reverb_time_s", 69, 30.0), ("pre_delay_ms", 101, 159.1),
                                 ("pre_delay_ms", 127, 200.0), ("high_damp_hz", 11, 1000.0), ("high_damp_hz", 40, 2000.0),
                                 ("high_damp_hz", 60, 20000.0), ("hpf_hz", 1, 21.2), ("hpf_hz", 104, 8000.0),
                                 ("lpf_hz", 16, 50.0), ("lpf_hz", 117, "Thru")):
            self.assertEqual(hall[name].shown(raw), shown, (name, raw))
        self.assertEqual(mono["delay_ms"].raw("x", 2700), 27000)
        self.assertEqual(mono["note"].raw("x", "1/4"), 9)
        self.assertEqual(hall["high_damp_hz"].raw("x", 1000), 34)
        self.assertEqual(hall["hpf_hz"].raw("x", 100), 28)
        self.assertEqual(hall["hpf_hz"].raw("x", "Thru"), 0)
        for p, value in ((hall["reverb_time_s"], 31), (hall["reverb_time_s"], {"raw": 70}), (hall["pre_delay_ms"], True),
                         (hall["high_damp_hz"], 500), (hall["hpf_hz"], 20), (hall["lpf_hz"], "thru"),
                         (mono["delay_ms"], 2700.1), (mono["note"], "2/1"), (mono["sync"], 1),
                         (mono["tempo_bpm"], {"raw": 301})):
            with self.subTest(value=value), self.assertRaises(ValueError):
                p.raw("x", value)

    def test_modulation_limits_read_off_the_editor(self):
        g, rotary, classic, pan = (fp.MODULES[m] for m in ("G Chorus", "Rotary Speaker", "Classic Flanger", "Auto Pan"))
        for p, value, raw in ((g["frequency_hz"], 39.7, 127), (g["mod_delay_ms"], 50, 127), (g["eq_q"], 0.1, 40),
                              (g["eq_q"], 10, 0), (g["eq_gain_db"], -12, -24), (g["low_shelf_hz"], 21.2, 1),
                              (g["high_shelf_hz"], 16000, 116), (rotary["horn_fast_hz"], 2.69, 64),
                              (rotary["mic_angle_deg"], 0, 0), (classic["mod_phase_deg"], -180, 0),
                              (pan["pan_direction"], "L>>R", 1)):
            with self.subTest(value=value):
                self.assertEqual(p.raw("x", value), raw)
        for p, value in ((rotary["horn_slow_hz"], 2.7), (rotary["rotor_fast_hz"], 2.6), (g["eq_q"], 0.05),
                         (g["mod_delay_ms"], 50.1)):
            with self.subTest(value=value), self.assertRaises(ValueError):
                p.raw("x", value)

    def test_dynamics_scales_read_off_the_editor(self):
        mbc, comp = fp.MODULES["MBC3"], fp.MODULES["Comp Distortion"]
        for p, raw, shown in ((mbc["low_attack_ms"], 29, 200), (mbc["release_ms"], 23, 3000), (mbc["low_ratio"], 7, 20.0),
                              (mbc["low_gain_db"], 0, "-inf"), (mbc["low_gain_db"], 1, -60), (mbc["low_gain_db"], 13, -24),
                              (mbc["low_gain_db"], 14, -23), (mbc["low_gain_db"], 55, 18), (mbc["main_gain_db"], 50, 12),
                              (comp["attack_ms"], 19, 40), (comp["release_ms"], 15, 680)):
            self.assertEqual(p.shown(raw), shown, raw)
        self.assertEqual(mbc["low_gain_db"].raw("x", "-inf"), 0)
        self.assertEqual(mbc["main_gain_db"].raw("x", 12), 49)
        for p, value in ((mbc["low_gain_db"], "Thru"), (mbc["low_gain_db"], 19), (comp["attack_ms"], 41),
                         (comp["release_ms"], 681), (comp["lpf_hz"], 900)):
            with self.subTest(value=value), self.assertRaises(ValueError):
                p.raw("x", value)

    def test_wah_speed_is_mirrored_and_limited_to_verified_values(self):
        speed = fp.MODULES["Vintage Wah"]["speed_hz"]
        self.assertEqual(speed.writes(speed.raw("x", 0.82)), [(0, 100), (12, 100)])
        for value in (1.0, {"raw": 99}, {"raw": 255}):
            with self.subTest(value=value), self.assertRaises(ValueError):
                speed.raw("x", value)

    def test_reverb_scales_read_off_the_editor(self):
        n2, space = fp.MODULES["Rev. N2 Hall"], fp.MODULES["Space Simulator"]
        for raw, shown in ((1, 0.1), (10, 0.55), (15, 0.8), (19, 1.0), (20, 1.1), (29, 2.0), (33, 2.4)):
            self.assertEqual(n2["low_ratio"].shown(raw), shown, raw)
        for raw, shown in ((0, 0.5), (33, 9.1), (73, 20.2), (80, 22.4), (103, 29.9), (104, 30.2)):
            self.assertEqual(space["width_m"].shown(raw), shown, raw)
        self.assertEqual(len(space["depth_m"].values), 105)
        self.assertEqual(n2["er_balance"].raw("x", "E=R"), 63)
        self.assertEqual(n2["er_balance"].raw("x", "E63>R"), 0)
        self.assertEqual(n2["er_balance"].raw("x", "E<R63"), 126)
        self.assertEqual(n2["er_balance"].describe()["kind"], "balance")
        for p, value in ((n2["er_balance"], "E<R64"), (n2["low_ratio"], 2.5), (space["width_m"], 31),
                         (space["space_type"], "Cave")):
            with self.subTest(value=value), self.assertRaises(ValueError):
                p.raw("x", value)

    def test_delay_limits_read_off_the_editor(self):
        lcr, ping, cross, echo = (fp.MODULES[m] for m in ("Delay LCR", "Ping Pong Delay", "Cross Delay", "Echo"))
        self.assertEqual(lcr["delay_l_ms"].raw("x", 1350), 13500)
        self.assertEqual(ping["delay_ms"].raw("x", 1638.3), 16383)
        self.assertEqual(echo["fb_delay_r_ms"].raw("x", 0.1), 1)
        self.assertEqual(echo["cross_fb_gain_percent"].raw("x", 99), 99)
        self.assertEqual(cross["type"].raw("x", "L first 2"), 4)
        for p, value in ((lcr["fb_gain_percent"], 95), (cross["fb_gain_percent"], 95), (lcr["delay_c_ms"], 1350.1),
                         (ping["delay_ms"], 1638.4), (echo["delay_l_ms"], 0), (cross["type"], "R cross L")):
            with self.subTest(value=value), self.assertRaises(ValueError):
                p.raw("x", value)


@unittest.skipUnless((FIXTURES / "m181-rest-rt.dmxf").is_file(), "Local fixtures are absent")
class RemainingRoundtripTests(unittest.TestCase):
    def test_the_editor_saved_the_library_values_unchanged(self):
        a, b = ShowFile.open(FIXTURES / "m180-rest-lib.dmxf"), ShowFile.open(FIXTURES / "m181-rest-rt.dmxf")
        for slot in (1, 2, 3, 4, 5, 6, 7, 9, 10, 11):
            with self.subTest(slot=slot):
                self.assertEqual(fp.read(a, slot), fp.read(b, slot))


@unittest.skipUnless((FIXTURES / "m167-mod-rt.dmxf").is_file(), "Local fixtures are absent")
class ModulationRoundtripTests(unittest.TestCase):
    def test_the_editor_saved_the_library_values_unchanged(self):
        a, b = ShowFile.open(FIXTURES / "m166-mod-lib.dmxf"), ShowFile.open(FIXTURES / "m167-mod-rt.dmxf")
        for slot in range(1, 13):
            with self.subTest(slot=slot):
                self.assertEqual(fp.read(a, slot), fp.read(b, slot))


@unittest.skipUnless((FIXTURES / "m155-delay-rt.dmxf").is_file(), "Local fixtures are absent")
class DelayRoundtripTests(unittest.TestCase):
    def test_the_editor_saved_the_library_values_unchanged(self):
        a, b = ShowFile.open(FIXTURES / "m154-delay-lib.dmxf"), ShowFile.open(FIXTURES / "m155-delay-rt.dmxf")
        for slot in range(1, 9):
            with self.subTest(slot=slot):
                self.assertEqual(fp.read(a, slot), fp.read(b, slot))


@unittest.skipUnless((FIXTURES / "m147b-gate-rt.dmxf").is_file(), "Local fixtures are absent")
class ReverbRoundtripTests(unittest.TestCase):
    def test_the_editor_saved_the_library_values_unchanged(self):
        for library, saved in (("m146-rev-lib", "m147-rev-rt"), ("m146b-gate-size", "m147b-gate-rt")):
            a, b = ShowFile.open(FIXTURES / f"{library}.dmxf"), ShowFile.open(FIXTURES / f"{saved}.dmxf")
            slots = [slot for slot, _, _ in rack.fx_occupancy(a)]
            self.assertEqual(slots, [slot for slot, _, _ in rack.fx_occupancy(b)])
            for slot in slots:
                with self.subTest(file=saved, slot=slot):
                    self.assertEqual(fp.read(a, slot), fp.read(b, slot))


@unittest.skipUnless((FIXTURES / "01-base.dmxf").is_file(), "Local fixtures are absent")
class EditTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        base = ShowFile.open(FIXTURES / "01-base.dmxf")
        edits, _, _ = rack.fx_plan(base, [{"slot": 1, "module": "HD Hall"}, {"slot": 3, "module": "Stereo Delay"}])
        cls.show, _ = f.edit_fields(base, edits, limit=8000)

    def test_apply_changes_only_the_named_values(self):
        edits, summary = fp.edits(self.show, [{"slot": 1, "parameters": {"reverb_time_s": 1.8, "lpf_hz": 8000}},
                                              {"slot": 3, "parameters": {"sync": True, "note_l": "1/8D"}}])
        changed, differences = f.edit_fields(self.show, edits, limit=8000)
        self.assertEqual(len(differences), 4)
        self.assertEqual(fp.read(changed, 1)["parameters"]["reverb_time_s"], {"value": 1.8, "raw": 15})
        self.assertEqual(fp.read(changed, 3)["parameters"]["note_l"], {"value": "1/8D", "raw": 8})
        self.assertEqual(summary[0]["parameters"]["lpf_hz"], {"value": 8000.0, "raw": 104})

    def test_rejected_requests(self):
        for settings in ([{"slot": 2, "parameters": {"mix_percent": 1}}], [{"slot": 5, "parameters": {"mix_percent": 1}}],
                         [{"slot": 1, "parameters": {}}], [{"slot": 1, "parameters": {"nope": 1}}],
                         [{"slot": 1, "parameters": {"mix_percent": 1}}] * 2, []):
            with self.subTest(settings=settings), self.assertRaises(ValueError):
                fp.edits(self.show, settings)


if __name__ == "__main__":
    unittest.main()
