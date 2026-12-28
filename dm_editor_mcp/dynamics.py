"""Dynamics 1 and 2 of input channels and the single dynamics of buses, matrices and stereo masters, typed per Dynamics type.
Types, raw order and units read from DM Editor 2.0.0 (m44 to m46): every bank holds a type string and ten raw parameters whose meaning depends on the type.
FET LIMITER and DiodeBridgeComp are typed from m50 on (stepped values are stored as indexes or steps); the key-in source and filter are typed per bank."""

from __future__ import annotations

from typing import Any

from .fields import FieldEdit, encode_source, read_fields
from .showfile import ShowFile

SECTION = "Mixing"
# scope -> (collection, count, entries per number, dynamics per entry)
SCOPES = {"channel": ("InputChannel", 120, 1, 2), "bus": ("Mix", 48, 1, 1), "matrix": ("Matrix", 12, 1, 1), "stereo": ("Stereo", 2, 2, 1)}
BANKS = "AB"
MINUS_INF = -32768


def _scale(factor: float):
    return (lambda v: round(v * factor)), (lambda r: r / factor)


# kind -> (to raw, from raw)
KINDS = {"db": _scale(100), "us": _scale(1000), "tenth": _scale(10), "ms": (round, lambda r: float(r)), "int": (round, lambda r: r), "hz": _scale(10), "q": _scale(1000),
         "half": (lambda v: round(v * 2), lambda r: r / 2),  # FET input/output and Diode threshold/gain move in 0.5 dB steps
         "fet_attack": (lambda v: round((0.80 - v) * 100), lambda r: round(0.80 - r / 100, 2)),  # raw 0 = 0.80 ms (slowest), 78 = 0.02 ms
         "fet_release": (lambda v: round((1100 - v) / 10), lambda r: float(1100 - 10 * r)),  # raw 0 = 1100 ms (slowest), 105 = 50 ms
         "bool": (int, bool)}

# name -> (raw index, kind, low, high, special values)
GATE = {"threshold_db": (0, "db", -72.0, 0.0), "attack_ms": (1, "ms", 0, 120), "range_db": (2, "db", -72.0, 0.0, {"-inf": MINUS_INF}),
        "hold_ms": (3, "us", 0.02, 1870.0), "decay_ms": (4, "us", 3.34, 42700.0)}
COMP = {"threshold_db": (0, "db", -60.0, 0.0), "attack_ms": (1, "ms", 0, 120), "release_ms": (2, "us", 3.34, 42700.0), "ratio": (3, "tenth", 1.0, 25.4, {"inf": 255}),
        "knee": (4, "int", 0, 5), "out_gain_db": (5, "db", -20.0, 40.0)}
COMP260 = {"threshold_db": (0, "db", -60.0, 0.0), "attack_ms": (1, "us", 0.01, 80.0), "release_ms": (2, "tenth", 6.2, 999.0), "ratio": (3, "ratio100", 1.0, 100.0, {"inf": 65535}),
           "knee": (4, "int", 0, 5), "out_gain_db": (5, "db", -20.0, 40.0)}
KINDS["ratio100"] = _scale(100)
DEESSER = {"threshold_db": (0, "db", -60.0, 0.0), "freq_hz": (1, "hz", 800.0, 16000.0), "q": (2, "q", 0.5, 25.0), "filter": (3, "enum", 0, 1, {"BELL": 0, "H.SHELF": 1})}
FET = {"input_db": (0, "half", -54.0, 0.0), "output_db": (1, "half", -54.0, 0.0), "ratio": (2, "enum", 0, 4, {4: 0, 8: 1, 12: 2, 20: 3, "ALL": 4}),
       "attack_ms": (3, "fet_attack", 0.02, 0.80), "release_ms": (4, "fet_release", 50.0, 1100.0), "io_link": (5, "bool", 0, 1)}
DIODE = {"threshold_db": (0, "half", -50.0, 0.0), "ratio": (1, "enum", 0, 6, {1.5: 0, 2: 1, 3: 2, 4: 3, 6: 4, 12: 5, 20: 6}),
         "recovery": (2, "enum", 0, 5, {"100ms": 0, "400ms": 1, "800ms": 2, "1500ms": 3, "auto1": 4, "auto2": 5}), "gain_db": (3, "half", 0.0, 20.0)}
# type string in the file -> (name in the Editor, parameters, factory defaults of the first raw values)
TYPES = {"GATE": ("Gate", GATE, [-2600, 0, -5600, 2540, 323000]), "PM Comp": ("Legacy Comp", COMP, [-800, 30, 256000, 25, 2, 0]),
         "Classic Comp": ("Comp 260", COMP260, [0, 3148, 2906, 800, 2, 0]), "EXPANDER": ("Expander", COMP, [-2300, 1, 69200, 17, 2, 350]),
         "DUCKING": ("Ducking", GATE, [-1900, 93, -2200, 1290000, 5980000]), "DE-ESSER": ("De-Esser", DEESSER, [-2500, 63000, 3200, 0]),
         "FET LIMITER": ("FET Limiter", FET, [-68, -40, 0, 25, 105, 1, -540]), "DiodeBridgeComp": ("Diode Bridge Comp", DIODE, [0, 1, 4, 0])}
