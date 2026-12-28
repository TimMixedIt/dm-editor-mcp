"""Scene memory: read, recall and store against the local DM Editor 2.0.0 files."""

from datetime import datetime, timezone
from pathlib import Path
import unittest

from dm_editor_mcp import FormatError, ShowFile, fields, groups, scenes
from dm_editor_mcp.compare import compare_shows
from dm_editor_mcp.mbdf import Budget, FILE_TAG

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "local"


@unittest.skipUnless((FIXTURES / "p1-flag1.dmxf").is_file(), "Local p1 scene files are absent")
class SceneReadTests(unittest.TestCase):
    def test_base_has_no_scene(self):
        got = scenes.settings(ShowFile.open(FIXTURES / "01-base.dmxf"))
        self.assertEqual((got["scenes"], got["last_recalled"], got["edited_since_recall"]), ([], {"A": None, "B": None}, False))

    def test_stored_scene_and_edit_flag(self):
        stored = scenes.settings(ShowFile.open(FIXTURES / "p1-scene-stored.dmxf"))
        self.assertEqual(len(stored["scenes"]), 1)
        scene = stored["scenes"][0]
        self.assertEqual((scene["bank"], scene["number"], scene["title"], scene["protect"], scene["stored"]),
                         ("A", "1.00", "P1FLAG", False, "2026-12-15 10:12:28"))
        self.assertEqual((stored["last_recalled"]["A"], stored["edited_since_recall"]), ("1.00", False))
        self.assertTrue(scenes.settings(ShowFile.open(FIXTURES / "p1-flag1.dmxf"))["edited_since_recall"])


@unittest.skipUnless((FIXTURES / "m70-scn-rt.dmxf").is_file(), "Local m67-m70 scene series is absent")
class SceneRecallTests(unittest.TestCase):
    """m67: SOUNDCHK and SHOW stored; m68: Editor recall of 1.00; m69: library recall of 2.00; m70: Editor save of m69."""

    def assert_only_project_stamp(self, a, b):
        self.assertEqual([d.path for d in compare_shows(a, b) if d.part != "save_metadata"], ["/1:Project"])

    def test_library_recall_equals_editor_recall(self):
        o = lambda n: ShowFile.open(FIXTURES / f"{n}.dmxf")
        self.assert_only_project_stamp(o("m68-scn-recall"), scenes.recall(o("m67-scn-store"), "1.00")[0])
        self.assert_only_project_stamp(o("p1-recall0"), scenes.recall(o("p1-scene-stored"), "1.00")[0])
        lib, info = scenes.recall(o("m68-scn-recall"), "2.00")
        self.assertEqual((info["title"], scenes.settings(lib)["last_recalled"]["A"]), ("SHOW", "2.00"))
        self.assertEqual([d for d in compare_shows(o("m69-scn-lib"), lib) if d.part != "save_metadata"], [])
        self.assert_only_project_stamp(o("m69-scn-lib"), o("m70-scn-rt"))

    def test_refusals(self):
        show = ShowFile.open(FIXTURES / "m67-scn-store.dmxf")
        for number, bank in (("3.00", "A"), ("1.00", "B")):
            with self.subTest(number=number, bank=bank), self.assertRaises(ValueError):
                scenes.recall(show, number, bank)
        with self.assertRaises(ValueError):
            scenes.recall(ShowFile.open(FIXTURES / "01-base.dmxf"), "1.00")


def _bare(show):
    """All entries as (group, content) without save ids; scene file names (random) are replaced by the scene number."""
    names = {s["file"]: s["number"].encode() for s in scenes.settings(show)["scenes"]}
    out = []
    for record in show._outer.records:
        if record.tag == FILE_TAG:
            data = show._outer.open_entry(record, Budget()).data
            data = data[:0x38] + data[0x48:]
            for name, number in names.items():
                data = data.replace(name.encode(), number.ljust(len(name), b"#"))
            out.append((record.group, names.get(record.name, record.name), data))
        else:
            out.append((record.tag, record.name, None))  # ProjectInfo carries the save time
    return out


