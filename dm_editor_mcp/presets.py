"""User presets of the input channel library (DM Editor 2.0.0, m460-m477).

File layout: PresetList/User/CHInput[0]/Info[n] lists the file name of library number n+1. Each preset is its own
entry `Lib/InCh/<UUID>.dm7p` with PresetInfo (title, categories, type, source channel, focus), a `Mixing` section with
the InputChannel block of the source channel (same layout as InputChannel[i] in the show) and a `Processing` section
with the head amp of its patched OMNI port. A stereo preset (PresetType STEREO, IncludedChNum 2) repeats Mixing and
Processing for the right channel. PresetOption is "[+48V]" when phantom power is on at a stored head amp. New entries stand in front of the older ones.

input_preset_template.dm7p holds the schemas of such an entry (from m460); every value in it is zero.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any
from uuid import uuid4

from . import models
from .fields import decode_source
from .mbdf import FILE_TAG, MMS_TAGS, Budget, Collection, Container, Record, Section
from .scenes import _entries, _read, _replace, _set, _text
from .showfile import ShowFile

GROUP = "Lib/InCh"
TEMPLATE = Path(__file__).with_name("input_preset_template.dm7p")
TITLE_MAX = 16
FOCUS_BITS = {"eq": 1, "dyn1": 2, "dyn2": 4}  # 0 = all (m460: 0 and 1, m462: 4; DYN1 = 2 by the button order)
HA = (("HeadAmp", 0),)


def _listing(show: ShowFile, library: str = "CHInput") -> tuple[Container, Section, int]:
    _, inner, sections = next(iter(_entries(show, "PresetList")))
    section = sections["PresetList"]
    return inner, section, section.root.child("User").child(library).child("Info").count


def _slot(number: int, library: str = "CHInput") -> tuple[tuple[str, int], ...]:
    return (("User", 0), (library, 0), ("Info", number - 1))


def _files(show: ShowFile, library: str = "CHInput") -> dict[int, str]:
    inner, section, count = _listing(show, library)
    files = {n: _read(inner, section, _slot(n, library), "FileName") for n in range(1, count + 1)}
    return {n: name for n, name in files.items() if name}


def _entry(show: ShowFile, file: str, group: str = GROUP) -> tuple[int, Record, Container, dict[str, Section]]:
    for index, record in enumerate(show._outer.records):
        if record.tag == FILE_TAG and (record.group, record.name) == (group, file):
            inner = show._outer.open_entry(record, Budget())
            sections = {}
            for part in inner.records:
                if part.tag in MMS_TAGS:
                    section = Section.parse(inner, part, Budget())
                    sections[section.function] = section
            return index, record, inner, sections
    raise ValueError(f"The preset file {file} is missing in the show")


def _focus_names(target: int) -> list[str]:
    return [name for name, bit in FOCUS_BITS.items() if target & bit] or ["all"]


def _focus_value(focus: list[str] | None) -> int:
    if not focus or focus == ["all"]:
        return 0
    unknown = [name for name in focus if name not in FOCUS_BITS]
    if unknown:
        raise ValueError(f"Unknown focus {unknown}; use all, or any of {', '.join(FOCUS_BITS)}")
    return sum(FOCUS_BITS[name] for name in set(focus))


def listing(show: ShowFile) -> list[dict[str, Any]]:
    """The user presets of the input channel library."""
    out = []
    for number, file in sorted(_files(show).items()):
        _, _, inner, sections = _entry(show, file)
        section = sections["PresetInfo"]
        info, focus = (("Info", 0),), (("Focus", 0), ("DM7", 0))
        out.append({"number": number, "title": _read(inner, section, info, "Title"),
                    "category": _read(inner, section, info, "Category1"),
                    "type": _read(inner, section, info, "PresetType"),
                    "source_channel": _read(inner, section, info, "Ch") + 1,
                    "protect": bool(_read(inner, section, info, "Protect")),
                    "focus": _focus_names(_read(inner, section, focus, "Target")), "file": file})
    return out


def _preset(show: ShowFile, number: int) -> dict[str, Any]:
    if type(number) is not int:
        raise ValueError("The preset number is an integer")
    preset = next((p for p in listing(show) if p["number"] == number), None)
    if preset is None:
        raise ValueError(f"There is no user input preset {number}")
    return preset


def _layout(collection: Collection) -> tuple:
    return (collection.size,
            tuple((p.name, p.kind, p.size, p.count, p.bit_offset) for p in collection.parameters),
            tuple((c.name, c.count, c.offset, _layout(c)) for c in collection.children))


def _current(show: ShowFile) -> tuple[Container, dict[str, Section]]:
    _, inner, sections = next(e for e in _entries(show, "Current") if e[0].name.endswith(".bup"))
    return inner, sections


def _sides(show: ShowFile, channel: int) -> list[int]:
    """[channel] for a mono input, [left, right] for either side of a stereo pair."""
    if show.model not in models.MODELS:
        raise ValueError("User presets are only verified for DM7")
    count = len(show.input_channel_names)
    if type(channel) is not int or not 1 <= channel <= count:
        raise ValueError(f"Input channel must be between 1 and {count}")
    inner, sections = _current(show)
    relation = _read(inner, sections["Mixing"], (("InputChannel", channel - 1), ("Signal", 0)), "Relation")
    if not relation:
        return [channel]
    left = channel if relation == 128 else channel - 1
    return [left, left + 1]


def _channel(show: ShowFile, channel: int) -> tuple[Container, Section, tuple[int, int], dict[str, Any]]:
    """Current Mixing, the (start, size) of the channel block and its bank A source."""
    inner, sections = _current(show)
    mixing = sections["Mixing"]
    base = (("InputChannel", channel - 1),)
    if _read(inner, mixing, base + (("InPatch", 0),), "Select"):
        raise ValueError(f"Input {channel} has patch bank B selected; that is not verified")
    source = decode_source(_read(inner, mixing, base + (("InPatch", 0), ("Bank", 0)), "Source"))
    return inner, mixing, mixing.locate_block(base), source


def _blocks(inner: Container) -> list[dict[str, Section]]:
    """The Mixing and Processing sections of a preset, one pair per stored channel."""
    sections = [Section.parse(inner, part, Budget()) for part in inner.records if part.tag in MMS_TAGS]
    mixing = [s for s in sections if s.function == "Mixing"]
    processing = [s for s in sections if s.function == "Processing"]
    return [{"Mixing": m, "Processing": p} for m, p in zip(mixing, processing, strict=True)]


def _two_channel_template(data: bytes) -> bytes:
    """A stereo preset (m471) repeats the Mixing and Processing records for the right channel."""
    records = Container.parse(data, Budget(), nested=True).records
    body = [r for r in records if r.tag in MMS_TAGS][1:]  # all but PresetInfo
    end = body[-1].end
    return data[:end] + data[body[0].start:end] + data[end:]


def _ha_block(section: Section, source: dict[str, Any]) -> tuple[int, int]:
    if source["kind"] != "omni_in":
        raise ValueError("The head amp is only verified for channels patched to an OMNI input")
    return section.locate_block((("Omni", 0), ("InputPort", source["port"] - 1)) + HA)


def _setup(show: ShowFile, edited: bool, number: int | None) -> dict[Record, bytes]:
    """ConsoleSetup remembers the last stored or recalled library number; a recall also sets Current.EditFlag."""
    replacements: dict[Record, bytes] = {}
    for record, inner, sections in _all_copies(show, "Setup"):
        data = bytearray(inner.data)
        if edited:
            _set(data, sections["Setup"], (("Scene", 0), ("Current", 0)), "EditFlag", 1)
        if number is not None:
            _set(data, sections["ConsoleSetup"], (("Library", 0), ("Preset", 0), ("Last", 0)), "PresetNo", number - 1)
        if data != inner.data:
            replacements[record] = bytes(data)
    return replacements


def _all_copies(show: ShowFile, group: str) -> list[tuple[Record, Container, dict[str, Section]]]:
    """Every backup copy of a group, the .old one included."""
    out = []
    for record in show._outer.records:
        if record.tag == FILE_TAG and record.group == group:
            inner = show._outer.open_entry(record, Budget())
            sections = {}
            for part in inner.records:
                if part.tag in MMS_TAGS:
                    section = Section.parse(inner, part, Budget())
                    sections[section.function] = section
            out.append((record, inner, sections))
    return out


def _list_edit(show: ShowFile, number: int, file: str, library: str = "CHInput") -> dict[Record, bytes]:
    replacements = {}
    for record, inner, sections in _all_copies(show, "PresetList"):
        data = bytearray(inner.data)
        _set(data, sections["PresetList"], _slot(number, library), "FileName", file)
        replacements[record] = bytes(data)
    return replacements


def store(show: ShowFile, channel: int, title: str, number: int | None = None, category: str = "",
          focus: list[str] | None = None) -> tuple[ShowFile, dict[str, Any]]:
    """Store an input channel as a new user preset. `number` defaults to the first free one."""
    _text("title", title, 1, TITLE_MAX)
    _text("category", category, 0, 11)
    target = _focus_value(focus)
    channels = _sides(show, channel)
    found = [_channel(show, c) for c in channels]
    used = _files(show)
    slots = _listing(show)[2]
    if number is None:
        number = next((n for n in range(1, slots + 1) if n not in used), None)
        if number is None:
            raise ValueError("The input channel library is full")
    if type(number) is not int or not 1 <= number <= slots:
        raise ValueError(f"The preset number must be between 1 and {slots}")
    if number in used:
        raise ValueError(f"Preset {number} is taken; delete it first")

    raw = TEMPLATE.read_bytes()
    if len(channels) == 2:
        raw = _two_channel_template(raw)
    template = Container.parse(raw, Budget(), nested=True)
    data = bytearray(raw)
    identity = uuid4()
    data[0x38:0x48] = uuid4().bytes
    info = next(Section.parse(template, part, Budget()) for part in template.records if part.tag in MMS_TAGS)
    live = _current(show)[1]["Processing"]
    headers = [r.start for r in template.records if r.tag in MMS_TAGS][1:]
    phantom = False
    for side, (blocks, (current, mixing, (start, size), source)) in enumerate(zip(_blocks(template), found, strict=True)):
        preset_mixing, processing = blocks["Mixing"], blocks["Processing"]
        if _layout(preset_mixing.root) != _layout(mixing.root.child("InputChannel")):
            raise ValueError("The input channel layout of this show differs from the verified one")
        data[preset_mixing.data_start:preset_mixing.data_start + size] = current.data[start:start + size]
        ha_start, ha_size = _ha_block(live, source)
        target_start, target_size = processing.locate_block(())
        if ha_size != target_size:
            raise ValueError("The head amp layout of this show differs from the verified one")
        data[target_start:target_start + target_size] = current.data[ha_start:ha_start + ha_size]
        phantom = phantom or bool(processing.locate_field((), "48V")[0].read(data))
        # Both data section headers name the source channel as CH + big-endian element index (m460, m462, m471).
        for header in headers[2 * side:2 * side + 2]:
            index = data.index(b"CH\0\0", header) + 4
            data[index:index + 4] = (channels[side] - 1).to_bytes(4, "big")

    base = (("Info", 0),)
    for field, value in (("ProductName", models.LIMITS[show.model].family), ("ProductSubName", show.model), ("IncludedChNum", len(channels)),
                         ("Title", title), ("Category1", category),
                         ("PresetType", "STEREO" if len(channels) == 2 else "MONO"),
                         ("PresetOption", "[+48V]" if phantom else ""), ("GroupName", GROUP)):
        _set(data, info, base, field, value)
    for side, source_channel in enumerate(channels):
        for field, value in (("ChType", "CH"), ("Ch", source_channel - 1), ("BlockNum", 2)):
            info.locate_field(base, field, side, writing=True)[0].write(data, value)
    _set(data, info, (("Focus", 0), ("DM7", 0)), "Target", target)

    file = identity.hex.upper() + ".dm7p"
    updated = _replace(show, {**_list_edit(show, number, file), **_setup(show, False, number)})
    records = updated._outer.records
    position = next(i for i, r in enumerate(records) if r.group in (GROUP, "PresetList"))  # newest first (m460)
    result = updated._insert_entry(position, GROUP, file, bytes(data))
    return result, {"stored": number, "title": title, "channels": channels, "focus": _focus_names(target),
                    "file": file, "status": "confirmed"}


# What a recall takes over (Editor recalls in m462, m463, m465, m467). Every field is taken, kept, or unknown: a recall
# is refused when the preset would differ from the channel in an unknown one.
KEPT = ("Label", "InPatch", "Automixer")
SEND_FIELDS = ("Pre", "Level", "Pan", "On")
TAKEN_FIELDS = {"Input": ("Phase", "Gain"), "Proc": ("EQDynOrder",), "Delay": ("On", "Time"), "DCA": ("Assign",),
                "MuteGroup": ("Assign",), "Fader": ("Level", "On"), "DirectOut": ("On", "Level"), "Insert": ("On",),
                "ToMix": SEND_FIELDS, "ToMatrix": SEND_FIELDS, "ToStereo": ("Pan", "ToStereoA", "ToStereoB")}


def _leaves(collection: Collection, start: int, path: tuple = ()):
    """(path, field, byte offset, width, bit) of every value below one InputChannel block."""
    for p in collection.parameters:
        for element in range(p.count):
            if p.size:
                yield path, p.name, start + p.bit_offset // 8 + element * p.size, p.size, 0
            else:
                byte, bit = divmod(p.bit_offset + element, 8)
                yield path, p.name, start + byte, 0, bit
    for child in collection.children:
        for i in range(child.count):
            yield from _leaves(child, start + child.offset + i * child.size, path + ((child.name, i),))


def _rule(path: tuple, field: str, focus: list[str]) -> str:
    names = tuple(name for name, _ in path)
    top, index = path[0] if path else ("", 0)
    bank = next((i for name, i in path if name == "Bank"), None)
    if focus == ["all"]:
        if top in KEPT:
            return "keep"
        if top in ("HPF", "LPF"):
            return "take" if index < 2 else "unknown"  # banks 3 and 4 are not reachable in the Editor
        if top in ("PEQ", "Dynamics"):
            return "take" if bank is not None and bank < 2 else "unknown"
        return "take" if len(names) == 1 and field in TAKEN_FIELDS.get(top, ()) else "unknown"
    if "eq" in focus:
        if top in ("HPF", "LPF") and index == 0:
            return "take"
        if top == "PEQ" and bank == 0:
            return "keep" if names == ("PEQ", "Bank") and field == "On" else "take"
    for number in (1, 2):
        if f"dyn{number}" in focus and top == "Dynamics" and index == number - 1:
            if bank == 0:
                return "keep" if names == ("Dynamics", "Bank") and field == "On" else "take"
            if "KeyIn" in names:
                return "unknown"
    return "keep"


def _get(data: bytes, offset: int, width: int, bit: int) -> bytes:
    return data[offset:offset + width] if width else bytes([(data[offset] >> bit) & 1])


def _put(data: bytearray, offset: int, width: int, bit: int, value: bytes) -> None:
    if width:
        data[offset:offset + width] = value
    else:
        data[offset] = data[offset] & ~(1 << bit) | value[0] << bit


def _plan_side(show: ShowFile, channel: int, inner: Container, saved: Section, focus: list[str]
               ) -> tuple[list[tuple[int, int, int, bytes]], int, dict[str, Any]]:
    """The values one stored block writes into one input, the block offset and the input's source."""
    current, mixing, (start, size), source = _channel(show, channel)
    if _layout(saved.root) != _layout(mixing.root.child("InputChannel")):
        raise ValueError("The input channel layout of the preset differs from the one of the show")
    wanted = inner.data[saved.data_start:saved.data_start + size]
    have = current.data[start:start + size]
    base = (("InputChannel", channel - 1),)
    if _read(current, mixing, base + (("ChannelLink", 0),), "GroupId"):
        raise ValueError(f"Input {channel} is in a channel link group; that is not verified")
    leaves = list(_leaves(saved.root, 0))
    for path, field, offset, width, bit in leaves:
        selects = field == "Select" and path and path[-1][0] in ("PEQ", "Dynamics")
        if selects and (_get(have, offset, width, bit) != b"\0" or _get(wanted, offset, width, bit) != b"\0"):
            raise ValueError("Bank B is selected for EQ or dynamics in the channel or the preset; that is not verified")

    # Sends into a stereo mix pair: a value of the second bus stays when the preset's two buses disagree (m465, m467).
    buses = {(path[0][1], field): _get(wanted, offset, width, bit)
             for path, field, offset, width, bit in leaves if path and path[0][0] == "ToMix"}
    paired = {bus for bus in range(1, 48, 2)
              if _read(current, mixing, (("Mix", bus), ("Signal", 0)), "Relation")}
    taken: list[tuple[int, int, int, bytes]] = []
    unknown: list[str] = []
    for path, field, offset, width, bit in leaves:
        new = _get(wanted, offset, width, bit)
        if new == _get(have, offset, width, bit):
            continue
        rule = _rule(path, field, focus)
        if path and path[0][0] == "ToMix" and field in ("Level", "Pre", "Pan") and path[0][1] in paired \
                and buses[(path[0][1], field)] != buses[(path[0][1] - 1, field)]:
            rule = "keep"
        if rule == "take":
            taken.append((offset, width, bit, new))
        elif rule == "unknown":
            unknown.append("/".join(f"{n}[{i}]" for n, i in path) + "/" + field)
    if unknown:
        raise ValueError(f"The preset differs from input {channel} in settings whose recall is not verified: "
                         + ", ".join(sorted(set(unknown))[:8]))
    return taken, start, source


