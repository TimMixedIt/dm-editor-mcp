"""DM Editor 2.0.0 asymmetric Make Pair and Break Pair regression fixtures."""

from pathlib import Path
import unittest

from dm_editor_mcp import FormatError, InputParameter as P, ShowFile
from dm_editor_mcp.compare import compare_shows
from dm_editor_mcp.fields import FieldEdit, edit_fields

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "local"
SERIES = ("mono", "grid", "pair", "split", "lib-pair", "lib-split", "pair-rt", "split-rt")


@unittest.skipUnless(all((FIXTURES / f"sp-{name}.dmxf").is_file() for name in SERIES),
                     "Local asymmetric stereo series is absent")
class StereoEditsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.shows = {name: ShowFile.open(FIXTURES / f"sp-{name}.dmxf") for name in SERIES}

    def assert_matches_editor(self, candidate, manual):
        # The manual reference starts with two off-grid source EQ gains. Only the
        # two original source values need adjustment for the on-grid writer probe.
        reference, _ = edit_fields(manual, [
            FieldEdit("Mixing", "InputChannel[8]/PEQ[0]/Bank[0]/Band[0]", "Gain", 420),
            FieldEdit("Mixing", "InputChannel[11]/PEQ[0]/Bank[0]/Band[0]", "Gain", -230),
        ])
        for difference in compare_shows(candidate, reference):
            if difference.part == "save_metadata":
                continue
            self.assertEqual(difference.part, "mms_values", difference)
            if difference.path == "/1:Project":
                self.assertTrue(263 <= difference.first_offset <= difference.last_offset <= 265, difference)
            elif difference.path.endswith("/1:Setup"):
                self.assertEqual((difference.first_offset, difference.last_offset), (505337, 505337))
            else:
                self.assertTrue(difference.path.endswith("/2:CnsSetup"), difference)
                self.assertTrue(123546 <= difference.first_offset <= difference.last_offset <= 124145, difference)

    def test_make_pair_copies_from_the_selected_channel_in_either_direction(self):
        grid = self.shows["grid"]
        before = grid.to_bytes()
        first, diff = grid.edit_stereo_pair(9, 10)
        pair, _ = first.edit_stereo_pair(12, 11)
        self.assertEqual(grid.to_bytes(), before)
        self.assertEqual({d.status for d in diff}, {"confirmed"})
        self.assertTrue(any(d.path == "InputChannel[9]/Fader[0]" and d.field == "Level"
                            and d.before == -500 and d.after == 390 for d in diff))
        self.assertEqual([pair.input_value(ch, P.FADER) for ch in range(9, 13)], [390, 390, -500, -500])
        self.assertEqual([pair.input_value(ch, P.ON) for ch in range(9, 13)], [True, True, False, False])
        self.assertEqual(pair.to_bytes(), self.shows["lib-pair"].to_bytes())
        self.assert_matches_editor(pair, self.shows["pair"])

    def test_break_pair_preserves_copied_values_and_restores_mono(self):
        first, diff = self.shows["lib-pair"].edit_stereo_pair(9, 10, paired=False)
        split, _ = first.edit_stereo_pair(12, 11, paired=False)
        self.assertEqual({d.field for d in diff}, {"Relation", "GainGang", "DelayGang", "PanType"})
        self.assertEqual([split.input_value(ch, P.STEREO_PAIR).raw_relation for ch in range(9, 13)], [0] * 4)
        self.assertEqual([split.input_value(ch, P.PAN) for ch in range(9, 13)], [0] * 4)
        self.assertEqual(split.to_bytes(), self.shows["lib-split"].to_bytes())
        self.assert_matches_editor(split, self.shows["split"])

    def test_rejects_unconfirmed_eq_rounding_and_unknown_channel_differences(self):
        with self.assertRaisesRegex(FormatError, "0.1 dB grid"):
            self.shows["mono"].edit_stereo_pair(9, 10)
        changed, _ = edit_fields(self.shows["grid"], [
            FieldEdit("Mixing", "InputChannel[8]/HPF[2]", "Frequency", 940),
        ])
        with self.assertRaisesRegex(FormatError, "outside the tested Make Pair scope"):
            changed.edit_stereo_pair(9, 10)
        with self.assertRaisesRegex(ValueError, "confirmed for CH 10/11"):
            self.shows["grid"].edit_stereo_pair(12, 13)
        dante, _ = edit_fields(self.shows["grid"], [
            FieldEdit("Mixing", "InputChannel[9]/InPatch[0]/Bank[0]", "Source", 0x01A00000),
        ])
        with self.assertRaisesRegex(FormatError, "local OMNI input patches"):
            dante.edit_stereo_pair(9, 10)
        noncenter, _ = edit_fields(self.shows["lib-pair"], [
            FieldEdit("Mixing", f"InputChannel[{i}]/ToStereo[0]", "Pan", 7) for i in (8, 9)
        ])
        with self.assertRaisesRegex(FormatError, "centered balance or R5"):
            noncenter.edit_stereo_pair(9, 10, paired=False)

    def test_both_offline_roundtrips_preserve_all_values_except_save_metadata(self):
        for suffix in ("pair", "split"):
            for difference in compare_shows(self.shows[f"lib-{suffix}"], self.shows[f"{suffix}-rt"]):
                if difference.part == "save_metadata":
                    continue
                self.assertEqual((difference.path, difference.part), ("/1:Project", "mms_values"))
                self.assertTrue(263 <= difference.first_offset <= difference.last_offset <= 265, difference)


