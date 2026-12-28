"""Bus setup of mix bus pairs (MX1/2 to MX47/48) and matrix pairs (MT1/2 to MT11/12): signal type STEREO or Mono x2,
bus type FIXED or VARI, Pan Link on or off (mix buses). Each step writes what the DM Editor 2.0.0 writes for it
(m64 against 01-base; back steps m411-m414). Mix Minus needs the Broadcast Package and Pan Link of matrix pairs
is not verified, both are refused. Pairs are given by their first, odd bus number (3 for MX3/4).
Raw values: Signal Relation 128/1 = stereo, 0/0 = Mono x2."""

from __future__ import annotations

from typing import Any

from . import models
from .fields import FieldEdit, read_fields
from .showfile import ShowFile

SECTION = "Mixing"
CHANNELS = 120
COUNTS = {"bus": 48, "matrix": 12}  # buses or matrices; pairs are the odd numbers below each count
ITEM_KEYS = {"pair", "signal_type", "bus_type", "pan_link"}
STEREO = (128, 1)  # Signal Relation of the odd and the even bus of a stereo pair
MONO = (0, 0)


def _pairs(target: str) -> list[int]:
    return list(range(1, COUNTS[target], 2))


def _collection(target: str) -> str:
    return "Mix" if target == "bus" else "Matrix"


def _check_target(target: str) -> None:
    if target not in COUNTS:
        raise ValueError("target must be bus or matrix")


def _relations(show: ShowFile, target: str) -> list[int]:
    collection, count = _collection(target), COUNTS[target]
    return [row["value"] for row in read_fields(show, SECTION, f"{collection}[0:{count}]/Signal[0]", "Relation")]


def _signal(first: int, second: int) -> str:
    if (first, second) == STEREO:
        return "STEREO"
    if (first, second) == (0, 0):
        return "MONO_X2"
    return "OTHER"


def settings(show: ShowFile, target: str = "bus") -> list[dict[str, Any]]:
    """One row per pair: signal_type (STEREO, MONO_X2 or OTHER with raw relation values); bus and bus_type, Pan Link of the odd bus for mix buses."""
    _check_target(target)
    relations = _relations(show, target)
    bus_types = pan_links = None
    if target == "bus":
        bus_types = [row["value"] for row in read_fields(show, SECTION, "Mix[0:48]", "BusType")]
        pan_links = [row["value"] for row in read_fields(show, SECTION, "Mix[0:48]/Signal[0]", "PanLink")]
    rows = []
    for pair in _pairs(target):
        row = {"pair": pair, "signal_type": _signal(relations[pair - 1], relations[pair]), "relation": [relations[pair - 1], relations[pair]]}
        if target == "bus":
            row["bus_type"] = bus_types[pair - 1]
            row["pan_link"] = bool(pan_links[pair - 1])
        rows.append(row)
    return rows


