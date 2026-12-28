"""To Stereo of channels and mix buses: validation, and the typed settings against the Editor file m64."""

from pathlib import Path
import unittest

from dm_editor_mcp import ShowFile, fields as f, to_stereo

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "local"
PAIR_SETUP = [f.FieldEdit("Mixing", "Mix[2]/Signal[0]", "Relation", 128), f.FieldEdit("Mixing", "Mix[3]/Signal[0]", "Relation", 1),  # MX3/4 pair
              f.FieldEdit("Mixing", "Mix[6]/Signal[0]", "Relation", 128), f.FieldEdit("Mixing", "Mix[7]/Signal[0]", "Relation", 1),  # MX7/8 pair
              f.FieldEdit("Mixing", "Mix[6]/Signal[0]", "PanLink", 1), f.FieldEdit("Mixing", "Mix[7]/Signal[0]", "PanLink", 1)]  # m64: Pan Link on MX7/8
CHANNEL_ITEMS = [{"number": 1, "st_a": False, "st_b": True}, {"number": 2, "mode": "LCR", "csr": 60, "to_lcr": True},
                 {"number": 3, "pan": -63}, {"number": 4, "pan": 25}]
BUS_ITEMS = [{"number": 1, "point": "PRE_DELAY", "st_a": True}, {"number": 2, "pan": -20, "st_b": True}, {"number": 3, "st_a": True}]
# (path, field, value) of every changed field, as Editor-saved in m64
M64_CHECKS = [("InputChannel[0]/ToStereo", "ToStereoA", 0), ("InputChannel[0]/ToStereo", "ToStereoB", 1),
              ("InputChannel[1]/ToStereo", "PanMode", "LCR"), ("InputChannel[1]/ToStereo", "CSR", 60), ("InputChannel[1]/ToStereo", "ToLCR", 1),
              ("InputChannel[2]/ToStereo", "Pan", -63), ("InputChannel[3]/ToStereo", "Pan", 25),
              ("Mix[0]/ToStereo", "Point", 80), ("Mix[0]/ToStereo", "ToStereoA", 1),
              ("Mix[1]/ToStereo", "Pan", -20), ("Mix[1]/ToStereo", "ToStereoB", 1),
              ("Mix[2]/ToStereo", "ToStereoA", 1), ("Mix[3]/ToStereo", "ToStereoA", 1),
              ("InputChannel[2]/ToMix[6]", "Pan", -63), ("InputChannel[2]/ToMix[7]", "Pan", -63),
              ("InputChannel[3]/ToMix[6]", "Pan", 25), ("InputChannel[3]/ToMix[7]", "Pan", 25)]


def value(show, path, field):
    return f.read_fields(show, "Mixing", path, field)[0]["value"]


