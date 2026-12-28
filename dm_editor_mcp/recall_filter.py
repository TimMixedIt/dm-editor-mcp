"""Recall Safe (show-wide) and Focus Recall (per scene) of a DM7 show.

File layout (m210 ... m213, DM Editor 2.0.0):
- Recall Safe lives in Setup only: `<object>/RecallSafe[0]/On` per object and the parameter matrix
  `RecallSafe[0]/<object>` (1 = the parameter is protected while the object is safe). RecallSafe[1] stays untouched.
- Focus lives in the SceneInfo of a scene: `Focus[0]/On` switches it, `<object>/Focus[0]/On` and the matrix
  `Focus[0]/<object>` (1 = the parameter is recalled) select the content, and `Focus[0]/DM7/Target` holds one bit
  pair per indicator of the scene list. The Current SceneInfo mirrors it when the scene is the last recalled one.
"""

from __future__ import annotations

from typing import Any

from . import scenes
from . import models
from .mbdf import MMS_TAGS, Budget, Container, Section
from .showfile import ShowFile

Path = tuple[tuple[str, int], ...]

# ---- objects ----------------------------------------------------------------

# name -> (collection, count, entries per number); a stereo master is two entries (L and R)
CHANNELS = {"input": ("InputChannel", 120, 1), "mix": ("Mix", 48, 1), "matrix": ("Matrix", 12, 1),
            "stereo": ("Stereo", 2, 2), "dca": ("DCA", 24, 1)}
SINGLE = {"channel_link": (("ChannelLink", 0),), "external_input": (("Dynamics", 0), ("ExternalIn", 0)),
          "rack_allocation": (("RackAllocation", 0),), "automixer": (("Automixer", 0),),
          "custom_fader_bank": (("CustomFaderBank", 0),), "fader_bank": (("Console", 0),), "sub_in": (("SubIn", 0),),
          "port_patch": (("PortToPort", 0),), "port_ha": (("PortToPortHA", 0),)}
RACKS = "abcdef"  # premium racks
SIDES = "AB"
TARGETS = (*CHANNELS, "mix_bus_type", "geq_rack", "effect_rack", "premium_rack", *SINGLE)
FACTORY_SAFE = {("rack_allocation", None, None, None), ("fader_bank", None, None, None)}  # On in 01-base


def _number(target: str, number: Any, count: int) -> int:
    if type(number) is not int or not 1 <= number <= count:
        raise ValueError(f"{target} needs a number from 1 to {count}")
    return number - 1


def _sides(side: str | None) -> tuple[int, ...]:
    if side is None:
        return 0, 1
    if side not in tuple(SIDES):
        raise ValueError("side must be A or B")
    return (SIDES.index(side),)


def _object_paths(target: str, number: int | None, rack: str | None, side: str | None) -> list[Path]:
    if target not in TARGETS:
        raise ValueError(f"target must be one of {', '.join(TARGETS)}")
    if rack is not None and target != "premium_rack":
        raise ValueError("rack is only used with premium_rack")
    if side is not None and target not in ("geq_rack", "premium_rack"):
        raise ValueError("side is only used with geq_rack and premium_rack")
    if target in SINGLE:
        if number is not None:
            raise ValueError(f"{target} has no number")
        return [SINGLE[target]]
    if target in CHANNELS:
        collection, count, stride = CHANNELS[target]
        first = _number(target, number, count) * stride
        return [((collection, first + i),) for i in range(stride)]
    if target == "mix_bus_type":  # number n = mix pair 2n-1/2n
        return [(("MixBusType", _number(target, number, 24)),)]
    if target == "effect_rack":  # the Editor links the A and B buttons of an FX rack
        return [(("EffectRack", 0), ("PlugIn", _number(target, number, 16)))]
    if target == "geq_rack":
        return [(("GEQRack", _number(target, number, 32)), ("LR", i)) for i in _sides(side)]
    if rack not in tuple(RACKS):
        raise ValueError("premium_rack needs rack a-f")
    slot = _number(target, number, 16)
    return [(("PremiumRack", RACKS.index(rack)), ("PlugIn", slot), ("LR", i)) for i in _sides(side)]


