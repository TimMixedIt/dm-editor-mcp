"""Knowledge base from the dm7-showfile-builder skill: files, resources, get_build_guide and the YAML template."""

import asyncio
from pathlib import Path
import unittest

try:
    from mcp.client import Client
    from mcp.server.mcpserver.exceptions import ToolError
    from dm_editor_mcp import server
except ImportError:
    server = None
try:
    import yaml
except ImportError:
    yaml = None

ROOT = Path(__file__).resolve().parents[1]
KNOWLEDGE = ROOT / "dm_editor_mcp" / "knowledge"
SKILL = ROOT / ".claude" / "skills" / "dm7-showfile-builder"
FILES = {"SKILL.md", "build-workflow.md", "dm7-architektur.md", "editor-gui-automation.md", "effekte-und-startwerte.md",
         "fragenkatalog.md", "tool-mapping.md", "band-example.yaml"}


class FileTests(unittest.TestCase):
    def test_knowledge_matches_the_skill_folder(self):
        self.assertEqual({p.name for p in KNOWLEDGE.iterdir()}, FILES)
        skill = {p.name: p for p in SKILL.rglob("*") if p.is_file()}
        for name in FILES:
            self.assertEqual((KNOWLEDGE / name).read_bytes(), skill[name].read_bytes(), name)

    @unittest.skipUnless(yaml, "pyyaml missing (uv sync installs the dev group)")
    def test_template_is_valid_yaml_with_tool_names(self):
        import json
        data = yaml.safe_load((KNOWLEDGE / "band-example.yaml").read_text(encoding="utf-8"))
        rack_modules = json.loads((ROOT / "dm_editor_mcp" / "rack_modules.json").read_text())
        fx_modules = json.loads((ROOT / "dm_editor_mcp" / "fx_modules.json").read_text())
        for slot in data["premium_rack"]:
            self.assertIn(slot["module"], rack_modules)
            for side in ("input_l", "input_r"):
                if side in slot:
                    self.assertIn(slot[side]["kind"], ("ins_ch", "ins_mx"))
                    self.assertIn(slot[side]["point"], "ABCD")
        for slot in data["fx"]:
            self.assertIn(slot["module"], fx_modules)
        if server:
            server.RackSlot(**{k: v for k, v in data["premium_rack"][0].items() if k != "offen"})
            server.FxSlot(**{k: v for k, v in data["fx"][0].items() if k != "offen"})
            for channel in data["channels"]:
                for dyn in channel.get("dyn", ()):
                    server.DynamicsSetting(number=channel["ch"], **dyn)


@unittest.skipUnless(server, "mcp package missing")
class ServerTests(unittest.TestCase):
    def test_resources_guide_and_prompt(self):
        async def run():
            async with Client(server.server) as client:
                uris = {str(r.uri) for r in (await client.list_resources()).resources}
                texts = {name: (await client.read_resource(f"dm7://knowledge/{name}")).contents[0].text for name in FILES}
                topics = (await client.call_tool("get_build_guide", {})).structured_content
                guide = (await client.call_tool("get_build_guide", {"topic": "tool-mapping"})).structured_content
                bad = await client.call_tool("get_build_guide", {"topic": "nope"})
                prompts = {p.name for p in (await client.list_prompts()).prompts}
                prompt = await client.get_prompt("build_show", {"input_liste": "CH1 Kick In"})
                return uris, texts, topics, guide, bad, prompts, prompt

        uris, texts, topics, guide, bad, prompts, prompt = asyncio.run(run())
        self.assertEqual(uris, {f"dm7://knowledge/{name}" for name in FILES})
        for name, text in texts.items():
            self.assertEqual(text, (KNOWLEDGE / name).read_text(encoding="utf-8"), name)
        self.assertEqual({t["uri"] for t in topics["topics"]}, uris)
        self.assertEqual(guide["text"], texts["tool-mapping.md"])
        self.assertTrue(bad.is_error)
        self.assertIn("build_show", prompts)
        self.assertIn("CH1 Kick In", prompt.messages[0].content.text)
        self.assertIn("get_build_guide", server.server.instructions)


if __name__ == "__main__":
    unittest.main()
