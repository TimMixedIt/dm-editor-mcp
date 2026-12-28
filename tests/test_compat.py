"""Newer versions stay usable as experimental; section layouts are compared with the V2.00 reference."""

from pathlib import Path
import unittest

from dm_editor_mcp import ShowFile
from dm_editor_mcp.channel import DM7_V200, InputParameter, input_capabilities
from dm_editor_mcp.compat import check, is_newer
try:
    from dm_editor_mcp import server
except ImportError:
    server = None

BASE = Path(__file__).resolve().parents[1] / "fixtures" / "local" / "01-base.dmxf"


class VersionTests(unittest.TestCase):
    def test_only_later_minor_versions_count_as_newer(self):
        self.assertTrue(is_newer(b"V\x02\x01\0"))
        for revision in (DM7_V200, b"V\x01\x05\0", b"V\x03\0\0"):
            self.assertFalse(is_newer(revision))

    def test_newer_version_is_writable_but_experimental(self):
        caps = {c.parameter: c for c in input_capabilities("DM7", "V2.01", b"V\x02\x01\0")}
        self.assertEqual({c.status for c in caps.values()}, {"experimental"})
        self.assertTrue(caps[InputParameter.FADER].write)
        older = {c.parameter: c for c in input_capabilities("DM7", "V1.05", b"V\x01\x05\0")}
        self.assertFalse(older[InputParameter.FADER].write)

    def test_tested_later_version_stays_confirmed(self):
        caps = {c.parameter: c for c in input_capabilities("DM7", "V2.02", b"V\x02\x02\0")}
        self.assertEqual({c.status for c in caps.values()}, {"confirmed"})
        self.assertEqual(caps[InputParameter.FADER].editor_version, "2.0.2")

    @unittest.skipUnless(server, "mcp package missing")
    def test_downgrade_reaches_nested_statuses(self):
        result = server._downgrade({"status": "confirmed", "changes": [{"status": "confirmed", "after": "confirmed"}]})
        self.assertEqual(result, {"status": "experimental",
                                  "changes": [{"status": "experimental", "after": "confirmed"}]})


@unittest.skipUnless(BASE.is_file(), "Local fixtures are absent")
class FileTests(unittest.TestCase):
    def test_reference_version_has_no_warning(self):
        result = check(ShowFile.open(BASE))
        self.assertEqual((result["changed_layouts"], result["unknown_sections"]), ([], []))
        self.assertNotIn("warning", result)

    def test_patched_version_byte_warns(self):
        data = bytearray(BASE.read_bytes())
        data[0x36] = 1  # V2.00 -> V2.01 in the outer header
        result = check(ShowFile.from_bytes(bytes(data)))
        self.assertEqual(result["format_version"], "V2.01")
        self.assertIn("experimental", result["warning"])


if __name__ == "__main__":
    unittest.main()
