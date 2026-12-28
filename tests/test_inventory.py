import re
import unittest
from pathlib import Path

from dm_editor_mcp.inventory import C, build_inventory

ROOT = Path(__file__).resolve().parent.parent


class InventoryTest(unittest.TestCase):
    def test_every_server_tool_is_listed(self):
        source = (ROOT / "dm_editor_mcp" / "server.py").read_text(encoding="utf-8")
        tools = set(re.findall(r"^@tool\b.*\n(?:@.*\n)*def (\w+)", source, re.M))
        self.assertGreater(len(tools), 40)
        listed = {t.strip() for e in build_inventory() for t in e["tool"].split(",") if t.strip()}
        self.assertEqual(tools - listed, set())
        self.assertEqual(listed - tools, set())

    def test_confirmed_entries_name_their_evidence(self):
        for e in build_inventory():
            if e["status"] != C:
                continue
            self.assertTrue(e["test"], e["vorgang"])
            if e["schreiben"]:
                self.assertTrue(e["fixture"], e["vorgang"])
            for name in e["test"].split(", "):
                self.assertTrue((ROOT / "tests" / name).exists(), name)


if __name__ == "__main__":
    unittest.main()