@unittest.skipUnless((FIXTURES / "m70-scn-rt.dmxf").is_file(), "Local m67-m70 scene series is absent")
class SceneStoreTests(unittest.TestCase):
    def setUp(self):
        self.base = ShowFile.open(FIXTURES / "01-base.dmxf")

    def test_library_store_equals_editor_store(self):
        """01-base -> store 1.00 -> CH 1 band 1 +3 dB -> store 2.00 gives the content of m67, including entry order."""
        editor = ShowFile.open(FIXTURES / "m67-scn-store.dmxf")
        at = lambda *t: datetime(2026, 12, 24, *t, tzinfo=timezone.utc)
        one, info = scenes.store(self.base, "SOUNDCHK", comment="base state", now=at(15, 31, 38))
        self.assertEqual((info["stored"], info["status"]), ("1.00", "confirmed"))
        edited = self.with_mixing_of(one, editor)
        two, _ = scenes.store(edited, "SHOW", "2.00", "ch1 eq +3", now=at(15, 33, 12))
        self.assertEqual(_bare(two), _bare(editor))
        again, _ = scenes.recall(two, "1.00")
        self.assertEqual(_bare(again), _bare(ShowFile.open(FIXTURES / "m68-scn-recall.dmxf")))

    def with_mixing_of(self, show, other):
        """`show` with the Mixing payload of `other` in both Current backups."""
        source = scenes._entries(other, "Current")[0]
        replacements = {}
        for record in show._outer.records:
            if record.tag == FILE_TAG and record.group == "Current":
                inner = show._outer.open_entry(record, Budget())
                data = bytearray(inner.data)
                target = next(e for e in scenes._entries(show, "Current"))[2]["Mixing"]
                data[scenes._payload(target)] = source[1].data[scenes._payload(source[2]["Mixing"])]
                replacements[record] = bytes(data)
        return ShowFile.from_bytes(show._outer.replace_entries(replacements))

    @unittest.skipUnless((FIXTURES / "editor-work-20261224.dmxf").is_file(), "Local Editor state with DCA groups is absent")
    def test_dca_labels_and_members_equal_an_editor_scene(self):
        """An Editor scene with named, coloured and assigned DCAs: SceneInfo built from its Mixing is byte-identical."""
        show = ShowFile.open(FIXTURES / "editor-work-20261224.dmxf")
        _, stored, parts = scenes._entries(show, "Scn/UserA")[0]
        want = scenes._info(stored, parts["SceneInfo"])
        now = datetime.strptime(want["stored"], "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
        result, info = scenes.store(show, want["title"], comment=want["comment"], now=now)
        _, new, sections = next(e for e in scenes._entries(result, "Scn/UserA") if e[0].name == info["file"])
        self.assertEqual(new.data[:0x38] + new.data[0x48:], stored.data[:0x38] + stored.data[0x48:])

    @unittest.skipUnless((FIXTURES / "m72-scn-rt.dmxf").is_file(), "Local m71/m72 roundtrip is absent")
    def test_editor_roundtrip_and_store_on_the_library_file(self):
        """m72: the Editor loaded m71, recalled 1.00 and 2.00, stored 3.00 with the longest texts and saved."""
        o = lambda n: ShowFile.open(FIXTURES / f"{n}.dmxf")
        library, editor = o("m71-scn-lib"), o("m72-scn-rt")
        self.assertEqual([d for d in compare_shows(library, editor) if "Mixing" in d.path], [])
        scene = scenes.settings(editor)["scenes"][2]
        self.assertEqual((len(scene["title"]), len(scene["comment"])), (scenes.TITLE_MAX, scenes.COMMENT_MAX))
        now = datetime.strptime(scene["stored"], "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
        state = scenes.recall(scenes.recall(library, "1.00")[0], "2.00")[0]
        ours = scenes.store(state, scene["title"], scene["number"], scene["comment"], now)[0]

        def content(show):
            # The Editor orders scene entries freely; ConsoleSetup also keeps the screen selection.
            out = {}
            for group, name, data in _bare(show):
                if group != "Setup" and data is not None:
                    out[group, name] = data
            _, inner, sections = next(e for e in scenes._entries(show, "Setup"))
            out["Setup"] = inner.data[scenes._payload(sections["Setup"])]
            return out

        self.assertEqual(content(ours), content(editor))

    def test_bitmaps_cover_every_member_kind(self):
        members = (("CH", 1), ("CH", 33), ("CH", 120), ("MX", 48), ("MT", 12), ("ST", 2))
        edits = groups.edits([{"kind": "assign", "group": "dca", "number": 24, "member": m, "index": i, "assigned": True} for m, i in members])
        show, info = scenes.store(fields.edit_fields(self.base, edits)[0], "BITS")
        _, inner, sections = scenes._entries(show, "Scn/UserA")[0]
        path = (("DCA", 23), ("AssignedBitmap", 0))
        read = lambda f, e: sections["SceneInfo"].locate_field(path, f, e)[0].read(inner.data)
        self.assertEqual([read("InputChannel", e) for e in range(4)], [1, 1, 0, 1 << 23])
        self.assertEqual([read("Mix", 0), read("Mix", 1), read("Matrix", 0), read("Stereo", 0)], [0, 1 << 15, 1 << 11, 0b1100])

    def test_store_leaves_source_and_older_scenes_alone(self):
        before = self.base.to_bytes()
        one, first = scenes.store(self.base, "ONE")
        two, second = scenes.store(one, "TWO", "7.00")
        self.assertEqual(self.base.to_bytes(), before)
        self.assertNotEqual(first["file"], second["file"])
        raw = lambda s: next(s._outer.raw(r) for r in s._outer.records if r.name == first["file"])
        self.assertEqual(raw(one), raw(two))
        got = scenes.settings(two)
        self.assertEqual([(s["number"], s["title"]) for s in got["scenes"]], [("1.00", "ONE"), ("7.00", "TWO")])
        self.assertEqual((got["last_recalled"]["A"], got["edited_since_recall"]), ("7.00", False))
        self.assertEqual(scenes.store(two, "NEXT")[1]["stored"], "8.00")

    def test_store_clears_the_edit_flag(self):
        show, _ = scenes.store(ShowFile.open(FIXTURES / "p1-flag1.dmxf"), "NEW")
        self.assertFalse(scenes.settings(show)["edited_since_recall"])

    def test_store_refusals(self):
        show = ShowFile.open(FIXTURES / "m67-scn-store.dmxf")
        cases = [{"title": ""}, {"title": "x" * 17}, {"title": "Gr\u00fcn"}, {"title": "A\n"}, {"title": "A", "comment": "x" * 33}]
        cases += [{"title": "A", "number": n} for n in ("2.00", "1.00", "0.00", "0.50", "500.00", "03.00", " 3.00", "3.00\n")]
        for case in cases:
            with self.subTest(case), self.assertRaises(ValueError):
                scenes.store(show, **case)
        later, _ = scenes.store(self.base, "LATE", "5.00")
        both, _ = scenes.store(later, "EARLY", "4.50")  # equals Store followed by editing the number
        self.assertEqual([s["number"] for s in scenes.settings(both)["scenes"]], ["4.50", "5.00"])
        self.assertEqual([number for number, file in scenes._slots(both) if file], ["5.00", "4.50"])

    def test_store_refuses_other_settings_in_current(self):
        show, _ = fields.edit_fields(self.base, [fields.FieldEdit("SceneInfo", "IndividualFading[0]", "On", 1)])
        with self.assertRaisesRegex(ValueError, "Individual Fade"):
            scenes.store(show, "FADE")

    def test_insert_entry_refuses_duplicates(self):
        outer = self.base._outer
        with self.assertRaises(FormatError):
            outer.insert_entry(1, "Current", "CurrentBackupFile.bup", b"x")


def _same(show):
    """_bare without entry order: the Editor reorders scene entries when it saves."""
    return sorted(_bare(show), key=repr)


@unittest.skipUnless((FIXTURES / "m200-scn-rename-current.dmxf").is_file(), "Local m191-m200 scene series is absent")
class SceneChangeTests(unittest.TestCase):
    """One Editor session starting from m72: update, rename, protect, delete and store after a delete."""

    TITLE, COMMENT = "T123456789123456", "C123456789A123456789B123456789D1"

    def open(self, name):
        return ShowFile.open(FIXTURES / f"{name}.dmxf")

    def assert_same(self, editor, library):
        for a, b in zip(_same(self.open(editor)), _same(library), strict=True):
            self.assertEqual(a[:2], b[:2])
            self.assertEqual(a[2], b[2], f"{a[0]}/{a[1]} differs")

    def test_update(self):
        show, _ = fields.edit_fields(self.open("m72-scn-rt"), [fields.FieldEdit("Mixing", "DCA[0]/Fader[0]", "On", 0)])
        result, info = scenes.update(show, "3.00", datetime(2026, 12, 26, 17, 22, 28, tzinfo=timezone.utc))
        self.assertEqual((info["title"], info["status"]), (self.TITLE, "confirmed"))
        self.assert_same("m191-scn-update", result)

    def test_rename(self):
        self.assert_same("m192-scn-rename", scenes.rename(self.open("m191-scn-update"), "2.00", "KONZERT", "set two")[0])

    def test_protect(self):
        self.assert_same("m193-scn-protect", scenes.protect(self.open("m192-scn-rename"), "2.00")[0])
        self.assert_same("m196-scn-unprotect", scenes.protect(self.open("m195-scn-delete-current"), "2.00", False)[0])

    def test_delete(self):
        # between m193 and m194 the last scene 3.00 was also protected and released again
        show = scenes.protect(scenes.protect(self.open("m193-scn-protect"), "3.00")[0], "3.00", False)[0]
        one = scenes.delete(show, "1.00")[0]
        self.assert_same("m194-scn-delete", one)
        self.assert_same("m195-scn-delete-current", scenes.delete(self.open("m194-scn-delete"), "3.00")[0])
        self.assert_same("m197-scn-delete-all", scenes.delete(self.open("m196-scn-unprotect"), "2.00")[0])

    @unittest.skipUnless((FIXTURES / "m202-scn-edit-rt.dmxf").is_file(), "Local m201/m202 roundtrip is absent")
    def test_editor_roundtrip_keeps_scenes(self):
        # m202 is the Editor save of m201 after loading it and recalling 1.00
        library, editor = self.open("m201-scn-edit-lib"), self.open("m202-scn-edit-rt")
        self.assertEqual(scenes.settings(library)["scenes"], scenes.settings(editor)["scenes"])
        numbers = {s["number"].encode() for s in scenes.settings(library)["scenes"]}
        entries = lambda show: [row for row in _same(show) if row[1] in numbers]
        self.assertEqual(entries(library), entries(editor))
        self.assertEqual(len(entries(library)), 3)

    def test_store_after_delete_and_current_scene_edits(self):
        stored = scenes.store(self.open("m194-scn-delete"), self.TITLE, comment=self.COMMENT,
                              now=datetime(2026, 12, 26, 17, 36, 46, tzinfo=timezone.utc))[0]
        self.assert_same("m199-scn-protect-current", scenes.protect(stored, "4.00")[0])
        released = scenes.protect(self.open("m199-scn-protect-current"), "4.00", False)[0]
        self.assert_same("m200-scn-rename-current", scenes.rename(released, "4.00", title="ZUGABE")[0])

    def test_refusals(self):
        show = self.open("m193-scn-protect")
        for call in (lambda: scenes.update(show, "2.00"), lambda: scenes.delete(show, "2.00"),
                     lambda: scenes.rename(show, "2.00", "X"), lambda: scenes.update(show, "9.00"),
                     lambda: scenes.delete(show, "2"), lambda: scenes.rename(show, "1.00"),
                     lambda: scenes.rename(show, "1.00", title=""), lambda: scenes.rename(show, "1.00", title="x" * 17),
                     lambda: scenes.rename(show, "1.00", comment="x" * 33)):
            with self.assertRaises(ValueError):
                call()

    def test_source_and_other_scenes_stay(self):
        show = self.open("m72-scn-rt")
        before = show.to_bytes()
        result = scenes.delete(scenes.update(show, "1.00")[0], "2.00")[0]
        self.assertEqual(show.to_bytes(), before)
        third = lambda s: next(s._outer.raw(r) for r in s._outer.records
                               if r.name == scenes.settings(s)["scenes"][-1]["file"])
        self.assertEqual(third(show), third(result))
        got = scenes.settings(result)
        self.assertEqual([s["number"] for s in got["scenes"]], ["1.00", "3.00"])
        self.assertEqual(got["last_recalled"]["A"], "1.00")
        self.assertEqual(scenes.recall(result, "3.00")[1]["recalled"], "3.00")


if __name__ == "__main__":
    unittest.main()