def _all_objects():
    """(target, number, rack, side) of every object that has a Recall Safe and a Focus switch."""
    for target, (_, count, _) in CHANNELS.items():
        yield from ((target, n, None, None) for n in range(1, count + 1))
    yield from (("mix_bus_type", n, None, None) for n in range(1, 25))
    yield from (("geq_rack", n, None, side) for n in range(1, 33) for side in SIDES)
    yield from (("effect_rack", n, None, None) for n in range(1, 17))
    yield from (("premium_rack", n, rack, side) for rack in RACKS for n in range(1, 17) for side in SIDES)
    yield from ((target, None, None, None) for target in SINGLE)


# switches of these went through an Editor load and save in Focus and Recall Safe (m331 ... m334 -> m342 ... m345)
ROUNDTRIP = (*CHANNELS, "geq_rack", "effect_rack", "premium_rack", "channel_link", "external_input", "automixer",
             "custom_fader_bank", "sub_in", "port_patch", "port_ha")


# ---- parameter columns -------------------------------------------------------

def _f(field: str, element: int = 0, *sub: tuple[str, int]) -> tuple[Path, str, int]:
    return sub, field, element


def _sends(collection: str, first: int = 0, count: int = 12) -> list[tuple[Path, str, int]]:
    return [_f("On", 0, (collection, i)) for i in range(first, first + count)]


_EQ = [_f("Filters"), _f("EQ"), _f("EQTheatreSelect"), _f("Proc")]
_TAIL = {"ch_on": [_f("ChannelOn")], "fader": [_f("Fader")], "pan": [_f("PanRouting")]}
INPUT_COLUMNS = {
    "patch": [_f("ChannelPatch")], "name": [_f("ChannelName")],
    "ha": [_f(name, 0, ("HeadAmp", 0)) for name in ("Gain", "Phase", "MSDecode")],
    "digital_gain": [_f("Phase"), _f("ChannelGain")], "eq": _EQ,
    "dyn1": [_f("Dynamics", 0), _f("DynamicsTheatreSelect", 0)],
    "dyn2": [_f("Dynamics", 1), _f("DynamicsTheatreSelect", 1)],
    "delay": [_f("Delay")], "direct_out": [_f("DirectOutPatch"), _f("DirectOutOn")], "insert": [_f("Insert")],
    "dca_assign": [_f("DCAAssignment")], "mute_assign": [_f("MuteAssignment")],
    "to_mix_1_12": _sends("ToMix", 0), "to_mix_13_24": _sends("ToMix", 12), "to_mix_25_36": _sends("ToMix", 24),
    "to_mix_37_48": _sends("ToMix", 36), "to_matrix": _sends("ToMatrix"),
    "surround": [_f("On", 0, ("ToSurround", 0))], **_TAIL}
OUTPUT_COLUMNS = {
    "patch": [_f("ChannelPatch")], "name": [_f("ChannelName")], "eq": _EQ,
    "dyn1": [_f("Dynamics"), _f("DynamicsTheatreSelect")], "delay": [_f("Delay")], "insert": [_f("Insert")],
    "dca_assign": [_f("DCAAssignment")], "mute_assign": [_f("MuteAssignment")], "to_matrix": _sends("ToMatrix"),
    **_TAIL}
COLUMNS = {"input": INPUT_COLUMNS, "mix": OUTPUT_COLUMNS, "stereo": OUTPUT_COLUMNS,
           "matrix": {k: v for k, v in OUTPUT_COLUMNS.items() if k != "to_matrix"},
           "dca": {"name": [_f("ChannelName")], "ch_on": _TAIL["ch_on"], "fader": _TAIL["fader"]}}


def _wanted(target: str, parameters: Any) -> set[str]:
    columns = COLUMNS[target]
    if parameters == "all":
        return set(columns)
    if not isinstance(parameters, list) or any(p not in columns for p in parameters):
        raise ValueError(f'parameters of {target} must be "all" or a list of: {", ".join(columns)}')
    return set(parameters)


