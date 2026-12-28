"""Sub In patches and attenuators and the Talkback output source: library file (m502) and its DM Editor re-save (m503)."""

from pathlib import Path
import unittest

from dm_editor_mcp import ShowFile, fields, sub_in
from dm_editor_mcp.compare import compare_shows


FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "local"


def item(target, number, kind=None, port=None, att=None):
    out = {"target": target, "number": number}
    if kind:
        out["source"] = {"kind": kind} if port is None else {"kind": kind, "port": port}
    if att is not None:
        out["att_db"] = att
    return out


ITEMS = [item("mix", 1, "omni_in", 1, 1.0), item("mix", 2, "omni_in", 32, -1.0), item("mix", 3, "aes_in", 4, 24.0),
         item("mix", 4, "dante_in", 144, -96.0), item("mix", 5, "usb_in", 18, -0.1), item("mix", 6, "py_in", 64, 0.3),
         item("mix", 7, "dante_in", 1, -9.6), item("mix", 8, att=10.5), item("mix", 48, "omni_in", 2),
         item("matrix", 1, "omni_in", 3, -3.5), item("matrix", 12, "omni_in", 4, -6.5),
         *(item("stereo", n, "omni_in", 4 + n, -1.5 * n) for n in range(1, 5)),
         *(item("cue", n, "omni_in", 8 + n, -0.5 * n) for n in range(1, 5))]
TALKBACK = (("omni_out", 2), ("dante_out", 1))


def build(show):
    edits = sub_in.edits(ITEMS)
    counts = fields.output_counts(show)
    edits += [fields.output_edit(point, port, {"kind": "talkback", "port": 1}, counts) for point, port in TALKBACK]
    return fields.edit_fields(show, edits)


class SubInValueTests(unittest.TestCase):
    def test_rejects_what_the_editor_does_not_offer(self):
        for bad in (item("surround_cue", 1, "omni_in", 1), item("mix", 49, att=0), item("cue", 5, att=0), item("mix", 1),
                    item("mix", 1, "mix", 1), item("mix", 1, att=24.1), item("mix", 1, att=-96.1), item("mix", 1, att=0.05),
                    item("mix", 1, "usb_in", 19), {**item("mix", 1, att=0), "gain": 1}):
            with self.assertRaises(ValueError, msg=bad):
                sub_in.edits([bad])

    def test_talkback_code(self):
        self.assertEqual(fields.encode_source({"kind": "talkback", "port": 1}), 0x5600000)
        self.assertEqual(fields.decode_source(0x5600000)["kind"], "talkback")


@unittest.skipUnless((FIXTURES / "m503-patchrest-rt.dmxf").is_file(), "Local patch rest fixtures missing")
class SubInRoundtripTests(unittest.TestCase):
    def test_library_reproduces_m502_and_is_confirmed(self):
        built, report = build(ShowFile.open(FIXTURES / "m220-patch-base.dmxf"))
        self.assertEqual({d.status for d in report}, {"confirmed"})
        self.assertEqual(compare_shows(built, ShowFile.open(FIXTURES / "m502-patchrest-lib.dmxf")), ())

    def test_editor_re_save_keeps_every_value(self):
        saved = ShowFile.open(FIXTURES / "m503-patchrest-rt.dmxf")
        for entry in ITEMS:
            got = sub_in.read(saved, entry["target"], entry["number"])
            if "source" in entry:
                self.assertEqual({k: got["source"][k] for k in entry["source"]}, entry["source"], entry)
            self.assertEqual(got["att_db"], entry.get("att_db", 0.0), entry)
        for point, port in TALKBACK:
            section, path = fields.OUTPUT_POINTS[point]
            value = fields.read_fields(saved, section, path.format(i=port - 1), "Source")[0]["value"]
            self.assertEqual(value["kind"], "talkback")


if __name__ == "__main__":
    unittest.main()
