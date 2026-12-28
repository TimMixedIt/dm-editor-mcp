"""Bypass and Tap Tempo: library file (m235) and its DM Editor re-save (m238), both built on m220."""

from pathlib import Path
import unittest

from dm_editor_mcp import ShowFile, fields, fx_params, rack, switches


FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "local"
PREMIUM = (("a", 1, "Analog Delay St"), ("a", 5, "Analog Delay Dual"), ("b", 1, "HQ.Pitch"),
           ("b", 5, "Dual Phaser"), ("b", 6, "Vintage Phaser"))
PREMIUM_SWITCHES = [{"rack": "a", "slot": 1, "tempo": 1, "bypass": True},
                    {"rack": "a", "slot": 5, "side": "B", "tempo": 2, "bypass": True},
                    {"rack": "b", "slot": 1, "tempo": 3}, {"rack": "b", "slot": 5, "tempo": 4},
                    {"rack": "b", "slot": 6, "tempo": "midi_clk"}]
TAPS = [{"tempo": n, "bpm": b} for n, b in ((1, 128), (2, 96), (3, 77), (4, 144))]


def apply(show, edits):
    return fields.edit_fields(show, edits, limit=8000)[0]


def build(show):
    """The batches of m235: mount, sync every other FX module, assign, bypass two, tap."""
    templates = rack.load_fx_templates()
    mounted, slot = [], 1
    for library in (m for m, params in fx_params.MODULES.items() if "sync" in params):
        name = next(k for k, t in templates.items() if t["library"] == library)
        size = templates[name]["slot_size"]
        slot += size == 2 and slot % 2 == 0
        if slot + size - 1 <= 16:
            mounted.append((slot, name))
            slot += size
    show = apply(show, rack.fx_plan(show, [{"slot": s, "module": m} for s, m in mounted])[0])
    show = apply(show, rack.plan(show, [{"rack": r, "slot": s, "module": m} for r, s, m in PREMIUM])[0])
    show = apply(show, fx_params.edits(show, [{"slot": s, "parameters": {"sync": n % 2 == 0}}
                                              for n, (s, _) in enumerate(mounted)])[0])
    assign = [{"slot": s, "tempo": 1 + n % 4} for n, (s, _) in enumerate(mounted)]
    show = apply(show, switches.switch_edits(show, assign, PREMIUM_SWITCHES)[0])
    show = apply(show, switches.switch_edits(show, [{"slot": mounted[i][0], "bypass": True} for i in (0, 2)], [])[0])
    return apply(show, switches.tempo_edits(show, TAPS)[0])


def state(show):
    """Everything the switch tools touch: switches, taps and every plug-in parameter."""
    values = lambda section, path: [r["value"] for r in fields.read_fields(show, section, path, "Value")]
    fx = switches.fx_units(show)
    premium = switches.premium_units(show)
    banks = [[fields.read_fields(show, "FX", f"FX[{u['slot'] - 1}]/Param/Bank", "Value", k)[0]["value"]
              for k in range(64)] for u in fx]
    sides = [values("PremiumRack", f"{rack._block(u['rack'], u['slot'])}/LR[{'AB'.index(u['side'])}]/Parameter[0:64]")
             for u in premium]
    return fx, premium, switches.tap_tempos(show), banks, sides


@unittest.skipUnless((FIXTURES / "m238-switch-rt.dmxf").is_file(), "Local switch series is absent")
class SwitchFixtureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base, cls.library, cls.roundtrip = (ShowFile.open(FIXTURES / f"{name}.dmxf") for name in (
            "m220-patch-base", "m235-switch-lib", "m238-switch-rt"))

    def test_library_batches_reproduce_the_stored_file(self):
        self.assertEqual(state(build(self.base)), state(self.library))

    def test_editor_roundtrip_keeps_switches_taps_and_parameters(self):
        self.assertEqual(state(self.roundtrip), state(self.library))

    def test_tap_is_carried_into_the_assigned_modules_only(self):
        show = apply(self.library, switches.tempo_edits(self.library, [{"tempo": 1, "bpm": 100}])[0])
        for before, after in zip(switches.fx_units(self.library), switches.fx_units(show)):
            bpm = fx_params.read(show, after["slot"])["parameters"]["tempo_bpm"]["value"]
            old = fx_params.read(self.library, before["slot"])["parameters"]["tempo_bpm"]["value"]
            self.assertEqual(bpm, 100 if after["tempo"] == 1 else old, after)
        self.assertEqual(switches.tap_bpm(show, 1), 100)

    def test_synced_analog_delay_keeps_both_tempo_copies(self):
        path = "PremiumRack2[0]/PlugIn[0]/LR[0]/Parameter"
        synced = apply(self.library, [fields.FieldEdit("PremiumRack", f"{path}[13]", "Value", 0)])
        for show, expected in ((self.library, {12}), (synced, {1, 12})):
            edits = switches.tempo_edits(show, [{"tempo": 1, "bpm": 100}])[0]
            found = {int(e.path.split("[")[-1][:-1]) for e in edits if e.path.startswith(path)}
            self.assertEqual(found, expected)

    def test_rejections(self):
        fx = switches.fx_units(self.library)[0]["slot"]
        for bad in ([{"tempo": 5, "bpm": 100}], [{"tempo": 1, "bpm": 24}], [{"tempo": 1, "bpm": 301}],
                    [{"tempo": 1, "bpm": 100}, {"tempo": 1, "bpm": 101}], []):
            with self.assertRaises(ValueError, msg=bad):
                switches.tempo_edits(self.library, bad)
        for fx_items, premium_items in (
                ([{"slot": fx}], []), ([{"slot": fx, "tempo": 5}], []), ([{"slot": fx, "tempo": True}], []),
                ([], [{"rack": "a", "slot": 1, "side": "B", "bypass": True}]),  # stereo module: side A only
                ([], [{"rack": "c", "slot": 1, "bypass": True}]), ([], [])):
            with self.assertRaises(ValueError, msg=(fx_items, premium_items)):
                switches.switch_edits(self.library, fx_items, premium_items)
        with self.assertRaisesRegex(ValueError, "follows Tap Tempo"):
            fx_params.edits(self.library, [{"slot": fx, "parameters": {"tempo_bpm": 100}}])

    def test_module_without_sync_takes_bypass_but_no_tempo(self):
        show = apply(self.base, rack.fx_plan(self.base, [{"slot": 1, "module": "HD Hall"}])[0])
        with self.assertRaisesRegex(ValueError, "no tempo sync"):
            switches.switch_edits(show, [{"slot": 1, "tempo": 1}], [])
        show = apply(show, switches.switch_edits(show, [{"slot": 1, "bypass": True, "tempo": "off"}], [])[0])
        self.assertTrue(switches.fx_units(show)[0]["bypass"])


if __name__ == "__main__":
    unittest.main()