# ---- reading and writing ------------------------------------------------------

def _get(data: bytes | bytearray, section: Section, path: Path, field: str, element: int = 0) -> int:
    return section.locate_field(path, field, element)[0].read(data)


def _put(data: bytearray, section: Section, path: Path, field: str, value: int, element: int = 0) -> None:
    section.locate_field(path, field, element, writing=True)[0].write(data, value)


def _on(data, section: Section, kind: str, path: Path) -> int:
    return _get(data, section, path + ((kind, 0),), "On")


def _selection(data, section: Section, kind: str, target: str, path: Path) -> tuple[list[str], list[str]]:
    """(complete columns, partly set columns) of one channel in the matrix."""
    full, partial = [], []
    base = ((kind, 0),) + path
    for name, fields in COLUMNS[target].items():
        bits = [_get(data, section, base + sub, field, element) for sub, field, element in fields]
        if all(bits):
            full.append(name)
        elif any(bits):
            partial.append(name)
    return full, partial


def _write_selection(data: bytearray, section: Section, kind: str, target: str, path: Path, wanted: set[str]) -> None:
    base = ((kind, 0),) + path
    for name, fields in COLUMNS[target].items():
        for sub, field, element in fields:
            _put(data, section, base + sub, field, int(name in wanted), element)
    if target != "dca":  # the DCA matrix has no All flag
        _put(data, section, base, "All", int(wanted == set(COLUMNS[target])))


def _label(target: str, number: int | None, rack: str | None, side: str | None) -> dict[str, Any]:
    return {k: v for k, v in (("target", target), ("number", number), ("rack", rack), ("side", side)) if v is not None}


def _objects(data, section: Section, kind: str, factory_default: bool) -> list[dict[str, Any]]:
    """Objects switched on, plus channels whose parameters differ from the factory matrix."""
    found = []
    for target, number, rack, side in _all_objects():
        paths = _object_paths(target, number, rack, side)
        on = any(_on(data, section, kind, p) for p in paths)
        entry = _label(target, number, rack, side)
        if target in COLUMNS:
            full, partial = _selection(data, section, kind, target, paths[0])
            complete = len(full) == len(COLUMNS[target])
            if not on and (complete if factory_default else not (full or partial)):
                continue
            entry["parameters"] = "all" if complete else full
            if partial:
                entry["partly"] = partial
        elif not on:
            continue
        entry["on"] = bool(on)
        found.append(entry)
    return found


# ---- Recall Safe --------------------------------------------------------------

def _setup(show: ShowFile) -> tuple[Container, Section]:
    _, inner, sections = next(e for e in scenes._entries(show, "Setup"))
    return inner, sections["Setup"]


def _check_model(show: ShowFile) -> None:
    if show.model not in models.MODELS:
        raise ValueError("Recall Safe and Focus are only verified for DM7")


def _check_inputs(show: ShowFile, items: list[dict[str, Any]]) -> None:
    for item in items:
        number = item.get("number")
        if item.get("target") == "input" and type(number) is int and number > models.INPUTS[show.model]:
            raise ValueError(f"input needs a number from 1 to {models.INPUTS[show.model]}")


def safe_settings(show: ShowFile) -> dict[str, Any]:
    """Recall Safe switches and protected parameters. Read only."""
    _check_model(show)
    inner, section = _setup(show)
    base = (("RecallSafe", 0),)
    return {"objects": _objects(inner.data, section, "RecallSafe", factory_default=True),
            "tap_tempo_safe": [n + 1 for n in range(5) if _get(inner.data, section, base + (("TapTempo", n),), "On")],
            "note": 'An object with on=true is protected from scene recalls. "parameters" says which of its parameters '
                    "that covers (factory: all). rack_allocation and fader_bank are on in the factory state."}


