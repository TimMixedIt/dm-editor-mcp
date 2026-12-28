"""Premium Rack templates and mounting against the local DM Editor 2.0.0 fixtures."""

from pathlib import Path
import unittest

from dm_editor_mcp import ShowFile, fields as f, rack
from dm_editor_mcp.compare import compare_shows

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "local"


class TemplateTests(unittest.TestCase):
    def test_catalog_is_consistent(self):
        catalog = rack.load_templates()
        self.assertGreaterEqual(len(catalog), 20)
        for name, t in catalog.items():
            self.assertTrue(1 <= t["slot_size"] <= 8 and t["item_num"] in (1, 2), name)
            self.assertEqual(len(t["sides"]), 2)
            self.assertTrue(all(len(s["parameters"]) == rack.PARAMETERS for s in t["sides"]), name)


@unittest.skipUnless((FIXTURES / "m6-rack.dmxf").is_file(), "Local rack series is absent")
class RackFixtureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = ShowFile.open(FIXTURES / "01-base.dmxf")
        cls.editor = ShowFile.open(FIXTURES / "m6-rack.dmxf")

    def test_library_mount_reproduces_the_editor_made_rack(self):
        items = [{"rack": "a", "slot": 1, "module": "Max100", "input_l": {"kind": "matrix", "port": 1}},
                 {"rack": "a", "slot": 2, "module": "dual phaser"}]
        edits, summary, used = rack.plan(self.base, items)
        result, _ = f.edit_fields(self.base, edits, limit=8000)
        self.assertEqual(used, 2)
        for d in compare_shows(result, self.editor):
            if d.part != "save_metadata":
                self.assertIn(d.path, ("/1:Project", "/4:Setup/SetupBackupFile.bup.old/1:Setup", "/5:Setup/SetupBackupFile.bup/1:Setup"), d)

    def test_fit_overlap_budget_and_unknown_module_are_rejected(self):
        bad = ([{"rack": "a", "slot": 14, "module": "REV-X"}],  # 6 units do not fit at slot 14
               [{"rack": "a", "slot": 1, "module": "REV-X"}, {"rack": "a", "slot": 3, "module": "Max100"}],  # overlap
               [{"rack": "e", "slot": 1, "module": "Max100"}], [{"rack": "a", "slot": 17, "module": "Max100"}],
               [{"rack": "a", "slot": 1, "module": "Nope"}])
        for items in bad:
            with self.subTest(items=items), self.assertRaises(ValueError):
                rack.plan(self.base, items)
        many = [{"rack": r, "slot": s, "module": "DaNSe Dual"} for r in "abcd" for s in (1, 9)]  # 8 x 8 = 64 fits
        self.assertEqual(rack.plan(self.base, many)[2], 64)
        with self.assertRaises(ValueError):
            rack.plan(self.base, many + [{"rack": "a", "slot": 17 - 1, "module": "Max100"}])

    def test_clear_and_replace(self):
        edits, _, _ = rack.plan(self.base, [{"rack": "b", "slot": 1, "module": "REV-X"}])
        mounted, _ = f.edit_fields(self.base, edits, limit=8000)
        self.assertEqual(rack.occupancy(mounted)["b"], [(1, 6, "REV-X")])
        edits, _, used = rack.plan(mounted, [{"rack": "b", "slot": 1, "module": None}])
        cleared, _ = f.edit_fields(mounted, edits, limit=8000)
        self.assertEqual((used, rack.occupancy(cleared)["b"]), (0, []))


@unittest.skipUnless((FIXTURES / "m11-rack-roundtrip.dmxf").is_file(), "Local m10/m11 rack series is absent")
class RackRoundtripTests(unittest.TestCase):
    def test_editor_roundtrip_of_a_library_mounted_rack_changes_only_the_timestamp(self):
        lib, editor = (ShowFile.open(FIXTURES / f"{n}.dmxf") for n in ("m10-rack-lib", "m11-rack-roundtrip"))
        self.assertEqual(rack.occupancy(editor), rack.occupancy(lib))
        self.assertEqual(sum(u for m in rack.occupancy(editor).values() for _, u, _ in m), 22)  # Editor showed 22/64
        for d in compare_shows(lib, editor):
            if d.part != "save_metadata":
                self.assertEqual((d.path, d.part), ("/1:Project", "mms_values"))
        for r, s in (("a", 1), ("a", 7), ("b", 1), ("c", 1), ("d", 5)):
            self.assertEqual(rack.capture(editor, r, s), rack.capture(lib, r, s))


