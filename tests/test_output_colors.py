"""Colors and icons of buses, matrices, stereo masters and DCAs against the local DM Editor 2.0.0 files m53 and m54."""

from pathlib import Path
import unittest

from dm_editor_mcp import ShowFile, bus, fields as f, groups as g
from dm_editor_mcp.compare import compare_shows

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "local"
mixing = lambda a, b: [d for d in compare_shows(a, b) if d.part == "mms_values" and d.path.endswith("1:Mixing")]


class ValidationTests(unittest.TestCase):
    def test_choices(self):
        for scope, bad in (("bus", {"bus": 1, "color": "Cyan"}), ("matrix", {"bus": 1, "color": "red"}), ("stereo", {"bus": 1, "icon": "Guitar"})):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                bus.edits([bad], scope)
        with self.assertRaises(ValueError):
            g.edits([{"kind": "dca", "number": 1, "color": "Magenta"}])
        self.assertEqual([(e.path, e.field, e.value) for e in bus.edits([{"bus": 2, "color": "Pink", "icon": "Video"}], "stereo")],
                         [("Stereo[2]/Label", "Color", "Pink"), ("Stereo[2]/Label", "Icon", "Video"), ("Stereo[3]/Label", "Color", "Pink"), ("Stereo[3]/Label", "Icon", "Video")])
        self.assertEqual(g.edits([{"kind": "mute", "number": 1, "name": "x"}])[0].field, "Name")  # mute groups have no color


@unittest.skipUnless((FIXTURES / "m54-color-rt.dmxf").is_file(), "Local m53/m54 series is absent")
class RoundtripTests(unittest.TestCase):
    def test_typed_colors_reproduce_m53_and_the_editor_roundtrip_changes_no_mixing_byte(self):
        base, lib, rt = (ShowFile.open(FIXTURES / f"{n}.dmxf") for n in ("01-base", "m53-color-lib", "m54-color-rt"))
        edits = bus.edits([{"bus": 1, "color": "Red", "icon": "Wedge"}, {"bus": 2, "color": "SkyBlue", "icon": "In-Ears"}, {"bus": 3, "color": "Pink", "icon": "Star2"},
                           {"bus": 48, "color": "OFF", "icon": "Exclamation"}], "bus")
        edits += bus.edits([{"bus": 1, "color": "Green", "icon": "Speaker"}, {"bus": 12, "color": "White", "icon": "Sub"}], "matrix")
        edits += bus.edits([{"bus": 1, "color": "Purple", "icon": "FoH"}, {"bus": 2, "color": "LtGreen", "icon": "Video"}], "stereo")
        edits += g.edits([{"kind": "dca", "number": 1, "color": "Blue", "icon": "DrumKit"}, {"kind": "dca", "number": 2, "color": "OFF", "icon": "Male"},
                          {"kind": "dca", "number": 24, "color": "Orange", "icon": "Kick"}])
        result, diffs = f.edit_fields(base, edits)
        self.assertTrue(all(d.status == "confirmed" for d in diffs))
        self.assertEqual(mixing(result, lib), [])
        self.assertEqual(mixing(lib, rt), [])
        self.assertEqual((bus.settings(rt, 48)[0]["color"], bus.settings(rt, 48)[0]["icon"]), ("OFF", "Exclamation"))
        self.assertEqual(bus.settings(rt, 2, "stereo")[0]["icon"], "Video")
        self.assertEqual((g.settings(rt)[23]["color"], g.settings(rt)[23]["icon"]), ("Orange", "Kick"))


if __name__ == "__main__":
    unittest.main()
