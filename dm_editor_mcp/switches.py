"""Bypass, Tap Tempo assignment and the four Tap Tempos of the FX and Premium racks.

Read from DM Editor 2.0.0 (fixtures m230-m234, see docs/TESTING.md):
- FX bypass sits on the slot, Premium Rack bypass on each side (a stereo module uses side A only).
- TempoAssign: 0 Off, 1-4 Tap Tempo 1-4, 5 MIDI CLK. Only modules with tempo sync have the selector.
- Mixing/Tempo[n]/Bpm is the tapped tempo, 25-300 bpm. When it changes or is assigned, the Editor copies it into the
  tempo field of every assigned module; this module does the same. The note-derived times a synced module shows are
  recalculated by the plug-in from that tempo and are not rewritten here.
"""

from __future__ import annotations

from typing import Any

from . import fx_params, rack
from .fields import FieldEdit, read_fields
from .showfile import ShowFile

TEMPOS = 4
BPM = (25, 300)
MIDI_CLK = "midi_clk"
_ASSIGN = ("off", 1, 2, 3, 4, MIDI_CLK)  # stored 0-5

# Parameter fields that hold the tempo of a Premium module. Analog Delay keeps a second copy while sync (13 = 0) is on.
_PREMIUM_BPM = {"Analog Delay": (12,), "HQ.Pitch": (7,), "Dual Phaser": (13,), "Vintage Phaser": (8,)}


def _fx_value(show: ShowFile, path: str, field: str, element: int = 0) -> Any:
    return read_fields(show, "FX", path, field, element)[0]["value"]


def _pr_value(show: ShowFile, path: str, field: str) -> Any:
    return read_fields(show, "PremiumRack", path, field)[0]["value"]


def _assigned(raw: int) -> Any:
    return _ASSIGN[raw] if 0 <= raw < len(_ASSIGN) else raw


def _fx_bpm_index(library: str) -> int | None:
    params = fx_params.MODULES.get(library, {})
    return params["tempo_bpm"].index if "sync" in params else None


def fx_units(show: ShowFile) -> list[dict[str, Any]]:
    """Every mounted FX module with its switches."""
    result = []
    for slot, _, name in rack.fx_occupancy(show):
        base = f"FX[{slot - 1}]"
        library = _fx_value(show, f"{base}/Param", "LibraryName")
        result.append({"slot": slot, "module": rack.catalog_name(name, rack.load_fx_templates()), "library": library,
                       "bypass": bool(_fx_value(show, base, "Bypass")),
                       "tempo": _assigned(_fx_value(show, f"{base}/Param", "TempoAssign")),
                       "tempo_sync_capable": _fx_bpm_index(library) is not None})
    return result


def premium_units(show: ShowFile) -> list[dict[str, Any]]:
    """Every side of every mounted Premium module with its switches."""
    result = []
    for letter, mounted in rack.occupancy(show).items():
        for slot, _, name in mounted:
            block = rack._block(letter, slot)
            for side in ("A", "B")[:2 if _pr_value(show, block, "ItemNum") == 2 else 1]:
                path = f"{block}/LR[{'AB'.index(side)}]"
                library = _pr_value(show, path, "LibraryName")
                result.append({"rack": letter, "slot": slot, "side": side,
                               "module": rack.catalog_name(name, rack.load_templates()), "library": library,
                               "bypass": bool(_pr_value(show, path, "Bypass")),
                               "tempo": _assigned(_pr_value(show, path, "TempoAssign")),
                               "tempo_sync_capable": library in _PREMIUM_BPM})
    return result


def _fx_bpm_edits(slot: int, library: str, bpm: int) -> list[FieldEdit]:
    return [FieldEdit("FX", f"FX[{slot - 1}]/Param/Bank", "Value", bpm, _fx_bpm_index(library))]


def _premium_bpm_edits(show: ShowFile, unit: dict[str, Any], bpm: int) -> list[FieldEdit]:
    path = f"{rack._block(unit['rack'], unit['slot'])}/LR[{'AB'.index(unit['side'])}]"
    indices = _PREMIUM_BPM[unit["library"]]
    if unit["library"] == "Analog Delay" and _pr_value(show, f"{path}/Parameter[13]", "Value") == 0:
        indices += (1,)
    return [FieldEdit("PremiumRack", f"{path}/Parameter[{i}]", "Value", bpm) for i in indices]


def tap_bpm(show: ShowFile, tempo: int) -> int:
    return read_fields(show, "Mixing", f"Tempo[{tempo - 1}]", "Bpm")[0]["value"]


def tap_tempos(show: ShowFile) -> list[dict[str, Any]]:
    units = fx_units(show) + premium_units(show)
    label = lambda u: f"FX{u['slot']}" if "rack" not in u else f"Premium {u['rack']}{u['slot']} {u['side']}"
    return [{"tempo": n, "bpm": tap_bpm(show, n), "assigned": [label(u) for u in units if u["tempo"] == n]}
            for n in range(1, TEMPOS + 1)]


