"""To Stereo of input channels (1-120) and mix buses (1-48): ST A, ST B, LCR switch, CSR, pan; buses also send point and Follow.

Fields: InputChannel[n]/ToStereo and Mix[n]/ToStereo in section Mixing. Belegt in m64-setup.dmxf (DM Editor 2.0.0) for
ST A/B, LCR, CSR, pan (-63..63 on the Editor's L63..R63 scale) and the bus point (Pre Delay 80, Post Fader 110);
bus LCR mode, TO LCR and CSR in m450/m451. The bus Follow bits survive an Editor save (m452/m453) but the Editor shows no
switch for them, so they stay experimental.
Mix buses in a stereo pair (Mix[2k] Signal Relation 128, Mix[2k+1] Relation 1) store every value in both entries.
With Pan Link on such a pair (Mix[2k] and Mix[2k+1] Signal PanLink 1), a channel's pan is also written to
InputChannel[n]/ToMix[2k] and ToMix[2k+1].
"""

from __future__ import annotations

from typing import Any

from .fields import FieldEdit, read_fields
from .showfile import ShowFile

SECTION = "Mixing"
SOURCES = {"channel": 120, "bus": 48}
# Bus To Stereo points: 80 and 110 from the Editor file m64, the other five shown correctly by the Editor in m65 (roundtrip m66).
POINTS = {"PRE_FILTER": 30, "PRE_PROC": 200, "MID_PROC": 210, "PRE_DELAY": 80, "PRE_FADER": 100, "POST_FADER": 110, "POST_ON": 120}
POINT_NAMES = {value: name for name, value in POINTS.items()}
MODES = {"ST": "ST/M", "LCR": "LCR"}
MODE_NAMES = {raw: mode for mode, raw in MODES.items()}
CSR = (0, 100)
PAN = (-63, 63)
PAIR_RELATION = (128, 1)  # Mix[2k] is the left entry, Mix[2k+1] the right entry of a stereo pair
BOOL_KEYS = {"st_a": "ToStereoA", "st_b": "ToStereoB", "to_lcr": "ToLCR"}
FOLLOW_KEYS = {"follow_on": "FollowOn", "follow_fader": "FollowFader", "follow_dca": "FollowDCA"}  # mix buses only
ALLOWED = {"number", "st_a", "st_b", "mode", "to_lcr", "csr", "pan", "point", *FOLLOW_KEYS}


def _path(source: str, number: Any) -> str:
    if source not in SOURCES:
        raise ValueError("source must be channel or bus")
    limit = SOURCES[source]
    if type(number) is not int or not 1 <= number <= limit:
        raise ValueError(f"{source} number must be 1-{limit}")
    return f"InputChannel[{number - 1}]/ToStereo" if source == "channel" else f"Mix[{number - 1}]/ToStereo"


def _pairs(show: ShowFile) -> tuple[set[int], set[int]]:
    """Stereo pair indices k (buses 2k+1 and 2k+2) and the subset with Pan Link on both entries."""
    relation = [row["value"] for row in read_fields(show, SECTION, "Mix[0:48]/Signal[0]", "Relation")]
    link = [row["value"] for row in read_fields(show, SECTION, "Mix[0:48]/Signal[0]", "PanLink")]
    paired = {k for k in range(24) if (relation[2 * k], relation[2 * k + 1]) == PAIR_RELATION}
    return paired, {k for k in paired if link[2 * k] == 1 and link[2 * k + 1] == 1}


def _flag(item: dict[str, Any], key: str) -> int:
    if type(item[key]) is not bool:
        raise ValueError(f"{key} must be true or false")
    return int(item[key])


def _limited(item: dict[str, Any], key: str, low: int, high: int) -> int:
    value = item[key]
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f"{key} must be an integer between {low} and {high}")
    return value


