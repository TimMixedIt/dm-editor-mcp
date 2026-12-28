import unittest

from dm_editor_mcp import models
from dm_editor_mcp.custom_faders import encode
from dm_editor_mcp.fields import FieldEdit, encode_source


class CompactLimitTests(unittest.TestCase):
    def check(self, path: str, field: str, value: int) -> None:
        models.check_edits("DM7C", [FieldEdit("Mixing", path, field, value)])

    def test_accepts_what_the_compact_has(self) -> None:
        self.check("InputChannel[71]/Label", "Color", 1)
        self.check("Mix[47]/ToStereo", "Pan", 0)
        self.check("Omni/OutputPort[15]/Patch", "Source", encode_source({"kind": "omni_in", "port": 16}))
        self.check("AES/OutputPort[1]/Patch", "Source", 0)
        self.check("CustomFaderBank/Course[0]/CustomFader[0]/Bank[0]", "ChID", encode({"kind": "channel", "number": 72}))

    def test_refuses_hidden_channels_and_ports(self) -> None:
        cases = (
            ("InputChannel[72]/Label", "Color", 1),
            ("Omni/OutputPort[0]/Patch", "Source", encode_source({"kind": "omni_in", "port": 17})),
            ("Omni/OutputPort[0]/Patch", "Source", encode_source({"kind": "aes_in", "port": 1})),
            ("Omni/OutputPort[0]/Patch", "Source", encode_source({"kind": "ch_direct_out", "port": 73})),
            ("AES/OutputPort[2]/Patch", "Source", 0),
            ("CustomFaderBank/Course[1]/CustomFader[0]/Bank[0]", "ChID", 0),
            ("CustomFaderBank/Course[0]/CustomFader[0]/Bank[0]", "ChID", encode({"kind": "channel", "number": 73})),
        )
        for path, field, value in cases:
            with self.subTest(path=path, value=value), self.assertRaisesRegex(ValueError, "DM7 Compact"):
                self.check(path, field, value)

    def test_a_dm7_keeps_every_place(self) -> None:
        models.check_edits("DM7", [FieldEdit("Mixing", "InputChannel[119]/Label", "Color", 1)])


if __name__ == "__main__":
    unittest.main()