def _clamped(bpm: int) -> int:
    return min(max(bpm, BPM[0]), BPM[1])


def tempo_edits(show: ShowFile, tempos: list[dict[str, Any]]) -> tuple[list[FieldEdit], list[dict[str, Any]]]:
    """Set tap tempos and carry each into the modules assigned to it. item = {tempo: 1-4, bpm: 25-300}."""
    edits: list[FieldEdit] = []
    summary: list[dict[str, Any]] = []
    units = fx_units(show) + premium_units(show)
    seen: set[int] = set()
    for item in tempos:
        tempo, bpm = item["tempo"], item["bpm"]
        if type(tempo) is not int or not 1 <= tempo <= TEMPOS:
            raise ValueError(f"tempo must be 1-{TEMPOS}")
        if type(bpm) is not int or not BPM[0] <= bpm <= BPM[1]:
            raise ValueError(f"bpm must be a whole number from {BPM[0]} to {BPM[1]}")
        if tempo in seen:
            raise ValueError(f"Tap Tempo {tempo} appears twice")
        seen.add(tempo)
        edits.append(FieldEdit("Mixing", f"Tempo[{tempo - 1}]", "Bpm", bpm))
        updated = 0
        for unit in units:
            if unit["tempo"] != tempo or not unit["tempo_sync_capable"]:
                continue
            updated += 1
            edits += _premium_bpm_edits(show, unit, bpm) if "rack" in unit else _fx_bpm_edits(unit["slot"], unit["library"], bpm)
        summary.append({"tempo": tempo, "bpm": bpm, "modules_updated": updated})
    if not edits:
        raise ValueError("No tempo given")
    return edits, summary


def switch_edits(show: ShowFile, fx: list[dict[str, Any]], premium: list[dict[str, Any]]) -> tuple[list[FieldEdit], list[dict[str, Any]]]:
    """Bypass and tempo assignment. fx item = {slot, bypass?, tempo?}, premium item = {rack, slot, side?, bypass?, tempo?}."""
    fx_found = {u["slot"]: u for u in fx_units(show)}
    premium_found = {(u["rack"], u["slot"], u["side"]): u for u in premium_units(show)}
    edits: list[FieldEdit] = []
    summary: list[dict[str, Any]] = []
    seen: set[tuple] = set()
    for item in [{**i, "kind": "fx"} for i in fx] + [{**i, "kind": "premium"} for i in premium]:
        if item["kind"] == "fx":
            key, unit, name = item["slot"], fx_found.get(item["slot"]), f"FX{item['slot']}"
        else:
            key = (item["rack"], item["slot"], item.get("side") or "A")
            unit, name = premium_found.get(key), f"Premium {key[0]}{key[1]} {key[2]}"
        if unit is None:
            raise ValueError(f"No module at {name} (use the first slot of a module; side B only exists on Dual modules)")
        if (item["kind"], key) in seen:
            raise ValueError(f"{name} appears twice")
        seen.add((item["kind"], key))
        bypass, tempo = item.get("bypass"), item.get("tempo")
        if bypass is None and tempo is None:
            raise ValueError(f"{name}: give bypass or tempo")
        fx_base = f"FX[{unit['slot'] - 1}]"
        side_path = f"{rack._block(unit['rack'], unit['slot'])}/LR[{'AB'.index(unit['side'])}]" if item["kind"] == "premium" else ""
        applied: dict[str, Any] = {"target": name, "module": unit["module"]}
        if bypass is not None:
            edits.append(FieldEdit("FX", fx_base, "Bypass", int(bool(bypass))) if item["kind"] == "fx"
                         else FieldEdit("PremiumRack", side_path, "Bypass", int(bool(bypass))))
            applied["bypass"] = bool(bypass)
        if tempo is not None:
            if tempo not in _ASSIGN or isinstance(tempo, bool):
                raise ValueError(f'{name}: tempo must be "off", 1-{TEMPOS} or "{MIDI_CLK}"')
            if tempo != "off" and not unit["tempo_sync_capable"]:
                raise ValueError(f"{name}: {unit['module']} has no tempo sync, so no Tap Tempo can be assigned")
            raw = _ASSIGN.index(tempo)
            edits.append(FieldEdit("FX", f"{fx_base}/Param", "TempoAssign", raw) if item["kind"] == "fx"
                         else FieldEdit("PremiumRack", side_path, "TempoAssign", raw))
            applied["tempo"] = tempo
            if type(tempo) is int and tempo:
                bpm = _clamped(tap_bpm(show, tempo))
                edits += (_fx_bpm_edits(unit["slot"], unit["library"], bpm) if item["kind"] == "fx"
                          else _premium_bpm_edits(show, unit, bpm))
                applied["bpm"] = bpm
        summary.append(applied)
    if not edits:
        raise ValueError("No switch given")
    return edits, summary
