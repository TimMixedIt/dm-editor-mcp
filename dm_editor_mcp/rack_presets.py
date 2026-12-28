"""User presets of the EQ rack library (8BandPEQ) and the FX rack library (DM Editor 2.0.0, m478-m483).

File layout: PresetList/User/PEQ[0]/Info[n] and PresetList/User/FX[0]/Info[n] list the file name of library number n+1,
each preset is its own entry `Lib/PEQ/<UUID>.dm7p` or `Lib/FX/<UUID>.dm7p`. A PEQ preset holds the HPF, LPF, PEQ and
NotchFilter blocks of one side of an 8BandPEQ; an FX preset holds the FX[i] block of one FX rack slot. PresetType is
the module name.

*_preset_template.dm7p hold the schemas of such entries (from m479); every value in them is zero.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any
from uuid import uuid4

from . import models
from .mbdf import FILE_TAG, MMS_TAGS, Budget, Container, Record, Section
from .presets import _all_copies, _entry, _files, _layout, _list_edit, _listing, _setup
from .scenes import _read, _replace, _set, _text
from .showfile import ShowFile

TITLE_MAX = 16
FX_SLOTS, EQ_SLOTS = 16, 32
PEQ_PARTS = ("HPF", "LPF", "PEQ", "NotchFilter")


class _Library:
    def __init__(self, key: str, group: str, list_name: str, channel_type: str, blocks: int):
        self.key, self.group, self.list_name, self.channel_type, self.blocks = key, group, list_name, channel_type, blocks
        self.template = Path(__file__).with_name(f"{key}_preset_template.dm7p")


LIBRARIES = {"peq": _Library("peq", "Lib/PEQ", "PEQ", "GEQ", 4), "fx": _Library("fx", "Lib/FX", "FX", "FX", 1)}


def _library(show: ShowFile, library: str) -> _Library:
    if show.model not in models.MODELS:
        raise ValueError("User presets are only verified for DM7")
    if library not in LIBRARIES:
        raise ValueError(f"The library must be one of {', '.join(LIBRARIES)}")
    return LIBRARIES[library]


def _sections(inner: Container) -> list[Section]:
    return [Section.parse(inner, part, Budget()) for part in inner.records if part.tag in MMS_TAGS]


def listing(show: ShowFile, library: str) -> list[dict[str, Any]]:
    """The user presets of the PEQ or FX rack library."""
    lib = _library(show, library)
    out = []
    for number, file in sorted(_files(show, lib.list_name).items()):
        _, _, inner, sections = _entry(show, file, lib.group)
        section, info = sections["PresetInfo"], (("Info", 0),)
        out.append({"number": number, "title": _read(inner, section, info, "Title"),
                    "module": _read(inner, section, info, "PresetType"),
                    "protect": bool(_read(inner, section, info, "Protect")), "file": file})
    return out


def _preset(show: ShowFile, lib: _Library, number: int) -> dict[str, Any]:
    if type(number) is not int:
        raise ValueError("The preset number is an integer")
    preset = next((p for p in listing(show, lib.key) if p["number"] == number), None)
    if preset is None:
        raise ValueError(f"There is no user {lib.key.upper()} preset {number}")
    return preset


def _current_copies(show: ShowFile) -> list[tuple[Record, Container, dict[str, Section]]]:
    return _all_copies(show, "Current")


def _current(show: ShowFile) -> tuple[Container, dict[str, Section]]:
    _, inner, sections = next(c for c in _current_copies(show) if c[0].name.endswith(".bup"))
    return inner, sections


def _slot_index(lib: _Library, slot: int) -> int:
    count = FX_SLOTS if lib.key == "fx" else EQ_SLOTS
    if type(slot) is not int or not 1 <= slot <= count:
        raise ValueError(f"{lib.key.upper()} slot must be 1-{count}")
    return slot - 1


def _targets(lib: _Library, sections: dict[str, Section], slot: int, side: str) -> list[tuple[str, int, int, Any]]:
    """(preset part, start, size, layout) of every block of one rack slot that a preset of this library holds."""
    index = _slot_index(lib, slot)
    if lib.key == "fx":
        section = sections["FX"]
        start, size = section.locate_block((("FX", index),))
        return [("FX", start, size, _layout(section.root.child("FX")))]
    section = sections["Mixing"]
    base = (("GEQRack2", index), ("AB", "AB".index(side)))
    collection = section.root.child("GEQRack2").child("AB")
    out = []
    for name in PEQ_PARTS:
        child = collection.child(name)
        start, size = section.locate_block(base + ((name, 0),))
        out.append((name, start, size * child.count, _layout(child)))
    return out


def _module(show: ShowFile, lib: _Library, slot: int, side: str) -> str:
    """The module of the slot; raises when the slot (side) cannot hold a preset of this library."""
    inner, sections = _current(show)
    index = _slot_index(lib, slot)
    if side not in ("A", "B") or (lib.key == "fx" and side != "A"):
        raise ValueError("side must be A or B for PEQ; FX slots have no side")
    if lib.key == "fx":
        name = _read(inner, sections["FX"], (("FX", index), ("Param", 0)), "PluginName")
        if not name:
            raise ValueError(f"FX slot {slot} is empty")
        return name
    name = _read(inner, sections["Mixing"], (("GEQRack2", index),), "Type")
    if name != "8BandPEQ":
        raise ValueError(f"EQ {slot} is {name or 'Blank'}; PEQ presets need an 8BandPEQ")
    return name


def _preset_parts(lib: _Library, inner: Container) -> dict[str, Section]:
    sections = [s for s in _sections(inner) if s.function != "PresetInfo"]
    return {s.root.name: s for s in sections}


def store(show: ShowFile, library: str, slot: int, title: str, number: int | None = None,
          side: str = "A") -> tuple[ShowFile, dict[str, Any]]:
    """Store a rack slot as a new user preset. `number` defaults to the first free one."""
    lib = _library(show, library)
    _text("title", title, 1, TITLE_MAX)
    module = _module(show, lib, slot, side)
    used = _files(show, lib.list_name)
    slots = _listing(show, lib.list_name)[2]
    if number is None:
        number = next((n for n in range(1, slots + 1) if n not in used), None)
        if number is None:
            raise ValueError(f"The {lib.key.upper()} library is full")
    if type(number) is not int or not 1 <= number <= slots:
        raise ValueError(f"The preset number must be between 1 and {slots}")
    if number in used:
        raise ValueError(f"Preset {number} is taken; delete it first")

    data = bytearray(lib.template.read_bytes())
    template = Container.parse(bytes(data), Budget(), nested=True)
    identity = uuid4()
    data[0x38:0x48] = uuid4().bytes
    info = next(s for s in _sections(template) if s.function == "PresetInfo")
    saved = _preset_parts(lib, template)
    inner, sections = _current(show)
    for name, start, size, layout in _targets(lib, sections, slot, side):
        part = saved[name]
        if _layout(part.root) != layout:
            raise ValueError("The rack layout of this show differs from the verified one")
        data[part.data_start:part.data_start + size] = inner.data[start:start + size]

    base = (("Info", 0),)
    for field, value in (("ProductName", models.LIMITS[show.model].family), ("ProductSubName", show.model), ("IncludedChNum", 1),
                         ("Title", title), ("Category1", "FX"), ("PresetType", module), ("GroupName", lib.group)):
        _set(data, info, base, field, value)
    for field, value in (("ChType", lib.channel_type), ("Ch", slot - 1), ("BlockNum", lib.blocks)):
        info.locate_field(base, field, 0, writing=True)[0].write(data, value)

    file = identity.hex.upper() + ".dm7p"
    replacements = {**_list_edit(show, number, file, lib.list_name), **_setup(show, True, None)}
    if lib.key == "fx":  # the Editor names the slot after the stored preset
        for record, copy, parts in _current_copies(show):
            changed = bytearray(copy.data)
            _set(changed, parts["FX"], (("FX", slot - 1), ("Param", 0)), "LibraryName", title)
            if changed != copy.data:
                replacements[record] = bytes(changed)
    updated = _replace(show, replacements)
    records = updated._outer.records
    position = next(i for i, r in enumerate(records)  # newest first
                    if r.tag == FILE_TAG and (r.group.startswith("Lib/") or r.group == "PresetList"))
    result = updated._insert_entry(position, lib.group, file, bytes(data))
    return result, {"stored": number, "library": library, "title": title, "slot": slot, "module": module,
                    "file": file, "status": "confirmed"}


def recall(show: ShowFile, library: str, number: int, slot: int,
           side: str = "A") -> tuple[ShowFile, dict[str, Any]]:
    """Recall a user preset into a rack slot the way the Editor does. An FX preset replaces the module of the slot
    (same slot width only) and keeps the slot's bypass; a PEQ preset keeps the on state of the slot side."""
    lib = _library(show, library)
    preset = _preset(show, lib, number)
    before = _module(show, lib, slot, side)
    _, _, inner, _ = _entry(show, preset["file"], lib.group)
    saved = _preset_parts(lib, inner)
    if lib.key == "fx":
        current, sections = _current(show)
        width = _read(current, sections["FX"], (("FX", slot - 1), ("Param", 0)), "SlotSize")
        wanted = _read(inner, saved["FX"], (("Param", 0),), "SlotSize")
        tempo = _read(current, sections["FX"], (("FX", slot - 1), ("Param", 0)), "TempoAssign")
        if tempo != _read(inner, saved["FX"], (("Param", 0),), "TempoAssign"):
            raise ValueError(f"Preset {number} and FX {slot} differ in the tempo assignment; that recall is not verified")
        if wanted != width:
            raise ValueError(f"Preset {number} ({preset['module']}) takes {wanted} slot(s), "
                             f"{before} in FX {slot} takes {width}; mount a module of the same width first")

    replacements: dict[Record, bytes] = {}
    for record, copy, parts in _current_copies(show):
        data = bytearray(copy.data)
        for name, start, size, layout in _targets(lib, parts, slot, side):
            part = saved[name]
            if _layout(part.root) != layout:
                raise ValueError("The rack layout of the preset differs from the one of the show")
            block = inner.data[part.data_start:part.data_start + size]
            if lib.key != "fx":
                data[start:start + size] = block
        if lib.key == "fx":
            target = parts["FX"]
            param = (("FX", slot - 1), ("Param", 0))
            _set(data, target, param, "PluginName", _read(inner, saved["FX"], (("Param", 0),), "PluginName"))
            _set(data, target, param, "LibraryName", preset["title"])
            # The Editor takes the mix balance of the preset and keeps the slot's bypass (m483).
            _set(data, target, (("FX", slot - 1),), "MixBalance",
                 _read(inner, saved["FX"], (), "MixBalance"))
            for k in range(64):
                value = saved["FX"].locate_field((("Param", 0), ("Bank", 0)), "Value", k)[0].read(inner.data)
                target.locate_field(param + (("Bank", 0),), "Value", k, writing=True)[0].write(data, value)
        if data != copy.data:
            replacements[record] = bytes(data)
    changed = bool(replacements)
    result = _replace(show, {**replacements, **_setup(show, changed, None)})
    return result, {"recalled": number, "library": library, "title": preset["title"], "slot": slot,
                    "module": preset["module"], "replaced_module": before, "changed": changed, "status": "confirmed"}


def _writable(preset: dict[str, Any]) -> None:
    if preset["protect"]:
        raise ValueError(f"Preset {preset['number']} is protected")


def rename(show: ShowFile, library: str, number: int, title: str) -> tuple[ShowFile, dict[str, Any]]:
    lib = _library(show, library)
    _text("title", title, 1, TITLE_MAX)
    preset = _preset(show, lib, number)
    _writable(preset)
    _, record, inner, sections = _entry(show, preset["file"], lib.group)
    data = bytearray(inner.data)
    _set(data, sections["PresetInfo"], (("Info", 0),), "Title", title)
    result = _replace(show, {record: bytes(data)}) if data != inner.data else show
    return result, {"number": number, "library": library, "before": preset["title"], "title": title,
                    "status": "confirmed"}


def delete(show: ShowFile, library: str, number: int) -> tuple[ShowFile, dict[str, Any]]:
    lib = _library(show, library)
    preset = _preset(show, lib, number)
    _writable(preset)
    updated = _replace(show, _list_edit(show, number, "", lib.list_name))
    result = updated._remove_entry(_entry(updated, preset["file"], lib.group)[0])
    return result, {"deleted": number, "library": library, "title": preset["title"], "status": "confirmed"}
