"""Experimental stereo send fixtures, pending Editor roundtrip acceptance."""
import unittest
from pathlib import Path

from dm_editor_mcp import ShowFile
from dm_editor_mcp.channel_sends import edits, settings
from dm_editor_mcp.fields import FieldEdit, edit_fields

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "local"


def _stereo(collection, left, extra=()):
    return [FieldEdit("Mixing", f"{collection}[{left + side}]/Signal[0]", "Relation", relation)
            for side, relation in enumerate((128, 1))] + list(extra)


@unittest.skipUnless((FIXTURES / "01-base.dmxf").is_file(), "Local 01-base file is absent")
class OtherPairTests(unittest.TestCase):
    """Stereo pairs other than MX1/2 (m421, m424/m425)."""

    def test_other_mix_and_matrix_pairs_write_both_buses(self):
        show, _ = edit_fields(ShowFile.open(FIXTURES / "01-base.dmxf"), _stereo("Mix", 10) + _stereo("Matrix", 2))
        for target, number, name, buses in (("MX", 12, "ToMix", (10, 11)), ("MT", 3, "ToMatrix", (2, 3))):
            with self.subTest(target=target):
                out = edits([dict(channel=5, target=target, number=number, pan=-20, pre_point=30)], show=show)
                self.assertEqual({(e.path, e.field, e.value) for e in out},
                                 {(f"InputChannel[4]/{name}[{bus}]", field, value)
                                  for bus in buses for field, value in (("Pan", -20), ("PrePoint", 30))})
                changed, report = edit_fields(show, out, context="stereo-pair-send")
                self.assertEqual({difference.status for difference in report}, {"confirmed"})
                rows = settings(changed, 5, target)["sends"]
                self.assertEqual([(row["number"], row["pan"]) for row in rows], [(bus + 1, -20) for bus in buses])

    def test_fixed_pair_is_refused(self):
        show, _ = edit_fields(ShowFile.open(FIXTURES / "01-base.dmxf"),
                              _stereo("Mix", 10, [FieldEdit("Mixing", "Mix[10]", "BusType", "FIXED")]))
        with self.assertRaises(ValueError):
            edits([dict(channel=5, target="MX", number=11, pan=0)], show=show)


@unittest.skipUnless(all((FIXTURES / name).is_file() for name in
                         ("01-base.dmxf", "m58-send-ref.dmxf", "m59-send-lib.dmxf")),
                     "Local send test fixtures absent")
class AdvancedSendTests(unittest.TestCase):
    def test_batch_reconstructs_editor_probe(self):
        base = ShowFile.open(FIXTURES / "01-base.dmxf")
        configuration = []
        for i, relation in enumerate((128, 1)):
            configuration.extend([
                FieldEdit("Mixing", f"Mix[{i}]/Signal[0]", "Relation", relation),
                FieldEdit("Mixing", f"Mix[{i}]", "DelayGang", 1),
                FieldEdit("Mixing", f"Mix[{i}]/ToStereo[0]", "PanType", "BALANCE"),
            ])
        configured, _ = edit_fields(base, configuration)
        items = [
            dict(channel=43, target="MX", number=1, pre_point=30, post_point=110,
                 follow_on=False, follow_fader=True, follow_dca=True),
            dict(channel=44, target="MX", number=1, pre_point=60),
            dict(channel=45, target="MX", number=1, pre_point=200),
            dict(channel=46, target="MX", number=1, pre_point=210),
            dict(channel=49, target="MX", number=1, pan=-63),
            dict(channel=50, target="MX", number=1, pan=63),
            dict(channel=51, target="MX", number=1, pan=-10),
        ]
        candidate, scoped = edit_fields(configured, edits(items, show=configured), context="stereo-pair-send")
        self.assertTrue(scoped)
        self.assertEqual({difference.status for difference in scoped}, {"confirmed"})
        _, generic = edit_fields(configured, [FieldEdit("Mixing", "InputChannel[42]/ToMix[0]", "PrePoint", 30)])
        self.assertEqual(generic[0].status, "experimental")
        self.assertEqual(candidate.to_bytes(), (FIXTURES / "m59-send-lib.dmxf").read_bytes())
        reference = ShowFile.open(FIXTURES / "m58-send-ref.dmxf")
        from dm_editor_mcp.fields import _copies
        reference_candidate, _ = edit_fields(candidate, [
            FieldEdit("Mixing", "InputChannel[50]/ToMix[0]", "Pan", 0),
            FieldEdit("Mixing", "InputChannel[50]/ToMix[1]", "Pan", 0),
        ])
        for left, right in zip(_copies(reference_candidate, "Mixing"), _copies(reference, "Mixing"), strict=True):
            self.assertEqual(left.container.data[left.section.data_start:left.section.data_start + left.section.root.size],
                             right.container.data[right.section.data_start:right.section.data_start + right.section.root.size])
        row = settings(candidate, 49, "MX")["sends"]
        self.assertEqual([(v["number"], v["pan"]) for v in row], [(1, -63), (2, -63)])
        with self.assertRaises(ValueError):
            edits([dict(channel=1, target="MX", number=1, pan=5)], show=base)
        with self.assertRaises(ValueError):
            edits([dict(channel=1, target="MT", number=1, pan=5)], show=configured)
        with self.assertRaises(ValueError):
            edits([dict(channel=1, target="MX", number=1, pan=True)], show=configured)
        with self.assertRaises(ValueError):  # MX3/4 is not a stereo pair here
            edits([dict(channel=1, target="MX", number=3, pan=0)], show=configured)
        linked, _ = edit_fields(configured, [FieldEdit("Mixing", "Mix[0]/Signal[0]", "PanLink", 1)])
        with self.assertRaises(ValueError):
            edits([dict(channel=1, target="MX", number=1, pan=0)], show=linked)
        with self.assertRaises(ValueError):
            edits([dict(channel=1, target="MX", number=1, pre_point=True)], show=configured)

    @unittest.skipUnless((FIXTURES / "m60-send-rt.dmxf").is_file(), "Local Editor roundtrip absent")
    def test_editor_roundtrip(self):
        from dm_editor_mcp.compare import compare_shows
        from dm_editor_mcp.fields import _copies

        candidate = ShowFile.open(FIXTURES / "m59-send-lib.dmxf")
        saved = ShowFile.open(FIXTURES / "m60-send-rt.dmxf")
        for difference in compare_shows(candidate, saved):
            if difference.part == "save_metadata":
                continue
            if difference.path == "/1:Project":
                self.assertEqual(difference.part, "mms_values")
                self.assertTrue(259 <= difference.first_offset <= difference.last_offset <= 265)
                continue
            self.assertTrue(difference.path.endswith("/2:CnsSetup"), difference)
            self.assertEqual(difference.part, "mms_values")
        before = _copies(candidate, "ConsoleSetup")
        after = _copies(saved, "ConsoleSetup")
        self.assertEqual(len(before), 2)
        for left, right in zip(before, after, strict=True):
            original = left.container.data[left.section.data_start:]
            saved_data = right.container.data[right.section.data_start:]
            changes = [(i, byte, saved_data[i]) for i, byte in enumerate(original) if byte != saved_data[i]]
            self.assertEqual(changes, [(123546, 0, 50), (124134, 0, 50), (124141, 0, 4), (124161, 48, 50)])
