import hashlib
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from dm_editor_mcp.probe import inspect_project


def synthetic_header(kind=b"ProjectFile", model=b"DM7", version=b"V\x02\x00\x00"):
    """Build a header fragment for tests, without a Yamaha payload."""
    header = bytearray(0x48)
    header[0:0x0C] = b"#YAMAHA MBDF"
    header[0x0C:0x18] = kind.ljust(12, b"\0")
    header[0x18:0x1C] = (0x24).to_bytes(4, "big")
    header[0x24:0x34] = model.ljust(16, b"\0")
    header[0x34:0x38] = version
    return bytes(header)


class ProbeTests(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(TemporaryDirectory())
        self.path = Path(directory) / "fixture.dmxf"

    def test_reads_header_and_fingerprints_complete_file(self):
        data = synthetic_header() + b"opaque" * 180_000
        self.path.write_bytes(data)

        self.assertEqual(inspect_project(self.path), {
            "container": "Yamaha MBDF",
            "kind": "ProjectFile",
            "header_model": "DM7",
            "header_version": "V2.00",
            "header_version_hex": "56 02 00 00",
            "size_bytes": len(data),
            "sha256": hashlib.sha256(data).hexdigest(),
        })
        self.assertEqual(self.path.read_bytes(), data)

    def test_unknown_version_reports_raw_bytes(self):
        self.path.write_bytes(synthetic_header(version=b"V\x02\x01\x80"))
        result = inspect_project(self.path)
        self.assertIsNone(result["header_version"])
        self.assertEqual(result["header_version_hex"], "56 02 01 80")

    def test_rejects_non_project_inputs(self):
        for data in (b"", synthetic_header()[:-1], b"X" * 72,
                     synthetic_header(kind=b"Scene"), synthetic_header(kind=b"UserKey")):
            with self.subTest(header=data[:24]):
                self.path.write_bytes(data)
                with self.assertRaises(ValueError):
                    inspect_project(self.path)

    def test_cli_prints_json(self):
        self.path.write_bytes(synthetic_header(version=b"V\x02\x01\x00"))
        result = subprocess.run(
            [sys.executable, "-B", "-m", "dm_editor_mcp.probe", str(self.path)],
            check=True, capture_output=True, text=True,
        )
        self.assertEqual(json.loads(result.stdout)["header_version"], "V2.01")

    def test_cli_reports_missing_file(self):
        result = subprocess.run(
            [sys.executable, "-B", "-m", "dm_editor_mcp.probe", str(self.path)],
            check=False, capture_output=True, text=True,
        )
        self.assertEqual(result.returncode, 2)
        self.assertIn("Dateiprüfung fehlgeschlagen", result.stderr)
        self.assertEqual(result.stdout, "")
