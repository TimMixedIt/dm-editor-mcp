"""Dante setup and device mounts against the local DM Editor 2.0.0 series (m26, m27)."""

from pathlib import Path
import unittest

from dm_editor_mcp import ShowFile, dante, fields as f
from dm_editor_mcp.compare import compare_shows

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "local"
SETUP = {"patch_by": "dante_controller", "bit_depth": 32, "latency_ms": 2.0, "preferred_leader": False}
OK_PATHS = ("/1:Project", "/4:Setup/SetupBackupFile.bup.old/1:Setup", "/5:Setup/SetupBackupFile.bup/1:Setup")


class CatalogTests(unittest.TestCase):
    def test_catalog(self):
        catalog = dante.load_devices()
        self.assertGreaterEqual(len(catalog), 23)
        self.assertEqual((catalog["Rio3224-D3"]["in_ports"], catalog["Rio3224-D3"]["out_ports"]), (26, 32))  # Editor shows 32IN/26OUT
        self.assertEqual((catalog["QL5"]["port_offset"], catalog["QL1"]["port_offset"]), (32, 16))


@unittest.skipUnless((FIXTURES / "m27-dante.dmxf").is_file(), "Local Dante series is absent")
class DanteFixtureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = ShowFile.open(FIXTURES / "01-base.dmxf")
        cls.m26 = ShowFile.open(FIXTURES / "m26-dante.dmxf")
        cls.m27 = ShowFile.open(FIXTURES / "m27-dante.dmxf")

    def test_setup_and_mount_reproduce_m26(self):
        edits = dante.setup_edits(SETUP) + dante.mount_edits(self.base, [{"slot": 4, "model": "Rio1608-D3", "unit_id": "Y003"}])
        result, _ = f.edit_fields(self.base, edits)
        for d in compare_shows(result, self.m26):
            if d.part != "save_metadata":
                self.assertIn(d.path, OK_PATHS, d)
        self.assertEqual(dante.setup_settings(result)["latency_ms"], 2.0)

    def test_all_mounts_reproduce_m27(self):
        items = [{"slot": 4, "model": "Rio1608-D3", "unit_id": "Y003"}, {"slot": 5, "model": "Rio3224-D2", "unit_id": "Y004"},
                 {"slot": 6, "model": "Rio1608-D2", "unit_id": "Y005"}, {"slot": 7, "model": "Rio3224-D", "unit_id": "Y006"},
                 {"slot": 8, "model": "Rio1608-D", "unit_id": "Y007"}, {"slot": 9, "model": "RMio64-D", "unit_id": "Y008"},
                 {"slot": 10, "model": "Ro8-D", "unit_id": "Y009"}, {"slot": 11, "model": "RSio64-D", "unit_id": "Y00A"},
                 {"slot": 12, "model": "RUio16-D", "unit_id": "Y00B"}, {"slot": 13, "model": "RUio0804-D", "unit_id": "Y00C"},
                 {"slot": 14, "model": "RUio1608SB-D", "unit_id": "Y00D"}, {"slot": 15, "model": "RUio16FLX-D", "unit_id": "Y00E"},
                 {"slot": 16, "model": "Tio1608-D", "unit_id": "Y00F"}, {"slot": 17, "model": "Tio1608-D2", "unit_id": "Y010"},
                 {"slot": 18, "model": "XMV4140-D", "unit_id": "Y011"}, {"slot": 19, "model": "XMV4280-D", "unit_id": "Y012"},
                 {"slot": 20, "model": "XMV8140-D", "unit_id": "Y013"}, {"slot": 21, "model": "XMV8280-D", "unit_id": "Y014"},
                 {"slot": 22, "model": "Ri8-D", "unit_id": "Y015"}, {"slot": 23, "model": "QL5", "unit_id": "Y016"}, {"slot": 24, "model": "QL1", "unit_id": "Y017"}]
        result, _ = f.edit_fields(self.base, dante.setup_edits(SETUP) + dante.mount_edits(self.base, items), limit=2000)
        by_slot = {m["slot"]: m["model"] for m in dante.mounted(result)}
        self.assertEqual(by_slot, {m["slot"]: m["model"] for m in dante.mounted(self.m27)})
        for slot in range(4, 25):
            for field in ("InPortNum", "OutPortNum", "WithRecall", "MeterType", "PortOffset", "DeviceMount"):
                path = f"DanteRemoteControl/IOUnit[{slot - 1}]"
                self.assertEqual(f.read_fields(result, "Setup", path, field)[0]["value"], f.read_fields(self.m27, "Setup", path, field)[0]["value"], (slot, field))

    @unittest.skipUnless((FIXTURES / "m28-ha.dmxf").is_file(), "Local m28 head amp file is absent")
    def test_head_amp_reproduces_the_values_set_in_the_editor(self):
        ha = ShowFile.open(FIXTURES / "m28-ha.dmxf")
        edits = dante.headamp_edits(self.m27, [{"slot": 1, "port": 1, "gain_db": 4.0, "phantom": True},
                                               {"slot": 1, "port": 2, "gain_db": 66.0, "hpf_on": True}])
        result, diffs = f.edit_fields(self.m27, edits)
        self.assertTrue(all(d.status == "confirmed" for d in diffs))
        for d in compare_shows(result, ha):
            if d.part != "save_metadata":
                self.assertIn(d.path, OK_PATHS, d)
        rows = dante.headamp_settings(result, 1, 1, 3)
        self.assertEqual((rows[0]["gain_db"], rows[0]["phantom"], rows[1]["gain_db"], rows[1]["hpf_on"], rows[2]["gain_db"]), (4.0, True, 66.0, True, -6.0))
        for bad in ([{"slot": 1, "port": 33, "gain_db": 0}], [{"slot": 1, "port": 1, "gain_db": 67}], [{"slot": 1, "port": 1, "gain_db": -7}],
                    [{"slot": 4, "port": 1, "gain_db": 0}], [{"slot": 30, "port": 1, "gain_db": 0}], [{"slot": 1, "port": 1}]):
            with self.assertRaises(ValueError):
                dante.headamp_edits(self.m27, bad)

    def test_validation_and_clear(self):
        for items in ([{"slot": 25, "model": "Rio3224-D3", "unit_id": "Y009"}], [{"slot": 4, "model": "Nope", "unit_id": "Y009"}],
                      [{"slot": 4, "model": "Rio3224-D3", "unit_id": "003"}], [{"slot": 4, "model": "Rio3224-D3", "unit_id": "Y001"}],
                      [{"slot": 4, "model": "Rio3224-D3"}]):
            with self.subTest(items=items), self.assertRaises(ValueError):
                dante.mount_edits(self.base, items)
        for bad in ({"bit_depth": 16}, {"latency_ms": 3.0}, {"patch_by": "x"}, {}):
            with self.assertRaises(ValueError):
                dante.setup_edits(bad)
        result, _ = f.edit_fields(self.m26, dante.mount_edits(self.m26, [{"slot": 4, "model": None}]))
        self.assertEqual([m["slot"] for m in dante.mounted(result)], [1, 2, 3])
        again, _ = f.edit_fields(result, dante.mount_edits(result, [{"slot": 4, "model": "Rio1608-D3", "unit_id": "Y003"}]))
        self.assertEqual([m["slot"] for m in dante.mounted(again)], [1, 2, 3, 4])
        done = f.edit_fields(self.base, dante.setup_edits({"bit_depth": 32}))[1]
        self.assertEqual(done[0].status, "confirmed")
        self.assertEqual(f.edit_fields(self.base, [f.FieldEdit("Setup", "DanteRemoteControl/IOUnit[3]/OutputPort[0]", "Gain", 100)])[1][0].status, "experimental")


if __name__ == "__main__":
    unittest.main()
