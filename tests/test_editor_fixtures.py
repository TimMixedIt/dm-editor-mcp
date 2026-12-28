"""Regression checks against the locally generated DM Editor 2.0.0 test series."""

import copy
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from dm_editor_mcp import ShowFile, Validation
from dm_editor_mcp.compare import compare_shows


FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "local"
FIXTURE_FILES = (
    "01-base.dmxf", "02-resave.dmxf", "03-resave.dmxf", "04-name-ch01.dmxf",
    "05-library-rename.dmxf", "06-editor-roundtrip.dmxf",
)
UPSTREAM_PATH = os.environ.get("YAMAHA_UPSTREAM_READER")
UPSTREAM_BLOB = "4558d120dc1b79a480ab99eb1bad5ada98d83802"
SETUP_EDIT_FLAGS = {
    "/4:Setup/SetupBackupFile.bup.old/1:Setup",
    "/5:Setup/SetupBackupFile.bup/1:Setup",
}
CURRENT_MIXES = {
    "/2:Current/CurrentBackupFile.bup/1:Mixing",
    "/3:Current/CurrentBackupFile.bup.old/1:Mixing",
}


@unittest.skipUnless((FIXTURES / FIXTURE_FILES[0]).is_file(), "Local DM Editor test series is absent")
class EditorFixtureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.files = tuple(FIXTURES / name for name in FIXTURE_FILES)
        cls.shows = tuple(ShowFile.open(path) for path in cls.files)

    def test_reads_all_names_and_checks_all_sections(self):
        base = self.shows[0]
        self.assertEqual(len(base.input_channel_names), 120)
        self.assertEqual((base.input_channel_names[0], base.input_channel_names[-1]), ("ch 1", "ch120"))
        for show in self.shows:
            self.assertEqual((show.model, show.header.version), ("DM7", "V2.00"))
            self.assertEqual(show.validation, Validation(9, 8, 21))

    def test_control_saves_change_only_save_metadata(self):
        for left, right in ((0, 1), (0, 2), (1, 2)):
            before, after = self.shows[left], self.shows[right]
            with self.subTest(before=FIXTURE_FILES[left], after=FIXTURE_FILES[right]):
                self.assertEqual(before.input_channel_names, after.input_channel_names)
                self.assertEqual(self._check_editor_metadata(before, after), [])

    def test_library_copy_changes_only_name_and_keeps_source(self):
        base, library_copy = self.shows[0], self.shows[4]
        self.assertEqual(base.rename_input_channel(1, "ch 1").to_bytes(), base.to_bytes())
        self.assertEqual(library_copy.input_channel_names, ("MCPCH01",) + base.input_channel_names[1:])
        self._assert_only_name_differences(compare_shows(base, library_copy))
        with TemporaryDirectory() as directory:
            candidate = base.rename_input_channel(1, "MCPCH01")
            path = candidate.save_as(Path(directory) / "rename.dmxf")
            reopened = ShowFile.open(path)
            self.assertEqual(reopened.to_bytes(), candidate.to_bytes())
            self.assertTrue(all(change.part == "compression_only" for change in compare_shows(library_copy, reopened)))
        self.assertEqual(self.files[0].read_bytes(), base.to_bytes())

    def test_manual_edit_also_marks_the_scene_dirty(self):
        base, manual = self.shows[0], self.shows[3]
        self.assertEqual(manual.input_channel_names, ("MCPCH01",) + base.input_channel_names[1:])
        changes = self._check_editor_metadata(base, manual)
        self._assert_only_name_differences([change for change in changes if change.path not in SETUP_EDIT_FLAGS])
        markers = [change for change in changes if change.path in SETUP_EDIT_FLAGS]
        self.assertEqual({change.path for change in markers}, SETUP_EDIT_FLAGS)
        self.assertEqual([(change.part, change.differing_bytes, change.first_offset, change.last_offset)
                          for change in markers], [("mms_values", 1, 505337, 505337)] * 2)

    def test_editor_roundtrip_has_no_other_payload_changes(self):
        base, library_copy, roundtrip = self.shows[0], self.shows[4], self.shows[5]
        self.assertEqual(roundtrip.input_channel_names, library_copy.input_channel_names)
        self.assertEqual(self._check_editor_metadata(library_copy, roundtrip), [])
        self._assert_only_name_differences(self._check_editor_metadata(base, roundtrip))

    @unittest.skipUnless(UPSTREAM_PATH, "Set YAMAHA_UPSTREAM_READER to the pinned original reader")
    def test_pinned_external_reader_agrees_on_names_and_other_known_fields(self):
        reader = Path(UPSTREAM_PATH)
        code = reader.read_bytes()
        blob = hashlib.sha1(f"blob {len(code)}\0".encode("ascii") + code, usedforsecurity=False).hexdigest()
        self.assertEqual(blob, UPSTREAM_BLOB)
        projections = []
        for path, ours in zip(self.files, self.shows, strict=True):
            proc = subprocess.run([sys.executable, "-I", "-B", str(reader), "check", str(path)],
                                  check=True, capture_output=True, text=True)
            self.assertIn("21 sections", proc.stdout)
            proc = subprocess.run([sys.executable, "-I", "-B", str(reader), "show", str(path), "--json"],
                                  check=True, capture_output=True, text=True)
            result = json.loads(proc.stdout)
            self.assertEqual(tuple(channel["name"] for channel in result["channels"]), ours.input_channel_names)
            del result["file"]
            projections.append(result)

        expected_rename = copy.deepcopy(projections[0])
        expected_rename["channels"][0]["name"] = "MCPCH01"
        self.assertEqual(projections, [projections[0]] * 3 + [expected_rename] * 3)

    def _check_editor_metadata(self, before, after):
        changes = compare_shows(before, after)
        headers = [change for change in changes if change.part == "save_metadata"]
        self.assertEqual(len(headers), 9)
        project = [change for change in changes if change.path == "/1:Project"]
        self.assertEqual(len(project), 1)
        self.assertEqual(project[0].part, "mms_values")
        self.assertGreaterEqual(project[0].first_offset, 259)
        self.assertLessEqual(project[0].last_offset, 265)
        return [change for change in changes if change not in headers and change not in project]

    def _assert_only_name_differences(self, changes):
        self.assertEqual(len(changes), 2)
        self.assertEqual({change.path for change in changes}, CURRENT_MIXES)
        self.assertEqual([(change.part, change.differing_bytes, change.first_offset, change.last_offset)
                          for change in changes], [("mms_values", 7, 10, 16)] * 2)
