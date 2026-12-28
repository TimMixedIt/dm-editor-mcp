"""Multi-parameter input edits: pure validation plus the local DM Editor 2.0.0 "p1" series."""

from pathlib import Path
import unittest

from dm_editor_mcp import FADER_OFF, FormatError, InputEdit as E, InputParameter as P, InputSource, PortKind, ShowFile, StereoPair
from dm_editor_mcp.channel import decode_input, encode_input
from dm_editor_mcp.compare import compare_shows
from dm_editor_mcp.fields import FieldEdit, _copies, edit_fields


FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "local"
EDITS = (
    E(1, P.NAME, "P1NAME01"), E(2, P.COLOR, "Green"), E(3, P.ICON, "Kick"), E(4, P.FADER, 390),
    E(5, P.ON, False), E(6, P.PAN, 10), E(7, P.PATCH, InputSource.omni(13)), E(8, P.PAN, -10),
)
EXPECTED = {(e.channel, e.parameter): e.value for e in EDITS}
SAVE_ONLY = {"save_metadata"}


class EncodeTests(unittest.TestCase):
    def test_rejects_values_outside_the_confirmed_ranges(self):
        bad = ((P.NAME, ""), (P.NAME, "ÄÖ"), (P.NAME, "123456789"), (P.COLOR, "NotAColor"), (P.ICON, "NotAnIcon"),
               (P.FADER, 1001), (P.FADER, -13801), (P.FADER, True), (P.ON, 1), (P.PAN, 11), (P.PAN, -11),
               (P.PATCH, InputSource.omni(33)), (P.PATCH, InputSource.omni(0)), (P.PATCH, 7),
               (P.PATCH, InputSource.dante(0)), (P.PATCH, InputSource.dante(145)),
               (P.PATCH, InputSource(PortKind.AES, 5)), (P.PATCH, InputSource(PortKind.USB, 19)),
               (P.PATCH, InputSource(PortKind.PY, 65)), (P.PATCH, InputSource(PortKind.UNPATCHED, 1)),
               (P.PATCH, InputSource(PortKind.UNKNOWN, raw=1)))
        for parameter, value in bad:
            with self.subTest(parameter=parameter, value=value), self.assertRaises(ValueError):
                encode_input(parameter, value)

    def test_accepts_the_boundaries_and_fader_off(self):
        self.assertEqual(encode_input(P.FADER, -32768), -32768)
        self.assertEqual((encode_input(P.PAN, -10), encode_input(P.PAN, 10)), (-10, 10))
        self.assertEqual(encode_input(P.PATCH, InputSource.omni(1)), 0x01401000)
        self.assertEqual(encode_input(P.PATCH, InputSource.omni(32)), 0x0140101F)
        self.assertEqual(encode_input(P.PATCH, InputSource.dante(1)), 0x01A00000)
        self.assertEqual(encode_input(P.PATCH, InputSource.dante(144)), 0x01A0008F)
        for kind, port, code in ((PortKind.AES, 4, 0x01601003), (PortKind.USB, 18, 0x01C00011),
                                 (PortKind.PY, 64, 0x02C0003F), (PortKind.UNPATCHED, None, 0)):
            self.assertEqual(encode_input(P.PATCH, InputSource(kind, port)), code)
            self.assertEqual(decode_input(P.PATCH, code), InputSource(kind, port))


