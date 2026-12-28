"""Plug-in key in of DynamicEQ4: library file (m242) and its DM Editor re-save (m243), both built on m220."""

from pathlib import Path
import unittest

from dm_editor_mcp import ShowFile, fields, rack
from dm_editor_mcp.compare import compare_shows


FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "local"
MODULES = (("a", 1, "St"), ("a", 4, "Dual"), ("a", 7, "St"), ("a", 10, "Dual"), ("a", 13, "St"), ("b", 1, "Dual"), ("b", 4, "St"))


def source(kind, port=None, point=None):
    return {"kind": kind} | ({"port": port} if port else {}) | ({"point": point} if point else {})


# Every source kind of the Editor's "Key In" patch window at the highest port it offers, plus all four stereo sides.
KEYS = ((source("omni_in", 32), source("aes_in", 4)), (source("dante_in", 144), source("usb_in", 18)),
        (source("py_in", 64), source("ins_ch", 120, "A")), (source("mix", 48), source("matrix", 12)),
        (source("stereo", 1), source("stereo", 2)), (source("stereo", 3), source("stereo", 4)),
        (source("mix", 4), source("unpatched")))
# m242 was built while AES inputs were still written as 0x1600000+n. The Editor keeps that code, the reader now calls it raw.
KEPT = [(({"kind": "raw"} if left == source("aes_in", 4) else left), ({"kind": "raw"} if right == source("aes_in", 4) else right))
        for left, right in KEYS]


def apply(show, edits):
    return fields.edit_fields(show, edits, limit=8000)[0]


def build(show):
    show = apply(show, rack.plan(show, [{"rack": r, "slot": s, "module": f"DynamicEQ4 {kind}"} for r, s, kind in MODULES])[0])
    return apply(show, rack.key_in_edits(show, [{"rack": r, "slot": s, "key_l": left, "key_r": right}
                                                for (r, s, _), (left, right) in zip(MODULES, KEYS)])[0])


def read(show):
    return [tuple({k: v for k, v in unit[key].items() if k in ("kind", "port", "point")} for key in ("key_l", "key_r"))
            for unit in rack.key_ins(show)]


@unittest.skipUnless((FIXTURES / "m243-keyin-rt.dmxf").is_file(), "Local key in series is absent")
class KeyInFixtureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base, cls.library, cls.roundtrip = (ShowFile.open(FIXTURES / f"{name}.dmxf") for name in (
            "m220-patch-base", "m242-keyin-lib", "m243-keyin-rt"))

    def test_library_builds_what_the_editor_kept(self):
        self.assertEqual(read(build(self.base)), list(KEYS))
        self.assertEqual(read(self.library), KEPT)
        self.assertEqual(read(self.roundtrip), KEPT)
        self.assertEqual({d.part for d in compare_shows(self.library, self.roundtrip)}, {"save_metadata", "mms_values"})

    def test_rejects_what_the_editor_does_not_offer(self):
        for key in (source("usb_in", 19), source("ins_ch", 1, "B"), source("ch_direct_out", 1),
                    {"kind": "raw", "code": 1}, source("mix", 49)):
            with self.assertRaises(ValueError, msg=key):
                rack.key_in_edits(self.library, [{"rack": "a", "slot": 1, "key_l": key}])
        for item in ({"rack": "c", "slot": 1, "key_l": source("mix", 1)}, {"rack": "a", "slot": 1}):
            with self.assertRaises(ValueError, msg=item):
                rack.key_in_edits(self.library, [item])
