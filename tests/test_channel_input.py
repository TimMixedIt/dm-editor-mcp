"""Polarity, digital gain and channel delay: validation, stereo ganging and the settings against the Editor file m77."""

from pathlib import Path
import unittest

from dm_editor_mcp import ShowFile, channel_input, fields as f
from dm_editor_mcp.compare import compare_shows

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "local"
# CH 9/10 are a stereo pair in m76; CH 9 gain and delay are mirrored to CH 10, polarity is not
M77 = [{"channel": 1, "polarity": True, "gain_db": 24, "delay_on": True, "delay_ms": 1000},
       {"channel": 2, "gain_db": -96.0, "delay_ms": 136.67}, {"channel": 3, "gain_db": -5.2},
       {"channel": 9, "polarity": True, "gain_db": 5.2, "delay_on": True, "delay_ms": 73.33}]


@unittest.skipUnless((FIXTURES / "m77-chproc-ref.dmxf").is_file(), "Local Editor files are absent")
class ChannelInputTests(unittest.TestCase):
    def setUp(self):
        self.base = ShowFile.open(FIXTURES / "m76-chproc-base.dmxf")
        self.editor = ShowFile.open(FIXTURES / "m77-chproc-ref.dmxf")

    def apply(self, show, items):
        return f.edit_fields(show, channel_input.edits(show, items))

    def test_library_matches_the_editor(self):
        result, differences = self.apply(self.base, M77)
        self.assertEqual({d.status for d in differences}, {"confirmed"})
        self.assertEqual(channel_input.settings(result), channel_input.settings(self.editor))
        current = "/2:Current/CurrentBackupFile.bup/1:Mixing"  # the .old copy of the Editor file lags one change behind
        self.assertNotIn(current, {d.path for d in compare_shows(result, self.editor)})

    def test_editor_roundtrip_keeps_the_library_values(self):
        library, roundtrip = ShowFile.open(FIXTURES / "m78-chproc-lib.dmxf"), ShowFile.open(FIXTURES / "m79-chproc-rt.dmxf")
        self.assertEqual(channel_input.settings(roundtrip), channel_input.settings(library))
        self.assertFalse([d.path for d in compare_shows(library, roundtrip) if d.part != "save_metadata" and "Mixing" in d.path])

    def test_reading_shows_pair_and_gang(self):
        row = channel_input.settings(self.editor, 10)[0]
        self.assertEqual(row, {"channel": 10, "polarity": False, "gain_db": 5.2, "delay_on": True, "delay_ms": 73.33, "delay_point": "PRE_FADER",
                               "partner": 9, "gain_gang": True, "delay_gang": True})

    def test_limits(self):
        for bad in ({"channel": 0, "gain_db": 0}, {"channel": 121, "gain_db": 0}, {"channel": 1}, {"channel": 1, "gain_db": 24.1},
                    {"channel": 1, "gain_db": -96.1}, {"channel": 1, "gain_db": 0.05}, {"channel": 1, "gain_db": True},
                    {"channel": 1, "delay_ms": -0.01}, {"channel": 1, "delay_ms": 1000.01}, {"channel": 1, "delay_ms": 0.005},
                    {"channel": 1, "delay_point": "POST_ON"}, {"channel": 1, "delay_point": 100}, {"channel": 1, "polarity": 1}, {"channel": 1, "delay_on": "yes"}, {"channel": 1, "phase": True}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                channel_input.edits(self.base, [bad])
        with self.assertRaises(ValueError):
            channel_input.edits(self.base, [{"channel": 1, "gain_db": 1}, {"channel": 1, "gain_db": 2}])

    def test_ganged_channels_with_different_values_need_both(self):
        apart, _ = self.apply(self.base, [{"channel": 9, "gain_db": 1}, {"channel": 10, "gain_db": 2}])
        self.assertEqual([r["gain_db"] for r in channel_input.settings(apart)[8:10]], [1.0, 2.0])
        with self.assertRaises(ValueError):
            channel_input.edits(apart, [{"channel": 10, "gain_db": 3}])
        again, _ = self.apply(apart, [{"channel": 9, "gain_db": 3}, {"channel": 10, "gain_db": 3}])
        self.assertEqual([r["gain_db"] for r in channel_input.settings(again)[8:10]], [3.0, 3.0])


# m440 = library output (from m76), m442 = the same file loaded and saved by the Editor
M440 = [{"channel": 4, "delay_point": "PRE_FILTER", "delay_on": True, "delay_ms": 12.34}, {"channel": 5, "delay_point": "PRE_DYN1"},
        {"channel": 7, "delay_point": "POST_FADER", "delay_on": True, "delay_ms": 100}, {"channel": 9, "delay_point": "PRE_DYN1"},
        {"channel": 12, "delay_point": "PRE_FILTER"}]


@unittest.skipUnless((FIXTURES / "m443-delaypt-gangoff.dmxf").is_file(), "Local Editor files are absent")
class DelayPointTests(unittest.TestCase):
    def open(self, name):
        return ShowFile.open(FIXTURES / f"{name}.dmxf")

    def test_points_written_by_the_editor(self):
        rows = channel_input.settings(self.open("m430-delaypt-probe"))
        self.assertEqual([r["delay_point"] for r in rows[:4] + rows[8:10]],
                         ["PRE_FILTER", "PRE_DYN1", "POST_FADER", "PRE_FADER", "POST_FADER", "POST_FADER"])

    def test_library_roundtrip(self):
        base = self.open("m76-chproc-base")
        result, differences = f.edit_fields(base, channel_input.edits(base, M440)
                                            + channel_input.delay_scale_edits(base, "frame", "29.97"))
        self.assertEqual({d.status for d in differences}, {"confirmed"})
        saved = self.open("m442-delaypt-rt-saved")
        self.assertEqual(channel_input.settings(result), channel_input.settings(saved))
        self.assertEqual(channel_input.delay_scale(saved), {"scale": "frame", "frame_rate": "29.97"})
        library = self.open("m440-delaypt-lib")
        self.assertFalse([d.path for d in compare_shows(library, saved) if d.part != "save_metadata" and d.path != "/1:Project"])

    def test_scales_and_frame_rates_written_by_the_editor(self):
        names = {"m431-delayscale-sample": ("sample", "30"), "m432-delayscale-msec": ("msec", "30"), "m433-frame-30": ("frame", "30"),
                 "m434-frame-2997": ("frame", "29.97"), "m435-frame-25": ("frame", "25"), "m436-frame-24": ("frame", "24"),
                 "m437-frame-60": ("frame", "60"), "m438-frame-5994": ("frame", "59.94"), "m439-frame-50": ("frame", "50")}
        for name, (scale, rate) in names.items():
            with self.subTest(name=name):
                self.assertEqual(channel_input.delay_scale(self.open(name)), {"scale": scale, "frame_rate": rate})

    def test_delay_point_is_shared_by_a_pair_without_gang(self):
        apart = self.open("m443-delaypt-gangoff")  # the Editor changed CH 9 with Gang off; CH 10 followed
        self.assertEqual([(r["delay_point"], r["delay_gang"]) for r in channel_input.settings(apart)[8:10]], [("POST_FADER", False)] * 2)
        result, _ = f.edit_fields(apart, channel_input.edits(apart, [{"channel": 10, "delay_point": "PRE_FILTER"}]))
        self.assertEqual([r["delay_point"] for r in channel_input.settings(result)[8:10]], ["PRE_FILTER"] * 2)
        with self.assertRaises(ValueError):
            channel_input.edits(apart, [{"channel": 9, "delay_point": "PRE_FILTER"}, {"channel": 10, "delay_point": "PRE_DYN1"}])

    def test_frame_rate_needs_frame(self):
        show = self.open("m432-delayscale-msec")
        for bad in ((None, None), (None, "25"), ("msec", "25"), ("frames", None), ("frame", "23.98")):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                channel_input.delay_scale_edits(show, *bad)
        self.assertEqual(len(channel_input.delay_scale_edits(self.open("m433-frame-30"), frame_rate="25")), 1)


if __name__ == "__main__":
    unittest.main()
