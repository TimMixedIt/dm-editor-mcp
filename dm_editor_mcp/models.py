"""Console models that share the DM7 show format, and what the smaller ones lack.

A DM7 Compact file (DM Editor 2.0.2) differs from a DM7 file only in ProductSubName "DM7C"; every section keeps the
DM7 sizes, including what the Compact does not have. Writes to those hidden places are refused here. Limits from the
Yamaha DM7 / DM7 Compact owner's manual: 72 input channels, 16 analog inputs, AES/EBU outputs 1-2 and no AES/EBU
input, no Bay L. DM5 and DM5 Compact files share the layout too but are not supported.
"""

from __future__ import annotations

import re
from typing import Iterable

MODELS = ("DM7", "DM7C")
INPUTS = {"DM7": 120, "DM7C": 72}
OMNI_INPUTS = {"DM7": 32, "DM7C": 16}
AES_INPUTS = {"DM7": 4, "DM7C": 0}
AES_OUTPUTS = {"DM7": 4, "DM7C": 2}
NAMES = {"DM7": "DM7", "DM7C": "DM7 Compact"}
_CHANNEL_CODES = 0x0C000000  # custom fader ChID of CH 1


def check_source(model: str, kind: str, port: int) -> None:
    """Refuse a patch source that the model does not have."""
    limit = {"ch_direct_out": INPUTS, "ins_ch": INPUTS, "omni_in": OMNI_INPUTS, "omni": OMNI_INPUTS,
             "aes_in": AES_INPUTS, "aes": AES_INPUTS}.get(kind)
    if limit is not None and port > limit[model]:
        available = f"1-{limit[model]}" if limit[model] else "none"
        raise ValueError(f"{NAMES[model]} has no {kind} {port} (available: {available})")


def check_edits(model: str, edits: Iterable) -> None:
    """Refuse field edits that reach what the model does not have. `edits` are FieldEdit-like."""
    if model == "DM7":
        return
    from .fields import decode_source

    for edit in edits:
        path = re.sub(r"\[0\](?=/|$)", "", edit.path) if not edit.path.startswith("InputChannel") else edit.path
        channel = re.match(r"InputChannel\[(\d+)(?::(\d+))?\]", edit.path)
        if channel and int(channel[1]) >= INPUTS[model]:
            raise ValueError(f"{NAMES[model]} has input channels 1-{INPUTS[model]}")
        if "CustomFaderBank" in path and "Course[1]" in path:
            raise ValueError(f"{NAMES[model]} has no Bay L")
        output = re.search(r"AES(?:\[0\])?/OutputPort\[(\d+)\]", edit.path)
        if output and int(output[1]) >= AES_OUTPUTS[model]:
            raise ValueError(f"{NAMES[model]} has AES outputs 1-{AES_OUTPUTS[model]}")
        if edit.field == "Source" and type(edit.value) is int:
            source = decode_source(edit.value)
            if "port" in source:
                check_source(model, source["kind"], source["port"])
        if edit.field == "ChID" and type(edit.value) is int and 0 <= edit.value - _CHANNEL_CODES < 120:
            if edit.value - _CHANNEL_CODES >= INPUTS[model]:
                raise ValueError(f"{NAMES[model]} has input channels 1-{INPUTS[model]}")
