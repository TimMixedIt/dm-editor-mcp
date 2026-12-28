"""Stereo pairs: EQ, dynamics and sends go to both channels (Editor reference m102-m104)."""

from pathlib import Path
import unittest

BASE = Path(__file__).resolve().parents[1] / "fixtures" / "local" / "01-base.dmxf"

try:
    from dm_editor_mcp import server
except ModuleNotFoundError:  # no mcp package
    server = None


@unittest.skipUnless(server and BASE.exists(), "needs mcp and fixtures/local/01-base.dmxf")
class PairMirrorTest(unittest.TestCase):
    def setUp(self):
        server.session.open(str(BASE))
        server.edit_stereo_pair(15, 16, True, preview=False)

    def hpf(self, channel):
        return server.get_channel_eq(channel)["hpf"]["freq_hz"]

    def test_eq_dynamics_and_sends_reach_the_partner(self):
        server.apply_channel_eq([server.ChEqFilter(kind="hpf", channel=15, on=True, freq_hz=200)])
        server.apply_dynamics([server.DynamicsSetting(number=16, dyn=2, type="De-Esser", on=True)])
        server.apply_channel_sends([server.SendSetting(channel=15, target="MX", number=46, level_db=-6.0)])
        for channel in (15, 16):
            self.assertEqual(self.hpf(channel), 200.0)
            self.assertEqual(server.get_dynamics(channel, 2)["type"], "De-Esser")
            self.assertIn((46, -6.0), [(s["number"], s["level_db"]) for s in server.get_channel_sends(channel)["sends"]])
        self.assertNotEqual(self.hpf(14), 200.0)

    def test_values_given_for_both_channels_are_kept(self):
        server.apply_channel_eq([server.ChEqFilter(kind="hpf", channel=15, freq_hz=200),
                                 server.ChEqFilter(kind="hpf", channel=16, freq_hz=300)])
        self.assertEqual((self.hpf(15), self.hpf(16)), (200.0, 300.0))

    def test_send_to_a_stereo_bus_writes_both_buses(self):
        server.apply_bus_setup([server.BusSetupSetting(pair=1, signal_type="STEREO")])
        server.apply_channel_sends([server.SendSetting(channel=15, target="MX", number=2, level_db=-6.0)])
        for channel in (15, 16):
            sends = {s["number"]: s["level_db"] for s in server.get_channel_sends(channel)["sends"]}
            self.assertEqual((sends[1], sends[2]), (-6.0, -6.0))

    def test_send_switched_on_at_minus_inf_is_reported(self):
        silent = server.apply_channel_sends([server.SendSetting(channel=1, target="MX", number=1, on=True)])
        self.assertIn("-inf", silent["warnings"][0])
        loud = server.apply_channel_sends([server.SendSetting(channel=1, target="MX", number=1, on=True, level_db=0.0)])
        self.assertNotIn("warnings", loud)


if __name__ == "__main__":
    unittest.main()