class FxTests(unittest.TestCase):
    def test_fx_catalog_is_consistent(self):
        catalog = rack.load_fx_templates()
        self.assertGreaterEqual(len(catalog), 41)
        for name, t in catalog.items():
            self.assertIn(t["slot_size"], (1, 2), name)
            self.assertEqual(len(t["bank"]), rack.FX_BANK, name)
        self.assertNotIn("Auto Synth", catalog)  # crashes DM Editor 2.0.0

    @unittest.skipUnless((FIXTURES / "m12-fx-1.dmxf").is_file(), "Local FX series is absent")
    def test_library_fx_mount_reproduces_the_editor_made_files(self):
        base = ShowFile.open(FIXTURES / "01-base.dmxf")
        for name, items in (("m12-fx-1", {1: "Space Simulator", 3: "HD Plate", 5: "HD Hall", 7: "HD Room", 9: "R3 Hall", 11: "R3 Room",
                                          13: "R3 Plate", 15: "N2 Hall"}),
                            ("m15-fx-4", {9: "Dual Pitch", 10: "Symphonic", 11: "Amp Simulator", 12: "Comp Distortion", 13: "MBC3", 14: "Isolator"})):
            editor = ShowFile.open(FIXTURES / f"{name}.dmxf")
            edits, _, used = rack.fx_plan(base, [{"slot": s, "module": m} for s, m in items.items()])
            result, _ = f.edit_fields(base, edits, limit=8000)
            self.assertEqual(rack.fx_occupancy(result), rack.fx_occupancy(editor), name)
            for d in compare_shows(result, editor):
                if d.part != "save_metadata":
                    self.assertIn(d.path, ("/1:Project", "/4:Setup/SetupBackupFile.bup.old/1:Setup", "/5:Setup/SetupBackupFile.bup/1:Setup"), (name, d))

    def test_fx_fit_overlap_and_unknown_are_rejected(self):
        if not (FIXTURES / "01-base.dmxf").is_file():
            self.skipTest("fixtures absent")
        base = ShowFile.open(FIXTURES / "01-base.dmxf")
        for items in ([{"slot": 16, "module": "HD Hall"}], [{"slot": 1, "module": "HD Hall"}, {"slot": 2, "module": "Echo"}],
                      [{"slot": 17, "module": "Echo"}], [{"slot": 1, "module": "Auto Synth"}],
                      [{"slot": 2, "module": "HD Hall"}]):  # two-slot modules start on odd slots
            with self.subTest(items=items), self.assertRaises(ValueError):
                rack.fx_plan(base, items)


@unittest.skipUnless((FIXTURES / "m18-fx-roundtrip.dmxf").is_file(), "Local m17/m18 FX series is absent")
class FxRoundtripTests(unittest.TestCase):
    def test_editor_roundtrip_of_a_library_mounted_fx_rack_changes_only_the_timestamp(self):
        lib, editor = (ShowFile.open(FIXTURES / f"{n}.dmxf") for n in ("m17-fx-lib", "m18-fx-roundtrip"))
        self.assertEqual(rack.fx_occupancy(editor), rack.fx_occupancy(lib))
        for d in compare_shows(lib, editor):
            if d.part != "save_metadata":
                self.assertEqual((d.path, d.part), ("/1:Project", "mms_values"))
        for slot, _, _ in rack.fx_occupancy(editor):
            self.assertEqual(rack.fx_capture(editor, slot), rack.fx_capture(lib, slot))


class EqTests(unittest.TestCase):
    def test_eq_catalog(self):
        self.assertEqual(set(rack.load_eq_templates()), {"31BandGEQ", "Flex15GEQ", "8BandPEQ", "Blank"})

    @unittest.skipUnless((FIXTURES / "m19-eq.dmxf").is_file(), "Local EQ series is absent")
    def test_library_eq_reproduces_the_editor_made_file_and_validates(self):
        base, editor = (ShowFile.open(FIXTURES / f"{n}.dmxf") for n in ("01-base", "m19-eq"))
        result, summary, changed = rack.eq_apply(base, [{"slot": 1, "module": "31BandGEQ"}, {"slot": 2, "module": "Flex15GEQ"}, {"slot": 3, "module": None}])
        self.assertEqual(changed, 3)
        self.assertEqual(rack.eq_occupancy(result)[:4], [(1, "31BandGEQ"), (2, "Flex15GEQ"), (3, "Blank"), (4, "8BandPEQ")])
        for d in compare_shows(result, editor):
            if d.part != "save_metadata":
                self.assertIn(d.path, ("/1:Project", "/4:Setup/SetupBackupFile.bup.old/1:Setup", "/5:Setup/SetupBackupFile.bup/1:Setup"), d)
        for bad in ([{"slot": 33, "module": "Blank"}], [{"slot": 1, "module": "Nope"}], [{"slot": 1, "module": "Blank", "input_a": {"kind": "mix", "port": 1}}],
                    [{"slot": 1, "module": "Blank"}, {"slot": 1, "module": "8BandPEQ"}]):
            with self.assertRaises(ValueError):
                rack.eq_apply(base, bad)
        wired, _, _ = rack.eq_apply(base, [{"slot": 6, "module": "31BandGEQ", "input_a": {"kind": "mix", "port": 1}}])
        self.assertEqual(f.read_fields(wired, "Mixing", "GEQRack2[5]/AB[0]/Patch", "Source")[0]["value"]["kind"], "mix")


