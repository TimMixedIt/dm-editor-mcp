"""FX returns: patch an FX rack output into an input channel (the channel's input patch, bank A or B).

InputChannel[n]/InPatch[0]/Bank[0|1] Source = 0x6C00000 + (FX slot-1)*16 + side (A/L = 0, B/R = 1), the codes the
Editor writes under Rack > FX > output > CH (m107: FX1 L/R, FX2 L, FX16 R into banks A and B).
"""

from __future__ import annotations

from typing import Any

from .fields import FieldEdit, decode_source, read_fields
from .insert import decode_patch, encode_patch
from .rack import fx_occupancy

SECTION = "Mixing"
CHANNELS = 120
BANKS = "AB"


def _path(channel: Any, bank: Any) -> str:
    if type(channel) is not int or not 1 <= channel <= CHANNELS:
        raise ValueError(f"channel must be 1-{CHANNELS}")
    if bank not in tuple(BANKS):
        raise ValueError("bank must be A or B")
    return f"InputChannel[{channel - 1}]/InPatch[0]/Bank[{BANKS.index(bank)}]"


def edits(items: list[dict[str, Any]]) -> list[FieldEdit]:
    """item = {channel, fx: 1-16 or None (unpatch), side?: "A"|"B", bank?: "A"|"B"}."""
    out, seen = [], set()
    for item in items:
        path = _path(item.get("channel"), item.get("bank") or "A")
        if path in seen:
            raise ValueError("Repeated change of one channel input")
        seen.add(path)
        fx = item.get("fx")
        code = 0 if fx is None else encode_patch({"rack": "fx", "slot": fx, "side": item.get("side") or "A"})
        out.append(FieldEdit(SECTION, path, "Source", code))
    if not out:
        raise ValueError("No FX return given")
    return out


def warnings(show: Any, items: list[dict[str, Any]]) -> list[str]:
    mounted = fx_occupancy(show)
    return list(dict.fromkeys(f"FX{i['fx']} is empty: mount a module (apply_fx_slots)." for i in items
                              if i.get("fx") is not None and not any(s <= i["fx"] < s + n for s, n, _ in mounted)))


def settings(show: Any) -> list[dict[str, Any]]:
    """All input channel inputs that are fed by an FX output."""
    rows = []
    for bank in BANKS:
        values = read_fields(show, SECTION, f"InputChannel[0:{CHANNELS}]/InPatch[0]/Bank[{BANKS.index(bank)}]", "Source")
        for i, row in enumerate(values):
            value = row["value"]
            patch = decode_patch(value["raw"] if isinstance(value, dict) else value)
            if patch.get("rack") == "fx":
                rows.append({"channel": i + 1, "bank": bank, "fx": patch["slot"], "side": patch["side"]})
    return sorted(rows, key=lambda r: (r["channel"], r["bank"]))
