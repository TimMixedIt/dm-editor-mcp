"""Insert of input channels (1-120), mix buses (1-48), matrices (1-12) and stereo masters: on, point and four slots A-D.

A slot holds the return of the insert in InputChannel[n]|Mix[n]/Insert[0]/Module[k]/Patch[0] Source (uint 4 bytes,
0 = empty). Like the DM Editor, patching a slot also patches the send: the input of the rack slot (Premium a-d, FX, EQ)
gets the source "insert point A-D of this channel or bus". For Outboard the slot holds the input port that returns the
signal, and an output port carries the insert point. Factory Point: channel 60 (Pre DYN1), bus 200 (Pre Proc).

Editor-confirmed: m64 (on, point, Premium a, FX, automatic send), m107 (Premium b/c/d, EQ, Outboard).
Matrix and stereo masters (1=ST A L, 2=ST A R, 3=ST B L, 4=ST B R, each entry on its own) use the same layout and
the points of a mix bus (m360-m364). The Editor couples on and point of L and R of a stereo master, so both are
written to the pair; the slots stay per side.

Rack codes: base + (slot-1)*16 + side (A = 0, B = 1); Premium rack b, c, d add 0x8000 per rack.
"""

from __future__ import annotations

from typing import Any

from .fields import FieldEdit, decode_source, encode_source, output_counts, read_fields
from .rack import eq_type, fx_occupancy, occupancy

SECTION = "Mixing"
OUTPUT_SECTION = "Processing"
SOURCES = {"channel": ("InputChannel", 120), "bus": ("Mix", 48), "matrix": ("Matrix", 12), "stereo": ("Stereo", 4)}
SEND_KINDS = {"channel": "ins_ch", "bus": "ins_mx", "matrix": "ins_mt", "stereo": "ins_st"}  # rack input codes read in m22
CHANNEL_POINTS = {"PRE_FILTER": 30, "PRE_DYN1": 60, "PRE_FADER": 100, "POST_ON": 120}  # Editor: 60/100 in m64, 30/120 shown in m65
# Bus points shown by the Editor in m65: 30 Pre Filter, 200 Pre Proc, 120 Post ON; 60 and 100 are blank for a bus.
# Pre Delay 80 and Post Fader 110: written by the Editor in m363 (Mix, Matrix and stereo master).
BUS_POINTS = {"PRE_FILTER": 30, "PRE_PROC": 200, "PRE_DELAY": 80, "POST_FADER": 110, "POST_ON": 120}
PATCH_BASE = {"premium": 0x6600000, "fx": 0x6C00000, "eq": 0x6800000}
PREMIUM_UNITS = "abcd"
PREMIUM_STRIDE = 0x8000
RACK_SLOTS = {"premium": 16, "fx": 16, "eq": 32}
SLOTS = "ABCD"
RETURN_KINDS = ("omni_in", "aes_in", "dante_in", "usb_in", "py_in")
SEND_PORTS = {"omni_out": "Omni", "aes_out": "AES", "dante_out": "Dante", "usb_out": "USB", "py_out": "PY"}


def encode_patch(patch: dict[str, Any]) -> int:
    """Stored code of a slot patch: none, premium (unit a-d), fx, eq or outboard (the code of its return port)."""
    if not isinstance(patch, dict) or "rack" not in patch:
        raise ValueError("patch needs a rack: none, premium, fx, eq or outboard")
    rack = patch["rack"]
    if rack == "none":
        if set(patch) != {"rack"}:
            raise ValueError("rack none takes no slot or side")
        return 0
    if rack == "outboard":
        if set(patch) != {"rack", "send", "return"} or not all(isinstance(patch[k], dict) for k in ("send", "return")):
            raise ValueError('outboard takes send {"kind": "omni_out"|..., "port": n} and return {"kind": "omni_in"|..., "port": n}')
        if patch["send"].get("kind") not in SEND_PORTS or type(patch["send"].get("port")) is not int:
            raise ValueError(f"send.kind must be one of {', '.join(SEND_PORTS)}, with a port")
        if patch["return"].get("kind") not in RETURN_KINDS:
            raise ValueError(f"return.kind must be one of {', '.join(RETURN_KINDS)}")
        return encode_source(patch["return"])
    if rack not in PATCH_BASE:
        raise ValueError("rack must be none, premium, fx, eq or outboard")
    wanted = {"rack", "slot", "side"}
    if set(patch) - ({"unit"} if rack == "premium" else set()) != wanted:
        raise ValueError("patch takes rack, slot and side" + (" (and unit a-d)" if rack == "premium" else ""))
    slot, side, unit = patch["slot"], patch["side"], patch.get("unit", "a")
    if type(slot) is not int or not 1 <= slot <= RACK_SLOTS[rack]:
        raise ValueError(f"slot must be 1-{RACK_SLOTS[rack]}")
    if side not in ("A", "B"):
        raise ValueError("side must be A or B")
    if unit not in tuple(PREMIUM_UNITS):
        raise ValueError("unit must be a, b, c or d (e/f have no DSP)")
    offset = PREMIUM_UNITS.index(unit) * PREMIUM_STRIDE if rack == "premium" else 0
    return PATCH_BASE[rack] + offset + (slot - 1) * 16 + (side == "B")


