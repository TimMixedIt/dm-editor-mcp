"""User presets of the input channel library against the local DM Editor 2.0.0 files."""

from pathlib import Path
import unittest

from dm_editor_mcp import FormatError, ShowFile, presets
from dm_editor_mcp.mbdf import Budget, FILE_TAG

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "local"


def show(name):
    return ShowFile.open(FIXTURES / f"{name}.dmxf")


def block(source, channel):
    inner, sections = presets._current(source)
    start, size = sections["Mixing"].locate_block((("InputChannel", channel - 1),))
    return inner.data[start:start + size]


def head_amps(source):
    inner, sections = presets._current(source)
    start, size = sections["Processing"].locate_block((("Omni", 0),))
    return inner.data[start:start + size]


def preset_payload(source, number):
    """The preset entry without its save id and title."""
    file = next(p["file"] for p in presets.listing(source) if p["number"] == number)
    _, _, inner, sections = presets._entry(source, file)
    data = bytearray(inner.data)
    data[0x38:0x48] = bytes(16)
    info = sections["PresetInfo"]
    data[info.text_slice((("Info", 0),), "Title", 64)] = bytes(64)
    return bytes(data)


@unittest.skipUnless((FIXTURES / "m469-preset-recall-rt.dmxf").is_file(), "Local m452/m460-m469 preset series is absent")
class PresetTests(unittest.TestCase):
    def test_listing(self):
        self.assertEqual(presets.listing(show("m452-tostereo-pre")), [])
        got = [(p["number"], p["title"], p["focus"], p["source_channel"]) for p in presets.listing(show("m460-preset-probe"))]
        self.assertEqual(got, [(1, "Initial Data", ["all"], 1), (2, "Initial Data", ["eq"], 2)])

    def test_library_store_equals_editor_store(self):
        editor = show("m460-preset-probe")
        built, info = presets.store(show("m452-tostereo-pre"), 1, "Initial Data")
        built, _ = presets.store(built, 2, "Initial Data", focus=["eq"])
        self.assertEqual(info["stored"], 1)
        for number in (1, 2):
            self.assertEqual(preset_payload(built, number), preset_payload(editor, number))
        groups = [r.group for r in built._outer.records if r.tag == FILE_TAG]
        self.assertEqual(groups, [r.group for r in editor._outer.records if r.tag == FILE_TAG])

    def test_library_store_of_another_channel_equals_editor_store(self):
        # The focus stored with a preset can be changed later in the Editor's library window; m462 was saved with DYN2.
        built, _ = presets.store(show("m461-preset-src"), 5, "Snare Test", number=3, category="Kick", focus=["dyn2"])
        self.assertEqual(preset_payload(built, 3), preset_payload(show("m462-preset-recalled"), 3))

    def test_library_recall_equals_editor_recall(self):
        for base, reference, plan in (("m466-preset-lib2", "m467-preset-ref", ((3, 8), (4, 9), (8, 10), (2, 11))),
                                      ("m464-preset-lib", "m465-preset-rt", ((10, 4), (11, 5), (12, 6), (9, 7)))):
            result, editor = show(base), show(reference)
            for channel, number in plan:
                result, _ = presets.recall(result, number, channel)
            for channel, _ in plan:
                with self.subTest(base=base, channel=channel):
                    self.assertEqual(block(result, channel), block(editor, channel))
            self.assertEqual(head_amps(result), head_amps(editor))

    def test_editor_keeps_library_presets(self):
        for written, saved in (("m464-preset-lib", "m465-preset-rt"), ("m468-preset-recall-lib", "m469-preset-recall-rt")):
            a, b = show(written), show(saved)
            self.assertEqual(presets.listing(a), presets.listing(b))
            for preset in presets.listing(a):
                self.assertEqual(preset_payload(a, preset["number"]), preset_payload(b, preset["number"]))
        a, b = show("m468-preset-recall-lib"), show("m469-preset-recall-rt")
        for channel in range(1, 13):
            self.assertEqual(block(a, channel), block(b, channel))
        self.assertEqual(head_amps(a), head_amps(b))

    def test_rename_and_delete(self):
        source = show("m460-preset-probe")
        renamed, info = presets.rename(source, 2, "Neu")
        self.assertEqual((info["before"], presets.listing(renamed)[1]["title"]), ("Initial Data", "Neu"))
        deleted, _ = presets.delete(renamed, 1)
        self.assertEqual([(p["number"], p["title"]) for p in presets.listing(deleted)], [(2, "Neu")])
        again, info = presets.store(deleted, 1, "Wieder")
        self.assertEqual(info["stored"], 1)
        self.assertEqual(len(presets.listing(again)), 2)

    def test_refusals(self):
        source = show("m460-preset-probe")
        for call in (lambda: presets.store(source, 1, ""), lambda: presets.store(source, 1, "x" * 17),
                     lambda: presets.store(source, 1, "X", number=1), lambda: presets.store(source, 0, "X"),
                     lambda: presets.store(source, 1, "X", focus=["pan"]), lambda: presets.recall(source, 5, 1),
                     lambda: presets.recall(source, 1, 121), lambda: presets.delete(source, 9)):
            with self.assertRaises((ValueError, FormatError)):
                call()


if __name__ == "__main__":
    unittest.main()