@unittest.skipUnless((FIXTURES / "p1-library.dmxf").is_file(), "Local p1 test series is absent")
class P1FixtureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = ShowFile.open(FIXTURES / "01-base.dmxf")
        cls.library = ShowFile.open(FIXTURES / "p1-library.dmxf")
        cls.roundtrip = ShowFile.open(FIXTURES / "p1-roundtrip.dmxf")
        cls.pair = ShowFile.open(FIXTURES / "p1-editor-pair.dmxf")

    def test_library_batch_reproduces_the_stored_file_byte_for_byte(self):
        self.assertEqual(self.base.edit_inputs(EDITS).to_bytes(), self.library.to_bytes())

    def test_preview_matches_the_result_and_writes_nothing(self):
        before = self.base.to_bytes()
        preview = self.base.preview_input_edits(EDITS)
        self.assertEqual({(d.channel, d.parameter): d.after for d in preview}, EXPECTED)
        self.assertEqual(self.base.to_bytes(), before)

    def test_batch_with_one_invalid_entry_changes_nothing(self):
        with self.assertRaises(ValueError):
            self.base.edit_inputs((E(1, P.NAME, "OK"), E(2, P.FADER, 5000)))
        with self.assertRaises(ValueError):
            self.base.edit_inputs((E(1, P.NAME, "A"), E(1, P.NAME, "B")))

    def test_editor_saved_files_hold_the_same_values_as_the_library_copy(self):
        for show in (self.library, self.roundtrip, self.pair):
            for (channel, parameter), value in EXPECTED.items():
                with self.subTest(channel=channel, parameter=parameter):
                    self.assertEqual(show.input_value(channel, parameter), value)

    def test_editor_roundtrip_of_the_library_copy_changes_only_save_metadata(self):
        for difference in compare_shows(self.library, self.roundtrip):
            if difference.part in SAVE_ONLY:
                continue
            # Project timestamp: only the minute/second bytes (payload offsets 263-265) move.
            self.assertEqual(difference.path, "/1:Project", difference)
            self.assertEqual(difference.part, "mms_values")
            self.assertTrue(263 <= difference.first_offset <= difference.last_offset <= 265, difference)

    def test_untouched_inputs_keep_their_values(self):
        for channel in range(9, 121):
            for parameter in (P.NAME, P.COLOR, P.ICON, P.FADER, P.ON, P.PAN, P.PATCH):
                self.assertEqual(self.library.input_value(channel, parameter),
                                 self.base.input_value(channel, parameter), (channel, parameter))

    def test_reads_editor_stereo_pair_as_reciprocal_one_based_channels(self):
        mono = StereoPair(None, 0)
        expected = [mono] * 120
        expected[8:10] = [StereoPair(10, 0x80), StereoPair(9, 0x01)]
        scene_roundtrip = ShowFile.open(FIXTURES / "s1-editor-roundtrip.dmxf")
        for show in (self.pair, scene_roundtrip):
            self.assertEqual([show.input_value(channel, P.STEREO_PAIR) for channel in range(1, 121)], expected)
        self.assertEqual(self.roundtrip.input_value(9, P.STEREO_PAIR), mono)
        capability = next(c for c in self.pair.capabilities() if c.parameter is P.STEREO_PAIR)
        self.assertEqual((capability.status, capability.read, capability.write), ("confirmed", True, False))
        with self.assertRaisesRegex(FormatError, "Editing stereo_pair is unsupported"):
            self.pair.preview_input_edits((E(9, P.STEREO_PAIR, 10),))

    def test_unknown_or_one_sided_stereo_links_do_not_report_a_partner(self):
        show, _ = edit_fields(self.pair, (FieldEdit("Mixing", "InputChannel[9]/Signal[0]", "Relation", 64),))
        self.assertEqual(show.input_value(9, P.STEREO_PAIR), StereoPair(None, 0x80))
        self.assertEqual(show.input_value(10, P.STEREO_PAIR), StereoPair(None, 64))

    @unittest.skipUnless(all((FIXTURES / f"{name}.dmxf").is_file() for name in ("p1-pair-probe", "p1-pair-rt")),
                         "Local stereo roundtrip is absent")
    def test_editor_roundtrip_of_stereo_probe_preserves_all_values(self):
        changes = []
        for index, relation in ((8, 0x80), (9, 0x01)):
            path = f"InputChannel[{index}]"
            changes.extend((
                FieldEdit("Mixing", f"{path}/Signal[0]", "Relation", relation),
                FieldEdit("Mixing", f"{path}/ToStereo[0]", "PanType", "BALANCE"),
                FieldEdit("Mixing", path, "GainGang", 1),
                FieldEdit("Mixing", path, "DelayGang", 1),
            ))
        rebuilt, _ = edit_fields(self.roundtrip, changes)
        probe, roundtrip = (ShowFile.open(FIXTURES / f"{name}.dmxf") for name in ("p1-pair-probe", "p1-pair-rt"))
        self.assertEqual(rebuilt.to_bytes(), probe.to_bytes())
        self.assertFalse(any(d.path.endswith(":Mixing") for d in compare_shows(probe, self.pair)))
        for difference in compare_shows(probe, roundtrip):
            if difference.part not in SAVE_ONLY:
                self.assertEqual((difference.path, difference.part), ("/1:Project", "mms_values"))
                self.assertTrue(263 <= difference.first_offset <= difference.last_offset <= 265, difference)

    def test_stored_user_scene_is_read_and_current_values_survive(self):
        stored = ShowFile.open(FIXTURES / "p1-scene-stored.dmxf")
        self.assertEqual(stored.validation.containers, self.roundtrip.validation.containers + 1)
        for (channel, parameter), value in EXPECTED.items():
            if (channel, parameter) != (5, P.ON):  # the scene series restored CH 5 to ON
                self.assertEqual(stored.input_value(channel, parameter), value, (channel, parameter))

    def test_writer_leaves_stored_scene_and_scene_list_untouched(self):
        from dm_editor_mcp.mbdf import Budget, Container
        stored = ShowFile.open(FIXTURES / "p1-scene-stored.dmxf")
        edited = stored.edit_inputs((E(9, P.NAME, "SCN09"), E(10, P.FADER, -500)))
        before, after = (Container.parse(show.to_bytes(), Budget()) for show in (stored, edited))
        changed = [a.name for a, b in zip(before.records, after.records) if before.raw(a) != after.raw(b)]
        self.assertEqual(changed, ["CurrentBackupFile.bup", "CurrentBackupFile.bup.old"])
        self.assertEqual(len(before.records), 11)  # incl. the Scn/UserA scene record

    @unittest.skipUnless((FIXTURES / "s1-editor-roundtrip.dmxf").is_file(), "Local s1 scene series is absent")
    def test_editor_roundtrip_with_stored_scene_changes_only_save_metadata(self):
        library = ShowFile.open(FIXTURES / "s1-library-scene.dmxf")
        roundtrip = ShowFile.open(FIXTURES / "s1-editor-roundtrip.dmxf")
        self.assertEqual(roundtrip.validation.containers, 10)
        for difference in compare_shows(library, roundtrip):
            if difference.part not in SAVE_ONLY:
                self.assertEqual((difference.path, difference.part), ("/1:Project", "mms_values"))
                self.assertTrue(263 <= difference.first_offset <= difference.last_offset <= 265, difference)
        self.assertEqual((roundtrip.input_value(9, P.NAME), roundtrip.input_value(10, P.FADER)), ("SCN09", -500))

    @unittest.skipUnless((FIXTURES / "m1-editor-roundtrip.dmxf").is_file(), "Local m1 MCP series is absent")
    def test_mcp_written_file_survives_the_editor_roundtrip(self):
        mcp, roundtrip = (ShowFile.open(FIXTURES / f"{name}.dmxf") for name in ("m1-mcp-batch", "m1-editor-roundtrip"))
        for channel in range(1, 121):
            for parameter in (P.NAME, P.COLOR, P.ICON, P.FADER, P.ON, P.PAN, P.PATCH):
                self.assertEqual(roundtrip.input_value(channel, parameter), mcp.input_value(channel, parameter))
        for difference in compare_shows(mcp, roundtrip):
            if difference.part in SAVE_ONLY:
                continue
            if difference.path.endswith("2:CnsSetup"):  # selected-channel UI state, 4 bytes (0 -> 3) per Setup backup
                self.assertEqual(difference.differing_bytes, 4, difference)
                continue
            self.assertEqual((difference.path, difference.part), ("/1:Project", "mms_values"))