def safe_beyond_factory(show: ShowFile) -> bool:
    """True when any object's Recall Safe switch differs from the factory state."""
    inner, section = _setup(show)
    return any(any(_on(inner.data, section, "RecallSafe", p) for p in _object_paths(*key)) != (key in FACTORY_SAFE)
               for key in _all_objects())


def set_safe(show: ShowFile, items: list[dict[str, Any]]) -> tuple[ShowFile, dict[str, Any]]:
    """Switch Recall Safe per object and choose the protected parameters of channels and DCAs."""
    _check_model(show)
    if not items:
        raise ValueError("Give at least one object")
    _check_inputs(show, items)
    plan = []
    for item in items:
        target, on, parameters = item.get("target"), item.get("on"), item.get("parameters")
        paths = _object_paths(target, item.get("number"), item.get("rack"), item.get("side"))
        if on is None and parameters is None:
            raise ValueError("Each object needs on, parameters or both")
        if parameters is not None and target not in COLUMNS:
            raise ValueError(f"{target} has no parameter selection, only on")
        plan.append((target, paths, on, None if parameters is None else _wanted(target, parameters)))

    def edit(group: str, inner: Container, section: Section, data: bytearray) -> None:
        if group != "Setup" or section.function != "Setup":
            return
        for target, paths, on, wanted in plan:
            for path in paths:
                if on is not None:
                    _put(data, section, path + (("RecallSafe", 0),), "On", int(bool(on)))
                if wanted is not None:
                    _write_selection(data, section, "RecallSafe", target, path, wanted)

    replacements = scenes._patch(show, edit)
    return scenes._replace(show, replacements), {"objects": len(plan), "changed_entries": len(replacements),
                                                 "status": "confirmed"}


# ---- Focus --------------------------------------------------------------------

# Scene list indicators, two bits each in Focus/DM7/Target: 0 nothing, 3 partly, 1 everything
CATEGORIES = ("rack", "ha", "in_patch", "out_patch", "in", "out", "dca", "others")
RACK_TARGETS = ("geq_rack", "effect_rack", "premium_rack")
OTHER_OBJECTS = {"mix_bus_type": "out", "channel_link": "others"}


def _category(target: str, column: str, field: str) -> str:
    if target == "dca":
        return "dca"
    if column == "name":
        return "others"
    if target != "input":
        return "out_patch" if column == "patch" else "out"
    if column == "ha":
        return "ha"
    return "in_patch" if field in ("ChannelPatch", "DirectOutPatch") else "in"


def _content(data, section: Section) -> tuple[dict[str, set], bool]:
    """Selected items per indicator, and whether an object with unknown indicator is focused."""
    found: dict[str, set] = {name: set() for name in CATEGORIES}
    unknown = False
    for key in _all_objects():
        target, paths = key[0], _object_paths(*key)
        for path in paths:
            if not _on(data, section, "Focus", path):
                continue
            if target in COLUMNS:
                for column, fields in COLUMNS[target].items():
                    for sub, field, element in fields:
                        if _get(data, section, (("Focus", 0),) + path + sub, field, element):
                            found[_category(target, column, field)].add((path, sub, field, element))
            elif target in RACK_TARGETS:
                found["rack"].add(path)
            elif target in OTHER_OBJECTS:
                found[OTHER_OBJECTS[target]].add(path)
            elif target != "fader_bank":  # its switch is on in the factory state and lights nothing
                unknown = True
    for bank in range(2):
        path = (("Focus", 0), ("Console", 0), ("Course", bank), ("FaderBank", 0))
        if _get(data, section, path, "SelectedBank"):
            found["others"].add(path)
    for n in range(5):
        if _get(data, section, (("Focus", 0), ("TapTempo", n)), "On"):
            found["others"].add(("TapTempo", n))
    return found, unknown


def _indicators(value: int) -> dict[str, str]:
    return {name: {0: "none", 1: "all"}.get(value >> 2 * i & 3, "partly") for i, name in enumerate(CATEGORIES)}


