"""MCP layer. Needs the `mcp` package (run with `uv run python -m unittest`); skipped otherwise."""

import asyncio
import hashlib
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

try:
    from mcp import StdioServerParameters
    from mcp.client import Client
    from mcp.server.mcpserver.exceptions import ToolError
    from dm_editor_mcp import server
except ImportError:
    server = None

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "fixtures" / "local" / "01-base.dmxf"
SCENE = ROOT / "fixtures" / "local" / "p1-scene-stored.dmxf"
CHANGES = [{"channel": 2, "parameter": "color", "value": "Green"}, {"channel": 7, "parameter": "input_patch", "value": 13},
           {"channel": 4, "parameter": "fader", "value": 390}, {"channel": 1, "parameter": "name", "value": "MCP01"}]


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


@unittest.skipUnless(server and BASE.is_file(), "mcp package or local fixtures missing")
class SessionTests(unittest.TestCase):
    def setUp(self):
        server.session = server.Session()
        server.session.open(str(BASE))
        self.changes = [server.Change(**c) for c in CHANGES]

    def test_requires_an_open_show(self):
        with self.assertRaises(ValueError):
            server.Session().show

    def test_preview_changes_nothing_and_apply_matches_it(self):
        s, before = server.session, server.session.show.to_bytes()
        preview = server.preview_changes(self.changes)
        self.assertEqual(len(preview["changes"]), 4)
        self.assertEqual(s.show.to_bytes(), before)
        server.apply_changes(self.changes)
        rows = {r["channel"]: r for r in server.get_channels(1, 7)}
        self.assertEqual((rows[1]["name"], rows[2]["color"], rows[4]["fader_db"]), ("MCP01", "Green", 3.9))
        self.assertEqual(rows[7]["input_patch"]["port"], 13)
        self.assertEqual(rows[1]["stereo_pair"], {"partner": None, "raw_relation": 0})

    @unittest.skipUnless((ROOT / "fixtures" / "local" / "p1-roundtrip.dmxf").is_file(), "Local editor roundtrip missing")
    def test_confirmed_color_and_icon_values_survive_editor_roundtrip(self):
        from dm_editor_mcp import ShowFile, InputParameter as P
        changes = [server.Change(channel=2, parameter="color", value="Green"),
                   server.Change(channel=3, parameter="icon", value="Kick")]
        preview = server.preview_changes(changes)
        self.assertEqual(len(preview["changes"]), 2)
        server.apply_changes(changes)
        staged = server.session.show
        reopened = ShowFile.open(ROOT / "fixtures" / "local" / "p1-roundtrip.dmxf")
        for channel in range(1, 121):
            for parameter in (P.COLOR, P.ICON):
                self.assertEqual(staged.input_value(channel, parameter), reopened.input_value(channel, parameter),
                                 (channel, parameter))
        self.assertEqual({staged.input_value(ch, P.COLOR) for ch in range(1, 121)}, {"Blue", "Green"})
        self.assertEqual({staged.input_value(ch, P.ICON) for ch in range(1, 121)}, {"Blank", "Kick"})
        before = staged.to_bytes()
        for parameter, value in (("color", "NotAColor"), ("icon", "NotAnIcon")):
            with self.assertRaises(ToolError):
                server.apply_changes([server.Change(channel=1, parameter=parameter, value=value)])
            self.assertEqual(server.session.show.to_bytes(), before)

    def test_invalid_entry_rejects_the_whole_batch(self):
        bad = self.changes + [server.Change(channel=3, parameter="fader", value=9999)]
        with self.assertRaises(ToolError):
            server.apply_changes(bad)
        self.assertEqual(len(server.session.history), 1)
        with self.assertRaises(ToolError):
            server.apply_changes([])

    def test_rollback_restores_the_opened_state(self):
        before = server.session.show.to_bytes()
        server.apply_changes(self.changes[:2])
        server.apply_changes(self.changes[2:])
        server.rollback_changes(2)
        self.assertEqual(server.session.show.to_bytes(), before)
        with self.assertRaises(ToolError):
            server.rollback_changes()

    def test_save_writes_new_file_audit_and_keeps_the_source(self):
        source_hash = sha(BASE)
        server.apply_changes(self.changes)
        with TemporaryDirectory() as tmp:
            target = Path(tmp) / "out.dmxf"
            record = server.save_show_as(str(target))
            self.assertEqual(sha(BASE), source_hash)
            self.assertEqual(record["target_sha256"], sha(target))
            audit = json.loads(Path(record["audit_file"]).read_text())
            self.assertEqual((audit["source_sha256"], len(audit["batches"])), (source_hash, 1))
            with self.assertRaises(ToolError):
                server.save_show_as(str(target))
            with self.assertRaises(ToolError):
                server.save_show_as(str(Path(tmp) / "out.txt"))

    def test_save_refuses_when_the_source_changed_on_disk(self):
        with TemporaryDirectory() as tmp:
            copy = Path(tmp) / "src.dmxf"
            copy.write_bytes(BASE.read_bytes())
            server.session.open(str(copy))
            copy.write_bytes(SCENE.read_bytes())
            with self.assertRaises(ToolError):
                server.save_show_as(str(Path(tmp) / "out.dmxf"))

    def test_schema_tools_preview_apply_rollback_and_audit(self):
        patch = [server.OutputPatch(point="dante_out", port=3, source=server.Source(kind="omni_in", port=12))]
        before = server.session.show.to_bytes()
        self.assertTrue(server.apply_output_patches(patch, preview=True)["preview"])
        self.assertEqual((server.session.show.to_bytes(), len(server.session.log)), (before, 0))
        result = server.apply_output_patches(patch)
        self.assertEqual(result["result"][0]["after"], 0x01401000 + 11)
        self.assertEqual(result["result"][0]["status"], "confirmed")  # Dante outputs: Editor-confirmed area
        row = server.read_fields("Processing", "Dante/OutputPort[2]/Patch", "Source")[0]["value"]
        self.assertEqual((row["kind"], row["port"]), ("omni_in", 12))
        other = server.apply_field_changes([server.FieldChange(section="Mixing", path="InputChannel[8]/Label", field="Name", value="Raw9")])
        self.assertEqual(other["result"][0]["status"], "experimental")
        self.assertEqual(server.get_channels(9, 9)[0]["name"], "Raw9")
        self.assertIn("Processing", {r["section"] for r in server.list_sections()})
        self.assertEqual(server.describe_schema("Processing", "Dante")["children"][0]["count"], 144)
        with TemporaryDirectory() as tmp:
            audit = server.save_show_as(str(Path(tmp) / "g.dmxf"))["batches"]
            self.assertEqual([b["kind"] for b in audit], ["fields", "fields"])
        server.rollback_changes(2)
        self.assertEqual(server.session.show.to_bytes(), before)

    def test_rack_tools(self):
        self.assertIn("REV-X", {m["module"] for m in server.list_rack_modules()})
        slots = [server.RackSlot(rack="a", slot=1, module="rev-x", input_l=server.Source(kind="matrix", port=1))]
        self.assertTrue(server.apply_rack_slots(slots, preview=True)["preview"])
        self.assertEqual(server.get_racks()["dsp_used"], 0)
        result = server.apply_rack_slots(slots)
        self.assertEqual((result["dsp_used"], result["status"]), (6, "confirmed"))  # Premium Rack: Editor-confirmed
        self.assertEqual(server.get_racks()["racks"]["a"], [{"slot": 1, "module": "REV-X", "slot_units": 6}])
        with self.assertRaises(ToolError):
            server.apply_rack_slots([server.RackSlot(rack="a", slot=3, module="Max100")])  # overlaps REV-X
        server.apply_rack_slots([server.RackSlot(rack="a", slot=1, module=None)])
        self.assertEqual(server.get_racks()["dsp_used"], 0)
        wired = [server.RackSlot(rack="b", slot=2, module="Max100", input_l=server.Source(kind="ins_ch", port=3, point="B"),
                                 input_r=server.Source(kind="ins_mon", port=3))]
        server.apply_rack_slots(wired)
        row = server.read_fields("Mixing", "PremiumRack[1]/Slot[1]/InputPort[0]/Patch", "Source")[0]["value"]
        self.assertEqual((row["kind"], row["port"], row["point"]), ("ins_ch", 3, "B"))

    def test_fx_tools(self):
        listing = server.list_fx_modules()
        self.assertIn("HD Hall", {m["module"] for m in listing["modules"]})
        slots = [server.FxSlot(slot=1, module="hd hall", input_l=server.Source(kind="mix", port=1)), server.FxSlot(slot=3, module="Echo")]
        self.assertTrue(server.apply_fx_slots(slots, preview=True)["preview"])
        self.assertEqual(server.get_fx()["units_used"], 0)
        result = server.apply_fx_slots(slots)
        self.assertEqual((result["units_used"], result["status"]), (3, "confirmed"))  # FX rack: Editor-confirmed
        self.assertEqual(server.get_fx()["fx"], [{"slot": 1, "module": "HD Hall", "slot_units": 2}, {"slot": 3, "module": "Echo", "slot_units": 1}])
        with self.assertRaises(ToolError):
            server.apply_fx_slots([server.FxSlot(slot=2, module="Echo")])  # overlaps HD Hall
        server.apply_fx_slots([server.FxSlot(slot=1, module=None), server.FxSlot(slot=3, module=None)])
        self.assertEqual(server.get_fx()["units_used"], 0)

    def test_eq_tools(self):
        slots = [server.EqSlot(slot=2, module="Flex15GEQ", input_a=server.Source(kind="mix", port=2))]
        self.assertTrue(server.apply_eq_slots(slots, preview=True)["preview"])
        self.assertEqual(server.get_eq()[1]["module"], "8BandPEQ")
        self.assertEqual(server.apply_eq_slots(slots)["status"], "confirmed")  # EQ rack: Editor-confirmed
        self.assertEqual(server.get_eq()[1]["module"], "Flex15GEQ")
        with self.assertRaises(ToolError):
            server.apply_eq_slots([server.EqSlot(slot=40, module="Blank")])
        server.apply_eq_slots([server.EqSlot(slot=4, module="8BandPEQ"), server.EqSlot(slot=5, module="31BandGEQ")])
        done = server.apply_eq_settings([server.PeqBand(kind="peq_band", slot=4, band=2, freq_hz=1000.0, gain_db=3.0, q=2.0),
                                         server.GeqBand(kind="geq_band", slot=5, band=17, gain_db=-6.0)])
        self.assertEqual((len(done["result"]), done["result"][0]["status"]), (4, "confirmed"))
        self.assertEqual(server.get_eq_settings(4)["bands"][1], {"band": 2, "freq_hz": 1000.0, "gain_db": 3.0, "q": 2.0, "bypass": False})
        self.assertEqual(server.get_eq_settings(5)["bands_db"][16], -6.0)
        with self.assertRaises(ToolError):
            server.apply_eq_settings([server.PeqBand(kind="peq_band", slot=4, band=1, gain_db=30.0)])

    def test_dante_tools(self):
        self.assertIn("Rio3224-D3", {d["model"] for d in server.list_dante_devices()["devices"]})
        setup = server.DanteSetup(patch_by="dante_controller", bit_depth=32, latency_ms=2.0)
        self.assertTrue(server.apply_dante_setup(setup, preview=True)["preview"])
        self.assertEqual(server.get_dante()["setup"]["bit_depth"], 24)
        server.apply_dante_setup(setup)
        self.assertEqual((server.get_dante()["setup"]["bit_depth"], server.get_dante()["setup"]["latency_ms"]), (32, 2.0))
        server.apply_dante_devices([server.DanteDevice(slot=4, model="rio1608-d3", unit_id="Y003")])
        self.assertEqual(server.get_dante()["devices"][-1], {"slot": 4, "model": "Rio1608-D3", "unit_id": "Y003", "in_ports": 10, "out_ports": 16})
        with self.assertRaises(ToolError):
            server.apply_dante_devices([server.DanteDevice(slot=5, model="Ro8-D", unit_id="Y003")])  # duplicate id
        server.apply_dante_devices([server.DanteDevice(slot=4, model="Rio3224-D3", unit_id="Y003")])
        done = server.apply_dante_headamp([server.DanteHeadAmp(slot=4, port=5, gain_db=12.5, phantom=True)])
        self.assertEqual((len(done["result"]), done["result"][0]["status"]), (2, "confirmed"))
        self.assertEqual(server.get_dante_headamp(4, 5, 5), [{"port": 5, "gain_db": 12.5, "phantom": True, "hpf_on": False, "hpf_freq_hz": 80.0}])

    def test_channel_eq_tools(self):
        settings = [server.ChEqBand(kind="band", channel=3, band=2, freq_hz=1000.0, gain_db=3.0, q=2.0),
                    server.ChEqFilter(kind="hpf", channel=3, on=True, freq_hz=90.0), server.ChEqType(kind="type", channel=3, bank="B", eq_type="AGGRESSIVE"),
                    server.ChEqOn(kind="eq_on", channel=3, on=False)]
        self.assertTrue(server.apply_channel_eq(settings, preview=True)["preview"])
        self.assertEqual(server.get_channel_eq(3)["bands"][1]["gain_db"], 0.0)
        done = server.apply_channel_eq(settings)
        self.assertEqual((len(done["result"]), done["result"][0]["status"]), (7, "confirmed"))
        row = server.get_channel_eq(3)
        self.assertEqual((row["bands"][1]["freq_hz"], row["bands"][1]["gain_db"], row["bands"][1]["q"], row["hpf"]["on"], row["hpf"]["freq_hz"]),
                         (1000.0, 3.0, 2.0, True, 90.0))
        self.assertEqual(server.get_channel_eq(3, "B")["type"], "AGGRESSIVE")
        with self.assertRaises(ToolError):
            server.apply_channel_eq([server.ChEqBand(kind="band", channel=3, band=1, gain_db=30.0)])

    def test_channel_sends_tools(self):
        sends = [server.SendSetting(channel=3, target="MX", number=7, level_db=-12.5, pre=True), server.SendSetting(channel=3, target="MT", number=2, on=False)]
        self.assertTrue(server.apply_channel_sends(sends, preview=True)["preview"])
        self.assertEqual(server.get_channel_sends(3)["sends"], [])
        done = server.apply_channel_sends(sends)
        self.assertEqual((len(done["result"]), done["result"][0]["status"]), (3, "confirmed"))
        self.assertEqual(server.get_channel_sends(3)["sends"], [{"target": "MX", "number": 7, "level_db": -12.5, "pre": True, "on": True},
                                                                {"target": "MT", "number": 2, "level_db": "-inf", "pre": False, "on": False}])
        with self.assertRaises(ToolError):
            server.apply_channel_sends([server.SendSetting(channel=3, target="MX", number=1, level_db=12.0)])

    def test_bus_and_stereo_send_tools(self):
        bus = [server.SendSetting(channel=5, target="MT", number=2, level_db=-6.0, pre=True)]
        self.assertTrue(server.apply_channel_sends(bus, preview=True, source="bus")["preview"])
        self.assertEqual(server.get_channel_sends(5, source="bus")["sends"], [])
        done = server.apply_channel_sends(bus, source="bus")
        self.assertEqual((len(done["result"]), done["result"][0]["status"]), (2, "confirmed"))
        self.assertEqual(server.get_channel_sends(5, source="bus")["sends"], [{"target": "MT", "number": 2, "level_db": -6.0, "pre": True, "on": True}])
        stereo = [server.SendSetting(channel=2, target="MT", number=12, level_db=3.0, on=False)]
        done = server.apply_channel_sends(stereo, source="stereo")
        self.assertEqual(len(done["result"]), 4)  # level and on on both the L and R entries of ST B
        self.assertEqual(server.get_channel_sends(2, source="stereo")["sends"], [{"target": "MT", "number": 12, "level_db": 3.0, "pre": False, "on": False}])
        with self.assertRaises(ToolError):
            server.apply_channel_sends([server.SendSetting(channel=5, target="MX", number=1, level_db=0.0)], source="bus")
        with self.assertRaises(ToolError):
            server.apply_channel_sends([server.SendSetting(channel=3, target="MT", number=1, level_db=0.0)], source="stereo")
        with self.assertRaises(ToolError):
            server.get_channel_sends(49, source="bus")

    def test_bus_tools(self):
        self.assertEqual(len(server.get_buses()), 48)
        change = [server.BusSetting(bus=5, name="Wedge 5", fader_db=-3.0, delay_on=True, delay_ms=12.5, eq_order="DYN1>EQ")]
        self.assertTrue(server.apply_buses(change, preview=True)["preview"])
        self.assertEqual(server.get_buses(5)[0]["name"], "MX 5")
        done = server.apply_buses(change)
        self.assertEqual((len(done["result"]), done["result"][0]["status"]), (5, "confirmed"))
        self.assertEqual(server.get_buses(5)[0], {"bus": 5, "name": "Wedge 5", "color": "Orange", "icon": "Blank", "fader_db": -3.0, "fader_on": True, "delay_on": True, "delay_ms": 12.5, "eq_order": "DYN1>EQ"})
        eq = [server.ChEqBand(kind="band", channel=5, band=8, freq_hz=9000.0, gain_db=-2.5), server.ChEqFilter(kind="hpf", channel=5, on=True, freq_hz=60.0)]
        self.assertEqual(server.apply_bus_eq(eq)["result"][0]["status"], "confirmed")
        row = server.get_bus_eq(5)
        self.assertEqual((row["bus"], row["bands"][7]["freq_hz"], row["bands"][7]["gain_db"], row["hpf"]["freq_hz"], len(row["bands"])), (5, 9000.0, -2.5, 60.0, 8))
        with self.assertRaises(ToolError):
            server.apply_buses([server.BusSetting(bus=5, delay_ms=2000.0)])
        with self.assertRaises(ToolError):
            server.apply_bus_eq([server.ChEqBand(kind="band", channel=49, band=1, gain_db=0.0)])

    def test_bus_setup_tools(self):
        self.assertEqual(server.get_bus_setup()[1], {"pair": 3, "signal_type": "MONO_X2", "relation": [0, 0], "bus_type": "VARI", "pan_link": False})
        setup = [server.BusSetupSetting(pair=3, signal_type="STEREO")]
        self.assertTrue(server.apply_bus_setup(setup, preview=True)["preview"])
        self.assertEqual(server.get_bus_setup()[1]["signal_type"], "MONO_X2")
        done = server.apply_bus_setup(setup)
        self.assertEqual(len(done["result"]), 6)
        self.assertEqual(server.get_bus_setup()[1]["signal_type"], "STEREO")
        with self.assertRaises(ToolError):
            server.apply_bus_setup([server.BusSetupSetting(pair=3, bus_type="FIXED")])  # FIXED needs a Mono x2 pair
        with self.assertRaises(ToolError):
            server.apply_bus_setup([server.BusSetupSetting(pair=4, signal_type="STEREO")])
        self.assertEqual(server.get_bus_setup("matrix")[0]["signal_type"], "MONO_X2")

    def test_automixer_tools(self):
        change = [server.AutomixerSlot(channel=2, weight_db=-4.5, group="b")]
        self.assertTrue(server.apply_automixer(change, preview=True)["preview"])
        self.assertEqual(server.get_automixer()["slots"], [])
        done = server.apply_automixer(change, groups=[server.AutomixerGroup(group="b", mute=True)], meter="input")
        self.assertEqual({row["status"] for row in done["result"]}, {"confirmed"})
        got = server.get_automixer()
        self.assertEqual((got["meter"], got["groups"][1], got["slots"][0]["channel"], got["slots"][0]["weight_db"]),
                         ("input", {"group": "b", "override": False, "mute": True}, 2, -4.5))
        with self.assertRaises(ToolError):
            server.apply_automixer([server.AutomixerSlot(slot=65, group="a")])
        with self.assertRaises(ValueError):
            server.AutomixerSlot(slot=1, bypass=True)

    def test_to_stereo_tools(self):
        self.assertEqual(server.get_to_stereo(1)[0], {"number": 1, "st_a": True, "st_b": False, "mode": "ST", "to_lcr": False, "csr": 50, "pan": 0})
        change = [server.ToStereoSetting(number=2, mode="LCR", csr=60, to_lcr=True)]
        self.assertTrue(server.apply_to_stereo(change, preview=True)["preview"])
        self.assertEqual(server.get_to_stereo(2)[0]["mode"], "ST")
        done = server.apply_to_stereo(change)
        self.assertEqual((len(done["result"]), done["result"][0]["status"]), (3, "confirmed"))
        self.assertEqual(server.get_to_stereo(2)[0], {"number": 2, "st_a": True, "st_b": False, "mode": "LCR", "to_lcr": True, "csr": 60, "pan": 0})
        self.assertEqual(server.apply_to_stereo([server.ToStereoSetting(number=1, point="PRE_DELAY")], source="bus")["result"][0]["after"], 80)
        self.assertEqual(server.get_to_stereo(1, "bus")[0]["point"], "PRE_DELAY")
        with self.assertRaises(ToolError):
            server.apply_to_stereo([server.ToStereoSetting(number=1, point="PRE_DELAY")])
        with self.assertRaises(ToolError):
            server.apply_to_stereo([server.ToStereoSetting(number=1, csr=101)])
        with self.assertRaises(ValueError):
            server.ToStereoSetting(number=1, foo=1)

    def test_insert_tools(self):
        self.assertEqual(server.get_insert(1)[0]["point"], "PRE_DYN1")
        change = [server.InsertSetting(number=1, on=True, point="PRE_FADER", slots={"A": {"rack": "premium", "slot": 1, "side": "A"}, "B": {"rack": "fx", "slot": 8, "side": "A"}})]
        self.assertTrue(server.apply_insert(change, preview=True)["preview"])
        self.assertEqual(server.get_insert(1)[0]["on"], False)
        done = server.apply_insert(change)
        self.assertEqual(len(done["result"]), 6)  # on, point, two slots and the two rack inputs
        row = server.get_insert(1)[0]
        self.assertEqual((row["on"], row["point"], row["slots"]["A"]["raw"], row["slots"]["B"]["slot"]), (True, "PRE_FADER", 0x6600000, 8))
        self.assertEqual(len(server.get_insert(source="bus")), 48)
        with self.assertRaises(ToolError):
            server.apply_insert([server.InsertSetting(number=1, slots={"A": {"rack": "premium", "slot": 17, "side": "A"}})])
        with self.assertRaises(ToolError):
            server.apply_insert([server.InsertSetting(number=5, point="PRE_FADER")], source="bus")
        self.assertIn("is empty", server.apply_insert([server.InsertSetting(number=2, slots={"A": {"rack": "premium", "unit": "d", "slot": 3, "side": "A"}})])["warnings"][0])
        server.apply_fx_returns([server.FxReturn(channel=61, fx=1, side="B")])
        self.assertEqual(server.get_fx_returns(), [{"channel": 61, "bank": "A", "fx": 1, "side": "B"}])
        with self.assertRaises(ToolError):
            server.apply_fx_returns([server.FxReturn(channel=121, fx=1)])

    def test_matrix_and_stereo_tools(self):
        self.assertEqual((len(server.get_buses(target="matrix")), len(server.get_buses(target="stereo"))), (12, 2))
        done = server.apply_buses([server.BusSetting(bus=2, name="Main B", fader_db=-6.0, balance=-10)], target="stereo")
        self.assertEqual((len(done["result"]), done["result"][0]["status"]), (6, "confirmed"))  # three fields on each of the L and R entries
        self.assertEqual(server.get_buses(2, "stereo")[0], {"bus": 2, "name": "Main B", "color": "Orange", "icon": "Blank", "fader_db": -6.0, "fader_on": True, "delay_on": False, "delay_ms": 0.0,
                                                           "eq_order": "EQ>DYN1", "balance": -10, "mono": False})
        server.apply_bus_eq([server.ChEqBand(kind="band", channel=1, band=8, freq_hz=9000.0, gain_db=-2.5)], target="stereo")
        self.assertEqual(server.get_bus_eq(1, target="stereo")["bands"][7]["gain_db"], -2.5)
        server.apply_buses([server.BusSetting(bus=12, name="Sub", delay_on=True, delay_ms=5.0)], target="matrix")
        self.assertEqual(server.get_buses(12, "matrix")[0]["name"], "Sub")
        server.apply_bus_eq([server.ChEqBand(kind="band", channel=12, band=1, gain_db=3.0)], target="matrix")
        self.assertEqual(server.get_bus_eq(12, target="matrix")["bands"][0]["gain_db"], 3.0)
        with self.assertRaises(ToolError):
            server.apply_buses([server.BusSetting(bus=1, balance=5)], target="matrix")
        with self.assertRaises(ToolError):
            server.apply_buses([server.BusSetting(bus=3, fader_db=0.0)], target="stereo")

    def test_group_tools(self):
        self.assertEqual((len(server.get_groups()), len(server.get_groups("mute"))), (24, 12))
        change = [server.DcaSetting(kind="dca", number=3, name="Drums", fader_db=-6.0, mute_target="PRE_POST"), server.MuteGroupSetting(kind="mute", number=2, name="Vocals"),
                  server.AssignSetting(kind="assign", group="dca", number=3, member="CH", index=1, assigned=True),
                  server.AssignSetting(kind="assign", group="dca", number=3, member="ST", index=1, assigned=True),
                  server.AssignSetting(kind="assign", group="mute", number=2, member="MX", index=5, assigned=True)]
        self.assertTrue(server.apply_groups(change, preview=True)["preview"])
        self.assertEqual(server.get_groups()[2]["members"], [])
        done = server.apply_groups(change)
        self.assertEqual((len(done["result"]), done["result"][0]["status"]), (8, "confirmed"))  # name, fader, target, CH1, ST A L and R, mute name, MX5
        self.assertEqual(server.get_groups()[2], {"number": 3, "name": "Drums", "members": ["CH1", "ST A"], "color": "Yellow", "icon": "Blank", "fader_db": -6.0, "mute_target": "PRE_POST"})
        self.assertEqual(server.get_groups("mute")[1], {"number": 2, "name": "Vocals", "members": ["MX5"]})
        server.apply_groups([server.AssignSetting(kind="assign", group="dca", number=3, member="CH", index=1, assigned=False)])
        self.assertEqual(server.get_groups()[2]["members"], ["ST A"])
        for bad in (server.DcaSetting(kind="dca", number=25, name="x"), server.DcaSetting(kind="dca", number=1, fader_db=11.0), server.MuteGroupSetting(kind="mute", number=13, name="x"),
                    server.AssignSetting(kind="assign", group="mute", number=13, member="CH", index=1, assigned=True), server.AssignSetting(kind="assign", group="dca", number=1, member="ST", index=3, assigned=True)):
            with self.assertRaises(ToolError):
                server.apply_groups([bad])

    def test_dynamics_tools(self):
        self.assertEqual(server.get_dynamics(1)["type"], "Gate")
        change = [server.DynamicsSetting(number=2, type="Comp 260", on=True, mix_balance=60, params={"threshold_db": -12.0, "ratio": 4.0, "release_ms": 200.0}),
                  server.DynamicsSetting(number=2, dyn=2, bank="B", type="De-Esser", params={"freq_hz": 7000.0, "filter": "H.SHELF"})]
        self.assertTrue(server.apply_dynamics(change, preview=True)["preview"])
        self.assertEqual(server.get_dynamics(2)["on"], False)
        done = server.apply_dynamics(change)
        self.assertEqual(done["result"][0]["status"], "confirmed")
        row = server.get_dynamics(2)
        self.assertEqual((row["type"], row["on"], row["mix_balance"], row["params"]["threshold_db"], row["params"]["ratio"], row["params"]["release_ms"], row["params"]["knee"]),
                         ("Comp 260", True, 60, -12.0, 4.0, 200.0, 2))
        self.assertEqual(server.get_dynamics(2, 2, "B")["params"], {"threshold_db": -25.0, "freq_hz": 7000.0, "q": 3.2, "filter": "H.SHELF"})
        server.apply_dynamics([server.DynamicsSetting(number=1, type="Gate", params={"range_db": "-inf", "hold_ms": 20.0}, active_bank="B")], target="stereo")
        self.assertEqual(server.get_dynamics(1, target="stereo")["params"]["range_db"], "-inf")
        self.assertEqual(server.get_dynamics(1, target="stereo")["active_bank"], "B")
        server.apply_dynamics([server.DynamicsSetting(number=3, type="Ducking", params={"threshold_db": -30.0})], target="bus")
        self.assertEqual(server.get_dynamics(3, target="bus")["type"], "Ducking")
        server.apply_dynamics([server.DynamicsSetting(number=4, type="FET Limiter", params={"input_db": -12.0, "ratio": "ALL", "io_link": True}),
                               server.DynamicsSetting(number=4, bank="B", type="Diode Bridge Comp", params={"ratio": 12, "recovery": "auto2"}, key_in=server.KeyInSetting(source="OTHER_PRE_DYN1", channel=2, filter="BPF", freq_hz=500.0, q=2.0),
                                                      ext_patch=server.ExtPatch(ext=1, source={"kind": "omni_in", "port": 9}))])
        fet = server.get_dynamics(4)
        self.assertEqual((fet["type"], fet["params"]["input_db"], fet["params"]["ratio"], fet["params"]["io_link"]), ("FET Limiter", -12.0, "ALL", True))
        diode = server.get_dynamics(4, bank="B")
        self.assertEqual((diode["params"]["ratio"], diode["params"]["recovery"], diode["key_in"]["channel"], diode["key_in"]["q"], diode["ext_patches"][0]["port"]), (12, "auto2", 2, 2.0, 9))
        for bad in (server.DynamicsSetting(number=2, params={"hold_ms": 5.0}), server.DynamicsSetting(number=2, type="FET Limiter", params={"input_db": 1.0}),
                    server.DynamicsSetting(number=2, type="Gate", key_in=server.KeyInSetting(source="MIX_OUT")), server.DynamicsSetting(number=2, type="Comp 260", params={"ratio": 101.0}),
                    server.DynamicsSetting(number=2, dyn=3, type="Gate"), server.DynamicsSetting(number=2, type="Gate", mix_balance=101), server.DynamicsSetting(number=2)):
            with self.assertRaises(ToolError):
                server.apply_dynamics([bad])
        with self.assertRaises(ToolError):
            server.apply_dynamics([server.DynamicsSetting(number=1, dyn=2, type="Gate")], target="bus")

    def test_copy_blocks_from_show(self):
        donor = ROOT / "fixtures" / "local" / "p1-library.dmxf"
        block = [server.Block(section="Mixing", path="InputChannel[0]")]
        self.assertEqual(server.copy_blocks_from_show(str(donor), block, preview=True)["applied_batches"], 0)
        server.copy_blocks_from_show(str(donor), block)
        self.assertEqual(server.get_channels(1, 1)[0]["name"], "P1NAME01")
        with self.assertRaises(ToolError):
            server.copy_blocks_from_show(str(donor), [server.Block(section="Nope", path="X")])

    def test_schema_rejects_unknown_fields_and_wrong_types(self):
        for bad in ({"channel": 1, "parameter": "name", "value": "x", "extra": 1},
                    {"channel": "1", "parameter": "name", "value": "x"},
                    {"channel": 1, "parameter": "gain", "value": 1}):
            with self.assertRaises(ValueError):
                server.Change(**bad)