@unittest.skipUnless(all((FIXTURES / f"sp2-{name}.dmxf").is_file() for name in
                         ("r5", "break", "cross", "lib-break", "lib-cross", "break-rt", "cross-rt")),
                     "Local noncenter and cross-boundary stereo fixtures are absent")
class AdditionalStereoTests(unittest.TestCase):
    def test_r5_break_and_even_odd_pair_match_editor_and_roundtrip(self):
        def show(name):
            return ShowFile.open(FIXTURES / f"sp2-{name}.dmxf")

        start = show("r5")
        split, changes = start.edit_stereo_pair(9, 10, paired=False)
        self.assertEqual(split.to_bytes(), show("lib-break").to_bytes())
        self.assertEqual([split.input_value(ch, P.PAN) for ch in (9, 10)], [0, 0])
        self.assertEqual(sum(d.field == "Pan" and d.before == 5 and d.after == 0 for d in changes), 2)
        cleared, _ = split.edit_stereo_pair(11, 12, paired=False)
        paired, _ = cleared.edit_stereo_pair(10, 11)
        self.assertEqual(paired.to_bytes(), show("lib-cross").to_bytes())
        self.assertEqual(paired.input_value(10, P.STEREO_PAIR).partner, 11)
        self.assertEqual(paired.input_value(11, P.STEREO_PAIR).partner, 10)
        for candidate, reference in ((split, show("break")), (paired, show("cross"))):
            for difference in compare_shows(candidate, reference):
                if difference.part == "save_metadata":
                    continue
                if difference.path == "/1:Project":
                    self.assertTrue(263 <= difference.first_offset <= difference.last_offset <= 265)
                else:
                    self.assertTrue(difference.path.endswith("/2:CnsSetup"), difference)
        for name in ("break", "cross"):
            for difference in compare_shows(show("lib-" + name), show(name + "-rt")):
                if difference.part == "save_metadata":
                    continue
                self.assertEqual((difference.path, difference.part), ("/1:Project", "mms_values"))
                self.assertTrue(263 <= difference.first_offset <= difference.last_offset <= 265)

    def test_rejects_repairing_an_already_paired_channel(self):
        with self.assertRaises(FormatError):
            ShowFile.open(FIXTURES / "sp2-break.dmxf").edit_stereo_pair(10, 11)


@unittest.skipUnless(all((FIXTURES / f"sp2-{name}.dmxf").is_file() for name in
                         ("mcp-break", "break-fresh", "lib-break", "mcp-cross", "cross-fresh", "lib-cross")),
                     "Local MCP stereo Editor roundtrips are absent")
class StereoClientRoundtripTests(unittest.TestCase):
    def test_editor_resave_preserves_mcp_candidate(self):
        for case in ("break", "cross"):
            with self.subTest(case=case):
                candidate = ShowFile.open(FIXTURES / f"sp2-mcp-{case}.dmxf")
                self.assertEqual(candidate.to_bytes(), (FIXTURES / f"sp2-lib-{case}.dmxf").read_bytes())
                saved = ShowFile.open(FIXTURES / f"sp2-{case}-fresh.dmxf")
                differences = compare_shows(candidate, saved)
                self.assertTrue(any(d.part == "save_metadata" for d in differences))
                for d in differences:
                    if d.part != "save_metadata":
                        self.assertEqual((d.path, d.part), ("/1:Project", "mms_values"), d)
                        self.assertEqual(d.before_size, d.after_size)
                        # ProjectInfo/Info/TimeStamp spans seven bytes.
                        self.assertTrue(259 <= d.first_offset <= d.last_offset <= 265, d)