@unittest.skipUnless((FIXTURES / "m21-eq-roundtrip.dmxf").is_file(), "Local m20/m21 EQ series is absent")
class EqRoundtripTests(unittest.TestCase):
    def test_editor_roundtrip_of_a_library_set_eq_rack_changes_only_the_timestamp(self):
        lib, editor = (ShowFile.open(FIXTURES / f"{n}.dmxf") for n in ("m20-eq-lib", "m21-eq-roundtrip"))
        self.assertEqual(rack.eq_occupancy(editor), rack.eq_occupancy(lib))
        for d in compare_shows(lib, editor):
            if d.part != "save_metadata":
                self.assertEqual((d.path, d.part), ("/1:Project", "mms_values"))


@unittest.skipUnless((FIXTURES / "m23-eq-values.dmxf").is_file(), "Local m23 EQ values are absent")
class EqSettingsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.m19 = ShowFile.open(FIXTURES / "m19-eq.dmxf")
        cls.m23 = ShowFile.open(FIXTURES / "m23-eq-values.dmxf")

    def test_typed_settings_reproduce_the_values_set_in_the_editor(self):
        settings = [
            {"slot": 4, "kind": "peq_band", "band": 1, "freq_hz": 106.0, "gain_db": 6.0, "q": 7.0},
            {"slot": 4, "kind": "peq_band", "band": 2, "gain_db": -4.0},
            {"slot": 4, "kind": "hpf", "on": True, "freq_hz": 100.0}, {"slot": 4, "kind": "lpf", "on": True, "freq_hz": 12500.0},
            {"slot": 4, "kind": "peq_attenuator", "gain_db": -3.0},
            {"slot": 1, "kind": "geq_band", "band": 3, "gain_db": -3.5}, {"slot": 1, "kind": "geq_band", "band": 18, "gain_db": 5.5}]
        result, _ = f.edit_fields(self.m19, rack.eq_settings_edits(self.m19, settings))
        for d in compare_shows(result, self.m23):
            if d.part != "save_metadata":
                self.assertIn(d.path, ("/1:Project", "/4:Setup/SetupBackupFile.bup.old/1:Setup", "/5:Setup/SetupBackupFile.bup/1:Setup"), d)
        peq = rack.eq_settings(result, 4)
        self.assertEqual((peq["bands"][0]["freq_hz"], peq["bands"][0]["gain_db"], peq["bands"][0]["q"]), (106.0, 6.0, 7.0))
        self.assertEqual((peq["hpf"]["freq_hz"], peq["lpf"]["freq_hz"], peq["attenuator_db"]), (100.0, 12500.0, -3.0))
        geq = rack.eq_settings(result, 1)["bands_db"]
        self.assertEqual((geq[2], geq[17]), (-3.5, 5.5))

    def test_limits_and_type_checks(self):
        bad = ([{"slot": 4, "kind": "peq_band", "band": 1, "gain_db": 18.5}], [{"slot": 4, "kind": "peq_band", "band": 1, "q": 0.05}],
               [{"slot": 4, "kind": "peq_band", "band": 1, "q": 16.5}], [{"slot": 4, "kind": "peq_band", "band": 9, "gain_db": 0}],
               [{"slot": 4, "kind": "peq_band", "band": 1, "freq_hz": 19.0}], [{"slot": 4, "kind": "hpf", "freq_hz": 20001}],
               [{"slot": 4, "kind": "peq_attenuator", "gain_db": 1.0}], [{"slot": 1, "kind": "geq_band", "band": 1, "gain_db": 15.5}],
               [{"slot": 1, "kind": "geq_band", "band": 32, "gain_db": 0}], [{"slot": 1, "kind": "geq_band", "band": 1, "gain_db": 0, "side": "B"}],
               [{"slot": 2, "kind": "peq_band", "band": 1, "gain_db": 0}],  # slot 2 is a Flex15GEQ
               [{"slot": 4, "kind": "geq_band", "band": 1, "gain_db": 0}], [{"slot": 1, "kind": "peq_band", "band": 1, "gain_db": 0}],
               [{"slot": 4, "kind": "peq_shelf", "shelf": "mid", "on": True}], [{"slot": 4, "kind": "nope"}], [])
        for settings in bad:
            with self.subTest(settings=settings), self.assertRaises((ValueError, KeyError)):
                rack.eq_settings_edits(self.m19, settings)
        edge = rack.eq_settings_edits(self.m19, [{"slot": 4, "kind": "peq_band", "band": 8, "freq_hz": 20000.0, "gain_db": -18.0, "q": 16.0}])
        self.assertEqual([e.value for e in edge], [200000, -1800, 16000])


if __name__ == "__main__":
    unittest.main()
