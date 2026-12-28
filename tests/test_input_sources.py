"""Input A/B patches, internal input sources and A/B select: Editor file (m290), library file (m292), re-save (m293)."""

from pathlib import Path
import unittest

from dm_editor_mcp import InputEdit as E, InputParameter as P, InputSource as S, PortKind as K, ShowFile, fields
from dm_editor_mcp.channel import PATCH_CODES, decode_input, encode_input
from dm_editor_mcp.compare import compare_shows


FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "local"
BANK_A = {21: S(K.AES, 1), 22: S(K.AES, 4), 23: S(K.FX, 16, side="B"), 24: S(K.MIX, 48), 25: S(K.STEREO, 2),
          26: S(K.PREMIUM, 1, side="A", unit="b"), 27: S(K.UNPATCHED), 28: S(K.USB, 18), 29: S(K.PLAYBACK, 1)}
BANK_B = {21: S(K.OMNI, 32), 22: S(K.DANTE, 144), 23: S(K.PY, 64), 24: S(K.MATRIX, 1), 25: S(K.STEREO, 3),
          26: S(K.PREMIUM, 16, side="B", unit="c"), 27: S(K.CUE, 2), 28: S(K.CUE, 3), 29: S(K.PLAYBACK, 2),
          30: S(K.FX, 1, side="A"), 31: S(K.PREMIUM, 1, side="A", unit="d"), 32: S(K.AES, 2)}
SELECT_B = (21, 24, 26, 30)
# m290: what the DM Editor stored after patching these on the m220 base.
EDITOR = {1: ("B", S(K.OMNI, 5)), 2: ("A", S(K.AES, 3)), 3: ("A", S(K.DANTE, 100)), 4: ("A", S(K.USB, 1)),
          5: ("A", S(K.USB, 18)), 6: ("A", S(K.MIX, 1)), 7: ("A", S(K.MIX, 48)), 8: ("A", S(K.MATRIX, 12)),
          9: ("A", S(K.STEREO, 1)), 10: ("A", S(K.PY, 40)), 11: ("A", S(K.STEREO, 4)), 12: ("A", S(K.CUE, 1)),
          13: ("A", S(K.CUE, 4)), 14: ("A", S(K.PLAYBACK, 1)), 15: ("A", S(K.PLAYBACK, 2)),
          16: ("A", S(K.PREMIUM, 1, side="B", unit="a")), 17: ("A", S(K.PREMIUM, 16, side="B", unit="d")),
          18: ("A", S(K.FX, 3, side="B"))}


def build(show):
    edits = [E(c, P.PATCH, source) for c, source in BANK_A.items()]
    edits += [E(c, P.PATCH_B, source) for c, source in BANK_B.items()]
    edits += [E(c, P.BANK, "B") for c in SELECT_B]
    show = show.edit_inputs(edits)
    counts = fields.output_counts(show)
    return fields.edit_fields(show, [fields.output_edit("dante_out", 6, {"kind": "aes_in", "port": 4}, counts)])[0]


class CodeTests(unittest.TestCase):
    def test_every_source_round_trips(self):
        sources = [S(kind, port) for kind, codes in PATCH_CODES.items() for port in range(1, len(codes) + 1)]
        sources += [S(K.FX, slot, side=side) for slot in (1, 16) for side in "AB"]
        sources += [S(K.PREMIUM, slot, side=side, unit=unit) for slot in (1, 16) for side in "AB" for unit in "abcd"]
        for source in (*sources, S(K.UNPATCHED)):
            self.assertEqual(decode_input(P.PATCH, encode_input(P.PATCH, source)), source)

    def test_out_of_range_and_incomplete_sources_are_refused(self):
        for source in (S(K.USB, 19), S(K.STEREO, 5), S(K.FX, 1), S(K.PREMIUM, 1, side="A"), S(K.FX, 17, side="A"),
                       S(K.OMNI, 1, side="A"), S(K.MIX, 0), S(K.UNPATCHED, 1)):
            with self.assertRaises(ValueError):
                encode_input(P.PATCH_B, source)
        with self.assertRaises(ValueError):
            encode_input(P.BANK, "C")


@unittest.skipUnless((FIXTURES / "m293-insrc-rt.dmxf").is_file(), "Local input source series is absent")
class InputSourceFixtureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base, cls.editor, cls.library, cls.roundtrip = (ShowFile.open(FIXTURES / f"{name}.dmxf") for name in (
            "m220-patch-base", "m290-inpatch-work", "m292-insrc-lib", "m293-insrc-rt"))

    def test_library_reproduces_the_editor_mixing_bytes(self):
        edits = [E(c, p, self.editor.input_value(c, p)) for c in range(1, 121) for p in (P.BANK, P.PATCH, P.PATCH_B)
                 if self.editor.input_value(c, p) != self.base.input_value(c, p)]
        result = self.base.edit_inputs(edits)
        changed = [d for d in compare_shows(result, self.editor) if d.part == "mms_values" and "Mixing" in d.path]
        self.assertEqual(changed, [])
        self.assertEqual(self.editor.input_value(1, P.BANK), "B")
        self.assertEqual(self.editor.input_value(19, P.PATCH), S(K.MIX, 2))
        for channel, (bank, source) in EDITOR.items():
            self.assertEqual(self.editor.input_value(channel, P.PATCH_B), source, f"CH {channel}")

    def test_library_batch_reproduces_the_stored_file(self):
        self.assertEqual(build(self.base).to_bytes(), self.library.to_bytes())

    def test_editor_kept_every_source(self):
        for channel in range(1, 121):
            for parameter in (P.BANK, P.PATCH, P.PATCH_B):
                self.assertEqual(self.roundtrip.input_value(channel, parameter),
                                 self.library.input_value(channel, parameter), f"CH {channel} {parameter}")
        sources = [fields.read_fields(show, "Processing", "Dante/OutputPort[5]/Patch", "Source")[0]["value"]
                   for show in (self.library, self.roundtrip)]
        self.assertEqual([(s["kind"], s["port"]) for s in sources], [("aes_in", 4)] * 2)


if __name__ == "__main__":
    unittest.main()
