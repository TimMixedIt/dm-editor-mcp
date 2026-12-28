"""Full DynamicEQ / DynamicEQ4 Q and ratio tables, checked against a library file (m245) and its DM Editor re-save (m246)."""

from pathlib import Path
import unittest

from dm_editor_mcp import ShowFile, rack_params
from dm_editor_mcp.compare import compare_shows


FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "local"


class DynamicEqTableTests(unittest.TestCase):
    def test_every_raw_value_has_one_label(self):
        for module, band in (("DynamicEQ", "band_1"), ("DynamicEQ4", "band_a")):
            params = rack_params.MODULES[module]
            for name, top in (("q", 74), ("ratio", 100)):
                parameter = params[f"{band}.{name}"]
                shown = [parameter.shown(raw) for raw in range(top + 1)]
                self.assertEqual(len(set(shown)), top + 1, f"{module} {name}")
                self.assertEqual([parameter.raw(name, value) for value in shown], list(range(top + 1)))


@unittest.skipUnless((FIXTURES / "m246-dyneq-rt.dmxf").is_file(), "Local DynamicEQ series is absent")
class DynamicEqFixtureTests(unittest.TestCase):
    def test_editor_kept_the_values(self):
        library, roundtrip = (ShowFile.open(FIXTURES / f"{name}.dmxf") for name in ("m245-dyneq-lib", "m246-dyneq-rt"))
        for slot in (1, 5):
            self.assertEqual(rack_params.read(library, "a", slot), rack_params.read(roundtrip, "a", slot))
        four = rack_params.read(roundtrip, "a", 1)["parameters"]
        self.assertEqual([four[f"band_{b}.q"]["value"] for b in "abcd"], [14.4, 4.3, 1.82, 0.52])
        self.assertEqual([four[f"band_{b}.ratio"]["value"] for b in "abcd"], ["114:1", "2.0:1", "1.03:1", "1:1.35"])
        two = rack_params.read(roundtrip, "a", 5)["parameters"]
        self.assertEqual([two[f"band_{b}.q"]["value"] for b in "12"], [10.9, 0.69])
        self.assertEqual([two[f"band_{b}.ratio"]["value"] for b in "12"], ["56.3:1", "1.87:1"])
        self.assertEqual({d.part for d in compare_shows(library, roundtrip)}, {"save_metadata", "mms_values"})
