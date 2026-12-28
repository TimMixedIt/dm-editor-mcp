"""Premium Rack modules: capture a module's default state from a show made in DM Editor, mount it by name.

Mounting a module only changes the slot's PlugIn block in `PremiumRack` (name, SlotSize, ItemNum, per-side library name,
bypass, tempo and 64 default parameter values) plus, optionally, the slot's input patch in `Mixing`.
Templates live in rack_modules.json and are captured from DM Editor 2.0.0 (DM7, V2.00); add modules with capture().
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .channel_eq import slope_value
from .fields import FieldEdit, encode_source, read_fields
from .showfile import ShowFile

RACKS = "abcdef"
USABLE_RACKS = "abcd"  # DM Editor shows "No DSP" for e/f
MAX_DSP = 64  # shared by all racks, as shown in the Editor ("DSP Usage x / 64")
SLOTS = 16
PARAMETERS = 64
TEMPLATE_FILE = Path(__file__).with_name("rack_modules.json")


def _check(rack: str, slot: int) -> tuple[int, int]:
    if rack not in tuple(RACKS):
        raise ValueError(f"rack must be one of {', '.join(RACKS)}")
    if type(slot) is not int or not 1 <= slot <= SLOTS:
        raise ValueError(f"slot must be 1-{SLOTS}")
    return RACKS.index(rack), slot - 1


def load_templates() -> dict[str, dict[str, Any]]:
    return json.loads(TEMPLATE_FILE.read_text(encoding="utf-8")) if TEMPLATE_FILE.is_file() else {}


def _block(rack: str, slot: int) -> str:
    r, s = _check(rack, slot)
    return f"PremiumRack2[{r}]/PlugIn[{s}]"


def _value(show: ShowFile, path: str, field: str, element: int = 0) -> Any:
    return read_fields(show, "PremiumRack", path, field, element)[0]["value"]


def capture(show: ShowFile, rack: str, slot: int) -> dict[str, Any]:
    """The module currently mounted in (rack, slot), as a template."""
    path = _block(rack, slot)
    name = _value(show, path, "PluginName")
    if not name:
        raise ValueError(f"Premium {rack}{slot} is empty")
    sides = []
    for side in (0, 1):
        base = f"{path}/LR[{side}]"
        sides.append({"library": _value(show, base, "LibraryName"), "bypass": _value(show, base, "Bypass"),
                      "tempo": _value(show, base, "TempoAssign"),
                      "parameters": [r["value"] for r in read_fields(show, "PremiumRack", f"{base}/Parameter[0:{PARAMETERS}]", "Value")]})
    return {"name": name, "slot_size": _value(show, path, "SlotSize"), "item_num": _value(show, path, "ItemNum"), "sides": sides}


def mount_edits(template: dict[str, Any] | None, rack: str, slot: int) -> list[FieldEdit]:
    """Edits that mount `template` in (rack, slot); None clears the slot."""
    path = _block(rack, slot)
    if template is None:
        template = {"name": "", "slot_size": 0, "item_num": 0,
                    "sides": [{"library": "", "bypass": 0, "tempo": 0, "parameters": [0] * PARAMETERS}] * 2}
    edits = [FieldEdit("PremiumRack", path, "PluginName", template["name"]),
             FieldEdit("PremiumRack", path, "SlotSize", template["slot_size"]),
             FieldEdit("PremiumRack", path, "ItemNum", template["item_num"])]
    for side, data in enumerate(template["sides"]):
        base = f"{path}/LR[{side}]"
        edits += [FieldEdit("PremiumRack", base, "LibraryName", data["library"]),
                  FieldEdit("PremiumRack", base, "Bypass", data["bypass"]),
                  FieldEdit("PremiumRack", base, "TempoAssign", data["tempo"])]
        edits += [FieldEdit("PremiumRack", f"{base}/Parameter[{i}]", "Value", v) for i, v in enumerate(data["parameters"])]
    return edits


def input_edit(rack: str, slot: int, side: int, source: dict[str, Any]) -> FieldEdit:
    r, s = _check(rack, slot)
    if side not in (1, 2):
        raise ValueError("input must be 1 (L) or 2 (R)")
    return FieldEdit("Mixing", f"PremiumRack[{r}]/Slot[{s}]/InputPort[{side - 1}]/Patch", "Source", encode_source(source))


def add_template(show: ShowFile, rack: str, slot: int, name: str | None = None) -> str:
    """Capture the module in (rack, slot) into rack_modules.json under `name` (default: the stored plugin name)."""
    template = capture(show, rack, slot)
    key = name or template["name"]
    TEMPLATE_FILE.write_text(json.dumps(load_templates() | {key: template}, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    return key


def occupancy(show: ShowFile) -> dict[str, list[tuple[int, int, str]]]:
    """Per rack: (first slot, slot units, module) for every mounted module. Follow-up slots of a module stay empty."""
    result = {}
    for rack in USABLE_RACKS:
        mounted = []
        for slot in range(1, SLOTS + 1):
            path = _block(rack, slot)
            name = _value(show, path, "PluginName")
            if name:
                mounted.append((slot, _value(show, path, "SlotSize"), name))
        result[rack] = mounted
    return result


def plan(show: ShowFile, items: list[dict[str, Any]]) -> tuple[list[FieldEdit], list[dict[str, Any]], int]:
    """Validated edits for rack changes. item = {rack, slot, module (None clears), input_l?, input_r?}."""
    catalog = {name.lower(): (name, data) for name, data in load_templates().items()}
    state = {rack: {slot: (size, name) for slot, size, name in slots} for rack, slots in occupancy(show).items()}
    edits: list[FieldEdit] = []
    summary: list[dict[str, Any]] = []
    for item in items:
        rack, slot, module = item["rack"], item["slot"], item.get("module")
        if rack not in USABLE_RACKS:
            raise ValueError(f"rack must be one of {', '.join(USABLE_RACKS)} (e/f have no DSP)")
        _check(rack, slot)
        racks = state[rack]
        template = None
        if module is not None:
            if module.lower() not in catalog:
                raise ValueError(f"Unknown module {module!r}. See list_rack_modules.")
            module, template = catalog[module.lower()]
            if slot + template["slot_size"] - 1 > SLOTS:
                raise ValueError(f"{module} needs {template['slot_size']} slot units and does not fit at {rack}{slot}")
        racks.pop(slot, None)
        if template is not None:
            end = slot + template["slot_size"]
            for other, (size, name) in racks.items():
                if slot < other + size and other < end:
                    raise ValueError(f"{module} at {rack}{slot} overlaps {name} at {rack}{other}")
            racks[slot] = (template["slot_size"], module)
        edits += mount_edits(template, rack, slot)
        for side, key in ((1, "input_l"), (2, "input_r")):
            if item.get(key) is not None:
                edits.append(input_edit(rack, slot, side, item[key]))
        summary.append({"rack": rack, "slot": slot, "module": module, "slot_units": template["slot_size"] if template else 0})
    used = sum(size for racks in state.values() for size, _ in racks.values())
    if used > MAX_DSP:
        raise ValueError(f"DSP budget exceeded: {used} of {MAX_DSP}")
    return edits, summary, used



# ---- Plug-in key in: only DynamicEQ4 has the selector (DM Editor 2.0.0, all 31 openable Premium modules checked) ----
KEY_IN_MODULES = ("DynamicEQ4 St", "DynamicEQ4 Dual")
# What the Editor's "Key In" patch window offers: (first port, last port) per source kind. Insert CH only at point A.
KEY_IN_PORTS = {"mix": 48, "matrix": 12, "stereo": 4, "omni_in": 32, "aes_in": 4, "dante_in": 144, "usb_in": 18,
                "py_in": 64, "ins_ch": 120}


def _key_in_path(rack: str, slot: int, side: int) -> str:
    r, s = _check(rack, slot)
    return f"PremiumRack[{r}]/Slot[{s}]/KeyInInput[{side}]/Patch"


def key_ins(show: ShowFile) -> list[dict[str, Any]]:
    """Key in sources of every mounted module that has them. key_l/key_r are L/R on a stereo and side A/B on a Dual module."""
    result = []
    for letter, mounted in occupancy(show).items():
        for slot, _, name in mounted:
            module = catalog_name(name, load_templates())
            if module not in KEY_IN_MODULES:
                continue
            sources = {key: read_fields(show, "Mixing", _key_in_path(letter, slot, side), "Source")[0]["value"]
                       for side, key in enumerate(("key_l", "key_r"))}
            result.append({"rack": letter, "slot": slot, "module": module, **sources})
    return result


def key_in_edits(show: ShowFile, items: list[dict[str, Any]]) -> tuple[list[FieldEdit], list[dict[str, Any]]]:
    """item = {rack, slot, key_l?, key_r?}; the module must already be mounted and have a key in."""
    found = {(u["rack"], u["slot"]) for u in key_ins(show)}
    edits: list[FieldEdit] = []
    summary: list[dict[str, Any]] = []
    seen: set[tuple[str, int]] = set()
    for item in items:
        rack, slot = item["rack"], item["slot"]
        name = f"Premium {rack}{slot}"
        if (rack, slot) not in found:
            raise ValueError(f"{name} holds no module with a key in (only {', '.join(KEY_IN_MODULES)}; use the first slot)")
        if (rack, slot) in seen:
            raise ValueError(f"{name} appears twice")
        seen.add((rack, slot))
        applied: dict[str, Any] = {"rack": rack, "slot": slot}
        for side, key in enumerate(("key_l", "key_r")):
            source = item.get(key)
            if source is None:
                continue
            kind = source.get("kind")
            if kind != "unpatched":
                if kind not in KEY_IN_PORTS:
                    raise ValueError(f"{name}: key in offers no {kind} source (unpatched, {', '.join(KEY_IN_PORTS)})")
                port = source.get("port")
                if type(port) is not int or not 1 <= port <= KEY_IN_PORTS[kind]:
                    raise ValueError(f"{name}: {kind} needs port 1-{KEY_IN_PORTS[kind]}")
                if kind == "ins_ch" and source.get("point") != "A":
                    raise ValueError(f"{name}: key in offers insert point A only")
            edits.append(FieldEdit("Mixing", _key_in_path(rack, slot, side), "Source", encode_source(source)))
            applied[key] = source
        if len(applied) == 2:
            raise ValueError(f"{name}: give key_l or key_r")
        summary.append(applied)
    if not edits:
        raise ValueError("No key in given")
    return edits, summary


# ---- FX rack: 16 slot units in section FX; stereo modules take two units, follow-up units stay empty ----
FX_SLOTS = 16
FX_BANK = 64
FX_TEMPLATE_FILE = Path(__file__).with_name("fx_modules.json")


def load_fx_templates() -> dict[str, dict[str, Any]]:
    return json.loads(FX_TEMPLATE_FILE.read_text(encoding="utf-8")) if FX_TEMPLATE_FILE.is_file() else {}


def _fx(show: ShowFile, path: str, field: str, element: int = 0) -> Any:
    return read_fields(show, "FX", path, field, element)[0]["value"]


def _fx_slot(slot: int) -> int:
    if type(slot) is not int or not 1 <= slot <= FX_SLOTS:
        raise ValueError(f"FX slot must be 1-{FX_SLOTS}")
    return slot - 1


def fx_capture(show: ShowFile, slot: int) -> dict[str, Any]:
    i = _fx_slot(slot)
    path, param = f"FX[{i}]", f"FX[{i}]/Param"
    name = _fx(show, param, "PluginName")
    if not name:
        raise ValueError(f"FX{slot} is empty")
    return {"name": name, "slot_size": _fx(show, param, "SlotSize"), "library": _fx(show, param, "LibraryName"),
            "tempo": _fx(show, param, "TempoAssign"), "bypass": _fx(show, path, "Bypass"),
            "mix_balance": _fx(show, path, "MixBalance"),
            "bank": [_fx(show, f"{param}/Bank", "Value", k) for k in range(FX_BANK)]}


def fx_mount_edits(template: dict[str, Any] | None, slot: int) -> list[FieldEdit]:
    i = _fx_slot(slot)
    path, param = f"FX[{i}]", f"FX[{i}]/Param"
    if template is None:
        template = {"name": "", "slot_size": 0, "library": "", "tempo": 0, "bypass": 0, "mix_balance": 100, "bank": [0] * FX_BANK}
    edits = [FieldEdit("FX", path, "Bypass", template["bypass"]), FieldEdit("FX", path, "MixBalance", template["mix_balance"]),
             FieldEdit("FX", param, "PluginName", template["name"]), FieldEdit("FX", param, "SlotSize", template["slot_size"]),
             FieldEdit("FX", param, "LibraryName", template["library"]), FieldEdit("FX", param, "TempoAssign", template["tempo"])]
    return edits + [FieldEdit("FX", f"{param}/Bank", "Value", v, k) for k, v in enumerate(template["bank"])]


def fx_input_edit(slot: int, side: int, source: dict[str, Any]) -> FieldEdit:
    i = _fx_slot(slot)
    if side not in (1, 2):
        raise ValueError("input must be 1 (L) or 2 (R)")
    return FieldEdit("Mixing", f"EffectRack/Slot[{i}]/InputPort[{side - 1}]/Patch", "Source", encode_source(source))


def fx_occupancy(show: ShowFile) -> list[tuple[int, int, str]]:
    found = []
    for slot in range(1, FX_SLOTS + 1):
        name = _fx(show, f"FX[{slot - 1}]/Param", "PluginName")
        if name:
            found.append((slot, _fx(show, f"FX[{slot - 1}]/Param", "SlotSize"), name))
    return found


def fx_add_template(show: ShowFile, slot: int, name: str) -> str:
    FX_TEMPLATE_FILE.write_text(json.dumps(load_fx_templates() | {name: fx_capture(show, slot)}, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    return name


def fx_plan(show: ShowFile, items: list[dict[str, Any]]) -> tuple[list[FieldEdit], list[dict[str, Any]], int]:
    """Validated edits for FX rack changes. item = {slot, module (None clears), input_l?, input_r?}."""
    catalog = {name.lower(): (name, data) for name, data in load_fx_templates().items()}
    state = {slot: (size, name) for slot, size, name in fx_occupancy(show)}
    edits: list[FieldEdit] = []
    summary: list[dict[str, Any]] = []
    for item in items:
        slot, module = item["slot"], item.get("module")
        _fx_slot(slot)
        template = None
        if module is not None:
            if module.lower() not in catalog:
                raise ValueError(f"Unknown FX module {module!r}. See list_fx_modules.")
            module, template = catalog[module.lower()]
            if slot + template["slot_size"] - 1 > FX_SLOTS:
                raise ValueError(f"{module} needs {template['slot_size']} FX slots and does not fit at FX{slot}")
            if template["slot_size"] == 2 and slot % 2 == 0:  # the Editor lays stereo FX out on slot pairs 1-2, 3-4, ...
                raise ValueError(f"{module} takes two FX slots and must start on an odd slot, not FX{slot}")
        state.pop(slot, None)
        if template is not None:
            end = slot + template["slot_size"]
            for other, (size, name) in state.items():
                if slot < other + size and other < end:
                    raise ValueError(f"{module} at FX{slot} overlaps {name} at FX{other}")
            state[slot] = (template["slot_size"], module)
        edits += fx_mount_edits(template, slot)
        for side, key in ((1, "input_l"), (2, "input_r")):
            if item.get(key) is not None:
                edits.append(fx_input_edit(slot, side, item[key]))
        summary.append({"slot": slot, "module": module, "slot_units": template["slot_size"] if template else 0})
    return edits, summary, sum(size for size, _ in state.values())


def catalog_name(stored: str, templates: dict[str, dict[str, Any]]) -> str:
    """The catalog name for a stored PluginName (the Editor shortens some), or the stored name if unknown."""
    return next((key for key, t in templates.items() if t["name"] == stored), stored)



# ---- EQ rack: 32 slots (Mixing/GEQRack2), each with sides A and B; the type is set by the whole slot block ----
EQ_SLOTS = 32
EQ_TEMPLATE_FILE = Path(__file__).with_name("eq_modules.json")
EQ_SECTION = "Mixing"


def load_eq_templates() -> dict[str, dict[str, Any]]:
    return json.loads(EQ_TEMPLATE_FILE.read_text(encoding="utf-8")) if EQ_TEMPLATE_FILE.is_file() else {}


def _eq_slot(slot: int) -> int:
    if type(slot) is not int or not 1 <= slot <= EQ_SLOTS:
        raise ValueError(f"EQ slot must be 1-{EQ_SLOTS}")
    return slot - 1


def eq_type(show: ShowFile, slot: int) -> str:
    return read_fields(show, EQ_SECTION, f"GEQRack2[{_eq_slot(slot)}]", "Type")[0]["value"] or "Blank"


def eq_occupancy(show: ShowFile) -> list[tuple[int, str]]:
    return [(slot, eq_type(show, slot)) for slot in range(1, EQ_SLOTS + 1)]


def eq_add_template(show: ShowFile, slot: int, name: str | None = None) -> str:
    from .fields import read_block, schema_md5
    i = _eq_slot(slot)
    key = name or eq_type(show, slot)
    template = {"block": read_block(show, EQ_SECTION, f"GEQRack2[{i}]").hex(), "schema_md5": schema_md5(show, EQ_SECTION)}
    EQ_TEMPLATE_FILE.write_text(json.dumps(load_eq_templates() | {key: template}, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    return key


def eq_apply(show: ShowFile, items: list[dict[str, Any]]) -> tuple[ShowFile, list[dict[str, Any]], int]:
    """Set EQ rack slot types (module None or 'Blank' clears) and optional inputs. item = {slot, module, input_a?, input_b?}."""
    from .fields import edit_fields, put_blocks
    catalog = {name.lower(): (name, t) for name, t in load_eq_templates().items()}
    blocks, inputs, summary, seen = [], [], [], set()
    for item in items:
        i = _eq_slot(item["slot"])
        if i in seen:
            raise ValueError(f"EQ slot {i + 1} appears twice")
        seen.add(i)
        module = item.get("module") or "Blank"
        if module.lower() not in catalog:
            raise ValueError(f"Unknown EQ module {module!r}. See list_eq_modules.")
        module, template = catalog[module.lower()]
        blocks.append((EQ_SECTION, f"GEQRack2[{i}]", bytes.fromhex(template["block"]), template["schema_md5"]))
        for side, key in ((0, "input_a"), (1, "input_b")):
            if item.get(key) is not None:
                if module == "Blank":
                    raise ValueError("A blank EQ slot has no inputs")
                inputs.append(FieldEdit(EQ_SECTION, f"GEQRack2[{i}]/AB[{side}]/Patch", "Source", encode_source(item[key])))
        summary.append({"slot": i + 1, "module": module})
    result, report = put_blocks(show, blocks)
    changed = sum(1 for r in report if r["bytes_changed"])
    if inputs:
        result, diffs = edit_fields(result, inputs)
        changed += len(diffs)
    return result, summary, changed


# ---- EQ settings in physical units. Units and limits read from DM Editor 2.0.0 (m23-m25) ----
PEQ_GAIN_DB = (-18.0, 18.0)  # the Editor shows more extreme raw values clamped
PEQ_Q = (0.1, 16.0)
PEQ_SHELF_Q = (0.1, 10.0)  # a higher shelving Q is shown as 10.0 (m282)
NOTCH_Q = (0.1, 63.0)  # notch filters A-D, shown clamped outside (m282)
NOTCHES = "ABCD"
GEQ_TYPES = ("31BandGEQ", "Flex15GEQ")
# limit_db as the Editor lists it -> (stored text, lowest gain, highest gain); read back from m281
GEQ_LIMITS = {15: ("+15dB_-15dB", -15.0, 15.0), 12: ("+12dB_-12dB", -12.0, 12.0), 6: ("+6dB_-6dB", -6.0, 6.0), -24: ("0dB_-24dB", -24.0, 0.0)}
FLEX_BANDS = 15  # a Flex15GEQ side uses at most 15 of its 31 bands; the Editor shows further ones as 0 (m282)
EQ_FREQ_HZ = (20.0, 20000.0)
ATTENUATOR_DB = (-18.0, 0.0)  # only -15 dB was seen; kept conservative


def _in_range(name: str, value: float, limits: tuple[float, float]) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not limits[0] <= value <= limits[1]:
        raise ValueError(f"{name} must be between {limits[0]} and {limits[1]}")
    return float(value)


def eq_settings_edits(show: ShowFile, settings: list[dict[str, Any]]) -> list[FieldEdit]:
    """Typed EQ settings -> field edits. Units: dB, Hz, Q. Requires the slot to hold the matching type."""
    edits: list[FieldEdit] = []
    gains: dict[tuple[int, int], dict[int, float]] = {}  # (slot index, side) -> band index -> requested GEQ gain
    limits: dict[tuple[int, int], int] = {}
    for item in settings:
        slot, kind = item["slot"], item["kind"]
        i = _eq_slot(slot)
        side = item.get("side", "A")
        if side not in ("A", "B"):
            raise ValueError("side must be A or B")
        wanted = GEQ_TYPES if kind in ("geq_band", "geq_limit") else ("8BandPEQ",)
        have = eq_type(show, slot)
        if have not in wanted:
            raise ValueError(f"EQ {slot} is {have}; {kind} needs {' or '.join(wanted)}. Use apply_eq_slots first.")
        if have == "31BandGEQ" and side == "B":
            raise ValueError("A 31BandGEQ has one side (A)")
        base = f"GEQRack2[{i}]/AB[{'AB'.index(side)}]"

        def put(path: str, field: str, value: int | bool) -> None:
            edits.append(FieldEdit(EQ_SECTION, f"{base}/{path}", field, int(value)))

        if kind == "peq_band":
            band = item["band"]
            if type(band) is not int or not 1 <= band <= 8:
                raise ValueError("band must be 1-8")
            path = f"PEQ/Band[{band - 1}]"
            if item.get("freq_hz") is not None:
                put(path, "Frequency", round(_in_range("freq_hz", item["freq_hz"], EQ_FREQ_HZ) * 10))
            if item.get("gain_db") is not None:
                put(path, "Gain", round(_in_range("gain_db", item["gain_db"], PEQ_GAIN_DB) * 100))
            if item.get("q") is not None:
                put(path, "Q", round(_in_range("q", item["q"], PEQ_Q) * 1000))
            if item.get("bypass") is not None:
                put(path, "Bypass", bool(item["bypass"]))
        elif kind == "peq_shelf":
            path = {"low": "PEQ/LowShelving", "high": "PEQ/HighShelving"}[item["shelf"]]
            if item.get("on") is not None:
                put(path, "On", bool(item["on"]))
            if item.get("q") is not None:
                put(path, "Q", round(_in_range("q", item["q"], PEQ_SHELF_Q) * 1000))
        elif kind == "peq_notch":
            if item.get("notch") not in tuple(NOTCHES):
                raise ValueError("notch must be A, B, C or D")
            path = f"NotchFilter[{NOTCHES.index(item['notch'])}]"
            if item.get("on") is not None:
                put(path, "On", bool(item["on"]))
            if item.get("freq_hz") is not None:
                put(path, "Frequency", round(_in_range("freq_hz", item["freq_hz"], EQ_FREQ_HZ) * 10))
            if item.get("q") is not None:
                put(path, "Q", round(_in_range("q", item["q"], NOTCH_Q) * 1000))
        elif kind == "peq_attenuator":
            put("PEQ/Attenuator", "Gain", round(_in_range("gain_db", item["gain_db"], ATTENUATOR_DB) * 100))
        elif kind in ("hpf", "lpf"):
            if item.get("on") is not None:
                put(kind.upper(), "On", bool(item["on"]))
            if item.get("freq_hz") is not None:
                put(kind.upper(), "Frequency", round(_in_range("freq_hz", item["freq_hz"], EQ_FREQ_HZ) * 10))
            if item.get("slope_db_oct") is not None:
                put(kind.upper(), "Slope", slope_value(kind, item["slope_db_oct"]))
        elif kind == "geq_limit":
            limit = item.get("limit_db")
            if type(limit) is not int or limit not in GEQ_LIMITS:
                raise ValueError("limit_db must be 15, 12, 6 or -24")
            limits[i, "AB".index(side)] = limit
            edits.append(FieldEdit(EQ_SECTION, f"{base}/GEQ", "Limit", GEQ_LIMITS[limit][0]))
        elif kind == "geq_band":
            band = item["band"]
            if type(band) is not int or not 1 <= band <= 31:
                raise ValueError("band must be 1-31 (20 Hz ... 20 kHz, third-octave)")
            gain = _in_range("gain_db", item["gain_db"], (-24.0, 15.0))  # the slot's limit is checked below
            gains.setdefault((i, "AB".index(side)), {})[band - 1] = gain
            put(f"GEQ/Band[{band - 1}]", "Gain", round(gain * 100))
        else:
            raise ValueError(f"Unknown EQ setting kind {kind!r}")
    if not edits:
        raise ValueError("No EQ setting given")
    for i, side_index in sorted(gains.keys() | limits.keys()):
        _check_geq(show, i, side_index, gains.get((i, side_index), {}), limits.get((i, side_index)))
    return edits


def _geq_state(show: ShowFile, i: int, side_index: int) -> tuple[int | None, list[float]]:
    """(limit_db, 31 band gains) of a GEQ side; limit_db is None for a text the Editor was not seen to write."""
    path = f"GEQRack2[{i}]/AB[{side_index}]/GEQ"
    text = read_fields(show, EQ_SECTION, path, "Limit")[0]["value"]
    limit = next((key for key, value in GEQ_LIMITS.items() if value[0] == text), None)
    return limit, [row["value"] / 100 for row in read_fields(show, EQ_SECTION, f"{path}/Band[0:31]", "Gain")]


def _check_geq(show: ShowFile, i: int, side_index: int, wanted: dict[int, float], new_limit: int | None) -> None:
    """The state after the batch must fit: written gains (all gains when the limit changes) inside the limit,
    and at most 15 bands in use on a Flex15GEQ."""
    limit, current = _geq_state(show, i, side_index)
    limit = new_limit if new_limit is not None else limit
    after = [wanted.get(band, gain) for band, gain in enumerate(current)]
    where = f"EQ {i + 1} side {'AB'[side_index]}"
    if limit is None:
        raise ValueError(f"{where} has an unknown GEQ limit; set one with geq_limit")
    low, high = GEQ_LIMITS[limit][1:]
    for band in (range(31) if new_limit is not None else sorted(wanted)):
        if not low <= after[band] <= high:
            raise ValueError(f"{where} band {band + 1}: {after[band]:g} dB is outside the limit of {low:g} to {high:g} dB")
    used = sum(1 for gain in after if gain)
    if eq_type(show, i + 1) == "Flex15GEQ" and any(wanted.values()) and used > FLEX_BANDS:
        raise ValueError(f"{where} would use {used} bands; a Flex15GEQ has {FLEX_BANDS}. Set other bands to 0 dB first.")


def eq_settings(show: ShowFile, slot: int, side: str = "A") -> dict[str, Any]:
    """Current EQ values of one slot side in physical units."""
    i, kind = _eq_slot(slot), eq_type(show, slot)
    if side not in ("A", "B") or (kind == "31BandGEQ" and side == "B"):
        raise ValueError("side must be A (B only exists on 8BandPEQ and Flex15GEQ)")
    base = f"GEQRack2[{i}]/AB[{'AB'.index(side)}]"
    rd = lambda path, field: read_fields(show, EQ_SECTION, f"{base}/{path}", field)[0]["value"]
    out: dict[str, Any] = {"slot": slot, "side": side, "type": kind, "on": bool(rd("", "On"))}
    if kind == "8BandPEQ":
        out["bands"] = [{"band": b + 1, "freq_hz": rd(f"PEQ/Band[{b}]", "Frequency") / 10, "gain_db": rd(f"PEQ/Band[{b}]", "Gain") / 100,
                         "q": rd(f"PEQ/Band[{b}]", "Q") / 1000, "bypass": bool(rd(f"PEQ/Band[{b}]", "Bypass"))} for b in range(8)]
        out["low_shelf"] = {"on": bool(rd("PEQ/LowShelving", "On")), "q": rd("PEQ/LowShelving", "Q") / 1000}
        out["high_shelf"] = {"on": bool(rd("PEQ/HighShelving", "On")), "q": rd("PEQ/HighShelving", "Q") / 1000}
        out["attenuator_db"] = rd("PEQ/Attenuator", "Gain") / 100
        for name in ("HPF", "LPF"):
            out[name.lower()] = {"on": bool(rd(name, "On")), "freq_hz": rd(name, "Frequency") / 10, "slope_db_oct": rd(name, "Slope")}
        out["notches"] = [{"notch": letter, "on": bool(rd(f"NotchFilter[{k}]", "On")), "freq_hz": rd(f"NotchFilter[{k}]", "Frequency") / 10,
                           "q": rd(f"NotchFilter[{k}]", "Q") / 1000} for k, letter in enumerate(NOTCHES)]
    elif kind in GEQ_TYPES:
        out["limit_db"], out["bands_db"] = _geq_state(show, i, "AB".index(side))
        if kind == "Flex15GEQ":
            out["available_bands"] = max(0, FLEX_BANDS - sum(1 for gain in out["bands_db"] if gain))
    return out