def _new_target(old: int, before: dict[str, set], after: dict[str, set], unknown: bool) -> int:
    value = old
    for i, name in enumerate(CATEGORIES):
        if before[name] == after[name]:
            continue
        previous = old >> 2 * i & 3
        if after[name]:
            bits = 1 if previous == 1 and after[name] >= before[name] else 3
        else:
            bits = previous if unknown else 0
        value = value & ~(3 << 2 * i) | bits << 2 * i
    return value


def _scene_section(show: ShowFile, file: str) -> tuple[Container, Section]:
    _, inner, sections = next(e for e in scenes._entries(show, "Scn/UserA") if e[0].name == file)
    return inner, sections["SceneInfo"]


def focus_settings(show: ShowFile, number: str) -> dict[str, Any]:
    """Focus switch, indicators and selected objects of one stored bank A scene. Read only."""
    _, scene = scenes._stored(show, number)
    inner, section = _scene_section(show, scene["file"])
    return {"scene": number, "title": scene["title"], "focus_on": scene["focus_on"],
            "indicators": _indicators(_get(inner.data, section, (("Focus", 0), ("DM7", 0)), "Target")),
            "objects": _objects(inner.data, section, "Focus", factory_default=False),
            "note": "With focus_on a recall of this scene only changes the selected parameters."}


def set_focus(show: ShowFile, number: str, items: list[dict[str, Any]] | None = None,
              focus_on: bool | None = None) -> tuple[ShowFile, dict[str, Any]]:
    """Set the Focus switch of a scene, the parameters of channels and DCAs that its recall covers, and the
    switches of racks and other objects."""
    _check_model(show)
    state, scene = scenes._stored(show, number)
    scenes._writable(number, scene)
    if focus_on is None and not items:
        raise ValueError("Give focus_on, objects or both")
    _check_inputs(show, items or [])
    plan = []
    for item in items or []:
        target, on, parameters = item.get("target"), item.get("on"), item.get("parameters")
        paths = _object_paths(target, item.get("number"), item.get("rack"), item.get("side"))
        if target in COLUMNS:
            if parameters is None:
                raise ValueError("Each channel or DCA needs parameters (an empty list removes it from the focus)")
            wanted = _wanted(target, parameters)
            plan.append((target, paths, bool(wanted), wanted))
        else:
            if parameters is not None or on is None:
                raise ValueError(f"{target} has no parameter selection, give on")
            plan.append((target, paths, bool(on), None))

    index = scenes._entry_index(show, scene["file"])
    record = show._outer.records[index]
    inner = show._outer.open_entry(record, Budget())
    data = bytearray(inner.data)
    section = next(x for x in (Section.parse(inner, p, Budget()) for p in inner.records if p.tag in MMS_TAGS)
                   if x.function == "SceneInfo")
    before = _content(data, section)[0]
    for target, paths, on, wanted in plan:
        for path in paths:
            _put(data, section, path + (("Focus", 0),), "On", int(on))
            if wanted is not None:
                _write_selection(data, section, "Focus", target, path, wanted)
    if focus_on is not None:
        _put(data, section, (("Focus", 0),), "On", int(bool(focus_on)))
    after, unknown = _content(data, section)
    path = (("Focus", 0), ("DM7", 0))
    target_bits = _new_target(_get(data, section, path, "Target"), before, after, unknown)
    _put(data, section, path, "Target", target_bits)
    info = section.schema_md5, bytes(data[scenes._payload(section)])

    def edit(group: str, entry: Container, part: Section, buffer: bytearray) -> None:
        if part.function == "SceneInfo" and state["last_recalled"]["A"] == number:
            scenes._put_info(part, buffer, info)

    replacements = scenes._patch(show, edit)
    if data != inner.data:
        replacements[record] = bytes(data)
    result = scenes._replace(show, replacements)
    return result, {"scene": number, "title": scene["title"],
                    "focus_on": scene["focus_on"] if focus_on is None else bool(focus_on),
                    "indicators": _indicators(target_bits), "changed_entries": len(replacements),
                    "status": "confirmed" if all(p[0] in ROUNDTRIP for p in plan) else "experimental"}
