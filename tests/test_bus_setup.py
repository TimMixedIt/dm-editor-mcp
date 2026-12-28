"""Bus pair setup (signal type, FIXED/VARI, Pan Link) against local DM Editor 2.0.0 files: m64-setup (base 01-base) and the
roundtrip m424-bs-lib -> m425-bs-rt of the back steps."""

from pathlib import Path
import unittest
from unittest import mock

from dm_editor_mcp import ShowFile, bus_setup, fields as f
from dm_editor_mcp.compare import compare_shows

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "local"
BASE, M64 = FIXTURES / "01-base.dmxf", FIXTURES / "m64-setup.dmxf"
SETTLE = [f.FieldEdit("Mixing", "InputChannel[2]/ToStereo[0]", "Pan", -63), f.FieldEdit("Mixing", "InputChannel[3]/ToStereo[0]", "Pan", 25)]  # the m64 pans of CH3 and CH4


def _snapshot(show: ShowFile) -> dict[str, list]:
    """Every field the m64 steps write, read from the file: Mix[2..7], Matrix[2..3] and the sends of inputs to Mix[4..7]."""
    read = lambda path, field: [row["value"] for row in f.read_fields(show, "Mixing", path, field)]
    out = {"mix relation": read("Mix[2:8]/Signal[0]", "Relation"), "mix delaygang": read("Mix[2:8]", "DelayGang"),
           "mix pantype": read("Mix[2:8]/ToStereo[0]", "PanType"), "mix bustype": read("Mix[4:6]", "BusType"),
           "mix panlink": read("Mix[6:8]/Signal[0]", "PanLink"), "matrix relation": read("Matrix[2:4]/Signal[0]", "Relation"),
           "matrix delaygang": read("Matrix[2:4]", "DelayGang")}
    for bus in range(4, 8):
        for field in ("Level", "On", "Pan"):
            out[f"tomix{bus} {field}"] = read(f"InputChannel[0:120]/ToMix[{bus}]", field)
    return out


class ValidationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not BASE.is_file():
            raise unittest.SkipTest("Local 01-base file is absent")
        cls.base = ShowFile.open(BASE)

    def test_refusals(self):
        bad = ([{"pair": 4, "signal_type": "STEREO"}], [{"pair": 49, "signal_type": "STEREO"}], [{"pair": 0, "signal_type": "STEREO"}],
               [{"pair": True, "signal_type": "STEREO"}], [{"pair": 3, "signal_type": "STEREO"}, {"pair": 3, "bus_type": "FIXED"}],
               [{"pair": 3, "signal_type": "MONO_X2"}], [{"pair": 5, "bus_type": "VARI"}], [{"pair": 3, "pan_link": False}],
               [{"pair": 7, "pan_link": True}], [{"pair": 5, "bus_type": "FIXED", "signal_type": "STEREO"}], [{"pair": 5, "name": "x"}],
               [{"pair": 3}], [], [{"pair": 3, "signal_type": "STEREO", "color": "Red"}])
        for items in bad:
            with self.subTest(items=items), self.assertRaises(ValueError):
                bus_setup.edits(self.base, items, "bus")
        for items in ([{"pair": 3, "bus_type": "FIXED"}], [{"pair": 3, "pan_link": True}], [{"pair": 13, "signal_type": "STEREO"}]):
            with self.subTest(items=items, target="matrix"), self.assertRaises(ValueError):
                bus_setup.edits(self.base, items, "matrix")
        with self.assertRaises(ValueError):
            bus_setup.edits(self.base, [{"pair": 1, "signal_type": "STEREO"}], "stereo")

    def test_fixed_and_pan_link_need_their_pair_state(self):
        stereo, _ = f.edit_fields(self.base, bus_setup.edits(self.base, [{"pair": 3, "signal_type": "STEREO"}]))
        with self.assertRaises(ValueError):  # FIXED is verified only on Mono x2
            bus_setup.edits(stereo, [{"pair": 3, "bus_type": "FIXED"}])
        self.assertEqual(len(bus_setup.edits(stereo, [{"pair": 3, "pan_link": True}])), 2 + 240)  # stereo already in the file: no signal_type needed


    def test_back_steps_write_what_the_editor_writes(self):
        setup = [{"pair": 3, "signal_type": "STEREO"}, {"pair": 5, "bus_type": "FIXED"}, {"pair": 7, "signal_type": "STEREO", "pan_link": True}]
        show, _ = f.edit_fields(self.base, bus_setup.edits(self.base, setup), limit=8000)
        show, _ = f.edit_fields(show, bus_setup.edits(show, [{"pair": 3, "signal_type": "STEREO"}], "matrix"))
        with self.assertRaises(ValueError):  # Pan Link is on: it has to go off with the step
            bus_setup.edits(show, [{"pair": 7, "signal_type": "MONO_X2"}])
        self.assertEqual({(e.path, e.field, e.value) for e in bus_setup.edits(show, [{"pair": 7, "pan_link": False}])},
                         {("Mix[6]/Signal[0]", "PanLink", 0), ("Mix[7]/Signal[0]", "PanLink", 0)})
        vari = bus_setup.edits(show, [{"pair": 5, "bus_type": "VARI"}])
        self.assertEqual(len(vari), 2 + 480)
        self.assertEqual({(e.field, e.value) for e in vari if e.path.startswith("InputChannel")}, {("Level", -32768), ("On", 1)})
        back, report = f.edit_fields(show, bus_setup.edits(show, [{"pair": 3, "signal_type": "MONO_X2"}, {"pair": 5, "bus_type": "VARI"},
                                                                  {"pair": 7, "signal_type": "MONO_X2", "pan_link": False}]), limit=8000, context="pan-link")
        self.assertEqual({d.status for d in report}, {"confirmed"})
        back, _ = f.edit_fields(back, bus_setup.edits(back, [{"pair": 3, "signal_type": "MONO_X2"}], "matrix"))
        rows = {row["pair"]: row for row in bus_setup.settings(back, "bus")}
        self.assertEqual(rows, {row["pair"]: row for row in bus_setup.settings(self.base, "bus")})
        self.assertEqual(bus_setup.settings(back, "matrix"), bus_setup.settings(self.base, "matrix"))

    def test_smaller_models_write_only_their_own_channel_sends(self):
        for model, inputs in (("DM7C", 72), ("DM5", 60), ("DM5C", 48)):
            with self.subTest(model=model), mock.patch.object(ShowFile, "model", new_callable=mock.PropertyMock, return_value=model):
                changes = bus_setup.edits(self.base, [{"pair": 3, "signal_type": "STEREO", "pan_link": True}])
                channels = {int(e.path.split("[")[1].split("]")[0]) for e in changes if e.path.startswith("InputChannel[")}
                self.assertEqual(channels, set(range(inputs)))


