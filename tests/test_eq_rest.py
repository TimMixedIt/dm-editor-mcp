"""HPF/LPF slopes, notch filters, rack shelving Q and Flex15GEQ, against DM Editor 2.0.0 files m280-m284."""

from pathlib import Path
import unittest

from dm_editor_mcp import ShowFile, channel_eq, channel_input, fields as f, rack
from dm_editor_mcp.compare import compare_shows

from eq_rest_items import BUS, CHANNEL, RACK, SLOTS

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "local"


class SlopeValidationTests(unittest.TestCase):
    def test_only_the_listed_slopes(self):
        for kind, good, bad in (("hpf", (6, 12, 18, 24), (0, 9, 30, 12.0, True)), ("lpf", (6, 12), (18, 24, 0))):
            for slope in good:
                edit = channel_eq.edits([{"kind": kind, "channel": 1, "slope_db_oct": slope}])[0]
                self.assertEqual((edit.field, edit.value), ("Slope", slope))
            for slope in bad:
                with self.subTest(kind=kind, slope=slope), self.assertRaises(ValueError):
                    channel_eq.edits([{"kind": kind, "channel": 1, "slope_db_oct": slope}])


@unittest.skipUnless((FIXTURES / "m283-eq-rest-lib.dmxf").is_file() and (FIXTURES / "m220-patch-base.dmxf").is_file(),
                     "Local m220/m283 files are absent")
class EqRestTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.slots = rack.eq_apply(ShowFile.open(FIXTURES / "m220-patch-base.dmxf"), SLOTS)[0]
        cls.lib = ShowFile.open(FIXTURES / "m283-eq-rest-lib.dmxf")

    def _bad(self, *items):
        for settings in items:
            with self.subTest(settings=settings), self.assertRaises(ValueError):
                rack.eq_settings_edits(self.lib, settings)

    def test_tools_produce_the_library_file(self):
        edits = channel_input.mirrored(self.slots, channel_eq.edits(CHANNEL))
        for scope, items in BUS.items():
            edits += channel_eq.edits(items, scope)
        result, _ = f.edit_fields(self.slots, edits + rack.eq_settings_edits(self.slots, RACK))
        self.assertEqual([d for d in compare_shows(result, self.lib) if d.part != "save_metadata"], [])

    def test_read_back(self):
        peq = rack.eq_settings(self.lib, 1)
        self.assertEqual([(n["on"], n["freq_hz"], n["q"]) for n in peq["notches"][::3]], [(True, 125.0, 20.0), (True, 4000.0, 63.0)])
        self.assertEqual((peq["hpf"]["slope_db_oct"], peq["lpf"]["slope_db_oct"]), (24, 6))
        self.assertEqual((peq["low_shelf"]["q"], peq["high_shelf"]["q"]), (0.7, 10.0))
        a, b = rack.eq_settings(self.lib, 2), rack.eq_settings(self.lib, 2, "B")
        self.assertEqual((a["limit_db"], a["available_bands"], b["limit_db"], b["available_bands"]), (12, 0, -24, 13))
        self.assertEqual(rack.eq_settings(self.lib, 3)["limit_db"], 6)
        self.assertEqual(channel_eq.settings(self.lib, 1)["hpf"]["slope_db_oct"], 24)
        self.assertEqual(channel_eq.settings(self.lib, 1, "A", "matrix")["hpf"]["slope_db_oct"], 24)

    def test_geq_limits_and_flex_band_count(self):
        band = lambda slot, number, gain, side="A": {"slot": slot, "side": side, "kind": "geq_band", "band": number, "gain_db": gain}
        limit = lambda slot, value, side="A": {"slot": slot, "side": side, "kind": "geq_limit", "limit_db": value}
        self._bad([band(3, 2, 6.5)], [band(2, 1, -13.0)], [band(2, 2, 0.5, "B")], [limit(2, 9)],
                  [band(2, 16, 1.0)],  # side A already uses 15 bands
                  [limit(2, 6)],  # its 12 dB gains do not fit
                  [limit(3, -24)])  # +6 dB does not fit a cut-only limit
        for ok in ([band(2, 16, 1.0), band(2, 1, 0.0)], [band(2, 1, 3.0)], [limit(3, -24), band(3, 1, 0.0)],
                   [limit(3, 15), band(3, 1, 15.0)]):
            with self.subTest(ok=ok):
                rack.eq_settings_edits(self.lib, ok)

    def test_notch_and_shelf_ranges(self):
        notch = lambda **kw: {"slot": 1, "kind": "peq_notch", "notch": "B", **kw}
        self._bad([notch(q=63.5)], [notch(q=0.05)], [notch(freq_hz=19.0)], [{"slot": 1, "kind": "peq_notch", "notch": "E", "on": True}],
                  [{"slot": 1, "kind": "peq_shelf", "shelf": "low", "q": 10.5}], [{"slot": 2, "kind": "peq_notch", "notch": "A", "on": True}],
                  [{"slot": 1, "kind": "lpf", "slope_db_oct": 24}])


@unittest.skipUnless((FIXTURES / "m284-eq-rest-rt.dmxf").is_file(), "Local m284 roundtrip is absent")
class EditorTests(unittest.TestCase):
    def test_editor_kept_every_value_of_the_library_file(self):
        lib, saved = ShowFile.open(FIXTURES / "m283-eq-rest-lib.dmxf"), ShowFile.open(FIXTURES / "m284-eq-rest-rt.dmxf")
        for d in compare_shows(lib, saved):
            if d.part != "save_metadata":
                self.assertIn(d.path, ("/1:Project", "/4:Setup/SetupBackupFile.bup.old/2:CnsSetup",
                                       "/5:Setup/SetupBackupFile.bup/2:CnsSetup"), d)

    def test_limit_texts_and_slopes_as_the_editor_wrote_them(self):
        slopes = channel_eq.settings(ShowFile.open(FIXTURES / "m280-slope-probe.dmxf"), 1)
        self.assertEqual((slopes["hpf"]["slope_db_oct"], slopes["lpf"]["slope_db_oct"]), (24, 6))
        probe = ShowFile.open(FIXTURES / "m281-eqrack-probe.dmxf")
        self.assertEqual([rack.eq_settings(probe, 2)["limit_db"], rack.eq_settings(probe, 2, "B")["limit_db"],
                          rack.eq_settings(probe, 3)["limit_db"]], [-24, 6, 12])


if __name__ == "__main__":
    unittest.main()
