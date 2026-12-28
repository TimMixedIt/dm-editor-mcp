"""Schema-driven field access against the local DM Editor 2.0.0 fixtures."""

from pathlib import Path
import unittest

from dm_editor_mcp import FormatError, InputParameter as P, ShowFile
from dm_editor_mcp import fields as f
from dm_editor_mcp.compare import compare_shows

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "local"


@unittest.skipUnless((FIXTURES / "p1-library.dmxf").is_file(), "Local test series is absent")
class FieldTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = ShowFile.open(FIXTURES / "01-base.dmxf")
        cls.donor = ShowFile.open(FIXTURES / "p1-library.dmxf")

    def test_paths(self):
        self.assertEqual(f.parse_path("A/B[3]/C"), (("A", 0, None), ("B", 3, None), ("C", 0, None)))
        for bad in ("A//B", "A[x]", "A[1:2]"):
            with self.assertRaises(ValueError):
                f.parse_path(bad)

    def test_browse_and_read(self):
        sections = {row["section"] for row in f.list_sections(self.base)}
        self.assertEqual(sections, {"Mixing", "Processing", "FX", "PremiumRack", "SceneInfo", "PresetInfo", "Setup", "ConsoleSetup"})
        self.assertEqual(f.describe(self.base, "Processing", "Dante")["children"][0]["count"], 144)
        rows = f.read_fields(self.base, "Processing", "Omni/OutputPort[0:16]/Patch", "Source")
        self.assertEqual(len(rows), 16)
        self.assertEqual(f.output_counts(self.base)["dante_out"], 144)
        with self.assertRaises(FormatError):
            f.read_fields(self.base, "Nope", "", "x")
        with self.assertRaises(FormatError):
            f.read_fields(self.base, "Processing", "Omni/OutputPort[16]/Patch", "Source")

    def test_edit_changes_only_the_target_bytes_in_both_copies(self):
        edit = f.output_edit("dante_out", 5, {"kind": "omni_in", "port": 9}, f.output_counts(self.base))
        result, diffs = f.edit_fields(self.base, [edit])
        self.assertEqual(len(diffs), 1)
        self.assertEqual(diffs[0].after, 0x01401000 + 8)
        value = f.read_fields(result, "Processing", "Dante/OutputPort[4]/Patch", "Source")[0]["value"]
        self.assertEqual((value["kind"], value["port"]), ("omni_in", 9))
        changed = {d.path for d in compare_shows(self.base, result) if d.part == "mms_values"}
        self.assertEqual(changed, {"/2:Current/CurrentBackupFile.bup/2:Process", "/3:Current/CurrentBackupFile.bup.old/2:Process"})
        self.assertEqual(f.edit_fields(result, [edit])[1], ())  # idempotent no-op

    def test_source_codebook_round_trips_and_matches_what_the_editor_showed(self):
        for kind, (base, count) in f.SOURCE_FAMILIES.items():
            for port in (1, count):
                code = f.encode_source({"kind": kind, "port": port})
                self.assertEqual(code, base + port - 1)
                self.assertEqual(f.decode_source(code)["kind"], kind)
                self.assertEqual(f.decode_source(code)["port"], port)
        self.assertEqual(f.decode_source(0x3E00000)["kind"], "mix")  # factory default of OMNI OUT 1
        self.assertEqual(f.encode_source({"kind": "ch_direct_out", "port": 1}), 0x3C08000)  # what the Editor wrote
        self.assertEqual(f.decode_source(0x4200011), {"kind": "stereo", "port": 4, "raw": 0x4200011, "hex": "0x4200011"})
        self.assertEqual(f.decode_source(0x5000001)["kind"], "cue")  # CUE A R
        self.assertEqual(f.decode_source(0x5400000)["kind"], "raw")  # OSC stays raw
        with self.assertRaises(ValueError):
            f.encode_source({"kind": "stereo", "port": 5})

    @unittest.skipUnless((FIXTURES / "m5-editor-select.dmxf").is_file(), "Local m5 series is absent")
    def test_editor_chosen_direct_out_and_roundtrip_of_library_patches(self):
        probe, editor = (ShowFile.open(FIXTURES / f"{n}.dmxf") for n in ("m2-patch-probe", "m5-editor-select"))
        read = lambda s, path: f.read_fields(s, "Processing", path, "Source")[0]["value"]
        self.assertEqual(read(editor, "Dante/OutputPort[9]/Patch")["raw"], 0x3C08000)  # Editor: "Direct Out 1"
        self.assertEqual(read(editor, "Dante/OutputPort[9]/Patch")["kind"], "ch_direct_out")
        for path in ("Omni/OutputPort[0]/Patch", "Omni/OutputPort[1]/Patch", "Dante/OutputPort[0]/Patch", "Dante/OutputPort[1]/Patch"):
            self.assertEqual(read(editor, path), read(probe, path), path)  # library-written values survived the Editor

    def test_insert_sources_match_the_codes_the_editor_wrote(self):
        seen = {  # source -> code, read from m22 (rack inputs picked in DM Editor 2.0.0)
            ("ins_ch", 1, "A"): 0x13C00000, ("ins_ch", 1, "B"): 0x13C01000, ("ins_ch", 1, "D"): 0x13C03000, ("ins_ch", 2, "A"): 0x13C00001,
            ("ins_ch", 12, "D"): 0x13C0300B, ("ins_ch", 13, "A"): 0x13C0000C, ("ins_ch", 72, "D"): 0x13C03047,
            ("ins_st", 1, "A"): 0x14200000, ("ins_st", 4, "D"): 0x14203011, ("ins_mx", 1, "A"): 0x13E00000, ("ins_mx", 48, "D"): 0x13E0302F,
            ("ins_mt", 1, "A"): 0x14000000, ("ins_mt", 12, "D"): 0x1400300B,
            ("ins_mon", 1, None): 0x15200000, ("ins_mon", 3, None): 0x15200002, ("ins_mon", 4, None): 0x15200010, ("ins_mon", 6, None): 0x15200012,
            ("ins_cue", 1, None): 0x15000000, ("ins_cue", 2, None): 0x15000001, ("ins_cue", 3, None): 0x15000010, ("ins_cue", 4, None): 0x15000011,
            ("ins_phones", 1, None): 0x15400000, ("ins_phones", 2, None): 0x15400001}
        for (kind, port, point), code in seen.items():
            source = {"kind": kind, "port": port} | ({"point": point} if point else {})
            self.assertEqual(f.encode_source(source), code, source)
            decoded = f.decode_source(code)
            self.assertEqual((decoded["kind"], decoded["port"], decoded.get("point")), (kind, port, point), hex(code))
        for bad in ({"kind": "ins_ch", "port": 1}, {"kind": "ins_ch", "port": 121, "point": "A"}, {"kind": "ins_mon", "port": 7},
                    {"kind": "ins_st", "port": 5, "point": "A"}, {"kind": "ins_mx", "port": 1, "point": "E"}):
            with self.assertRaises(ValueError):
                f.encode_source(bad)

    def test_validation_rejects_bad_values_and_batches(self):
        for edit in (f.FieldEdit("Processing", "Omni/OutputPort[0]/Patch", "Source", -1),
                     f.FieldEdit("Processing", "Omni/OutputPort[0]/Patch", "Source", 2 ** 32),
                     f.FieldEdit("Processing", "Omni/OutputPort[0]/Patch", "Source", "x"),
                     f.FieldEdit("Processing", "Omni/OutputPort[99]/Patch", "Source", 0),
                     f.FieldEdit("Processing", "Omni/OutputPort[0]/Patch", "Nope", 0),
                     f.FieldEdit("Mixing", "InputChannel[0]/Label", "Name", "x" * 64)):
            with self.subTest(edit=edit), self.assertRaises((ValueError, FormatError)):
                f.edit_fields(self.base, [edit])
        ok = f.FieldEdit("Processing", "Omni/OutputPort[0]/Patch", "Source", 0)
        with self.assertRaises(ValueError):
            f.edit_fields(self.base, [ok, ok])
        with self.assertRaises(ValueError):
            f.encode_source({"kind": "dante_in", "port": 145})
        with self.assertRaises(ValueError):
            f.encode_source({"kind": "nope"})

    def test_block_copy_from_donor_reproduces_the_donor_channel(self):
        result, report = f.copy_blocks(self.base, self.donor, [f.BlockCopy("Mixing", "InputChannel[0]"),
                                                               f.BlockCopy("Mixing", "InputChannel[6]")])
        self.assertTrue(all(row["bytes_changed"] for row in report))
        for channel in (1, 7):
            for parameter in (P.NAME, P.COLOR, P.ICON, P.FADER, P.ON, P.PAN, P.PATCH):
                self.assertEqual(result.input_value(channel, parameter), self.donor.input_value(channel, parameter))
        self.assertEqual(result.input_value(2, P.NAME), "ch 2")
        with self.assertRaises(ValueError):
            f.copy_blocks(self.base, self.donor, [f.BlockCopy("Mixing", "InputChannel[0]"), f.BlockCopy("Mixing", "InputChannel[0]/Label")])
        with self.assertRaises(ValueError):
            f.copy_blocks(self.base, self.donor, [f.BlockCopy("Mixing", "")])


if __name__ == "__main__":
    unittest.main()
