"""Regression for the locally validated DM Editor color and icon catalog."""
import asyncio
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

from dm_editor_mcp import ShowFile
from dm_editor_mcp.compare import compare_shows

try:
    from mcp import StdioServerParameters
    from mcp.client import Client
except ImportError:
    Client = None

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "fixtures" / "local"
BASE = FIXTURES / "01-base.dmxf"
CANDIDATE = FIXTURES / "catalog-final.dmxf"
AUDIT = FIXTURES / "catalog-final.dmxf.audit.json"
ROUNDTRIP = FIXTURES / "catalog-final-rt.dmxf"


@unittest.skipUnless(Client and all(path.is_file() for path in (BASE, CANDIDATE, AUDIT, ROUNDTRIP)),
                     "Local catalog acceptance files or MCP package missing")
class CatalogRoundtripTests(unittest.TestCase):
    def test_stdio_batch_matches_candidate_and_editor_save(self):
        changes = json.loads(AUDIT.read_text())["batches"][0]["changes"]
        icons = ("Kick", "Snare", "Hi-Hat", "Tom", "F.Tom", "Cymbal", "DrumKit", "Perc.",
                 "E.Bass", "A.Guitar", "E.Guitar", "BassAmp", "GuitarAmp", "A.Bass",
                 "Strings", "DI", "Trumpet", "Trombone", "Saxophone", "Flute", "Piano",
                 "Organ", "Keyboard", "Mallet", "Male", "Female", "Choir", "BG Vocal",
                 "Dynamic", "Condenser", "InstMic", "Wireless", "Headset", "Podium", "FoH",
                 "Speaker", "Sub", "Wedge", "Video", "In-Ears", "Monitor", "Fx", "Media1",
                 "Media2", "Media3", "Mixer", "PC", "Processor", "Audience", "L.Arrow",
                 "R.Arrow", "Exclamation", "Smile", "Money", "Star1", "Star2", "Blank")
        colors = ("Blue", "Green", "Yellow", "Orange", "White", "Red", "Purple",
                  "LtGreen", "SkyBlue", "Pink", "OFF")
        expected = ([{"channel": i, "parameter": "icon", "value": v} for i, v in enumerate(icons, 1)] +
                    [{"channel": i, "parameter": "color", "value": v} for i, v in enumerate(colors, 61)])
        self.assertEqual(changes, expected)

        async def exercise(destination):
            params = StdioServerParameters(command=sys.executable,
                                           args=["-B", "-m", "dm_editor_mcp.server"], cwd=str(ROOT))
            async with Client(params) as client:
                async def ok(name, arguments):
                    result = await client.call_tool(name, arguments)
                    self.assertFalse(result.is_error, result.content)
                    return result

                await ok("open_show", {"path": str(BASE)})
                capabilities = await ok("get_capabilities", {})
                capability_rows = capabilities.structured_content
                if isinstance(capability_rows, dict):
                    capability_rows = capability_rows["result"]
                choices = {row["parameter"]: set(row["choices"]) for row in capability_rows}
                self.assertEqual(choices["icon"], set(icons))
                self.assertEqual(choices["color"], set(colors))
                preview = await ok("preview_changes", {"changes": changes})
                actual = {(row["channel"], row["parameter"], row["after"])
                          for row in preview.structured_content["changes"]}
                self.assertEqual(actual, {(c["channel"], c["parameter"], c["value"]) for c in changes
                                          if not (c["parameter"] == "icon" and c["value"] == "Blank")
                                          and not (c["parameter"] == "color" and c["value"] == "Blue")})
                for parameter, invalid in (("icon", "NotAnIcon"), ("color", "NotAColor"),
                                           ("color", "Cyan"), ("color", "Magenta"), ("color", "Brown")):
                    bad = changes + [{"channel": 100, "parameter": parameter, "value": invalid}]
                    self.assertTrue((await client.call_tool("apply_changes", {"changes": bad})).is_error)
                info = await ok("get_show_info", {})
                self.assertEqual(info.structured_content["applied_batches"], 0)
                await ok("apply_changes", {"changes": changes})
                await ok("save_show_as", {"destination": str(destination)})
                await ok("open_show", {"path": str(destination)})

        with TemporaryDirectory() as temporary:
            output = Path(temporary) / "output.dmxf"
            asyncio.run(exercise(output))
            self.assertEqual(output.read_bytes(), CANDIDATE.read_bytes())

        differences = compare_shows(ShowFile.open(CANDIDATE), ShowFile.open(ROUNDTRIP))
        self.assertTrue(any(d.part == "save_metadata" for d in differences))
        for difference in differences:
            if difference.part == "save_metadata":
                continue
            self.assertEqual((difference.path, difference.part), ("/1:Project", "mms_values"), difference)
            self.assertTrue(259 <= difference.first_offset <= difference.last_offset <= 265, difference)
