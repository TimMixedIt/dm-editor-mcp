import unittest

from dm_editor_mcp import models
from dm_editor_mcp.custom_faders import encode
from dm_editor_mcp.fields import FieldEdit, encode_source


def check(model: str, path: str, field: str, value: int, *, section: str = "Mixing", element: int = 0) -> None:
    models.check_edits(model, [FieldEdit(section, path, field, value, element)])


class Dm5LimitTests(unittest.TestCase):
    def test_accepts_what_the_model_has(self) -> None:
        for model, inputs, omni in (("DM5", 60, 32), ("DM5C", 48, 16)):
            with self.subTest(model=model):
                check(model, f"InputChannel[{inputs - 1}]/ToMix[23]", "On", 1)
                check(model, "Mix[23]/ToStereo", "Pan", 0)
                check(model, "DCA[11]/Label", "Color", 1)
                check(model, "InputChannel[0]/DCA[0]", "Assign", 1, element=11)
                check(model, "InputChannel[0]/DCA[0]", "Assign", 0, element=23)  # clearing a hidden bit is harmless
                check(model, "Omni/OutputPort[15]/Patch", "Source", encode_source({"kind": "omni_in", "port": omni}))
                check(model, "Dante/OutputPort[63]/Patch", "Source", encode_source({"kind": "dante_in", "port": 64}))
                check(model, "CustomFaderBank/Course[0]/CustomFader[0]/Bank[0]", "ChID",
                      encode({"kind": "channel", "number": inputs}))

    def test_refuses_what_the_model_lacks(self) -> None:
        cases = (
            ("InputChannel[60]/Label", "Color", 1, {}),
            ("InputChannel[0]/ToMix[24]", "On", 1, {}),
            ("Mix[24]/ToStereo", "Pan", 0, {}),
            ("DCA[12]/Label", "Color", 1, {}),
            ("InputChannel[0]/DCA[0]", "Assign", 1, {"element": 12}),
            ("Omni/OutputPort[16]/Patch", "Source", 0, {}),
            ("AES/OutputPort[0]/Patch", "Source", 0, {}),
            ("Dante/OutputPort[64]/Patch", "Source", 0, {}),
            ("Omni/OutputPort[0]/Patch", "Source", encode_source({"kind": "mix", "port": 25}), {}),
            ("Omni/OutputPort[0]/Patch", "Source", encode_source({"kind": "dante_in", "port": 65}), {}),
            ("CustomFaderBank/Course[0]/CustomFader[0]/Bank[0]", "ChID", encode({"kind": "mix", "number": 25}), {}),
            ("CustomFaderBank/Course[0]/CustomFader[0]/Bank[0]", "ChID", encode({"kind": "dca", "number": 13}), {}),
            ("PremiumRack2[0]/PlugIn", "PluginName", 0, {"section": "PremiumRack"}),
        )
        for model in ("DM5", "DM5C"):
            for path, field, value, extra in cases:
                with self.subTest(model=model, path=path), self.assertRaisesRegex(ValueError, "DM5"):
                    check(model, path, field, value, **extra)

    def test_only_the_dm5_has_bay_l(self) -> None:
        check("DM5", "CustomFaderBank/Course[1]/CustomFader[0]/Bank[0]", "ChID", 0)
        with self.assertRaisesRegex(ValueError, "Bay L"):
            check("DM5C", "CustomFaderBank/Course[1]/CustomFader[0]/Bank[0]", "ChID", 0)


if __name__ == "__main__":
    unittest.main()
