"""Mix bus (MX1-48), matrix (MT1-12) and stereo master (ST A, ST B) basics: name, fader level and on, delay and EQ/dynamics order. Raw units read from DM Editor 2.0.0 (m35-m37):
Fader Level 0.01 dB (-32768 = -inf), Delay Time in microseconds (100000 = 100.00 ms, Editor maximum 1000 ms), EQDynOrder 0 = EQ > DYN1, 1 = DYN1 > EQ.
The EQ itself goes through channel_eq with scope "bus", "matrix" or "stereo"."""

from __future__ import annotations

from typing import Any

from .channel import _SPECS, InputParameter
from .fields import FieldEdit, read_fields
from .showfile import ShowFile

SECTION = "Mixing"
# scope -> (collection, count, entries per number); a stereo master is stored as an L and an R entry that the Editor keeps equal
SCOPES = {"bus": ("Mix", 48, 1), "matrix": ("Matrix", 12, 1), "stereo": ("Stereo", 2, 2)}
FADER_DB = (-70.0, 10.0)  # +10 is the Editor maximum, -70 the lowest finite step seen on sends; -inf is "-inf"
MINUS_INF = -32768
DELAY_MS = (0.0, 1000.0)  # the Editor clamps higher values to 1000 ms
ORDERS = {"EQ>DYN1": 0, "DYN1>EQ": 1}
COLORS = _SPECS[InputParameter.COLOR].choices  # the Editor's lists, verified by Codex for input channels and here for outputs (m53, m54)
ICONS = _SPECS[InputParameter.ICON].choices
BALANCE = (-63, 63)
# Mono: ST B only (Editor: field STEREO/MONO in the selected channel view, DM7 manual "ST Mode and LCR Mode"; m61-m63)  # stereo masters only; the Editor shows raw -15 as L15 and clamps a higher value to R63


def _paths(number: Any, scope: str) -> list[str]:
    collection, count, stride = SCOPES[scope]
    if type(number) is not int or not 1 <= number <= count:
        raise ValueError(f"{scope} must be 1-{count}")
    return [f"{collection}[{(number - 1) * stride + k}]" for k in range(stride)]


def edits(items: list[dict[str, Any]], scope: str = "bus") -> list[FieldEdit]:
    """item = {bus (number of the bus, matrix or stereo master), name?, color?, icon?, fader_db?, fader_on?, delay_on?, delay_ms?, eq_order?, balance? (stereo only), mono? (ST B only)}; only given fields change."""
    out: list[FieldEdit] = []
    for item in items:
        for path in _paths(item["bus"], scope):
            out += _item_edits(item, path)
    if not out:
        raise ValueError("No bus given")
    return out


def _item_edits(item: dict[str, Any], path: str) -> list[FieldEdit]:
    out: list[FieldEdit] = []
    if item.get("mono") is not None:
        if path not in ("Stereo[2]", "Stereo[3]"):
            raise ValueError("mono exists only on ST B (stereo 2); the Editor offers no Mono switch for ST A, buses or matrices")
        out.append(FieldEdit(SECTION, path, "Mono", int(bool(item["mono"]))))
    if item.get("balance") is not None:
        balance = item["balance"]
        if not path.startswith("Stereo"):
            raise ValueError("balance exists only on the stereo masters")
        if type(balance) is not int or not BALANCE[0] <= balance <= BALANCE[1]:
            raise ValueError(f"balance must be an integer between {BALANCE[0]} (L) and {BALANCE[1]} (R)")
        out.append(FieldEdit(SECTION, f"{path}/Out", "Balance", balance))
    if item.get("name") is not None:
        name = item["name"]
        if not isinstance(name, str) or not 1 <= len(name) <= 8 or not name.isascii() or not name.isprintable():
            raise ValueError("name must contain 1-8 printable ASCII characters")
        out.append(FieldEdit(SECTION, f"{path}/Label", "Name", name))
    for key, field, choices in (("color", "Color", COLORS), ("icon", "Icon", ICONS)):
        if item.get(key) is not None:
            if item[key] not in choices:
                raise ValueError(f"{key} must be one of {', '.join(choices)}")
            out.append(FieldEdit(SECTION, f"{path}/Label", field, item[key]))
    if item.get("fader_db") is not None:
        level = item["fader_db"]
        if level == "-inf":
            raw = MINUS_INF
        elif isinstance(level, bool) or not isinstance(level, (int, float)) or not FADER_DB[0] <= level <= FADER_DB[1]:
            raise ValueError(f"fader_db must be between {FADER_DB[0]} and {FADER_DB[1]} or '-inf'")
        else:
            raw = round(level * 100)
        out.append(FieldEdit(SECTION, f"{path}/Fader", "Level", raw))
    if item.get("fader_on") is not None:
        out.append(FieldEdit(SECTION, f"{path}/Fader", "On", int(bool(item["fader_on"]))))
    if item.get("delay_on") is not None:
        out.append(FieldEdit(SECTION, f"{path}/Delay", "On", int(bool(item["delay_on"]))))
    if item.get("delay_ms") is not None:
        ms = item["delay_ms"]
        if isinstance(ms, bool) or not isinstance(ms, (int, float)) or not DELAY_MS[0] <= ms <= DELAY_MS[1]:
            raise ValueError(f"delay_ms must be between {DELAY_MS[0]} and {DELAY_MS[1]}")
        out.append(FieldEdit(SECTION, f"{path}/Delay", "Time", round(ms * 1000)))
    if item.get("eq_order") is not None:
        if item["eq_order"] not in ORDERS:
            raise ValueError("eq_order must be 'EQ>DYN1' or 'DYN1>EQ'")
        out.append(FieldEdit(SECTION, f"{path}/Proc", "EQDynOrder", ORDERS[item["eq_order"]]))
    if not out:
        raise ValueError("Give at least one setting for each bus")
    return out


def settings(show: ShowFile, number: int | None = None, scope: str = "bus") -> list[dict[str, Any]]:
    """One bus, matrix or stereo master, or all of them when number is None (a stereo master reports its L entry)."""
    collection, count, stride = SCOPES[scope]
    span = _paths(number, scope)[0] if number is not None else f"{collection}[0:{count * stride}]"
    rd = lambda sub, field: [r["value"] for r in read_fields(show, SECTION, f"{span}{sub}", field)][::stride if number is None else 1]
    colors, icons = rd("/Label", "Color"), rd("/Label", "Icon")
    names, levels, fon, don, times, orders = rd("/Label", "Name"), rd("/Fader", "Level"), rd("/Fader", "On"), rd("/Delay", "On"), rd("/Delay", "Time"), rd("/Proc", "EQDynOrder")
    balances = rd("/Out", "Balance") if scope == "stereo" else None
    monos = rd("", "Mono") if scope == "stereo" else None
    first = (number or 1) - 1
    return [{"bus": first + i + 1, "name": names[i], "color": colors[i], "icon": icons[i], "fader_db": "-inf" if levels[i] == MINUS_INF else levels[i] / 100, "fader_on": bool(fon[i]),
             "delay_on": bool(don[i]), "delay_ms": times[i] / 1000, "eq_order": next(k for k, v in ORDERS.items() if v == orders[i])}
            | ({"balance": balances[i]} if balances else {}) | ({"mono": bool(monos[i])} if monos and first + i == 1 else {}) for i in range(len(names))]