def decode_patch(code: int) -> dict[str, Any]:
    """Inverse of encode_patch (outboard without its send, which sits on the output port); unknown codes are {"raw": code}."""
    if code == 0:
        return {"rack": "none", "raw": 0}
    for rack, base in PATCH_BASE.items():
        offset, unit = code - base, 0
        if rack == "premium" and 0 <= offset < len(PREMIUM_UNITS) * PREMIUM_STRIDE:
            unit, offset = divmod(offset, PREMIUM_STRIDE)
        if 0 <= offset < RACK_SLOTS[rack] * 16 and offset % 16 in (0, 1):
            found = {"rack": rack, "slot": offset // 16 + 1, "side": "AB"[offset % 16], "raw": code}
            return {**found, "unit": PREMIUM_UNITS[unit]} if rack == "premium" else found
    source = decode_source(code)
    if source["kind"] in RETURN_KINDS:
        return {"rack": "outboard", "return": {"kind": source["kind"], "port": source["port"]}, "raw": code}
    return {"raw": code}


def _rack_input(patch: dict[str, Any]) -> str:
    """Mixing path of the input of the rack slot side a decoded patch returns from."""
    slot, side = patch["slot"] - 1, "AB".index(patch["side"])
    if patch["rack"] == "premium":
        return f"PremiumRack[{PREMIUM_UNITS.index(patch.get('unit', 'a'))}]/Slot[{slot}]/InputPort[{side}]/Patch"
    if patch["rack"] == "fx":
        return f"EffectRack/Slot[{slot}]/InputPort[{side}]/Patch"
    return f"GEQRack2[{slot}]/AB[{side}]/Patch"


def _check_number(source: str, number: Any) -> str:
    if source not in SOURCES:
        raise ValueError("source must be channel, bus, matrix or stereo")
    collection, count = SOURCES[source]
    if type(number) is not int or not 1 <= number <= count:
        raise ValueError(f"{source} must be 1-{count}")
    return collection


def _point_code(source: str, point: Any) -> int:
    table = CHANNEL_POINTS if source == "channel" else BUS_POINTS
    if point not in table:
        raise ValueError(f"point for {source} must be one of {', '.join(table)}")
    return table[point]


def _source(show: Any, section: str, path: str) -> int:
    value = read_fields(show, section, path, "Source")[0]["value"]
    return value["raw"] if isinstance(value, dict) else value


def _sends(show: Any) -> dict[int, list[tuple[str, int, str]]]:
    """Insert source code -> output ports carrying it, as (kind, port, path)."""
    counts, found = output_counts(show), {}
    for kind, name in SEND_PORTS.items():
        for row, value in enumerate(read_fields(show, OUTPUT_SECTION, f"{name}/OutputPort[0:{counts[kind]}]/Patch", "Source")):
            code = value["value"]["raw"] if isinstance(value["value"], dict) else value["value"]
            if code:
                found.setdefault(code, []).append((kind, row + 1, f"{name}/OutputPort[{row}]/Patch"))
    return found


def _slot_users(show: Any) -> dict[int, list[tuple[str, str]]]:
    """Slot patch code -> insert slots that hold it, as (collection[number-1], path)."""
    found: dict[int, list[tuple[str, str]]] = {}
    for collection, count in SOURCES.values():
        for k in range(len(SLOTS)):
            values = read_fields(show, SECTION, f"{collection}[0:{count}]/Insert[0]/Module[{k}]/Patch[0]", "Source")
            for i, value in enumerate(values):
                code = value["value"]["raw"] if isinstance(value["value"], dict) else value["value"]
                if code:
                    found.setdefault(code, []).append((collection, f"{collection}[{i}]/Insert[0]/Module[{k}]/Patch[0]"))
    return found


def edits(show: Any, items: list[dict[str, Any]], source: str = "channel") -> list[FieldEdit]:
    """item = {number, on?, point?: name, slots?: {"A"|"B"|"C"|"D": patch}, replace?}; only given fields change.

    A rack input, output port or rack return that something else uses is only taken over with replace=true (the
    Editor asks "Steal this patch?" there)."""
    out: list[FieldEdit] = []
    changes: list[tuple[str, int, str, dict[str, Any], int, bool]] = []  # path, ins code, label, patch, code, replace
    switches: dict[tuple[str, str], int] = {}  # (path, field) -> value
    for item in items:
        collection = _check_number(source, item.get("number"))
        base = f"{collection}[{item['number'] - 1}]/Insert[0]"
        wanted = {}
        if item.get("on") is not None:
            wanted["On"] = int(bool(item["on"]))
        if item.get("point") is not None:
            wanted["Point"] = _point_code(source, item["point"])
        index = item["number"] - 1
        for i in ((index & ~1, index | 1) if source == "stereo" else (index,)):
            for field, value in wanted.items():
                key = (f"{collection}[{i}]/Insert[0]", field)
                if switches.setdefault(key, value) != value:
                    raise ValueError("L and R of a stereo master share on and point; the values differ")
        for letter, patch in (item.get("slots") or {}).items():
            if letter not in SLOTS:
                raise ValueError("slot letters are A, B, C or D")
            path = f"{base}/Module[{SLOTS.index(letter)}]/Patch[0]"
            code = encode_patch(patch)
            ins = encode_source({"kind": SEND_KINDS[source], "port": item["number"], "point": letter})
            changes.append((path, ins, f"{source} {item['number']} insert {letter}", patch, code, bool(item.get("replace"))))
    out = [FieldEdit(SECTION, path, field, value) for (path, field), value in switches.items()]
    if len({c[0] for c in changes}) != len(changes):
        raise ValueError("Repeated change of one insert slot")
    if changes:
        out += _patch_edits(show, changes)
    if not out:
        raise ValueError("No insert given")
    return out


def _patch_edits(show: Any, changes: list[tuple[str, int, str, dict[str, Any], int, bool]]) -> list[FieldEdit]:
    sends, users, counts = _sends(show), _slot_users(show), output_counts(show)
    changed_paths = {c[0] for c in changes}
    planned: dict[tuple[str, str], int] = {}
    # first release what the changed slots used before
    for path, ins, _, _, code, _ in changes:
        old = decode_patch(_source(show, SECTION, path))
        if old.get("rack") in PATCH_BASE and old["raw"] != code and _source(show, SECTION, _rack_input(old)) == ins:
            planned[SECTION, _rack_input(old)] = 0
        for _, _, port_path in sends.get(ins, []):
            planned[OUTPUT_SECTION, port_path] = 0
    taken: set[tuple[str, str]] = set()

    def claim(section: str, path: str, value: int, label: str, what: str, replace: bool) -> None:
        if (section, path) in taken:
            raise ValueError(f"{what} is used twice in this call")
        taken.add((section, path))
        now = planned.get((section, path), _source(show, section, path))
        if now not in (0, value) and not replace:
            raise ValueError(f"{label}: {what} is already patched to {_name(now)}. Pass replace=true to take it over.")
        planned[section, path] = value

    returns: set[int] = set()
    for path, ins, label, patch, code, replace in changes:
        planned[SECTION, path] = code
        if patch["rack"] == "none":
            continue
        if patch["rack"] == "outboard":
            kind, port = patch["send"]["kind"], patch["send"]["port"]
            if not 1 <= port <= counts[kind]:
                raise ValueError(f"{kind} port must be 1-{counts[kind]}")
            claim(OUTPUT_SECTION, f"{SEND_PORTS[kind]}/OutputPort[{port - 1}]/Patch", ins, label, f"{kind} {port}", replace)
            continue
        where = f"{patch['rack']} {patch.get('unit', '') if patch['rack'] == 'premium' else ''}{patch['slot']} {patch['side']}"
        if patch["rack"] == "eq" and patch["side"] == "B" and eq_type(show, patch["slot"]) == "31BandGEQ":
            raise ValueError(f"EQ {patch['slot']} is a 31BandGEQ and only has side A")
        if code in returns:
            raise ValueError(f"{where} is used twice in this call")
        returns.add(code)
        for _, other in users.get(code, []):
            if other not in changed_paths:
                if not replace:
                    raise ValueError(f"{label}: {where} already returns to {other}. Pass replace=true to take it over.")
                planned[SECTION, other] = 0
        claim(SECTION, _rack_input(patch), ins, label, f"the input of {where}", replace)
    return [FieldEdit(section, path, "Source", value) for (section, path), value in planned.items()
            if _source(show, section, path) != value]


def _name(code: int) -> str:
    source = decode_source(code)
    if source["kind"] == "raw":
        return source["hex"]
    return f"{source['kind']} {source['port']}" + (f" point {source['point']}" if "point" in source else "")


def warnings(show: Any, items: list[dict[str, Any]]) -> list[str]:
    """Patched rack slots that hold no processor, so the inserted signal is lost."""
    premium, fx = occupancy(show), fx_occupancy(show)
    covered = lambda mounted, slot: any(first <= slot < first + size for first, size, _ in mounted)
    found = []
    for item in items:
        for patch in (item.get("slots") or {}).values():
            rack, slot = patch.get("rack"), patch.get("slot")
            if rack == "premium" and not covered(premium[patch.get("unit", "a")], slot):
                found.append(f"Premium {patch.get('unit', 'a')}{slot} is empty: mount a module (apply_rack_slots).")
            elif rack == "fx" and not covered(fx, slot):
                found.append(f"FX{slot} is empty: mount a module (apply_fx_slots).")
            elif rack == "eq" and eq_type(show, slot) == "Blank":
                found.append(f"EQ {slot} is blank: set a type (apply_eq_slots).")
    return list(dict.fromkeys(found))


def settings(show: Any, source: str = "channel", number: int | None = None) -> list[dict[str, Any]]:
    """Insert on, point (name, or raw value if unknown) and slots A-D of one channel, bus, matrix or stereo master, or of all of them when number is None."""
    collection = _check_number(source, number) if number is not None else SOURCES[source][0]
    count = SOURCES[source][1]
    first, stop = (number - 1, number) if number is not None else (0, count)
    span = f"{collection}[{first}:{stop}]/Insert[0]"
    rd = lambda sub, field: [r["value"] for r in read_fields(show, SECTION, f"{span}{sub}", field)]
    names = {v: k for k, v in (CHANNEL_POINTS if source == "channel" else BUS_POINTS).items()}
    ons, points = rd("", "On"), rd("", "Point")
    slots = [rd(f"/Module[{k}]/Patch[0]", "Source") for k in range(len(SLOTS))]
    sends = None
    rows = []
    for i in range(stop - first):
        row_slots = {}
        for k, letter in enumerate(SLOTS):
            patch = decode_patch(slots[k][i]["raw"] if isinstance(slots[k][i], dict) else slots[k][i])
            if patch.get("rack") == "outboard":
                sends = _sends(show) if sends is None else sends
                ins = encode_source({"kind": SEND_KINDS[source], "port": first + i + 1, "point": letter})
                ports = sends.get(ins, [])
                patch["send"] = {"kind": ports[0][0], "port": ports[0][1]} if ports else None
            row_slots[letter] = patch
        rows.append({"number": first + i + 1, "on": bool(ons[i]), "point": names.get(points[i], points[i]), "slots": row_slots})
    return rows
