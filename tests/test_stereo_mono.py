"""ST B STEREO/MONO switch against the local DM Editor 2.0.0 files m61 to m63."""

from pathlib import Path
import unittest

from dm_editor_mcp import ShowFile, bus, fields as f
from dm_editor_mcp.compare import compare_shows

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "local"
mixing = lambda a, b: [d for d in compare_shows(a, b) if d.part == "mms_values" and d.path.endswith("1:Mixing")]


class ValidationTests(unittest.TestCase):
    def test_only_st_b(self):
        self.assertEqual([(e.path, e.field, e.value) for e in bus.edits([{"bus": 2, "mono": True}], "stereo")],
                         [("Stereo[2]", "Mono", 1), ("Stereo[3]", "Mono", 1)])
        for scope, bad in (("stereo", {"bus": 1, "mono": True}), ("bus", {"bus": 1, "mono": True}), ("matrix", {"bus": 1, "mono": False})):
            with self.subTest(scope=scope), self.assertRaises(ValueError):
                bus.edits([bad], scope)


@unittest.skipUnless((FIXTURES / "m63-mono-rt.dmxf").is_file(), "Local m61 to m63 series is absent")
class FixtureTests(unittest.TestCase):
    def test_library_matches_the_editor_file_and_the_roundtrip_changes_no_mixing_byte(self):
        base, ref, lib, rt = (ShowFile.open(FIXTURES / f"{n}.dmxf") for n in ("01-base", "m61-mono", "m62-mono-lib", "m63-mono-rt"))
        result, diffs = f.edit_fields(base, bus.edits([{"bus": 2, "mono": True}], "stereo"))
        self.assertEqual([(d.path, d.status) for d in diffs], [("Stereo[2]", "confirmed"), ("Stereo[3]", "confirmed")])
        self.assertEqual(mixing(result, ref), [])
        self.assertEqual(mixing(result, lib), [])
        self.assertEqual(mixing(lib, rt), [])
        self.assertTrue(bus.settings(rt, 2, "stereo")[0]["mono"])
        self.assertNotIn("mono", bus.settings(rt, 1, "stereo")[0])


if __name__ == "__main__":
    unittest.main()
