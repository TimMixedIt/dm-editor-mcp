"""Insert on, point and slot patches of channels and buses, and FX returns, against DM Editor reference files."""

from pathlib import Path
import unittest

from dm_editor_mcp import ShowFile, fields as f, fx_return, insert

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "local"


class ValidationTests(unittest.TestCase):
    def test_limits_and_points(self):
        for bad in ({"number": 0, "on": True}, {"number": 121, "on": True}, {"number": 1, "point": "POST_ON_X"}, {"number": 1, "point": "PRE_PROC"},
                    {"number": 1, "slots": {"E": {"rack": "none"}}}, {"number": 1, "slots": {"A": {"rack": "none", "slot": 1}}},
                    {"number": 1, "slots": {"A": {"rack": "premium", "slot": 17, "side": "A"}}}, {"number": 1, "slots": {"A": {"rack": "premium", "slot": 1, "side": "C"}}},
                    {"number": 1, "slots": {"A": {"rack": "premium", "slot": True, "side": "A"}}}, {"number": 1, "slots": {"A": {"rack": "eq"}}}, {"number": 1, "slots": {"A": {"rack": "premium", "unit": "e", "slot": 1, "side": "A"}}},
                    {"number": 1, "slots": {"A": {"rack": "outboard", "send": {"kind": "mix", "port": 1}, "return": {"kind": "omni_in", "port": 1}}}}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                insert.edits(None, [bad], "channel")
        with self.assertRaises(ValueError):
            insert.edits(None, [{"number": 1, "point": "PRE_DYN1"}], "bus")  # bus has no Pre DYN1
        with self.assertRaises(ValueError):
            insert.edits(None, [{"number": 49, "on": True}], "bus")
        with self.assertRaises(ValueError):
            insert.edits(None, [{"number": 13, "on": True}], "matrix")
        with self.assertRaises(ValueError):
            insert.edits(None, [{"number": 1}], "channel")  # nothing to change
        for source, number in (("stereo", 5), ("monitor", 1)):
            with self.assertRaises(ValueError):
                insert.edits(None, [{"number": number, "on": True}], source)
        self.assertEqual([e.path for e in insert.edits(None, [{"number": 4, "on": True}], "stereo")], ["Stereo[2]/Insert[0]", "Stereo[3]/Insert[0]"])
        with self.assertRaises(ValueError):
            insert.edits(None, [{"number": 1, "on": True}, {"number": 2, "on": False}], "stereo")
        self.assertEqual([e.value for e in insert.edits(None, [{"number": 2, "point": "PRE_DELAY"}], "bus")], [80])
        self.assertEqual([e.value for e in insert.edits(None, [{"number": 4, "point": "POST_FADER"}], "matrix")], [110])
        self.assertEqual([e.value for e in insert.edits(None, [{"number": 12, "point": "PRE_PROC"}], "matrix")], [200])
        self.assertEqual([e.value for e in insert.edits(None, [{"number": 120, "on": 1, "point": "POST_ON"}], "channel")], [1, 120])
        self.assertEqual([e.value for e in insert.edits(None, [{"number": 48, "point": "PRE_PROC"}], "bus")], [200])


class CodingTests(unittest.TestCase):
    def test_patch_codes(self):
        self.assertEqual(insert.encode_patch({"rack": "premium", "slot": 1, "side": "A"}), 0x6600000)
        self.assertEqual(insert.encode_patch({"rack": "fx", "slot": 8, "side": "A"}), 0x6C00070)
        self.assertEqual(insert.encode_patch({"rack": "premium", "slot": 16, "side": "B"}), 0x66000F1)
        self.assertEqual(insert.encode_patch({"rack": "none"}), 0)
        self.assertEqual(insert.decode_patch(0x6C00070), {"rack": "fx", "slot": 8, "side": "A", "raw": 0x6C00070})
        self.assertEqual(insert.decode_patch(0x6600000)["slot"], 1)
        self.assertEqual(insert.decode_patch(0x6600005), {"raw": 0x6600005})  # not an A or B side
        self.assertEqual(insert.decode_patch(0), {"rack": "none", "raw": 0})
        # codes written by DM Editor 2.0.0 in m107
        for code, patch in ((0x6608000, {"rack": "premium", "unit": "b", "slot": 1, "side": "A"}),
                            (0x6610001, {"rack": "premium", "unit": "c", "slot": 1, "side": "B"}),
                            (0x66180F1, {"rack": "premium", "unit": "d", "slot": 16, "side": "B"}),
                            (0x6800101, {"rack": "eq", "slot": 17, "side": "B"})):
            self.assertEqual(insert.encode_patch(patch), code)
            self.assertEqual(insert.decode_patch(code), {**patch, "raw": code})


@unittest.skipUnless((FIXTURES / "01-base.dmxf").is_file() and (FIXTURES / "m64-setup.dmxf").is_file(), "Local m64 insert fixtures are absent")
class FixtureTests(unittest.TestCase):
    def test_channel_insert_reproduces_the_editor_file(self):
        base, m64 = ShowFile.open(FIXTURES / "01-base.dmxf"), ShowFile.open(FIXTURES / "m64-setup.dmxf")
        self.assertEqual(insert.settings(base, "channel", 1)[0], {"number": 1, "on": False, "point": "PRE_DYN1",
                                                                  "slots": {"A": {"rack": "none", "raw": 0}, "B": {"rack": "none", "raw": 0}, "C": {"rack": "none", "raw": 0}, "D": {"rack": "none", "raw": 0}}})
        change = [{"number": 1, "on": True, "point": "PRE_FADER", "slots": {"A": {"rack": "premium", "slot": 1, "side": "A"}, "B": {"rack": "fx", "slot": 8, "side": "A"}}}]
        result, diffs = f.edit_fields(base, insert.edits(base, change, "channel"))
        self.assertEqual(len(diffs), 6)  # on, point, two slots and the two rack inputs the Editor patches with them
        self.assertEqual(insert.settings(result, "channel", 1), insert.settings(m64, "channel", 1))
        self.assertEqual(insert.settings(result, "channel", 1)[0]["slots"]["B"]["rack"], "fx")
        for path in ("PremiumRack[0]/Slot[0]/InputPort[0]/Patch", "EffectRack/Slot[7]/InputPort[0]/Patch"):
            self.assertEqual(f.read_fields(result, "Mixing", path, "Source"), f.read_fields(m64, "Mixing", path, "Source"))


M107 = [
    {"number": 1, "slots": {"A": {"rack": "premium", "unit": "b", "slot": 1, "side": "A"}, "B": {"rack": "premium", "unit": "c", "slot": 1, "side": "B"},
                            "C": {"rack": "premium", "unit": "d", "slot": 1, "side": "A"}, "D": {"rack": "eq", "slot": 17, "side": "B"}}},
    {"number": 2, "replace": True, "slots": {"A": {"rack": "outboard", "send": {"kind": "omni_out", "port": 5}, "return": {"kind": "omni_in", "port": 7}},
                                             "B": {"rack": "eq", "slot": 1, "side": "A"}, "C": {"rack": "premium", "unit": "b", "slot": 16, "side": "B"},
                                             "D": {"rack": "premium", "unit": "d", "slot": 16, "side": "B"}}}]
M107_FIELDS = [("Mixing", f"InputChannel[{n}]/Insert[0]/Module[{k}]/Patch[0]") for n in range(2) for k in range(4)] + [
    ("Mixing", p) for p in ("PremiumRack[1]/Slot[0]/InputPort[0]/Patch", "PremiumRack[2]/Slot[0]/InputPort[1]/Patch",
                            "PremiumRack[3]/Slot[0]/InputPort[0]/Patch", "PremiumRack[1]/Slot[15]/InputPort[1]/Patch",
                            "PremiumRack[3]/Slot[15]/InputPort[1]/Patch", "GEQRack2[16]/AB[1]/Patch", "GEQRack2[0]/AB[0]/Patch")] + [
    ("Processing", "Omni/OutputPort[4]/Patch")]


@unittest.skipUnless((FIXTURES / "01-base.dmxf").is_file() and (FIXTURES / "m107-ins-ref.dmxf").is_file(), "Local m107 fixtures are absent")
class OtherRackFixtureTests(unittest.TestCase):
    def setUp(self):
        self.base, self.ref = ShowFile.open(FIXTURES / "01-base.dmxf"), ShowFile.open(FIXTURES / "m107-ins-ref.dmxf")

    def test_premium_eq_and_outboard_inserts_reproduce_the_editor_file(self):
        result, diffs = f.edit_fields(self.base, insert.edits(self.base, M107))
        self.assertEqual(len(diffs), len(M107_FIELDS))
        for section, path in M107_FIELDS:
            with self.subTest(path=path):
                self.assertEqual(f.read_fields(result, section, path, "Source"), f.read_fields(self.ref, section, path, "Source"))
        self.assertEqual(insert.settings(result, "channel", 2), insert.settings(self.ref, "channel", 2))
        self.assertEqual(insert.settings(result, "channel", 2)[0]["slots"]["A"]["send"], {"kind": "omni_out", "port": 5})

    def test_fx_returns_reproduce_the_editor_file(self):
        items = [{"channel": 73, "fx": 1}, {"channel": 3, "bank": "B", "fx": 1, "side": "B"}, {"channel": 62, "fx": 2}, {"channel": 64, "fx": 16, "side": "B"}]
        result, _ = f.edit_fields(self.base, fx_return.edits(items))
        self.assertEqual(fx_return.settings(result), fx_return.settings(self.ref))
        self.assertEqual(len(fx_return.settings(self.ref)), 4)

    def test_occupied_patches_need_replace(self):
        outboard = M107[1] | {"replace": False}
        with self.assertRaisesRegex(ValueError, "already patched"):
            insert.edits(self.base, [outboard])  # OMNI 5 carries MIX 5 by default
        with self.assertRaisesRegex(ValueError, "used twice|already"):
            insert.edits(self.base, [{"number": n, "slots": {"A": {"rack": "fx", "slot": 1, "side": "A"}}} for n in (1, 2)])
        with self.assertRaisesRegex(ValueError, "already returns"):
            insert.edits(self.ref, [{"number": 5, "slots": {"A": {"rack": "eq", "slot": 1, "side": "A"}}}])
        result, _ = f.edit_fields(self.ref, insert.edits(self.ref, [{"number": 5, "replace": True, "slots": {"A": {"rack": "eq", "slot": 1, "side": "A"}}}]))
        self.assertEqual(insert.settings(result, "channel", 2)[0]["slots"]["B"]["rack"], "none")
        self.assertEqual(f.read_fields(result, "Mixing", "GEQRack2[0]/AB[0]/Patch", "Source")[0]["value"]["port"], 5)

    def test_clearing_releases_send(self):
        clear = [{"number": n, "slots": {k: {"rack": "none"} for k in "ABCD"}} for n in (1, 2)]
        result, _ = f.edit_fields(self.ref, insert.edits(self.ref, clear))
        for section, path in M107_FIELDS:
            with self.subTest(path=path):
                self.assertEqual(f.read_fields(result, section, path, "Source")[0]["value"]["raw"], 0)



@unittest.skipUnless((FIXTURES / "01-base.dmxf").is_file(), "Local base fixture is absent")
class MatrixStereoTests(unittest.TestCase):
    """Library behaviour on the base file; the Editor files are checked in EditorMatrixStereoTests."""

    def test_patch_send_and_release(self):
        base = ShowFile.open(FIXTURES / "01-base.dmxf")
        for source, number, kind, path in (("matrix", 12, "ins_mt", "Matrix[11]"), ("stereo", 2, "ins_st", "Stereo[1]")):
            with self.subTest(source=source):
                change = [{"number": number, "on": True, "point": "POST_ON", "slots": {"B": {"rack": "fx", "slot": 8, "side": "A"}}}]
                result, diffs = f.edit_fields(base, insert.edits(base, change, source))
                row = insert.settings(result, source, number)[0]
                self.assertEqual((row["on"], row["point"], row["slots"]["B"]["slot"]), (True, "POST_ON", 8))
                sent = f.read_fields(result, "Mixing", "EffectRack/Slot[7]/InputPort[0]/Patch", "Source")[0]["value"]
                self.assertEqual(sent["raw"], f.encode_source({"kind": kind, "port": number, "point": "B"}))
                self.assertEqual({d.status for d in diffs if d.path.startswith(path)}, {"confirmed"})
                with self.assertRaises(ValueError):  # the rack slot now returns to this insert
                    insert.edits(result, [{"number": 1, "slots": {"A": {"rack": "fx", "slot": 8, "side": "A"}}}], "channel")
                freed, _ = f.edit_fields(result, insert.edits(result, [{"number": number, "slots": {"B": {"rack": "none"}}}], source))
                self.assertEqual(f.read_fields(freed, "Mixing", "EffectRack/Slot[7]/InputPort[0]/Patch", "Source")[0]["value"]["raw"], 0)


@unittest.skipUnless((FIXTURES / "m366-ins-points-rt.dmxf").is_file(), "Local m360-m366 insert fixtures are absent")
class EditorMatrixStereoTests(unittest.TestCase):
    def open(self, name):
        return ShowFile.open(FIXTURES / f"{name}.dmxf")

    def test_editor_keeps_the_library_inserts(self):
        for lib, saved in (("m360-ins-ms-lib", "m362-ins-ms-rt"), ("m365-ins-points-lib", "m366-ins-points-rt")):
            for source in ("channel", "bus", "matrix", "stereo"):
                with self.subTest(lib=lib, source=source):
                    self.assertEqual(insert.settings(self.open(lib), source), insert.settings(self.open(saved), source))

    def test_points_written_by_the_editor(self):
        ref = self.open("m363-ins-ms-ref")
        self.assertEqual(insert.settings(ref, "bus", 2)[0]["point"], "PRE_DELAY")
        self.assertEqual(insert.settings(ref, "matrix", 4)[0]["point"], "POST_FADER")

    def test_editor_couples_on_and_point_of_a_stereo_master(self):
        switches = lambda show: [(r["on"], r["point"]) for r in insert.settings(show, "stereo")[:2]]
        self.assertEqual(switches(self.open("m363-ins-ms-ref")), [(True, "PRE_DELAY"), (True, "PRE_DELAY")])
        self.assertEqual(switches(self.open("m364-ins-st-off")), [(False, "PRE_DELAY"), (False, "PRE_DELAY")])

if __name__ == "__main__":
    unittest.main()