def edits(show: ShowFile, items: list[dict[str, Any]], target: str = "bus") -> list[FieldEdit]:
    """item = {pair (odd first bus number), signal_type?: "STEREO"|"MONO_X2", bus_type?: "FIXED"|"VARI" (bus only),
    pan_link?: bool (bus only)}; only given fields change."""
    channels = models.LIMITS[show.model].inputs  # sends of channels the model does not have stay untouched
    _check_target(target)
    if not items:
        raise ValueError("No pair given")
    collection = _collection(target)
    relations = _relations(show, target)
    bus_types = pan_links = None
    if target == "bus":
        bus_types = [row["value"] for row in read_fields(show, SECTION, "Mix[0:48]", "BusType")]
        pan_links = [row["value"] for row in read_fields(show, SECTION, "Mix[0:48]/Signal[0]", "PanLink")]
    seen: set[int] = set()
    out: list[FieldEdit] = []
    for item in items:
        pair = item.get("pair")
        if type(pair) is not int or pair not in _pairs(target):
            raise ValueError(f"pair must be an odd number 1-{COUNTS[target] - 1} (the first bus of the pair, e.g. 3 for {'MX3/4' if target == 'bus' else 'MT3/4'})")
        if pair in seen:
            raise ValueError(f"pair {pair} is given twice")
        seen.add(pair)
        if set(item) - ITEM_KEYS:
            raise ValueError(f"unknown keys: {', '.join(sorted(set(item) - ITEM_KEYS))}")
        signal, bus_type, pan_link = item.get("signal_type"), item.get("bus_type"), item.get("pan_link")
        if target == "matrix" and (bus_type is not None or pan_link is not None):
            raise ValueError("bus_type and pan_link exist only for mix buses (Pan Link of matrices is not verified)")
        if signal not in (None, "STEREO", "MONO_X2"):
            raise ValueError("signal_type must be STEREO or MONO_X2")
        if bus_type not in (None, "FIXED", "VARI"):
            raise ValueError("bus_type must be FIXED or VARI")
        if pan_link not in (None, True, False):
            raise ValueError("pan_link must be true or false")
        if signal is None and bus_type is None and pan_link is None:
            raise ValueError("Give at least one setting for each pair")
        current = (relations[pair - 1], relations[pair])
        stereo_after = signal == "STEREO" or (signal is None and current == STEREO)
        buses = (pair - 1, pair)  # zero-based schema indices of the two buses
        if bus_type is not None and stereo_after:
            raise ValueError("bus_type can be changed only on a Mono x2 pair")
        if bus_type == "VARI" and any(bus_types[index] != "FIXED" for index in buses):
            raise ValueError("bus_type VARI: the pair is not FIXED (the step would switch its sends to -inf)")
        if pan_link is True and not stereo_after:
            raise ValueError("pan_link needs a stereo pair: give signal_type STEREO for it too (or it must already be stereo)")
        if pan_link is False and not (stereo_after or current == STEREO):
            raise ValueError("pan_link false needs a stereo pair")
        if signal == "MONO_X2":
            if current != STEREO:
                raise ValueError("signal_type MONO_X2: the pair is not stereo")
            if target == "bus" and pan_link is not False and any(pan_links[index] for index in buses):
                raise ValueError("signal_type MONO_X2: the pair has Pan Link on, give pan_link false too")
        if signal is not None:
            stereo = signal == "STEREO"
            for index, relation in zip(buses, STEREO if stereo else MONO):
                out.append(FieldEdit(SECTION, f"{collection}[{index}]/Signal[0]", "Relation", relation))
                out.append(FieldEdit(SECTION, f"{collection}[{index}]", "DelayGang", int(stereo)))
                if target == "bus":
                    out.append(FieldEdit(SECTION, f"Mix[{index}]/ToStereo[0]", "PanType", "BALANCE" if stereo else "PAN"))
        if bus_type is not None:
            # The Editor resets the input sends: FIXED to 0 dB and off, VARI to -inf and on.
            level, on = (0, 0) if bus_type == "FIXED" else (-32768, 1)
            for index in buses:
                out.append(FieldEdit(SECTION, f"Mix[{index}]", "BusType", bus_type))
            for channel in range(channels):
                for index in buses:
                    out.append(FieldEdit(SECTION, f"InputChannel[{channel}]/ToMix[{index}]", "Level", level))
                    out.append(FieldEdit(SECTION, f"InputChannel[{channel}]/ToMix[{index}]", "On", on))
        if pan_link is False:
            for index in buses:
                out.append(FieldEdit(SECTION, f"Mix[{index}]/Signal[0]", "PanLink", 0))
        if pan_link:
            pans = [row["value"] for row in read_fields(show, SECTION, f"InputChannel[0:{channels}]/ToStereo[0]", "Pan")]
            for index in buses:
                out.append(FieldEdit(SECTION, f"Mix[{index}]/Signal[0]", "PanLink", 1))
            for channel, pan in enumerate(pans):
                for index in buses:
                    out.append(FieldEdit(SECTION, f"InputChannel[{channel}]/ToMix[{index}]", "Pan", pan))
    return out
