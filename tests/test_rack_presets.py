"""PEQ and FX rack library presets (m479: stored by DM Editor 2.0.0, m480: after three FX recalls in the Editor)."""

import unittest

from dm_editor_mcp import rack_presets
from dm_editor_mcp.scenes import _entries, _read

from tests.test_presets import FIXTURES, show

NEEDED = ("m478-peqfx-src", "m479-peqfx-stored", "m480-peqfx-recalled")


def current(value, section):
    _, inner, sections = next(e for e in _entries(value, "Current") if e[0].name.endswith(".bup"))
    return inner, sections[section]


def block(value, section, path):
    inner, found = current(value, section)
    start, size = found.locate_block(path)
    return inner.data[start:start + size]


def fx_values(value, slot):
    inner, section = current(value, "FX")
    param = (("FX", slot - 1), ("Param", 0))
    return ([_read(inner, section, param, name) for name in ("PluginName", "LibraryName", "SlotSize")]
            + [section.locate_field(param + (("Bank", 0),), "Value", k)[0].read(inner.data) for k in range(64)])


def eq_parts(value, slot, side="A"):
    base = (("GEQRack2", slot - 1), ("AB", "AB".index(side)))
    return [block(value, "Mixing", base + ((name, 0),)) for name in ("HPF", "LPF", "PEQ")] + [
        block(value, "Mixing", base + (("NotchFilter", k),)) for k in range(4)]


@unittest.skipUnless(all((FIXTURES / f"{n}.dmxf").is_file() for n in NEEDED), "private fixtures")
class RackPresetTests(unittest.TestCase):
    def test_listing_of_editor_presets(self):
        stored = show("m479-peqfx-stored")
        (peq,), (fx,) = rack_presets.listing(stored, "peq"), rack_presets.listing(stored, "fx")
        self.assertEqual((1, "Initial Data", "8BandPEQ"), (peq["number"], peq["title"], peq["module"]))
        self.assertEqual((1, "Initial Data", "Echo"), (fx["number"], fx["title"], fx["module"]))

    def test_recall_matches_the_editor(self):
        stored, edited = show("m479-peqfx-stored"), show("m480-peqfx-recalled")
        for slot in (3, 4):
            result, entry = rack_presets.recall(stored, "fx", 1, slot)
            self.assertEqual(fx_values(edited, slot), fx_values(result, slot), slot)
        self.assertEqual("Symphonic", entry["replaced_module"])
        # EQ 4 side A of m479 is the Editor's own recall of the PEQ preset.
        result, _ = rack_presets.recall(stored, "peq", 1, 5)
        self.assertEqual(eq_parts(stored, 4), eq_parts(result, 5))
        self.assertEqual(eq_parts(stored, 5, "B"), eq_parts(result, 5, "B"))

    def test_store_reproduces_the_editor_presets(self):
        source = show("m479-peqfx-stored")
        for library, slot in (("peq", 1), ("fx", 1)):
            result, entry = rack_presets.store(source, library, slot, "Kopie")
            self.assertEqual(2, entry["stored"])
            target = 6 if library == "peq" else 2
            if library == "peq":
                recalled, _ = rack_presets.recall(result, library, 2, target, "B")
                self.assertEqual(eq_parts(source, 1), eq_parts(recalled, target, "B"))
                self.assertEqual(eq_parts(source, target), eq_parts(recalled, target))
            else:
                recalled, _ = rack_presets.recall(result, library, 2, target)
                self.assertEqual([v for v in fx_values(source, 1) if v != "Initial Data"],
                                 [v for v in fx_values(recalled, 2) if v != "Kopie"])
                self.assertEqual("Kopie", fx_values(result, 1)[1])

    @unittest.skipUnless((FIXTURES / "m483-peqfx-rt.dmxf").is_file(), "private fixtures")
    def test_library_presets_after_the_editor_roundtrip(self):
        """m482 holds presets written by this library; m483 is the Editor's save after recalling two of them."""
        built, edited = show("m482-peqfx-one"), show("m483-peqfx-rt")
        for library in ("peq", "fx"):
            self.assertEqual(rack_presets.listing(built, library), rack_presets.listing(edited, library))
        result, _ = rack_presets.recall(built, "fx", 1, 3)
        result, _ = rack_presets.recall(result, "peq", 1, 5)
        self.assertEqual(fx_values(edited, 3), fx_values(result, 3))
        self.assertEqual(eq_parts(edited, 5), eq_parts(result, 5))
        for path in ((("FX", 2),),):
            self.assertEqual(block(edited, "FX", path), block(result, "FX", path))

    def test_rename_delete_and_refusals(self):
        stored = show("m479-peqfx-stored")
        renamed, _ = rack_presets.rename(stored, "peq", 1, "Neu")
        self.assertEqual("Neu", rack_presets.listing(renamed, "peq")[0]["title"])
        deleted, _ = rack_presets.delete(stored, "fx", 1)
        self.assertEqual([], rack_presets.listing(deleted, "fx"))
        self.assertEqual(1, len(rack_presets.listing(deleted, "peq")))
        for call in (lambda: rack_presets.recall(stored, "peq", 1, 2),       # Flex15GEQ
                     lambda: rack_presets.recall(stored, "fx", 1, 9),        # empty FX slot
                     lambda: rack_presets.recall(stored, "fx", 2, 1),        # no such preset
                     lambda: rack_presets.store(stored, "fx", 1, "x", 1),    # number taken
                     lambda: rack_presets.store(stored, "fx", 1, "x", side="B"),
                     lambda: rack_presets.listing(stored, "geq")):
            with self.assertRaises(ValueError):
                call()


if __name__ == "__main__":
    unittest.main()
