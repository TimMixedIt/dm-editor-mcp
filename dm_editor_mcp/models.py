"""Console models that share the DM7 show format, and what the smaller ones lack.

A DM7 Compact, DM5 or DM5 Compact file (DM Editor 2.0.2) differs from a DM7 file only in ProductName ("DM7" or "DM5")
and ProductSubName; every section keeps the DM7 sizes, including what the model does not have. Writes to those hidden
places are refused here. Limits: from Yamaha's manual and specifications, checked in DM Editor 2.0.2 in the model's
mode (DM5: channel pages, patch dialogs, Custom Fader bays, rack page; DM7 Compact: input and output patch, window
title "BAY C").
The Premium Rack of a DM5 needs a PY-DSP card, which a show file does not prove, so it is not written.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Iterable


@dataclass(frozen=True, slots=True)
class Limits:
    name: str
    family: str  # ProductName in ProjectInfo and SceneInfo
    inputs: int
    mixes: int
    dcas: int
    omni_in: int
    omni_out: int | None  # None: not restricted
    aes_in: int
    aes_out: int
    dante: int
    bay_l: bool
    premium_rack: bool
    automixer_slots: int = 64


LIMITS = {
    "DM7": Limits("DM7", "DM7", 120, 48, 24, 32, None, 4, 4, 144, True, True),
    "DM7C": Limits("DM7 Compact", "DM7", 72, 48, 24, 16, None, 0, 2, 144, False, True),
    "DM5": Limits("DM5", "DM5", 60, 24, 12, 32, 16, 0, 0, 64, True, False, 12),
    "DM5C": Limits("DM5 Compact", "DM5", 48, 24, 12, 16, 16, 0, 0, 64, False, False, 12),
}
MODELS = tuple(LIMITS)
_CHANNEL_CODES = {"inputs": 0x0C000000, "mixes": 0x10000000, "dcas": 0x1C000000}  # custom fader ChID of number 1
_PORT_LIMITS = {
    "ch_direct_out": "inputs", "ins_ch": "inputs", "mix": "mixes", "ins_mx": "mixes", "omni_in": "omni_in",
    "omni": "omni_in", "aes_in": "aes_in", "aes": "aes_in", "dante_in": "dante", "dante": "dante",
}
_NUMBERED = {"input": ("inputs", "input channels"), "mix": ("mixes", "mix buses"), "dca": ("dcas", "DCA groups")}


def cap(model: str, target: str, count: int) -> int:
    """How many of the `count` stored channels of a target the model has."""
    return min(count, getattr(LIMITS[model], _NUMBERED[target][0])) if target in _NUMBERED else count


def check_number(model: str, target: str, number: int) -> None:
    """Refuse an input, mix or DCA number that the model does not have. Other targets pass."""
    if target in _NUMBERED:
        attribute, label = _NUMBERED[target]
        limit = getattr(LIMITS[model], attribute)
        if number > limit:
            raise ValueError(f"{LIMITS[model].name} has {label} 1-{limit}")


def check_source(model: str, kind: str, port: int) -> None:
    """Refuse a patch source that the model does not have."""
    attribute = _PORT_LIMITS.get(kind)
    if attribute is None:
        return
    limit = getattr(LIMITS[model], attribute)
    if port > limit:
        available = f"1-{limit}" if limit else "none"
        raise ValueError(f"{LIMITS[model].name} has no {kind} {port} (available: {available})")


def check_edits(model: str, edits: Iterable) -> None:
    """Refuse field edits that reach what the model does not have. `edits` are FieldEdit-like."""
    if model == "DM7":
        return
    from .fields import decode_source

    limits = LIMITS[model]
    for edit in edits:
        path = re.sub(r"\[0\](?=/|$)", "", edit.path) if not edit.path.startswith("InputChannel") else edit.path
        for target, pattern in (("input", r"^InputChannel\[(\d+)(?::(\d+))?\]"),
                                ("mix", r"(?:^|/)(?:To)?Mix\[(\d+)(?::(\d+))?\]"),
                                ("dca", r"(?:^|/)DCA\[(\d+)(?::(\d+))?\]")):
            found = re.search(pattern, edit.path)
            if found:
                check_number(model, target, int(found[1]) + 1)
        if edit.field == "Assign" and edit.value and re.search(r"/DCA(\[0\])?$", edit.path):
            check_number(model, "dca", edit.element + 1)
        if not limits.premium_rack and (edit.section == "PremiumRack" or re.match(r"PremiumRack\[", edit.path)):
            raise ValueError(f"{limits.name} has a Premium Rack only with a PY-DSP card; it is not written")
        if "CustomFaderBank" in path and "Course[1]" in path and not limits.bay_l:
            raise ValueError(f"{limits.name} has no Bay L")
        output = re.search(r"(Omni|AES|Dante)(?:\[0\])?/OutputPort\[(\d+)\]", edit.path)
        if output:
            count = {"Omni": limits.omni_out, "AES": limits.aes_out, "Dante": limits.dante}[output[1]]
            if count is not None and int(output[2]) >= count:
                available = f"1-{count}" if count else "none"
                raise ValueError(f"{limits.name} has no {output[1]} output {int(output[2]) + 1} (available: {available})")
        if edit.field == "Source" and type(edit.value) is int:
            source = decode_source(edit.value)
            if "port" in source:
                check_source(model, source["kind"], source["port"])
        slot = re.search(r"DuganAutomixer/Channel\[(\d+)(?::(\d+))?\]", path)
        number = int(slot[2] or int(slot[1]) + 1) if slot else 0
        if edit.field == "Assign" and re.search(r"/Automixer(\[0\])?$", edit.path):
            number = edit.value
        if number > limits.automixer_slots:
            raise ValueError(f"{limits.name} has automixer slots 1-{limits.automixer_slots}")
        if edit.field == "ChID" and type(edit.value) is int:
            for target, (attribute, _) in _NUMBERED.items():
                offset = edit.value - _CHANNEL_CODES[attribute]
                if 0 <= offset < 0x01000000:  # kind in the top byte, zero-based number in the next one
                    check_number(model, target, (offset >> 16) + 1)