def recall(show: ShowFile, number: int, channel: int, focus: list[str] | None = None) -> tuple[ShowFile, dict[str, Any]]:
    """Recall a user preset into an input channel or stereo pair the way the Editor does. `focus` defaults to the
    preset's own. A mono preset needs a mono input, a stereo preset a pair (the Editor's mixed cases are not verified)."""
    preset = _preset(show, number)
    _, _, inner, sections = _entry(show, preset["file"])
    count = _read(inner, sections["PresetInfo"], (("Info", 0),), "IncludedChNum")
    if (preset["type"], count) not in (("MONO", 1), ("STEREO", 2)):
        raise ValueError("Only mono and stereo input presets are verified")
    focus = preset["focus"] if focus is None else _focus_names(_focus_value(focus))
    channels = _sides(show, channel)
    if len(channels) != count:
        raise ValueError(f"A {preset['type'].lower()} preset needs "
                         + ("a stereo pair" if count == 2 else "a mono input") + f"; input {channel} is not one")
    blocks = _blocks(inner)
    plans = [_plan_side(show, c, inner, b["Mixing"], focus) for c, b in zip(channels, blocks, strict=True)]
    head_amps = []
    if focus == ["all"]:
        for block in blocks:
            ha_start, ha_size = block["Processing"].locate_block(())
            head_amps.append(inner.data[ha_start:ha_start + ha_size])

    replacements: dict[Record, bytes] = {}
    changed_ha = False
    for record, copy, parts in _all_copies(show, "Current"):
        data = bytearray(copy.data)
        for side, (taken, _, source) in enumerate(plans):
            offset0, _ = parts["Mixing"].locate_block((("InputChannel", channels[side] - 1),))
            for offset, width, bit, value in taken:
                _put(data, offset0 + offset, width, bit, value)
            if head_amps:
                target, length = _ha_block(parts["Processing"], source)
                if length != len(head_amps[side]):
                    raise ValueError("The head amp layout of this show differs from the verified one")
                changed_ha = changed_ha or data[target:target + length] != head_amps[side]
                data[target:target + length] = head_amps[side]
        if data != copy.data:
            replacements[record] = bytes(data)
    edited = bool(replacements)
    result = _replace(show, {**replacements, **_setup(show, edited, number)})
    status = "confirmed" if len(focus) == 1 else "experimental"
    return result, {"recalled": number, "title": preset["title"], "channels": channels, "focus": focus,
                    "changed_values": sum(len(p[0]) for p in plans), "head_amp_changed": changed_ha, "status": status}


def _writable(preset: dict[str, Any]) -> None:
    if preset["protect"]:
        raise ValueError(f"Preset {preset['number']} is protected")


def rename(show: ShowFile, number: int, title: str) -> tuple[ShowFile, dict[str, Any]]:
    _text("title", title, 1, TITLE_MAX)
    preset = _preset(show, number)
    _writable(preset)
    _, record, inner, sections = _entry(show, preset["file"])
    data = bytearray(inner.data)
    _set(data, sections["PresetInfo"], (("Info", 0),), "Title", title)
    result = _replace(show, {record: bytes(data)}) if data != inner.data else show
    return result, {"number": number, "before": preset["title"], "title": title, "status": "confirmed"}


def delete(show: ShowFile, number: int) -> tuple[ShowFile, dict[str, Any]]:
    preset = _preset(show, number)
    _writable(preset)
    updated = _replace(show, _list_edit(show, number, ""))
    result = updated._remove_entry(_entry(updated, preset["file"])[0])
    return result, {"deleted": number, "title": preset["title"], "status": "confirmed"}
