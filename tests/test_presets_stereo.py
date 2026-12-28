"""Stereo pair presets against the local DM Editor 2.0.0 files."""

import unittest

from dm_editor_mcp import presets

from tests.test_presets import FIXTURES, block, preset_payload, show

# m470 and m472 are library builds. An Editor save over them (same content as m471 and m473) makes them useless here.
OVERWRITTEN = "{} was saved over in the DM Editor; restore the library build"


def taken(source):
    return [p["number"] for p in presets.listing(source)]


@unittest.skipUnless((FIXTURES / "m477-stpreset-lib-rt.dmxf").is_file(), "Local m470-m477 preset series is absent")
class StereoPresetTests(unittest.TestCase):
    def test_library_store_equals_editor_store(self):
        editor = show("m473-stpreset-recalled")
        # m471/m473: pair 9/10 with 48V left, mono CH 5 with 48V, pair 13/14 with 48V on the right only.
        for number, channel, source, focus in ((11, 9, "m470-stpreset-src", ["dyn2"]),
                                               (11, 10, "m470-stpreset-src", ["dyn2"]),
                                               (10, 5, "m472-stpreset-targets", None),
                                               (9, 13, "m472-stpreset-targets", None)):
            with self.subTest(number=number, channel=channel):
                before = show(source)
                if number in taken(before):
                    self.skipTest(OVERWRITTEN.format(source))
                built, _ = presets.store(before, channel, "Snare Test", number=number, focus=focus)
                self.assertEqual(preset_payload(built, number), preset_payload(editor, number))

    def test_library_recall_equals_editor_recall(self):
        # m472 holds the targets and, from m471, the Editor's preset 11.
        result = show("m472-stpreset-targets")
        if 9 in taken(result):
            self.skipTest(OVERWRITTEN.format("m472-stpreset-targets"))
        for channel, focus in ((11, ["all"]), (3, ["eq"]), (7, ["dyn1"]), (8, ["dyn2"])):
            result, _ = presets.recall(result, 11, channel, focus=focus)
        editor = show("m475-stpreset-eq-saved")
        for channel in (3, 4, 7, 8, 11, 12):
            with self.subTest(channel=channel):
                self.assertEqual(block(result, channel), block(editor, channel))
        for port in (3, 7, 11, 12):
            a, b = (presets._current(x)[1]["Processing"] for x in (result, editor))
            x, y = (presets._ha_block(s, {"kind": "omni_in", "port": port}) for s in (a, b))
            self.assertEqual(presets._current(result)[0].data[x[0]:sum(x)], presets._current(editor)[0].data[y[0]:sum(y)])

    def test_editor_keeps_library_presets_and_recalls(self):
        a, b = show("m476-stpreset-lib"), show("m477-stpreset-lib-rt")
        self.assertEqual(presets.listing(a), presets.listing(b))
        for preset in presets.listing(a):
            self.assertEqual(preset_payload(a, preset["number"]), preset_payload(b, preset["number"]))
        for channel in (3, 4, 6, 7, 8, 11, 12, 13, 14):
            self.assertEqual(block(a, channel), block(b, channel))

    def test_mono_and_stereo_do_not_mix(self):
        source = show("m473-stpreset-recalled")
        with self.assertRaisesRegex(ValueError, "needs a mono input"):
            presets.recall(source, 10, 13)
        with self.assertRaisesRegex(ValueError, "needs a stereo pair"):
            presets.recall(source, 11, 5)