@unittest.skipUnless(all((FIXTURES / f"{name}.dmxf").is_file() for name in
                         ("s1-editor-roundtrip", "p1-scene-stored", "p1-recall0", "p1-flag1", "p1-recall1")),
                     "Local scene recall series is absent")
class SceneRecallTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.stored, cls.modified, cls.recall0, cls.flag1, cls.recall1 = (
            ShowFile.open(FIXTURES / f"{name}.dmxf") for name in
            ("p1-scene-stored", "s1-editor-roundtrip", "p1-recall0", "p1-flag1", "p1-recall1")
        )

    def assert_flags(self, show, expected):
        flags = []
        for copy in _copies(show, "Setup"):
            field = copy.section.locate((("Scene", 0), ("Current", 0)), "EditFlag", (2, 0))
            flags.append(field.read(copy.container.data))
        self.assertEqual(flags, [expected, expected])

    def non_save_differences(self, before, after):
        differences = {}
        for difference in compare_shows(before, after):
            if difference.part in SAVE_ONLY:
                continue
            if difference.path == "/1:Project":
                self.assertEqual(difference.part, "mms_values")
                self.assertTrue(263 <= difference.first_offset <= difference.last_offset <= 265, difference)
                continue
            differences[difference.path] = difference
        return differences

    def test_flag_zero_does_not_prevent_recall_and_both_current_copies_match_store(self):
        self.assert_flags(self.modified, 0)
        self.assert_flags(self.recall0, 0)
        self.assertEqual(self.modified.input_value(9, P.NAME), "SCN09")
        self.assertEqual(self.modified.input_value(10, P.FADER), -500)
        self.assertEqual(self.recall0.input_value(9, P.NAME), "ch 9")
        self.assertEqual(self.recall0.input_value(10, P.FADER), FADER_OFF)
        differences = self.non_save_differences(self.stored, self.recall0)
        self.assertEqual({
            path: (difference.part, difference.differing_bytes) for path, difference in differences.items()
        }, {
            "/2:Current/CurrentBackupFile.bup/5:Scene": ("mms_values", 138),
            "/3:Current/CurrentBackupFile.bup.old/5:Scene": ("mms_values", 138),
        })

    def test_editor_save_keeps_flag_one_and_recall_restores_both_current_copies(self):
        self.assert_flags(self.flag1, 1)
        self.assert_flags(self.flag1.rename_input_channel(1, "FLAGONE"), 1)
        self.assert_flags(self.recall1, 0)
        self.assertIs(self.flag1.input_value(5, P.ON), False)
        self.assertIs(self.recall1.input_value(5, P.ON), True)
        self.assertFalse(self.non_save_differences(self.recall0, self.recall1))


