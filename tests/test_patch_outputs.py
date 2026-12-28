"""Input patches to AES/USB/PY and output patches: library file (m221) and its DM Editor re-save (m222)."""

from pathlib import Path
import unittest

from dm_editor_mcp import InputEdit as E, InputParameter as P, InputSource as S, PortKind as K, ShowFile, fields
from dm_editor_mcp.compare import compare_shows


FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "local"
INPUTS = ((1, K.AES, 1), (2, K.AES, 4), (3, K.USB, 1), (4, K.USB, 32), (5, K.PY, 1), (6, K.PY, 64),
          (7, K.UNPATCHED, None), (33, K.OMNI, 5))
# m221 was built before the Editor showed that AES inputs are 0x1601000 and USB ends at 18. The file still holds
# the old codes, so these entries are written raw to reproduce it byte for byte.
LEGACY_INPUTS = {1: 0x1600000, 2: 0x1600003, 4: 0x1C0001F}
LEGACY_OUTPUTS = {("aes_in", 4): 0x1600003, ("usb_in", 32): 0x1C0001F}
# (point, port) -> source as the DM Editor listed it for m221 (recorder_out was not shown there).
OUTPUTS = {
    "dante_out": {1: ("matrix", 12), 2: ("stereo", 1), 3: ("ch_direct_out", 1), 4: ("ch_direct_out", 120),
                  5: ("omni_in", 1), 6: ("aes_in", 4), 7: ("usb_in", 32), 8: ("py_in", 64), 9: ("dante_in", 144),
                  10: ("unpatched", None), 144: ("mix", 48)},
    "aes_out": {1: ("mix", 48), 2: ("matrix", 1), 3: ("ch_direct_out", 1), 4: ("unpatched", None)},
    "usb_out": {1: ("mix", 1), 2: ("omni_in", 1), 3: ("ch_direct_out", 2), 32: ("matrix", 12)},
    "omni_out": {1: ("matrix", 1), 2: ("stereo", 3), 16: ("ch_direct_out", 120)},
    "py_out": {1: ("matrix", 1), 64: ("stereo", 4)},
    "recorder_out": {1: ("mix", 1), 2: ("matrix", 1)},
}


def build(show):
    show = show.edit_inputs(tuple(E(c, P.PATCH, S(kind, port)) for c, kind, port in INPUTS if c not in LEGACY_INPUTS))
    show = fields.edit_fields(show, [fields.FieldEdit("Mixing", f"InputChannel[{c - 1}]/InPatch[0]/Bank[0]", "Source", code)
                                     for c, code in LEGACY_INPUTS.items()])[0]
    counts = fields.output_counts(show)
    return fields.edit_fields(show, [fields.output_edit(
        point, port, {"kind": "raw", "code": LEGACY_OUTPUTS[kind, source]} if (kind, source) in LEGACY_OUTPUTS
        else {"kind": kind, "port": source}, counts) for point, ports in OUTPUTS.items() for port, (kind, source) in ports.items()])


# Monitor sources on DANTE 1-28 in the order the DM Editor listed them for m271, plus two out-of-range codes and two OMNI ports.
MONITOR = [(kind, port) for kind, count in (("cue", 4), ("monitor", 6), ("surround_cue", 6), ("surround_monitor", 12))
           for port in range(1, count + 1)]
# Insert sends as the DM Editor listed them on DANTE 19-36 of the probe file m270.
INSERTS = [("ins_ch", 1, "A"), ("ins_ch", 120, "D"), ("ins_mx", 48, "B"), ("ins_mt", 12, "C"), ("ins_st", 1, "A"),
           ("ins_st", 2, "B"), ("ins_st", 3, "C"), ("ins_st", 4, "D"), ("ins_cue", 1, None), ("ins_cue", 2, None),
           ("ins_cue", 3, None), ("ins_cue", 4, None), ("ins_mon", 1, None), ("ins_mon", 3, None), ("ins_mon", 4, None),
           ("ins_mon", 6, None), ("ins_phones", 1, None), ("ins_phones", 2, None)]


def build_monitor(show):
    counts = fields.output_counts(show)
    sources = [{"kind": kind, "port": port} for kind, port in MONITOR]
    sources += [{"kind": "raw", "code": code} for code in (0x5E00006, 0x600000C)]
    edits = [fields.output_edit("dante_out", i + 1, source, counts) for i, source in enumerate(sources)]
    edits += [fields.output_edit("omni_out", 1, {"kind": "monitor", "port": 1}, counts),
              fields.output_edit("omni_out", 2, {"kind": "cue", "port": 4}, counts)]
    return fields.edit_fields(show, edits)


class MonitorSourceTests(unittest.TestCase):
    def test_codes_round_trip_and_ports_are_bounded(self):
        for kind, port in MONITOR:
            decoded = fields.decode_source(fields.encode_source({"kind": kind, "port": port}))
            self.assertEqual((decoded["kind"], decoded["port"]), (kind, port))
        for kind, (_, indices) in fields.MONITOR_FAMILIES.items():
            for port in (0, len(indices) + 1, None):
                with self.assertRaises(ValueError):
                    fields.encode_source({"kind": kind, "port": port})


@unittest.skipUnless((FIXTURES / "m272-monitor-rt.dmxf").is_file(), "Local monitor source series is absent")
class MonitorFixtureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base, cls.library, cls.roundtrip, cls.probe = (ShowFile.open(FIXTURES / f"{name}.dmxf") for name in (
            "m220-patch-base", "m271-monitor-lib", "m272-monitor-rt", "m270-src-probe"))

    def test_library_batch_reproduces_the_stored_file(self):
        result, differences = build_monitor(self.base)
        self.assertEqual(result.to_bytes(), self.library.to_bytes())
        self.assertEqual({d.status for d in differences}, {"confirmed"})

    def test_editor_roundtrip_keeps_mixing_and_output_patches(self):
        self.assertFalse([d for d in compare_shows(self.library, self.roundtrip)
                          if d.path.endswith(("Mixing", "Processing"))])

    def test_editor_saved_insert_sends_on_outputs(self):
        rows = fields.read_fields(self.probe, "Processing", f"Dante/OutputPort[18:{18 + len(INSERTS)}]/Patch", "Source")
        self.assertEqual([(r["value"]["kind"], r["value"]["port"], r["value"].get("point")) for r in rows], INSERTS)


@unittest.skipUnless((FIXTURES / "m222-patch-rt.dmxf").is_file(), "Local output patch series is absent")
class PatchFixtureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base, cls.library, cls.roundtrip = (ShowFile.open(FIXTURES / f"{name}.dmxf") for name in (
            "m220-patch-base", "m221-patch-lib", "m222-patch-rt"))

    def test_library_batch_reproduces_the_stored_file(self):
        result, differences = build(self.base)
        self.assertEqual(result.to_bytes(), self.library.to_bytes())
        statuses = {d.path.split("[")[0]: d.status for d in differences}
        self.assertEqual(statuses.pop("Recorder"), "experimental")
        self.assertEqual(set(statuses.values()), {"confirmed"})

    def test_editor_roundtrip_keeps_mixing_and_output_patches(self):
        self.assertFalse([d for d in compare_shows(self.library, self.roundtrip)
                          if d.path.endswith(("Mixing", "Processing"))])


if __name__ == "__main__":
    unittest.main()
