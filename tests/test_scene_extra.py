"""Duplicate, renumber, fade and Store after a recall against the DM Editor series m301 ... m316."""

from pathlib import Path
import unittest

from dm_editor_mcp import ShowFile, scenes
from dm_editor_mcp.mbdf import Budget, FILE_TAG

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "local"


def _open(name):
    return ShowFile.open(FIXTURES / f"{name}.dmxf")


def _content(show):
    """Entries without save ids, project stamp and .old backups (they lag by one Editor save); random scene file
    names are replaced by the scene number."""
    names = {s["file"]: s["number"].encode() for s in scenes.settings(show)["scenes"]}
    out = {}
    for record in show._outer.records:
        if record.tag == FILE_TAG and not record.name.endswith(".old"):
            data = show._outer.open_entry(record, Budget()).data
            data = data[:0x38] + data[0x48:]
            for name, number in names.items():
                data = data.replace(name.encode(), number.ljust(len(name), b"#"))
            out[record.group, names.get(record.name, record.name)] = data
    return out


@unittest.skipUnless((FIXTURES / "m316-scnx-delete-dup-protected.dmxf").is_file(), "Local m301-m316 series is absent")
class SceneExtraTests(unittest.TestCase):
    def assert_same(self, built, editor):
        a, b = _content(built), _content(_open(editor))
        self.assertEqual(sorted(a, key=repr), sorted(b, key=repr))
        self.assertEqual([k for k in a if a[k] != b[k]], [])

    def test_duplicate(self):
        base = _open("m190-scn-base")
        # the Editor duplicated 1.00 with the list cursor on it
        cursor = scenes.protect(base, "1.00", False)[0]
        got, info = scenes.duplicate(cursor, "1.00")
        self.assertEqual(info["number"], "4.00")
        self.assert_same(got, "m301-scnx-duplicate")

    def test_renumber(self):
        for before, old, new, after in (("m301-scnx-duplicate", "4.00", "1.50", "m302-scnx-renumber"),
                                        ("m302-scnx-renumber", "3.00", "5.25", "m303-scnx-renumber-current"),
                                        ("m303-scnx-renumber-current", "1.50", "8.5", "m304-scnx-renumber-850")):
            with self.subTest(after=after):
                self.assert_same(scenes.renumber(_open(before), old, new)[0], after)

    def test_fade(self):
        got = scenes.set_fade(_open("m304-scnx-renumber-850"), "8.50", True, 11.0,
                              {"input": [1, 3], "mix": [1], "dca": [2]})[0]
        self.assert_same(got, "m305-scnx-fade")
        self.assertEqual(scenes.fade_settings(got, "8.50")["channels"]["input"], [1, 3])
        self.assert_same(scenes.set_fade(_open("m313-scnx-store-after-recall"), "10.00", False)[0],
                         "m314-scnx-fade-off-current")

    def test_recall_store_and_update_keep_focus_and_fade(self):
        recalled = scenes.recall(_open("m310-scnx-lib"), "8.50")[0]
        self.assert_same(recalled, "m312-scnx-recall-fade")
        editor = _open("m313-scnx-store-after-recall")
        scene = next(s for s in scenes.settings(editor)["scenes"] if s["number"] == "10.00")
        at = scenes.datetime.strptime(scene["stored"], "%Y-%m-%d %H:%M:%S").replace(tzinfo=scenes.timezone.utc)
        got = scenes.store(_open("m312-scnx-recall-fade"), "SOUNDCHK", comment="base state", now=at)[0]
        self.assert_same(got, "m313-scnx-store-after-recall")

    def test_delete_and_duplicate_protected(self):
        show = scenes.delete(_open("m315-scnx-update-fade"), "5.25")[0]
        show = scenes.protect(show, "1.00")[0]
        got, info = scenes.duplicate(show, "1.00")
        self.assertEqual((info["number"], info["protect"]), ("2.00", True))
        self.assert_same(got, "m316-scnx-delete-dup-protected")

    def test_individual_fade_carries_over(self):
        items = [{"target": "input", "number": 1, "fader": True, "pan": True, "seconds": 60.0, "offset": 59.0},
                 {"target": "stereo", "number": 2, "fader": True, "seconds": 1.5}]
        show, info = scenes.set_fade(_open("m305-scnx-fade"), "8.50", individual_on=True, individual=items)
        self.assertEqual((info["status"], info["individual_on"]), ("confirmed", True))
        show = scenes.store(scenes.recall(show, "8.50")[0], "X")[0]
        show = scenes.update(show, "9.00")[0]
        stored = scenes.fade_settings(show, "9.00")
        self.assertEqual([(i["target"], i["number"], i["seconds"], i["offset"]) for i in stored["individual"]],
                         [("input", 1, 60.0, 59.0), ("stereo", 2, 1.5, 0.0)])
        for bad in ({"target": "mix", "number": 1, "pan": True}, {"target": "input", "number": 1},
                    {"target": "input", "number": 1, "offset": 60.1}, {"target": "dca", "number": 25, "fader": True}):
            with self.assertRaises(ValueError):
                scenes.set_fade(show, "9.00", individual=[bad])

    @unittest.skipUnless((FIXTURES / "m702-indfade-rt.dmxf").is_file(), "Local m701/m702 Individual Fade files are absent")
    def test_individual_fade_editor(self):
        # m702-rt: the Editor recalled 8.50 of the library file, stored it as 9.00 and saved
        editor = _open("m702-indfade-rt")
        scene = next(s for s in scenes.settings(editor)["scenes"] if s["number"] == "9.00")
        at = scenes.datetime.strptime(scene["stored"], "%Y-%m-%d %H:%M:%S").replace(tzinfo=scenes.timezone.utc)
        built = scenes.recall(_open("m702-indfade-lib"), "8.50")[0]
        built = scenes.store(built, "SOUNDCHK", comment="base state", now=at)[0]
        # DM Editor 2.0.2 writes its file version (V2.02, header byte 0x36) into every entry
        a, b = ({k: v[:0x36] + v[0x37:] for k, v in _content(show).items()} for show in (built, editor))
        self.assertEqual(sorted(a, key=repr), sorted(b, key=repr))
        self.assertEqual([k for k in a if a[k] != b[k]], [])

    def test_refusals(self):
        show = _open("m316-scnx-delete-dup-protected")
        for call in (lambda: scenes.renumber(show, "1.00", "3.00"), lambda: scenes.renumber(show, "8.50", "9.00"),
                     lambda: scenes.renumber(show, "8.50", "500.00"), lambda: scenes.renumber(show, "8.50", "0.50"),
                     lambda: scenes.duplicate(show, "8.50", "9.00"), lambda: scenes.set_fade(show, "1.00", True),
                     lambda: scenes.set_fade(show, "8.50", seconds=60.1), lambda: scenes.set_fade(show, "8.50")):
            with self.assertRaises(ValueError):
                call()

    @unittest.skipUnless((FIXTURES / "m321-scnx-rt.dmxf").is_file(), "Local m320/m321 roundtrip is absent")
    def test_editor_roundtrip(self):
        self.assert_same(scenes.recall(_open("m320-scnx-lib"), "3.00")[0], "m321-scnx-rt")