def edits(show: ShowFile, items: list[dict[str, Any]], source: str = "channel") -> list[FieldEdit]:
    """item = {number, st_a?, st_b?, mode? ("ST"|"LCR"), to_lcr?, csr? (0-100), pan? (-63..63),
    point?, follow_on?, follow_fader?, follow_dca? (bus only)}; only given fields change.
    A bus in a stereo pair writes both entries; a channel's pan also writes its ToMix pan on linked pairs."""
    if not items:
        raise ValueError("No channel or bus given")
    paired, linked = _pairs(show)
    out: list[FieldEdit] = []
    for item in items:
        unknown = set(item) - ALLOWED
        if unknown:
            raise ValueError(f"Unknown keys: {', '.join(sorted(unknown))}")
        number = item.get("number")
        path = _path(source, number)
        bus_only = [key for key in ("point", *FOLLOW_KEYS) if key in item]
        if bus_only and source != "bus":
            raise ValueError(f"{', '.join(bus_only)}: only for mix buses")
        values: list[tuple[str, int | str]] = []
        for key, field in (BOOL_KEYS | FOLLOW_KEYS).items():
            if item.get(key) is not None:
                values.append((field, _flag(item, key)))
        if item.get("mode") is not None:
            if item["mode"] not in MODES:
                raise ValueError("mode must be ST or LCR")
            values.append(("PanMode", MODES[item["mode"]]))
        if item.get("csr") is not None:
            values.append(("CSR", _limited(item, "csr", *CSR)))
        if item.get("pan") is not None:
            values.append(("Pan", _limited(item, "pan", *PAN)))
        if item.get("point") is not None:
            if item["point"] not in POINTS:
                raise ValueError(f"point must be one of {', '.join(POINTS)}")
            values.append(("Point", POINTS[item["point"]]))
        if not values:
            raise ValueError("Give at least one setting for each channel or bus")
        # a bus in a stereo pair stores every value in both entries (Mix[2k] and Mix[2k+1])
        targets = [f"Mix[{2 * ((number - 1) // 2) + side}]/ToStereo" for side in (0, 1)] if source == "bus" and (number - 1) // 2 in paired else [path]
        out += [FieldEdit(SECTION, target, field, value) for target in targets for field, value in values]
        if source == "channel" and "pan" in item:
            # Pan Link: the channel's pan also goes to its ToMix sends on every linked stereo pair
            out += [FieldEdit(SECTION, f"InputChannel[{number - 1}]/ToMix[{bus}]", "Pan", item["pan"]) for k in sorted(linked) for bus in (2 * k, 2 * k + 1)]
    return out


def settings(show: ShowFile, source: str = "channel", number: int | None = None) -> list[dict[str, Any]]:
    """To Stereo of one channel or bus, or of all of them when number is None. Buses add point, the Follow switches and paired (in a stereo pair)."""
    base = "InputChannel" if source == "channel" else "Mix"
    count = SOURCES.get(source)
    if count is None:
        raise ValueError("source must be channel or bus")
    span = _path(source, number)[:-len("/ToStereo")] if number is not None else f"{base}[0:{count}]"
    rd = lambda field: [row["value"] for row in read_fields(show, SECTION, f"{span}/ToStereo", field)]
    modes, csr, pan = rd("PanMode"), rd("CSR"), rd("Pan")
    st_a, st_b, lcr = rd("ToStereoA"), rd("ToStereoB"), rd("ToLCR")
    points = rd("Point") if source == "bus" else None
    follow = {key: rd(field) for key, field in FOLLOW_KEYS.items()} if source == "bus" else {}
    paired, _ = _pairs(show) if source == "bus" else (set(), set())
    first = number if number is not None else 1
    rows = []
    for i in range(len(modes)):
        row = {"number": first + i, "st_a": bool(st_a[i]), "st_b": bool(st_b[i]), "mode": MODE_NAMES.get(modes[i], modes[i]),
               "to_lcr": bool(lcr[i]), "csr": csr[i], "pan": pan[i]}
        if points is not None:
            row["point"] = POINT_NAMES.get(points[i], points[i])
            row.update({key: bool(values[i]) for key, values in follow.items()})
            row["paired"] = (first + i - 1) // 2 in paired
        rows.append(row)
    return rows