@unittest.skipUnless(server and BASE.is_file(), "mcp package or local fixtures missing")
class StdioTests(unittest.TestCase):
    def test_channel_input_tools(self):
        change = [server.ChannelInputSetting(channel=2, polarity=True, gain_db=-5.2, delay_on=True, delay_ms=12.5)]
        self.assertTrue(server.apply_channel_input(change, preview=True)["preview"])
        self.assertEqual(server.get_channel_input(2)[0]["gain_db"], 0.0)
        done = server.apply_channel_input(change)
        self.assertEqual({r["status"] for r in done["result"]}, {"confirmed"})
        self.assertEqual(server.get_channel_input(2)[0], {"channel": 2, "polarity": True, "gain_db": -5.2, "delay_on": True, "delay_ms": 12.5, "delay_point": "PRE_FADER",
                                                          "partner": None, "gain_gang": False, "delay_gang": False})
        with self.assertRaises(ToolError):
            server.apply_channel_input([server.ChannelInputSetting(channel=1, gain_db=25)])
        with self.assertRaises(ValueError):
            server.ChannelInputSetting(channel=1, foo=1)

    def test_tools_over_a_real_stdio_process(self):
        async def run(target):
            params = StdioServerParameters(command=sys.executable, args=["-B", "-m", "dm_editor_mcp.server"], cwd=str(ROOT))
            async with Client(params) as client:
                names = {tool.name for tool in (await client.list_tools()).tools}
                await client.call_tool("open_show", {"path": str(BASE)})
                preview = await client.call_tool("preview_changes", {"changes": CHANGES})
                bad = await client.call_tool("apply_changes", {"changes": [{"channel": 999, "parameter": "name", "value": "x"}]})
                await client.call_tool("apply_changes", {"changes": CHANGES})
                saved = await client.call_tool("save_show_as", {"destination": target})
                return names, preview, bad, saved

        with TemporaryDirectory() as tmp:
            names, preview, bad, saved = asyncio.run(run(str(Path(tmp) / "stdio.dmxf")))
            self.assertEqual(names, {"open_show", "get_show_info", "get_capabilities", "get_channels", "validate_show",
                                     "preview_changes", "apply_changes", "rollback_changes", "save_show_as",
                                     "list_sections", "describe_schema", "read_fields", "apply_field_changes",
                                     "apply_output_patches", "get_sub_in", "apply_sub_in", "copy_blocks_from_show", "list_rack_modules", "get_racks",
                                     "apply_rack_slots", "get_rack_key_in", "apply_rack_key_in", "list_rack_parameters", "get_rack_parameters", "apply_rack_parameters", "list_fx_modules", "get_fx", "apply_fx_slots", "list_fx_parameters", "get_fx_parameters", "apply_fx_parameters", "get_plugin_switches", "apply_plugin_switches", "get_tap_tempo", "apply_tap_tempo", "list_eq_modules", "get_eq", "apply_eq_slots", "get_eq_settings", "apply_eq_settings",
                                     "list_dante_devices", "get_dante", "apply_dante_devices", "apply_dante_setup", "get_dante_headamp", "apply_dante_headamp", "get_channel_eq", "apply_channel_eq", "get_channel_sends", "apply_channel_sends", "get_buses", "apply_buses", "get_bus_setup", "apply_bus_setup", "get_bus_eq", "apply_bus_eq", "get_groups", "apply_groups", "list_input_presets", "store_input_preset", "recall_input_preset", "rename_input_preset", "delete_input_preset", "list_rack_presets", "store_rack_preset", "recall_rack_preset", "rename_rack_preset", "delete_rack_preset", "get_scenes", "recall_scene", "store_scene", "update_scene", "rename_scene", "delete_scene", "protect_scene", "duplicate_scene", "renumber_scene", "get_fade", "set_fade", "get_recall_safe", "set_recall_safe", "get_focus", "set_focus", "get_dynamics", "apply_dynamics", "get_to_stereo", "apply_to_stereo", "get_insert", "apply_insert", "get_fx_returns", "apply_fx_returns", "get_channel_input", "apply_channel_input", "get_delay_scale", "apply_delay_scale", "get_custom_fader_banks", "apply_custom_fader_banks", "get_user_defined_keys", "list_user_defined_key_functions", "apply_user_defined_keys", "edit_stereo_pair", "get_automixer", "apply_automixer", "get_build_guide"})
            self.assertFalse(preview.is_error)
            self.assertTrue(bad.is_error)
            self.assertIn("between 1 and 120", bad.content[0].text)
            self.assertFalse(saved.is_error)
            self.assertTrue((Path(tmp) / "stdio.dmxf").is_file())

    @unittest.skipUnless((ROOT / "fixtures" / "local" / "m452-tostereo-pre.dmxf").is_file(), "Local m452 show missing")
    def test_input_preset_tools_over_stdio(self):
        async def run(tmp):
            params = StdioServerParameters(command=sys.executable, args=["-B", "-m", "dm_editor_mcp.server"], cwd=str(ROOT))
            async with Client(params) as client:
                async def ok(name, args):
                    result = await client.call_tool(name, args)
                    self.assertFalse(result.is_error, result.content)
                    return result.structured_content
                titles = lambda got: [(p["number"], p["title"]) for p in got["presets"]]
                await ok("open_show", {"path": str(ROOT / "fixtures" / "local" / "m452-tostereo-pre.dmxf")})
                await ok("store_input_preset", {"channel": 1, "title": "Git", "preview": True})
                self.assertEqual(titles(await ok("list_input_presets", {})), [])
                await ok("store_input_preset", {"channel": 1, "title": "Git"})
                await ok("store_input_preset", {"channel": 2, "title": "Vox", "focus": ["eq"]})
                await ok("rename_input_preset", {"number": 2, "title": "Voc"})
                await ok("recall_input_preset", {"number": 1, "channel": 3})
                bad = await client.call_tool("recall_input_preset", {"number": 9, "channel": 3})
                self.assertTrue(bad.is_error)
                self.assertIn("no user input preset 9", bad.content[0].text)
                await ok("delete_input_preset", {"number": 2})
                await ok("rollback_changes", {})
                await ok("delete_input_preset", {"number": 1})
                target = str(Path(tmp) / "presets.dmxf")
                await ok("save_show_as", {"destination": target})
                await ok("open_show", {"path": target})
                self.assertIsInstance(titles(await ok("list_input_presets", {})), list)
        with TemporaryDirectory() as tmp:
            asyncio.run(run(tmp))

    def test_rack_preset_tools_over_stdio(self):
        async def run(tmp):
            params = StdioServerParameters(command=sys.executable, args=["-B", "-m", "dm_editor_mcp.server"], cwd=str(ROOT))
            async with Client(params) as client:
                async def ok(name, args):
                    result = await client.call_tool(name, args)
                    self.assertFalse(result.is_error, result.content)
                    return result.structured_content
                titles = lambda got: [(p["number"], p["title"]) for p in got["presets"]]
                await ok("open_show", {"path": str(ROOT / "fixtures" / "local" / "m482-peqfx-one.dmxf")})
                await ok("store_rack_preset", {"library": "peq", "slot": 1, "title": "Git", "preview": True})
                self.assertEqual(len(titles(await ok("list_rack_presets", {"library": "peq"}))), 2)
                await ok("store_rack_preset", {"library": "peq", "slot": 1, "title": "Git"})
                await ok("rename_rack_preset", {"library": "peq", "number": 3, "title": "Gitarre"})
                await ok("recall_rack_preset", {"library": "peq", "number": 3, "slot": 8, "side": "B"})
                await ok("recall_rack_preset", {"library": "fx", "number": 1, "slot": 4})
                bad = await client.call_tool("recall_rack_preset", {"library": "fx", "number": 9, "slot": 4})
                self.assertTrue(bad.is_error)
                self.assertIn("no user FX preset 9", bad.content[0].text)
                await ok("delete_rack_preset", {"library": "peq", "number": 3})
                target = str(Path(tmp) / "rack-presets.dmxf")
                await ok("save_show_as", {"destination": target})
                await ok("open_show", {"path": target})
                self.assertEqual(len(titles(await ok("list_rack_presets", {"library": "fx"}))), 3)
        with TemporaryDirectory() as tmp:
            asyncio.run(run(tmp))

    def test_store_scene_over_stdio(self):
        async def run(tmp):
            params = StdioServerParameters(command=sys.executable, args=["-B", "-m", "dm_editor_mcp.server"], cwd=str(ROOT))
            async with Client(params) as client:
                async def ok(name, args):
                    result = await client.call_tool(name, args)
                    self.assertFalse(result.is_error, result.content)
                    return result.structured_content
                stored = lambda got: [(s["number"], s["title"]) for s in got["scenes"]]
                await ok("open_show", {"path": str(BASE)})
                preview = await ok("store_scene", {"title": "SOUNDCHK", "preview": True})
                self.assertEqual((preview["stored"], stored(await ok("get_scenes", {}))), ("1.00", []))
                await ok("store_scene", {"title": "SOUNDCHK"})
                await ok("apply_changes", {"changes": [{"channel": 1, "parameter": "name", "value": "Kick"}]})
                await ok("store_scene", {"title": "SHOW", "comment": "with Kick"})
                bad = await client.call_tool("store_scene", {"title": "AGAIN", "number": "2.00"})
                self.assertTrue(bad.is_error)
                self.assertIn("update_scene", bad.content[0].text)
                await ok("protect_scene", {"number": "1.00"})
                for name, args in (("delete_scene", {"number": "1.00"}), ("update_scene", {"number": "1.00"}),
                                   ("rename_scene", {"number": "1.00", "title": "X"}), ("delete_scene", {"number": "9.00"})):
                    refused = await client.call_tool(name, args)
                    self.assertTrue(refused.is_error, name)
                await ok("protect_scene", {"number": "1.00", "protect": False})
                await ok("set_focus", {"number": "1.00", "focus_on": True,
                                       "objects": [{"target": "input", "number": 1, "parameters": ["eq"]}]})
                await ok("get_focus", {"number": "1.00"})
                await ok("set_focus", {"number": "1.00", "focus_on": False,
                                       "objects": [{"target": "input", "number": 1, "parameters": []}]})
                await ok("duplicate_scene", {"number": "1.00", "new_number": "1.50", "preview": True})
                await ok("renumber_scene", {"number": "2.00", "new_number": "8.5", "preview": True})
                await ok("set_fade", {"number": "1.00", "fade_on": True, "seconds": 2.5, "channels": {"input": [1]}, "preview": True})
                self.assertEqual((await ok("get_fade", {"number": "1.00"}))["seconds"], 0)
                await ok("set_recall_safe", {"objects": [{"target": "input", "number": 1, "on": True}], "preview": True})
                await ok("get_recall_safe", {})
                await ok("rename_scene", {"number": "2.00", "title": "SET TWO"})
                await ok("update_scene", {"number": "2.00"})
                await ok("delete_scene", {"number": "2.00"})
                self.assertEqual(stored(await ok("get_scenes", {})), [("1.00", "SOUNDCHK")])
                await ok("rollback_changes", {"steps": 5})
                self.assertEqual(stored(await ok("get_scenes", {})), [("1.00", "SOUNDCHK"), ("2.00", "SHOW")])
                await ok("store_scene", {"title": "EXTRA"})
                await ok("rollback_changes", {})
                target = str(Path(tmp) / "scenes.dmxf")
                await ok("save_show_as", {"destination": target})
                await ok("open_show", {"path": target})
                self.assertEqual(stored(await ok("get_scenes", {})), [("1.00", "SOUNDCHK"), ("2.00", "SHOW")])
                await ok("recall_scene", {"number": "1.00"})
                first = await ok("get_channels", {"first": 1, "last": 1})
                await ok("recall_scene", {"number": "2.00"})
                return first, await ok("get_channels", {"first": 1, "last": 1})

        with TemporaryDirectory() as tmp:
            first, second = asyncio.run(run(tmp))
        name = lambda got: got["result"][0]["name"]
        self.assertEqual((name(first), name(second)), ("ch 1", "Kick"))

    def test_stereo_over_stdio(self):
        fixture = ROOT / "fixtures" / "local"
        start = fixture / "sp2-r5.dmxf"
        if not all((fixture / n).is_file() for n in ("sp2-r5.dmxf", "sp2-lib-break.dmxf", "sp2-lib-cross.dmxf")):
            self.skipTest("Local stereo fixtures missing")

        async def run(tmp):
            params = StdioServerParameters(command=sys.executable, args=["-B", "-m", "dm_editor_mcp.server"], cwd=str(ROOT))
            async with Client(params) as client:
                async def ok(name, args):
                    result = await client.call_tool(name, args)
                    self.assertFalse(result.is_error, result.content)
                    return result
                await ok("open_show", {"path": str(start)})
                args = {"source": 9, "partner": 10, "paired": False}
                preview = await ok("edit_stereo_pair", args)
                rows = preview.structured_content["result"]
                self.assertTrue(rows)
                self.assertEqual({(r["channel"], r["before"], r["after"]) for r in rows if r["field"] == "Pan"},
                                 {(9, 5, 0), (10, 5, 0)})
                untouched = str(Path(tmp) / "untouched.dmxf")
                await ok("save_show_as", {"destination": untouched})
                self.assertEqual(Path(untouched).read_bytes(), start.read_bytes())
                await ok("edit_stereo_pair", {**args, "preview": False})
                first = str(Path(tmp) / "break.dmxf")
                await ok("save_show_as", {"destination": first})
                self.assertEqual(Path(first).read_bytes(), (fixture / "sp2-lib-break.dmxf").read_bytes())
                self.assertTrue((await client.call_tool("edit_stereo_pair", {"source": 10, "partner": 11, "paired": True, "preview": False})).is_error)
                await ok("rollback_changes", {})
                restored = str(Path(tmp) / "restored.dmxf")
                await ok("save_show_as", {"destination": restored})
                self.assertEqual(Path(restored).read_bytes(), start.read_bytes())
                applied = await ok("edit_stereo_pair", {**args, "preview": False})
                self.assertEqual(preview.structured_content.get("result"), applied.structured_content.get("result"))
                await ok("edit_stereo_pair", {"source": 11, "partner": 12, "paired": False, "preview": False})
                pair_args = {"source": 10, "partner": 11, "paired": True}
                pair_preview = await ok("edit_stereo_pair", pair_args)
                pair_rows = pair_preview.structured_content["result"]
                self.assertTrue(pair_rows)
                self.assertEqual({(r["channel"], r["after"]) for r in pair_rows if r["field"] == "Relation"},
                                 {(10, 128), (11, 1)})
                self.assertIn((11, -500, 390), [(r["channel"], r["before"], r["after"]) for r in pair_rows
                                               if r["path"].endswith("/Fader[0]") and r["field"] == "Level"])
                pair_apply = await ok("edit_stereo_pair", {**pair_args, "preview": False})
                self.assertEqual(pair_rows, pair_apply.structured_content["result"])
                cross = str(Path(tmp) / "cross.dmxf")
                await ok("save_show_as", {"destination": cross})
                self.assertEqual(Path(cross).read_bytes(), (fixture / "sp2-lib-cross.dmxf").read_bytes())
                await ok("open_show", {"path": cross})
                reopened = str(Path(tmp) / "reopened.dmxf")
                await ok("save_show_as", {"destination": reopened})
                self.assertEqual(Path(reopened).read_bytes(), Path(cross).read_bytes())

        with TemporaryDirectory() as tmp:
            asyncio.run(run(tmp))


if __name__ == "__main__":
    unittest.main()