EDITOR_NAMES = {v[0]: k for k, v in TYPES.items()}
KEY_SOURCES = {"SELF": "SELF POST EQ", "OTHER_PRE_DYN1": "OTHER PRE EQ", "MIX_OUT": "MIX OUT", **{f"EXT{i}": f"EXTERNAL INPUT {i}" for i in range(1, 5)}}
OTHER_PRE_BASE, MIX_OUT_BASE = 0x3C18000, 0x3E00000  # Other Pre DYN1 offers CH1-24, MX Out MX1-48 (m49, m50)
KEY_FILTERS = ("NONE", "HPF", "BPF", "LPF")
KEY_FREQ_HZ, KEY_Q = (20.0, 20000.0), (0.1, 10.0)  # the Q only matters for BPF


def _entries(item: dict[str, Any], scope: str) -> list[str]:
    collection, count, stride, dyns = SCOPES[scope]
    number, dyn = item["number"], item.get("dyn", 1)
    if type(number) is not int or not 1 <= number <= count:
        raise ValueError(f"number must be 1-{count}")
    if type(dyn) is not int or not 1 <= dyn <= dyns:
        raise ValueError(f"dyn must be 1-{dyns}" if dyns > 1 else "only dynamics 1 exists here")
    if item.get("bank", "A") not in tuple(BANKS):
        raise ValueError("bank must be A or B")
    return [f"{collection}[{(number - 1) * stride + k}]/Dynamics" + (f"[{dyn - 1}]" if dyns > 1 else "") for k in range(stride)]


def _encode(name: str, spec: tuple, value: Any) -> int:
    index, kind, low, high, *special = spec
    if kind == "bool":
        if not isinstance(value, bool):
            raise ValueError(f"{name} must be true or false")
        return int(value)
    if special and not isinstance(value, bool) and value in special[0]:
        return special[0][value]
    if kind == "enum":
        raise ValueError(f"{name} must be one of {', '.join(map(str, special[0]))}")
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not low <= value <= high:
        raise ValueError(f"{name} must be between {low} and {high}" + (f" or one of {', '.join(map(repr, special[0]))}" if special else ""))
    return KINDS[kind][0](value)


def _decode(spec: tuple, raw: int) -> Any:
    index, kind, low, high, *special = spec
    if special:
        for key, r in special[0].items():
            if raw == r:
                return key
        if kind == "enum":
            return raw
    return KINDS[kind][1](raw)


def _key_in(key: dict[str, Any], path: str, bank_index: int) -> list[FieldEdit]:
    base, out = f"{path}/KeyIn[{bank_index}]", []
    if key.get("source") is not None:
        source = key["source"]
        if source not in KEY_SOURCES:
            raise ValueError(f"key_in source must be one of {', '.join(KEY_SOURCES)}")
        code = 0
        if source == "OTHER_PRE_DYN1":
            n = key.get("channel")
            if type(n) is not int or not 1 <= n <= 24:
                raise ValueError("OTHER_PRE_DYN1 needs channel 1-24")
            code = OTHER_PRE_BASE + n - 1
        elif source == "MIX_OUT":
            n = key.get("mix")
            if type(n) is not int or not 1 <= n <= 48:
                raise ValueError("MIX_OUT needs mix 1-48")
            code = MIX_OUT_BASE + n - 1
        out += [FieldEdit(SECTION, base, "SourceSelect", KEY_SOURCES[source]), FieldEdit(SECTION, base, "Source", code)]
    if key.get("filter") is not None:
        if key["filter"] not in KEY_FILTERS:
            raise ValueError(f"key_in filter must be one of {', '.join(KEY_FILTERS)}")
        out.append(FieldEdit(SECTION, base, "FilterType", key["filter"]))
    for name, field, limits, scale in (("freq_hz", "FilterFrequency", KEY_FREQ_HZ, 10), ("q", "FilterQ", KEY_Q, 1000)):
        if key.get(name) is not None:
            value = key[name]
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not limits[0] <= value <= limits[1]:
                raise ValueError(f"key_in {name} must be between {limits[0]} and {limits[1]}")
            out.append(FieldEdit(SECTION, base, field, round(value * scale)))
    return out


