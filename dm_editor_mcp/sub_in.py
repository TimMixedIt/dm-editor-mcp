"""Sub In of mix buses (1-48), matrices (1-12), stereo (1-4) and cue (1-4): source patch and attenuator.

Fields in section Mixing: Mix/Matrix/Stereo[n]/SubIn/Patch and SubIn/Attenuator, Cue[c]/SubIn/Line[l]/... for cue.
Read in DM Editor 2.0.0, PATCH > Sub In (m500, m501): the dialog offers OMNI, AES, Dante, USB and PY; the attenuator is
stored in 0.01 dB, shown in 0.1 dB and limited to -96.0..+24.0 dB. The list shows no surround cue rows, so those are left out.
"""

from __future__ import annotations

from typing import Any

from .fields import FieldEdit, encode_source, read_fields
from .showfile import ShowFile

SECTION = "Mixing"
TARGETS = {"mix": 48, "matrix": 12, "stereo": 4, "cue": 4}  # stereo and cue: 1=A L, 2=A R, 3=B L, 4=B R
SOURCES = ("unpatched", "omni_in", "aes_in", "dante_in", "usb_in", "py_in")
ATT_DB = (-96.0, 24.0)
ALLOWED = {"target", "number", "source", "att_db"}


def _path(target: Any, number: Any) -> str:
    if target not in TARGETS:
        raise ValueError(f"target must be one of {', '.join(TARGETS)}")
    if type(number) is not int or not 1 <= number <= TARGETS[target]:
        raise ValueError(f"{target} number must be 1-{TARGETS[target]}")
    if target == "cue":
        cue, line = divmod(number - 1, 2)
        return f"Cue[{cue}]/SubIn/Line[{line}]"
    return f"{target.capitalize()}[{number - 1}]/SubIn"


def read(show: ShowFile, target: str, number: int) -> dict[str, Any]:
    path = _path(target, number)
    source = read_fields(show, SECTION, f"{path}/Patch", "Source")[0]["value"]
    gain = read_fields(show, SECTION, f"{path}/Attenuator", "Gain")[0]["value"]
    return {"target": target, "number": number, "source": source, "att_db": gain / 100}


def read_all(show: ShowFile, target: str | None = None) -> list[dict[str, Any]]:
    """All Sub In entries of one target kind, or only those that are patched or attenuated over all kinds."""
    if target is not None:
        _path(target, 1)
        return [read(show, target, n) for n in range(1, TARGETS[target] + 1)]
    rows = (read(show, kind, n) for kind, count in TARGETS.items() for n in range(1, count + 1))
    return [row for row in rows if row["source"]["kind"] != "unpatched" or row["att_db"]]


def edits(items: list[dict[str, Any]]) -> list[FieldEdit]:
    """item = {target, number, source? ({kind, port}), att_db? (-96.0..24.0 in steps of 0.1)}; only given fields change."""
    if not items:
        raise ValueError("No Sub In given")
    out: list[FieldEdit] = []
    for item in items:
        unknown = set(item) - ALLOWED
        if unknown:
            raise ValueError(f"Unknown keys: {', '.join(sorted(unknown))}")
        path = _path(item.get("target"), item.get("number"))
        if "source" not in item and "att_db" not in item:
            raise ValueError("Give source and/or att_db")
        if "source" in item:
            source = item["source"]
            if source.get("kind") not in SOURCES:
                raise ValueError(f"A Sub In takes {', '.join(SOURCES)}")
            code = encode_source(source)
            out.append(FieldEdit(SECTION, f"{path}/Patch", "Source", code))
        if "att_db" in item:
            att = item["att_db"]
            if type(att) not in (int, float) or not ATT_DB[0] <= att <= ATT_DB[1] or abs(att * 10 - round(att * 10)) > 1e-6:
                raise ValueError("att_db must be -96.0..24.0 in steps of 0.1")
            out.append(FieldEdit(SECTION, f"{path}/Attenuator", "Gain", round(att * 10) * 10))
    return out
