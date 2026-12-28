"""Bus Setup, To Stereo and insert against the local DM Editor 2.0.0 series m64 to m66 (library file m65, Editor roundtrip m66)."""

from pathlib import Path
import unittest

from dm_editor_mcp import ShowFile, bus_setup as bs, fields as f, insert, to_stereo as ts
from dm_editor_mcp.compare import compare_shows

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "local"
mixing = lambda a, b: [d for d in compare_shows(a, b) if d.part == "mms_values" and d.path.endswith("1:Mixing")]
E = lambda p, fl, v: f.FieldEdit("Mixing", p, fl, v)


def build(base):
    statuses = []

    def step(show, edits, **kw):
        result, diffs = f.edit_fields(show, edits, **kw)
        statuses.extend(d.status for d in diffs)
        return result

    s = step(base, insert.edits(base, [{"number": 5, "on": True, "point": "PRE_FILTER", "slots": {"A": {"rack": "premium", "slot": 2, "side": "B"}, "B": {"rack": "fx", "slot": 1, "side": "A"},
                                                                                                "C": {"rack": "fx", "slot": 16, "side": "B"}, "D": {"rack": "premium", "slot": 16, "side": "A"}}},
                                       {"number": 6, "point": "POST_ON"}], "channel") + insert.edits(base, [{"number": 9, "on": True}], "bus"))
    s, _ = f.edit_fields(s, [E("Mix[9]/Insert", "Point", 100), E("Mix[10]/Insert", "Point", 120), E("Mix[11]/Insert", "Point", 30), E("Mix[12]/Insert", "Point", 60)])  # raw probes
    s = step(s, ts.edits(s, [{"number": 7, "mode": "LCR", "csr": 0, "to_lcr": True}, {"number": 8, "mode": "LCR", "csr": 100}, {"number": 9, "pan": 63}, {"number": 10, "pan": -63}], "channel")
             + ts.edits(s, [{"number": 13, "point": "PRE_FILTER", "st_a": True}, {"number": 14, "point": "PRE_PROC"}, {"number": 15, "point": "MID_PROC"}, {"number": 16, "point": "PRE_FADER"},
                            {"number": 17, "point": "POST_ON"}, {"number": 18, "pan": 63, "st_b": True}], "bus"), context="pan-link")
    s = step(s, bs.edits(s, [{"pair": 19, "signal_type": "STEREO"}, {"pair": 21, "bus_type": "FIXED"}, {"pair": 23, "signal_type": "STEREO", "pan_link": True}], "bus")
             + bs.edits(s, [{"pair": 5, "signal_type": "STEREO"}], "matrix"), limit=8000, context="pan-link")
    s = step(s, ts.edits(s, [{"number": 11, "pan": 40}], "channel") + ts.edits(s, [{"number": 19, "st_a": True, "pan": -30}], "bus"), context="pan-link")
    return s, statuses


@unittest.skipUnless((FIXTURES / "m66-setup-rt.dmxf").is_file(), "Local m64 to m66 series is absent")
class SetupRoundtripTests(unittest.TestCase):
    def test_typed_settings_reproduce_m65_and_the_editor_roundtrip_changes_no_mixing_byte(self):
        base, lib, rt = (ShowFile.open(FIXTURES / f"{n}.dmxf") for n in ("01-base", "m65-setup-lib", "m66-setup-rt"))
        result, statuses = build(base)
        self.assertEqual(set(statuses), {"confirmed"})
        # m65 was written before apply_insert patched the rack inputs like the Editor does: release them again
        sends = [E(path, "Source", 0) for path in ("PremiumRack[0]/Slot[1]/InputPort[1]/Patch", "PremiumRack[0]/Slot[15]/InputPort[0]/Patch",
                                                   "EffectRack/Slot[0]/InputPort[0]/Patch", "EffectRack/Slot[15]/InputPort[1]/Patch")]
        result, _ = f.edit_fields(result, sends)
        self.assertEqual(mixing(result, lib), [])
        self.assertEqual(mixing(lib, rt), [])
        self.assertEqual(insert.settings(rt, "channel", 5)[0]["slots"]["A"], {"rack": "premium", "slot": 2, "side": "B", "raw": 0x6600011, "unit": "a"})
        self.assertEqual(insert.settings(rt, "bus", 11)[0]["point"], "POST_ON")
        self.assertEqual(insert.settings(rt, "bus", 10)[0]["point"], 100)  # Pre Fader code is blank in the Editor for a bus
        self.assertEqual([r["point"] for r in ts.settings(rt, "bus")[12:17]], ["PRE_FILTER", "PRE_PROC", "MID_PROC", "PRE_FADER", "POST_ON"])
        self.assertEqual([f.read_fields(rt, "Mixing", f"InputChannel[{c}]/ToMix[{m}]", "Pan")[0]["value"] for c in (8, 9, 10) for m in (22, 23)], [63, 63, -63, -63, 40, 40])


if __name__ == "__main__":
    unittest.main()