@unittest.skipUnless((FIXTURES / "01-base.dmxf").is_file(), "Local base file is absent")
class ValidationTests(unittest.TestCase):
    def setUp(self):
        self.show = ShowFile.open(FIXTURES / "01-base.dmxf")

    def test_limits_and_names(self):
        for bad in ({"number": 0, "pan": 0}, {"number": 121, "pan": 0}, {"number": 1, "pan": 64}, {"number": 1, "pan": -64}, {"number": 1, "pan": True},
                    {"number": 1, "csr": 101}, {"number": 1, "csr": -1}, {"number": 1, "csr": 50.0}, {"number": 1, "mode": "XY"},
                    {"number": 1, "st_a": 1}, {"number": 1, "to_lcr": "yes"}, {"number": 1}, {"number": 1, "foo": True}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                to_stereo.edits(self.show, [bad], "channel")
        for bad in ({"number": 49, "pan": 0}, {"number": 1, "point": "PRE_FADER", "csr": 101}, {"number": 1, "point": "PRE_DELAY_X"}, {"number": 1, "point": 80}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                to_stereo.edits(self.show, [bad], "bus")
        with self.assertRaises(ValueError):
            to_stereo.edits(self.show, [{"number": 1, "point": "POST_FADER"}], "channel")  # point exists only on buses
        with self.assertRaises(ValueError):
            to_stereo.edits(self.show, [], "channel")
        with self.assertRaises(ValueError):
            to_stereo.edits(self.show, [{"number": 1, "st_a": True}], "stereo")
        with self.assertRaises(ValueError):
            to_stereo.settings(self.show, "channel", 121)

    def test_follow_switches_exist_only_on_buses_and_stay_experimental(self):
        for bad in ({"number": 1, "follow_on": True}, {"number": 1, "follow_dca": False}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                to_stereo.edits(self.show, [bad], "channel")
        with self.assertRaises(ValueError):
            to_stereo.edits(self.show, [{"number": 1, "follow_fader": 1}], "bus")
        edits = to_stereo.edits(self.show, [{"number": 5, "follow_on": True, "follow_fader": False, "follow_dca": True}], "bus")
        result, diffs = f.edit_fields(self.show, edits)
        self.assertEqual({d.status for d in diffs}, {"experimental"})
        row = to_stereo.settings(result, "bus", 5)[0]
        self.assertEqual((row["follow_on"], row["follow_fader"], row["follow_dca"]), (True, False, True))
        self.assertNotIn("follow_on", to_stereo.settings(result, "channel", 5)[0])

    def test_limits_are_inclusive_and_points_map_to_raw_values(self):
        items = [{"number": 1, "csr": 0, "pan": -63}, {"number": 2, "csr": 100, "pan": 63, "mode": "ST"}]
        self.assertEqual([(e.path, e.field, e.value) for e in to_stereo.edits(self.show, items[:1], "channel")],
                         [("InputChannel[0]/ToStereo", "CSR", 0), ("InputChannel[0]/ToStereo", "Pan", -63)])
        self.assertEqual(to_stereo.edits(self.show, [{"number": 1, "point": "PRE_DELAY"}], "bus")[0].value, 80)
        self.assertEqual([e.value for e in to_stereo.edits(self.show, [{"number": 2, "mode": "ST"}], "channel")], ["ST/M"])


@unittest.skipUnless((FIXTURES / "01-base.dmxf").is_file() and (FIXTURES / "m64-setup.dmxf").is_file(), "Local base or m64 file is absent")
class FixtureTests(unittest.TestCase):
    def test_typed_settings_reproduce_the_m64_editor_values(self):
        base, m64 = ShowFile.open(FIXTURES / "01-base.dmxf"), ShowFile.open(FIXTURES / "m64-setup.dmxf")
        base, _ = f.edit_fields(base, PAIR_SETUP)
        edits = to_stereo.edits(base, CHANNEL_ITEMS, "channel") + to_stereo.edits(base, BUS_ITEMS, "bus")
        result, diffs = f.edit_fields(base, edits)
        self.assertEqual(len(diffs), 17)
        for path, field, expected in M64_CHECKS:
            with self.subTest(path=path, field=field):
                self.assertEqual(value(result, path, field), expected)
                self.assertEqual(value(result, path, field), value(m64, path, field))
        self.assertEqual(to_stereo.settings(result, "channel", 2)[0],
                         {"number": 2, "st_a": True, "st_b": False, "mode": "LCR", "to_lcr": True, "csr": 60, "pan": 0})
        bus3 = to_stereo.settings(result, "bus", 3)[0]
        self.assertEqual((bus3["st_a"], bus3["paired"]), (True, True))
        self.assertEqual(to_stereo.settings(result, "bus", 1)[0]["point"], "PRE_DELAY")
        self.assertEqual(to_stereo.settings(result, "bus", 9)[0]["paired"], False)
        self.assertEqual(len(to_stereo.settings(result, "channel")), 120)
        self.assertEqual(len(to_stereo.settings(result, "bus")), 48)

    def test_pan_link_writes_only_linked_pairs(self):
        base, _ = f.edit_fields(ShowFile.open(FIXTURES / "01-base.dmxf"), PAIR_SETUP[:2])  # pair MX3/4 without Pan Link
        edits = to_stereo.edits(base, [{"number": 3, "pan": 10}], "channel")
        self.assertEqual([(e.path, e.field) for e in edits], [("InputChannel[2]/ToStereo", "Pan")])


@unittest.skipUnless(all((FIXTURES / f"{n}.dmxf").is_file() for n in ("m450-tostereo-lib", "m451-tostereo-rt", "m452-tostereo-pre", "m453-tostereo-pre-rt")),
                     "Local m450-m453 files are absent")
class BusRoundtripTests(unittest.TestCase):
    def test_bus_lcr_csr_and_follow_survive_the_editor(self):
        for library, saved in (("m450-tostereo-lib", "m451-tostereo-rt"), ("m452-tostereo-pre", "m453-tostereo-pre-rt")):
            with self.subTest(library=library):
                before = to_stereo.settings(ShowFile.open(FIXTURES / f"{library}.dmxf"), "bus")
                after = to_stereo.settings(ShowFile.open(FIXTURES / f"{saved}.dmxf"), "bus")
                self.assertEqual(before, after)
                self.assertEqual([(r["mode"], r["csr"], r["to_lcr"]) for r in after[:3]],
                                 [("LCR", 0, True), ("LCR", 100, True), ("LCR", 35, False)])


if __name__ == "__main__":
    unittest.main()
