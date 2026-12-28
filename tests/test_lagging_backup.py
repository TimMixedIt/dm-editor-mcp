"""The Editor can save a file whose .old backup is one change behind Current (seen on 25 December 2026 after a delay change).
Writing exactly that value must still work: Current decides, both backups get the new value."""

from pathlib import Path
import unittest

from dm_editor_mcp import InputEdit, InputParameter as P, ShowFile, channel_sends, fields as f

BASE = Path(__file__).resolve().parents[1] / "fixtures" / "local" / "01-base.dmxf"


def with_old(show, edits):
    """`show` with `edits` applied to Current only, so that every .old backup lags behind."""
    changed, _ = f.edit_fields(show, edits)
    entries = {}
    for section in sorted({e.section for e in edits}):
        newer = {c.record.name: c.container.data for c in f._copies(changed, section)}
        for copy in f._copies(show, section):
            if not copy.record.name.endswith(".old"):
                entries[copy.record] = newer[copy.record.name]
    return ShowFile.from_bytes(show._outer.replace_entries(entries))


def both(show, section, path, field):
    steps = f._single(f.parse_path(path))
    return [c.section.locate_field(steps, field)[0].read(c.container.data) for c in f._copies(show, section)]


@unittest.skipUnless(BASE.is_file(), "Local base file is absent")
class LaggingBackupTests(unittest.TestCase):
    def setUp(self):
        self.base = ShowFile.open(BASE)

    def test_field_write(self):
        show = with_old(self.base, [f.FieldEdit("Mixing", "InputChannel[1]/Delay", "Time", 136670)])
        self.assertEqual(sorted(both(show, "Mixing", "InputChannel[1]/Delay", "Time")), [0, 136670])
        result, differences = f.edit_fields(show, [f.FieldEdit("Mixing", "InputChannel[1]/Delay", "Time", 5000)])
        self.assertEqual([(d.before, d.after) for d in differences], [(136670, 5000)])
        self.assertEqual(both(result, "Mixing", "InputChannel[1]/Delay", "Time"), [5000, 5000])

    def test_value_equal_to_the_lagging_copy(self):
        show = with_old(self.base, [f.FieldEdit("Mixing", "InputChannel[1]/Delay", "Time", 136670)])
        result, differences = f.edit_fields(show, [f.FieldEdit("Mixing", "InputChannel[1]/Delay", "Time", 0)])
        self.assertEqual([(d.before, d.after) for d in differences], [(136670, 0)])
        self.assertEqual(both(result, "Mixing", "InputChannel[1]/Delay", "Time"), [0, 0])

    def test_input_edit(self):
        show = with_old(self.base, [f.FieldEdit("Mixing", "InputChannel[0]/Label", "Name", "Newer")])
        result = show.edit_inputs([InputEdit(1, P.NAME, "Kick")])
        self.assertEqual(both(result, "Mixing", "InputChannel[0]/Label", "Name"), ["Kick", "Kick"])

    def test_stereo_pair(self):
        show = with_old(self.base, [f.FieldEdit("Mixing", "InputChannel[8]/Fader", "Level", -500)])
        result, _ = show.edit_stereo_pair(9, 10)
        # the partner gets the source value from Current in both backups
        self.assertEqual(both(result, "Mixing", "InputChannel[9]/Fader", "Level"), [-500, -500])

    def test_advanced_send_conditions_come_from_current(self):
        pair = [f.FieldEdit("Mixing", f"Mix[{bus}]/Signal", "Relation", value) for bus, value in ((0, 128), (1, 1))]
        pair += [f.FieldEdit("Mixing", f"Mix[{bus}]", "BusType", "VARI") for bus in (0, 1)]
        paired, _ = f.edit_fields(self.base, pair)
        show = with_old(paired, [f.FieldEdit("Mixing", "Mix[0]/Signal", "PanLink", 1)])
        items = [{"channel": 1, "target": "MX", "number": 1, "pan": -10}]
        with self.assertRaises(ValueError):
            channel_sends.edits(items, show=show)
        show = with_old(f.edit_fields(paired, [f.FieldEdit("Mixing", "Mix[0]/Signal", "PanLink", 1)])[0],
                        [f.FieldEdit("Mixing", "Mix[0]/Signal", "PanLink", 0)])
        self.assertTrue(channel_sends.edits(items, show=show))


if __name__ == "__main__":
    unittest.main()