class SettingsTests(unittest.TestCase):
    @unittest.skipUnless(BASE.is_file(), "Local 01-base file is absent")
    def test_base_file_is_mono_vari_without_pan_link(self):
        rows = bus_setup.settings(ShowFile.open(BASE), "bus")
        self.assertEqual(len(rows), 24)
        self.assertEqual(rows[1], {"pair": 3, "signal_type": "MONO_X2", "relation": [0, 0], "bus_type": "VARI", "pan_link": False})
        self.assertEqual(len(bus_setup.settings(ShowFile.open(BASE), "matrix")), 6)


@unittest.skipUnless(BASE.is_file() and M64.is_file(), "Local 01-base and m64-setup files are absent")
class FixtureTests(unittest.TestCase):
    def test_typed_settings_reproduce_m64_values(self):
        base, m64 = ShowFile.open(BASE), ShowFile.open(M64)
        base, _ = f.edit_fields(base, SETTLE)  # send pans of CH3 and CH4, so Pan Link copies real values
        bus_items = [{"pair": 3, "signal_type": "STEREO"}, {"pair": 5, "bus_type": "FIXED"}, {"pair": 7, "signal_type": "STEREO", "pan_link": True}]
        edits = bus_setup.edits(base, bus_items, "bus")
        self.assertEqual(len(edits), 6 + 482 + 248)  # pair 3: 6 fields; pair 5: 2 BusType + 480 send fields; pair 7: 6 + 2 PanLink + 240 send pans
        result, _ = f.edit_fields(base, edits, limit=8000)
        result, _ = f.edit_fields(result, bus_setup.edits(result, [{"pair": 3, "signal_type": "STEREO"}], "matrix"))
        self.assertEqual(_snapshot(result), _snapshot(m64))
        rows = {row["pair"]: row for row in bus_setup.settings(result, "bus")}
        self.assertEqual((rows[3]["signal_type"], rows[5]["signal_type"], rows[5]["bus_type"], rows[7]["pan_link"]), ("STEREO", "MONO_X2", "FIXED", True))
        self.assertEqual(bus_setup.settings(result, "matrix")[1]["signal_type"], "STEREO")


@unittest.skipUnless((FIXTURES / "m425-bs-rt.dmxf").is_file(), "Local m424/m425 roundtrip is absent")
class BackStepRoundtripTests(unittest.TestCase):
    def test_editor_keeps_every_mixing_byte(self):
        lib, rt = ShowFile.open(FIXTURES / "m424-bs-lib.dmxf"), ShowFile.open(FIXTURES / "m425-bs-rt.dmxf")
        self.assertEqual([d for d in compare_shows(lib, rt) if d.part == "mms_values" and d.path.endswith("1:Mixing")], [])


if __name__ == "__main__":
    unittest.main()