def edits(show: ShowFile, items: list[dict[str, Any]], scope: str = "channel") -> list[FieldEdit]:
    """item = {number, dyn?, bank?, type?, on?, mix_balance?, active_bank?, params?, key_in?, ext_patch?}. Giving a type resets the bank to that type's factory values first.
    key_in = {source (SELF, OTHER_PRE_DYN1 + channel 1-24, MIX_OUT + mix 1-48, EXT1-EXT4), filter (NONE, HPF, BPF, LPF), freq_hz, q}; ext_patch = {ext: 1-4, source: patch} sets the shared EXT IN patch."""
    out: list[FieldEdit] = []
    for item in items:
        for path in _entries(item, scope):
            bank = f"{path}/Bank[{BANKS.index(item.get('bank', 'A'))}]"
            before = len(out)
            current = read_fields(show, SECTION, bank, "Type")[0]["value"]
            typ = EDITOR_NAMES.get(item["type"]) if item.get("type") else current
            if item.get("type") and typ is None:
                raise ValueError(f"type must be one of {', '.join(EDITOR_NAMES)}")
            if typ not in TYPES:
                raise ValueError(f"Dynamics type {typ!r} is not typed; use apply_field_changes with raw values")
            params = item.get("params") or {}
            spec = TYPES[typ][1]
            unknown = [k for k in params if k not in spec]
            if unknown:
                raise ValueError(f"{TYPES[typ][0]} has no parameter {', '.join(unknown)}; it has {', '.join(spec)}")
            raw = dict(enumerate(TYPES[typ][2] + [0] * (10 - len(TYPES[typ][2])))) if item.get("type") else {}
            for name, value in params.items():
                raw[spec[name][0]] = _encode(name, spec[name], value)
            if item.get("type"):
                out.append(FieldEdit(SECTION, bank, "Type", typ))
            out += [FieldEdit(SECTION, f"{bank}/Parameter[{i}]", "Value", v) for i, v in sorted(raw.items())]
            if item.get("on") is not None:
                out.append(FieldEdit(SECTION, bank, "On", int(bool(item["on"]))))
            if item.get("mix_balance") is not None:
                mix = item["mix_balance"]
                if type(mix) is not int or not 0 <= mix <= 100:
                    raise ValueError("mix_balance must be an integer between 0 and 100")
                out.append(FieldEdit(SECTION, bank, "MixBalance", mix))
            if item.get("active_bank") is not None:
                if item["active_bank"] not in tuple(BANKS):
                    raise ValueError("active_bank must be A or B")
                out.append(FieldEdit(SECTION, path, "Select", BANKS.index(item["active_bank"])))
            if item.get("key_in"):
                out += _key_in(item["key_in"], path, BANKS.index(item.get("bank", "A")))
            if len(out) == before and not item.get("ext_patch"):
                raise ValueError("Give a type, on, mix_balance, active_bank, params, key_in or ext_patch for each dynamics")
        if item.get("ext_patch"):
            ext = item["ext_patch"]
            if type(ext.get("ext")) is not int or not 1 <= ext["ext"] <= 4:
                raise ValueError("ext_patch needs ext 1-4")
            out.append(FieldEdit(SECTION, f"Dynamics/KeyIn[0]/ExternalIn[{ext['ext'] - 1}]", "Source", encode_source(ext["source"])))
    if not out:
        raise ValueError("No dynamics given")
    return out


def settings(show: ShowFile, number: int, dyn: int = 1, bank: str = "A", scope: str = "channel") -> dict[str, Any]:
    path = _entries({"number": number, "dyn": dyn, "bank": bank}, scope)[0]
    base = f"{path}/Bank[{BANKS.index(bank)}]"
    rd = lambda sub, field: read_fields(show, SECTION, sub, field)[0]["value"]
    typ = rd(base, "Type")
    raw = [rd(f"{base}/Parameter[{i}]", "Value") for i in range(10)]
    result: dict[str, Any] = {"number": number, "dyn": dyn, "bank": bank, "active_bank": BANKS[rd(path, "Select")], "on": bool(rd(base, "On")), "mix_balance": rd(base, "MixBalance")}
    key = f"{path}/KeyIn[{BANKS.index(bank)}]"
    code = rd(key, "Source")["raw"]  # read_fields already decodes source fields
    source = next((k for k, v in KEY_SOURCES.items() if v == rd(key, "SourceSelect")), rd(key, "SourceSelect"))
    key_in: dict[str, Any] = {"source": source, "filter": rd(key, "FilterType"), "freq_hz": rd(key, "FilterFrequency") / 10, "q": rd(key, "FilterQ") / 1000}
    if source == "OTHER_PRE_DYN1":
        key_in["channel"] = code - OTHER_PRE_BASE + 1
    elif source == "MIX_OUT":
        key_in["mix"] = code - MIX_OUT_BASE + 1
    result["key_in"] = key_in
    result["ext_patches"] = [rd(f"Dynamics/KeyIn[0]/ExternalIn[{i}]", "Source") for i in range(4)]
    if typ in TYPES:
        result |= {"type": TYPES[typ][0], "params": {name: _decode(spec, raw[spec[0]]) for name, spec in TYPES[typ][1].items()}}
    else:
        result |= {"type": typ, "raw_parameters": raw}
    return result