if __name__ == "__main__":
    unittest.main()


DANTE_EDITS = (E(1, P.PATCH, InputSource.dante(100)), E(77, P.PATCH, InputSource.omni(4)),
               E(120, P.PATCH, InputSource.dante(144)))
# CH 2 and 3 were added for the Editor check of the library copy (m74 -> m75).
DANTE_LIBRARY = DANTE_EDITS + (E(2, P.PATCH, InputSource.dante(49)), E(3, P.PATCH, InputSource.dante(97)))


@unittest.skipUnless((FIXTURES / "m75-dante-rt.dmxf").is_file(), "Local Dante input patch series is absent")
class DantePatchFixtureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base, cls.editor, cls.library, cls.roundtrip = (ShowFile.open(FIXTURES / f"{name}.dmxf") for name in (
            "01-base", "m73-dante-patch", "m74-dante-lib", "m75-dante-rt"))

    def test_library_writes_the_same_mixing_data_as_the_editor(self):
        result = self.base.edit_inputs(DANTE_EDITS)
        # Besides the patches the Editor sets the scene EditFlag and remembers its Patch view; neither is Mixing data.
        self.assertFalse([d for d in compare_shows(result, self.editor) if d.path.endswith("Mixing")])

    def test_library_batch_reproduces_the_stored_file(self):
        self.assertEqual(self.base.edit_inputs(DANTE_LIBRARY).to_bytes(), self.library.to_bytes())

    def test_editor_roundtrip_keeps_every_input_patch(self):
        for channel in range(1, 121):
            self.assertEqual(self.roundtrip.input_value(channel, P.PATCH),
                             self.library.input_value(channel, P.PATCH), channel)
        self.assertFalse([d for d in compare_shows(self.library, self.roundtrip) if d.path.endswith("Mixing")])
