"""Scene memory of a DM7 show: list, recall, store, update, rename, protect and delete (bank A).

File layout (p1-scene-stored, p1-recall0, p1-flag1, DM Editor 2.0.0): SceneList/Bank[2]/Info[500] lists FileName and
SceneNumber per slot. Each stored scene is its own entry `Scn/UserA/<UUID>.dm7s` with SceneInfo (title, comment,
protect, time stamp, focus) and full Mixing/Processing/FX/PremiumRack copies. Setup/Scene holds the last recalled
number per bank and Current.EditFlag (1 = edited since the last recall or store). Only bank A has been seen; that
bank index 1 is user bank B is an assumption.
"""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import re
from typing import Any
from uuid import uuid4

from . import models
from .mbdf import END_TAG, FILE_TAG, HEADER_SIZE, MMS_TAGS, Budget, Container, Record, Section
from .showfile import ShowFile

BANKS = ("A", "B")
SLOTS = 500


def _entries(show: ShowFile, group: str) -> list[tuple[Record, Container, dict[str, Section]]]:
    budget, out = Budget(), []
    for record in show._outer.records:
        if record.tag == FILE_TAG and record.group == group and not record.name.endswith(".old"):
            inner = show._outer.open_entry(record, budget)
            sections = {}
            for part in inner.records:
                if part.tag in MMS_TAGS:
                    section = Section.parse(inner, part, budget)
                    sections[section.function] = section
            out.append((record, inner, sections))
    return out


def _read(inner: Container, section: Section, path: tuple[tuple[str, int], ...], field: str) -> str | int:
    return section.locate_field(path, field)[0].read(inner.data)


def _order(number: str) -> int:
    return int(number.replace(".", "")) if re.fullmatch(r"\d+\.\d\d", number) else 0


def _slots(show: ShowFile) -> list[tuple[str, str]]:
    """(number, file) of the 500 bank A slots in file order; ("", "") when free."""
    _, inner, sections = next(iter(_entries(show, "SceneList")))
    listing = sections["SceneList"]
    return [(_read(inner, listing, (("Bank", 0), ("Info", i)), "SceneNumber"),
             _read(inner, listing, (("Bank", 0), ("Info", i)), "FileName")) for i in range(SLOTS)]


def _info(inner: Container, section: Section) -> dict[str, Any]:
    info = (("Info", 0),)
    stamp = [_read(inner, section, info + (("TimeStamp", 0),), f) for f in ("Year", "Month", "Day", "Hour", "Minute", "Second")]
    return {"title": _read(inner, section, info, "Title"), "comment": _read(inner, section, info, "Comment"),
            "protect": bool(_read(inner, section, info, "Protect")),
            "stored": "{:04d}-{:02d}-{:02d} {:02d}:{:02d}:{:02d}".format(*stamp),
            "focus_on": bool(_read(inner, section, (("Focus", 0),), "On"))}


def _patch(show: ShowFile, edit) -> dict[Record, bytes]:
    """Run `edit(group, inner, section, data)` on every MMS section of Current, Setup and SceneList; keep changed entries."""
    replacements: dict[Record, bytes] = {}
    for record in show._outer.records:
        if record.tag != FILE_TAG or record.group not in ("Current", "Setup", "SceneList") or record.name.endswith(".dm7s"):
            continue
        inner = show._outer.open_entry(record, Budget())
        data = bytearray(inner.data)
        for part in inner.records:
            if part.tag in MMS_TAGS:
                edit(record.group, inner, Section.parse(inner, part, Budget()), data)
        if data != inner.data:
            replacements[record] = bytes(data)
    return replacements


def _replace(show: ShowFile, replacements: dict[Record, bytes]) -> ShowFile:
    if not replacements:
        return show
    result = ShowFile.from_bytes(show._outer.replace_entries(replacements))
    show._verify_replacement(result, replacements)
    return result


def _scene_info(show: ShowFile, file: str) -> tuple[str, bytes]:
    """(schema, payload) of the SceneInfo of one stored scene."""
    _, inner, sections = next(e for e in _entries(show, "Scn/UserA") if e[0].name == file)
    section = sections["SceneInfo"]
    return section.schema_md5, inner.data[_payload(section)]


def _last_info(show: ShowFile, state: dict[str, Any]) -> tuple[str, bytes] | None:
    """SceneInfo of the last recalled or stored bank A scene, None when there is none (or it was deleted)."""
    number = state["last_recalled"]["A"]
    scene = next((s for s in state["scenes"] if s["number"] == number and not s.get("missing")), None)
    return _scene_info(show, scene["file"]) if scene else None


def _put_info(section: Section, data: bytearray, info: tuple[str, bytes]) -> None:
    if section.schema_md5 != info[0]:
        raise ValueError("Schema of SceneInfo differs between scene and current")
    data[_payload(section)] = info[1]


def _select(section: Section, data: bytearray, number: str) -> None:
    """The scene the Editor's list cursor is on."""
    _set(data, section, (("Scene", 0), ("Bank", 0)), "SelectedScene", number)


def _write_list(section: Section, inner: Container, data: bytearray, entries: list[tuple[str, str]]) -> None:
    """Write (number, file) pairs into the first slots of bank A and clear the rest."""
    for slot in range(SLOTS):
        path = (("Bank", 0), ("Info", slot))
        number, file = entries[slot] if slot < len(entries) else ("", "")
        if (_read(inner, section, path, "FileName"), _read(inner, section, path, "SceneNumber")) != (file, number):
            _set(data, section, path, "FileName", file)
            _set(data, section, path, "SceneNumber", number)


def settings(show: ShowFile) -> dict[str, Any]:
    """Stored scenes (bank, number, title, comment, protect, time stamp, focus on) and the recall state."""
    files = {}
    for group in ("Scn/UserA", "Scn/UserB"):
        for record, inner, sections in _entries(show, group):
            files[record.name] = _info(inner, sections["SceneInfo"])
    scenes = []
    for _, inner, sections in _entries(show, "SceneList"):
        listing = sections["SceneList"]
        for bank, label in enumerate(BANKS):
            for slot in range(SLOTS):
                path = (("Bank", bank), ("Info", slot))
                name = _read(inner, listing, path, "FileName")
                if name:
                    scenes.append({"bank": label, "number": _read(inner, listing, path, "SceneNumber"), "file": name,
                                   **files.get(name, {"missing": True})})
    scenes.sort(key=lambda s: (s["bank"], _order(s["number"])))  # the list is shown by number, slots need not be
    _, inner, sections = next(e for e in _entries(show, "Setup"))
    setup = sections["Setup"]
    last = {label: _read(inner, setup, (("Scene", 0), ("Bank", bank), ("Last", 0)), "SceneNumber") or None
            for bank, label in enumerate(BANKS)}
    edited = bool(_read(inner, setup, (("Scene", 0), ("Current", 0)), "EditFlag"))
    return {"scenes": scenes, "last_recalled": last, "edited_since_recall": edited,
            "note": "Bank A only. recall_scene follows Focus and Recall Safe of channels and DCAs. store_scene adds a scene; update_scene, "
                    "rename_scene, renumber_scene, delete_scene, protect_scene and set_fade change stored ones; duplicate_scene copies one."}


# Recall in DM Editor 2.0.0 (m67 -> m68, p1-scene-stored -> p1-recall0): the scene's Mixing, Processing, FX,
# PremiumRack and SceneInfo payloads replace those of both Current backups byte for byte; Setup/Scene/Bank/Last and
# ConsoleSetup/Scene/Bank/SelectedScene take the number; EditFlag goes to 0. Focus Recall and Recall Safe narrow what
# is taken over, see scene_recall.
FACTORY_SAFE = ("rack_allocation",)


def _payload(section: Section) -> slice:
    return slice(section.data_start, section.data_start + section.root.size * section.root.count)


def _set(data: bytearray, section: Section, path: tuple[tuple[str, int], ...], field: str, value: str | int) -> None:
    section.locate_field(path, field, writing=True)[0].write(data, value)


def recall(show: ShowFile, number: str, bank: str = "A") -> tuple[ShowFile, dict[str, Any]]:
    """Recall a stored scene the way the Editor does, with its Focus and the show's Recall Safe."""
    from . import scene_recall  # builds on recall_filter, which builds on this module

    if bank != "A":
        raise ValueError("Only bank A is verified")
    state = settings(show)
    found = [s for s in state["scenes"] if s["bank"] == bank and s["number"] == number]
    if len(found) != 1 or found[0].get("missing"):
        raise ValueError(f"No stored scene {number} in bank {bank}")
    scene = found[0]
    _, source, sections = next(e for e in _entries(show, "Scn/UserA") if e[0].name == scene["file"])

    _, setup_inner, setup_sections = next(e for e in _entries(show, "Setup"))
    setup = setup_sections["Setup"]
    bad = scene_recall.unsupported(setup_inner.data, setup, "RecallSafe", FACTORY_SAFE)
    allocation_safe = "rack_allocation" not in bad
    bad = [name for name in bad if name != "rack_allocation"]
    if bad:
        raise ValueError(f"Recall Safe of {', '.join(bad)} differs from the factory; that is not verified")
    safe = scene_recall.selection(setup_inner.data, setup, "RecallSafe")
    safe_objects = scene_recall.switched(setup_inner.data, setup, "RecallSafe")
    focus, focus_objects = None, set()
    if scene["focus_on"]:
        info = sections["SceneInfo"]
        bad = scene_recall.unsupported(source.data, info, "Focus", ())
        if bad:
            raise ValueError(f"The scene focuses {', '.join(bad)}; that is not verified")
        focus = scene_recall.selection(source.data, info, "Focus")
        focus_objects = scene_recall.switched(source.data, info, "Focus")

    _, now_inner, now_sections = next(e for e in _entries(show, "Current"))
    now = {name: (now_inner.data, now_sections[name]) for name in scene_recall.COPIED}
    then = {name: (source.data, sections[name]) for name in scene_recall.COPIED}
    payloads = scene_recall.Recall(now, then).merge(focus, safe, focus_objects, safe_objects,
                                                       allocation_safe)
    if sections["SceneInfo"].schema_md5 != now_sections["SceneInfo"].schema_md5:
        raise ValueError("Schema of SceneInfo differs between scene and current")
    payloads["SceneInfo"] = source.data[_payload(sections["SceneInfo"])]

    def edit(group: str, inner: Container, section: Section, data: bytearray) -> None:
        if group == "Current" and section.function in payloads:
            data[_payload(section)] = payloads[section.function]
        elif section.function == "Setup":
            _set(data, section, (("Scene", 0), ("Bank", 0), ("Last", 0)), "SceneNumber", number)
            _set(data, section, (("Scene", 0), ("Current", 0)), "EditFlag", 0)
        elif section.function == "ConsoleSetup":
            _select(section, data, number)

    changed = _patch(show, edit)
    summary = {"recalled": number, "bank": bank, "title": scene["title"], "focus": focus is not None,
               "recall_safe": len(safe) + len(safe_objects), "changed_entries": len(changed), "status": "confirmed"}
    return _replace(show, changed), summary


# Store in DM Editor 2.0.0 (01-base -> m67, p1-scene-stored, editor-work-20261224): the new Scn/UserA entry holds the MMS
# records of Current byte for byte. Only SceneInfo differs: product names, title, comment, UTC time stamp and a copy of
# the DCA labels and members from Mixing. SceneList gets file name and number, Last and SelectedScene the number,
# EditFlag 0. A second store also left the SceneInfo of the previously selected scene in Current (m67).
RECORDS = ("SceneInfo", "Mixing", "Processing", "FX", "PremiumRack")  # order inside the scene entry
FACTORY_INFO = "49b8080ceb34e4f713e4581a68f10710cafcc044ec08ebcd0727cc7a98f5cee5"  # sha256 of SceneInfo in 01-base with the fields store writes set to zero (Focus, Fade ... untouched)
FACTORY_INFO_NO_RECALL = "07ce5bd1663d94fbde4b10e497f9be2e37ace610a3df730f86f889f07cfe0ee3"  # same, Focus blocks zeroed too
TITLE_MAX, COMMENT_MAX = 16, 32  # the Editor cuts typed text there (m72)
BITMAPS = {"InputChannel": 120, "Mix": 48, "Matrix": 12, "Stereo": 4}
STAMP = ("Year", "Month", "Day", "Hour", "Minute", "Second")


def _focus_blocks(section: Section) -> list[tuple[tuple[str, int], ...]]:
    paths = [(("Focus", 0),)]
    for child in section.root.children:
        if any(c.name == "Focus" for c in child.children):
            paths += [((child.name, i), ("Focus", 0)) for i in range(child.count)]
        for sub in child.children:
            if any(c.name == "Focus" for c in sub.children):
                paths += [((child.name, i), (sub.name, j), ("Focus", 0))
                          for i in range(child.count) for j in range(sub.count)]
    return paths


def _factory_info(inner: Container, section: Section, keep_recall: bool = False) -> bool:
    """True when only fields that store writes itself differ from the factory SceneInfo (with `keep_recall`: or Focus,
    Fade and Individual Fade, which Store and Update carry over)."""
    data = bytearray(inner.data)
    info = (("Info", 0),)
    for field in ("ProductName", "ProductSubName", "Protect", "Title", "Comment"):
        region = section.locate_field(info, field)[0].region
        data[region] = bytes(region.stop - region.start)
    blocks = [info + (("TimeStamp", 0),)]
    for dca in range(24):
        blocks += [(("DCA", dca), ("Label", 0)), (("DCA", dca), ("AssignedBitmap", 0))]
    for path in blocks:
        start, size = section.locate_block(path)
        data[start:start + size] = bytes(size)
    if keep_recall:
        for path in _focus_blocks(section) + [(("Fading", 0),), (("IndividualFading", 0),)]:
            start, size = section.locate_block(path)
            data[start:start + size] = bytes(size)
    return hashlib.sha256(data[_payload(section)]).hexdigest() == (FACTORY_INFO_NO_RECALL if keep_recall else FACTORY_INFO)


def _fill_info(data: bytearray, source: Container, sections: dict[str, Section], title: str, comment: str,
               now: datetime, model: str) -> None:
    """Write the SceneInfo of a new scene into `data`, a copy of the Current entry `source`."""
    section, mixing = sections["SceneInfo"], sections["Mixing"]
    info = (("Info", 0),)
    for field, value in (("ProductName", models.LIMITS[model].family), ("ProductSubName", model), ("Protect", 0), ("Title", title), ("Comment", comment)):
        _set(data, section, info, field, value)
    for field, value in zip(STAMP, now.astimezone(timezone.utc).timetuple()):
        _set(data, section, info + (("TimeStamp", 0),), field, value)
    for dca in range(24):
        label = (("DCA", dca), ("Label", 0))
        for field in ("Name", "Color", "Icon"):
            _set(data, section, label, field, _read(source, mixing, label, field))
        for collection, count in BITMAPS.items():
            words = [0] * ((count + 31) // 32)
            for index in range(count):
                member = mixing.locate_field(((collection, index), ("DCA", 0)), "Assign", dca)[0].read(source.data)
                words[index // 32] |= member << (index % 32)
            for element, word in enumerate(words):
                path = (("DCA", dca), ("AssignedBitmap", 0))
                section.locate_field(path, collection, element, writing=True)[0].write(data, word)


def _text(label: str, value: str, low: int, high: int) -> None:
    if not isinstance(value, str) or not low <= len(value) <= high or not value.isascii() or (value and not value.isprintable()):
        raise ValueError(f"{label} must contain {low}-{high} printable ASCII characters (the Editor's limit)")


def store(show: ShowFile, title: str, number: str | None = None, comment: str = "",
          now: datetime | None = None) -> tuple[ShowFile, dict[str, Any]]:
    """Store the current state as a new bank A scene the way the Editor does. `number` defaults to the next whole one
    after the highest; another free number equals storing and then editing the number."""
    _text("title", title, 1, TITLE_MAX)
    _text("comment", comment, 0, COMMENT_MAX)
    before = settings(show)
    if any(scene["bank"] != "A" for scene in before["scenes"]):
        raise ValueError("The show has bank B scenes; only bank A is verified")
    used = [scene["number"] for scene in before["scenes"]]
    if any(not re.fullmatch(r"\d+\.\d\d", n) for n in used):
        raise ValueError("The scene list has a number in an unknown format")
    number = f"{max(map(_order, used), default=0) // 100 + 1}.00" if number is None else number
    number = _number(number)
    if number in used:
        raise ValueError(f"Scene {number} exists; use update_scene to overwrite it")
    if len(used) >= SLOTS:
        raise ValueError("Bank A is full")

    file, scene = _build_scene(show, title, comment, now)
    info = _last_info(show, before)
    listed = [entry for entry in _slots(show) if entry[1]] + [(number, file)]  # m313: slot order stays, no sorting

    def edit(group: str, inner: Container, section: Section, data: bytearray) -> None:
        if section.function == "SceneInfo" and info is not None:
            _put_info(section, data, info)
        elif section.function == "Setup":
            _set(data, section, (("Scene", 0), ("Bank", 0), ("Last", 0)), "SceneNumber", number)
            _set(data, section, (("Scene", 0), ("Current", 0)), "EditFlag", 0)
        elif section.function == "ConsoleSetup":
            _select(section, data, number)
        elif section.function == "SceneList":
            _write_list(section, inner, data, listed)  # a store also closes the gaps left by deleted scenes

    replacements = _patch(show, edit)
    updated = _replace(show, replacements)
    position = max(i for i, r in enumerate(updated._outer.records) if r.group == "SceneList") + 1  # newest scene first, as in m67
    result = updated._insert_entry(position, "Scn/UserA", file, scene)
    return result, {"stored": number, "bank": "A", "title": title, "comment": comment, "file": file,
                    "changed_entries": len(replacements) + 1, "status": "confirmed"}


def _build_scene(show: ShowFile, title: str, comment: str, now: datetime | None,
                 info: tuple[str, bytes] | None = None) -> tuple[str, bytes]:
    """File name and content of a scene entry holding the current state. `info`: SceneInfo of the scene it replaces."""
    _, source, sections = next(e for e in _entries(show, "Current"))
    filled = bytearray(source.data)
    if info is not None:
        _put_info(sections["SceneInfo"], filled, info)
    elif not _factory_info(source, sections["SceneInfo"], keep_recall=True):
        raise ValueError("The current scene info has non-factory settings besides Focus and Fade; storing them is not verified")
    _fill_info(filled, source, sections, title, comment, now or datetime.now(timezone.utc), show.model)
    records = {}
    for part in source.records:
        if part.tag in MMS_TAGS:
            records[Section.parse(source, part, Budget()).function] = bytes(filled[part.start:part.end])
    identity = uuid4()
    end = next(r for r in source.records if r.tag == END_TAG)
    header = bytearray(source.data[:HEADER_SIZE])
    header[12:24] = b"Scene".ljust(12, b"\0")
    header[0x38:0x48] = uuid4().bytes
    scene = bytes(header) + b"".join(records[name] for name in RECORDS) + source.raw(end)
    return identity.hex.upper() + ".dm7s", scene


# Changing stored scenes in DM Editor 2.0.0 (m72 -> m191 ... m200):
# - Update (m191) writes the current state into a new entry and file name, keeps title and comment, takes a new time
#   stamp; Current gets the SceneInfo of the previously last scene, as with Store. The Editor offers it for the last
#   recalled scene only; writing into another one equals recalling it, rebuilding the current state and updating.
# - Title, comment (m192, m200) and protect (m193, m196, m199) change only the SceneInfo of the scene, plus Current
#   when it is the last recalled one. The time stamp stays. The list cursor moves to the scene.
# - Delete (m194, m195, m197) removes the entry and empties its list slot without closing the gap; Last keeps the
#   number, Current stays. The cursor moves to the next scene, else the previous one. A later Store closes the gap (m199).
# - A protected scene cannot be updated, renamed or deleted.


def _stored(show: ShowFile, number: str) -> tuple[dict[str, Any], dict[str, Any]]:
    """(state, scene) for one existing bank A scene."""
    state = settings(show)
    if any(scene["bank"] != "A" for scene in state["scenes"]):
        raise ValueError("The show has bank B scenes; only bank A is verified")
    found = [s for s in state["scenes"] if s["number"] == number]
    if len(found) != 1 or found[0].get("missing"):
        raise ValueError(f"No stored scene {number} in bank A")
    return state, found[0]


def _writable(number: str, scene: dict[str, Any]) -> None:
    if scene["protect"]:
        raise ValueError(f"Scene {number} is protected; remove the protection first (protect_scene)")


def _entry_index(show: ShowFile, file: str) -> int:
    return next(i for i, r in enumerate(show._outer.records)
                if r.tag == FILE_TAG and (r.group, r.name) == ("Scn/UserA", file))


def update(show: ShowFile, number: str, now: datetime | None = None) -> tuple[ShowFile, dict[str, Any]]:
    """Overwrite a stored scene with the current state; title and comment stay."""
    state, scene = _stored(show, number)
    _writable(number, scene)
    old = next(e for e in _entries(show, "Scn/UserA") if e[0].name == scene["file"])
    if not _factory_info(old[1], old[2]["SceneInfo"], keep_recall=True):
        raise ValueError(f"Scene {number} has non-factory settings besides Focus and Fade; updating it is not verified")
    file, content = _build_scene(show, scene["title"], scene["comment"], now, _scene_info(show, scene["file"]))
    info = _last_info(show, state)

    def edit(group: str, inner: Container, section: Section, data: bytearray) -> None:
        if section.function == "SceneInfo" and info is not None:
            _put_info(section, data, info)
        elif section.function == "Setup":
            _set(data, section, (("Scene", 0), ("Bank", 0), ("Last", 0)), "SceneNumber", number)
            _set(data, section, (("Scene", 0), ("Current", 0)), "EditFlag", 0)
        elif section.function == "ConsoleSetup":
            _select(section, data, number)
        elif section.function == "SceneList":
            for slot in range(SLOTS):
                path = (("Bank", 0), ("Info", slot))
                if _read(inner, section, path, "FileName") == scene["file"]:
                    _set(data, section, path, "FileName", file)

    replacements = _patch(show, edit)
    updated = _replace(show, replacements)
    index = _entry_index(updated, scene["file"])
    result = updated._remove_entry(index)._insert_entry(index, "Scn/UserA", file, content)
    return result, {"updated": number, "bank": "A", "title": scene["title"], "file": file,
                    "changed_entries": len(replacements) + 1, "status": "confirmed"}


def _change_info(show: ShowFile, state: dict[str, Any], scene: dict[str, Any],
                 values: list[tuple[tuple[tuple[str, int], ...], str, str | int]]) -> tuple[ShowFile, int]:
    """Write fields of a stored SceneInfo, mirror it into Current for the last scene and move the cursor there."""
    index = _entry_index(show, scene["file"])
    record = show._outer.records[index]
    inner = show._outer.open_entry(record, Budget())
    data = bytearray(inner.data)
    section = next(x for x in (Section.parse(inner, p, Budget()) for p in inner.records if p.tag in MMS_TAGS)
                   if x.function == "SceneInfo")
    for path, field, value in values:
        _set(data, section, path, field, value)
    info = section.schema_md5, bytes(data[_payload(section)])
    number = scene["number"]

    def edit(group: str, inner: Container, target: Section, buffer: bytearray) -> None:
        if target.function == "SceneInfo" and state["last_recalled"]["A"] == number:
            _put_info(target, buffer, info)
        elif target.function == "ConsoleSetup":
            _select(target, buffer, number)

    replacements = _patch(show, edit)
    if data != inner.data:
        replacements[record] = bytes(data)
    return _replace(show, replacements), len(replacements)


def rename(show: ShowFile, number: str, title: str | None = None, comment: str | None = None) -> tuple[ShowFile, dict[str, Any]]:
    """Change title and/or comment of a stored scene."""
    if title is None and comment is None:
        raise ValueError("Give a title, a comment or both")
    if title is not None:
        _text("title", title, 1, TITLE_MAX)
    if comment is not None:
        _text("comment", comment, 0, COMMENT_MAX)
    state, scene = _stored(show, number)
    _writable(number, scene)
    values = {"Title": scene["title"] if title is None else title, "Comment": scene["comment"] if comment is None else comment}
    result, changed = _change_info(show, state, scene, [((("Info", 0),), field, value) for field, value in values.items()])
    return result, {"renamed": number, "bank": "A", "title": values["Title"], "comment": values["Comment"],
                    "changed_entries": changed, "status": "confirmed"}


def protect(show: ShowFile, number: str, on: bool = True) -> tuple[ShowFile, dict[str, Any]]:
    """Protect a stored scene or remove the protection."""
    state, scene = _stored(show, number)
    result, changed = _change_info(show, state, scene, [((("Info", 0),), "Protect", int(bool(on)))])
    return result, {"scene": number, "bank": "A", "title": scene["title"], "protect": bool(on),
                    "changed_entries": changed, "status": "confirmed"}


def delete(show: ShowFile, number: str) -> tuple[ShowFile, dict[str, Any]]:
    """Delete a stored scene."""
    state, scene = _stored(show, number)
    _writable(number, scene)
    others = sorted((s["number"] for s in state["scenes"] if s["number"] != number), key=lambda n: int(n.replace(".", "")))
    later = [n for n in others if int(n.replace(".", "")) > int(number.replace(".", ""))]
    cursor = later[0] if later else others[-1] if others else ""

    def edit(group: str, inner: Container, section: Section, data: bytearray) -> None:
        if section.function == "ConsoleSetup":
            _select(section, data, cursor)
        elif section.function == "SceneList":
            for slot in range(SLOTS):
                path = (("Bank", 0), ("Info", slot))
                if _read(inner, section, path, "FileName") == scene["file"]:
                    _set(data, section, path, "FileName", "")
                    _set(data, section, path, "SceneNumber", "")

    replacements = _patch(show, edit)
    updated = _replace(show, replacements)
    result = updated._remove_entry(_entry_index(updated, scene["file"]))
    return result, {"deleted": number, "bank": "A", "title": scene["title"],
                    "changed_entries": len(replacements) + 1, "status": "confirmed"}


# Number and copy in DM Editor 2.0.0 (m190 -> m301 ... m304):
# - Duplicate (m301) adds an entry equal to the source scene (new file name), numbered with the next whole number after
#   the highest one, in the first free slot behind the list. Current stays.
# - Editing the number (m302 ... m304) changes only SceneNumber of the list slot, which keeps its place, moves the list
#   cursor, and Last when it is the last recalled scene. The keypad takes 1.00 to 499.99 and refuses a taken number.
NUMBER_MAX = 49999  # hundredths


def _number(value: Any) -> str:
    """A scene number as the list stores it ("8.50"), from "8", "8.5" or "8.50"."""
    match = re.fullmatch(r"([1-9]\d{0,2})(?:\.(\d{1,2}))?", value) if isinstance(value, str) else None
    hundredths = int(match[1]) * 100 + int((match[2] or "").ljust(2, "0")) if match else 0
    if not 100 <= hundredths <= NUMBER_MAX:
        raise ValueError('A scene number must be from "1.00" to "499.99"')
    return f"{hundredths // 100}.{hundredths % 100:02d}"


def renumber(show: ShowFile, number: str, new_number: str) -> tuple[ShowFile, dict[str, Any]]:
    """Give a stored scene another number."""
    state, scene = _stored(show, number)
    _writable(number, scene)
    new = _number(new_number)
    if any(s["number"] == new for s in state["scenes"]):
        raise ValueError(f"Scene {new} exists")

    def edit(group: str, inner: Container, section: Section, data: bytearray) -> None:
        if section.function == "ConsoleSetup":
            _select(section, data, new)
        elif section.function == "Setup" and state["last_recalled"]["A"] == number:
            _set(data, section, (("Scene", 0), ("Bank", 0), ("Last", 0)), "SceneNumber", new)
        elif section.function == "SceneList":
            for slot in range(SLOTS):
                path = (("Bank", 0), ("Info", slot))
                if _read(inner, section, path, "FileName") == scene["file"]:
                    _set(data, section, path, "SceneNumber", new)

    replacements = _patch(show, edit)
    return _replace(show, replacements), {"renumbered": number, "number": new, "bank": "A", "title": scene["title"],
                                          "changed_entries": len(replacements), "status": "confirmed"}


def duplicate(show: ShowFile, number: str, new_number: str | None = None) -> tuple[ShowFile, dict[str, Any]]:
    """Copy a stored scene. `new_number` defaults to the first free whole number after the source."""
    state, scene = _stored(show, number)
    used = {s["number"] for s in state["scenes"]}
    if new_number is None:
        new = next((f"{n}.00" for n in range(_order(number) // 100 + 1, NUMBER_MAX // 100 + 1) if f"{n}.00" not in used), None)
        if new is None:
            raise ValueError("No free whole number after the source; give new_number")
    else:
        new = _number(new_number)
    if new in used:
        raise ValueError(f"Scene {new} exists")
    slots = _slots(show)
    free = next((i for i, (_, file) in enumerate(slots) if not file), None)
    if free is None:
        raise ValueError("Bank A is full")
    index = _entry_index(show, scene["file"])
    content = bytearray(show._outer.open_entry(show._outer.records[index], Budget()).data)
    content[0x38:0x48] = uuid4().bytes
    file = uuid4().hex.upper() + ".dm7s"
    cursor = number if new_number is None else new  # an own number equals Duplicate followed by editing the number

    def edit(group: str, inner: Container, section: Section, data: bytearray) -> None:
        if section.function == "ConsoleSetup":
            _select(section, data, cursor)
        elif section.function == "SceneList":
            path = (("Bank", 0), ("Info", free))
            _set(data, section, path, "FileName", file)
            _set(data, section, path, "SceneNumber", new)

    replacements = _patch(show, edit)
    updated = _replace(show, replacements)
    position = max(i for i, r in enumerate(updated._outer.records) if r.group == "Scn/UserA") + 1
    result = updated._insert_entry(position, "Scn/UserA", file, bytes(content))
    return result, {"duplicated": number, "number": new, "bank": "A", "title": scene["title"],
                    "protect": scene["protect"], "file": file, "changed_entries": len(replacements) + 1,
                    "status": "confirmed"}


# Fade Time of a scene (m305, m313 ... m315): SceneInfo/Fading holds FadeTime in 0.1 s, On (the Fade button of the
# list) and one switch per channel; a stereo master is an L and an R entry. A recall ends on the same values with or
# without fade. Individual Fade (the Individual button) is IndividualFading: On, and per channel FadeTime and
# StartOffset in 0.1 s plus the Fader switch; input channels have a Pan switch too.
FADE_TARGETS = {"input": ("InputChannel", 120, 1), "mix": ("Mix", 48, 1), "matrix": ("Matrix", 12, 1),
                "stereo": ("Stereo", 2, 2), "dca": ("DCA", 24, 1)}
FADE_MAX = 600  # tenths of a second; 0.0 to 60.0 s as in the Yamaha reference manual


def _scene_info_section(show: ShowFile, file: str) -> tuple[Container, Section]:
    _, inner, sections = next(e for e in _entries(show, "Scn/UserA") if e[0].name == file)
    return inner, sections["SceneInfo"]


INDIVIDUAL_KEYS = {"seconds": "FadeTime", "offset": "StartOffset"}


def _switches(target: str) -> dict[str, str]:
    return {"fader": "Fader", "pan": "Pan"} if target == "input" else {"fader": "Fader"}


def _tenths(value: Any, label: str) -> int:
    if type(value) not in (int, float) or not 0 <= round(value * 10) <= FADE_MAX or abs(value * 10 - round(value * 10)) > 1e-6:
        raise ValueError(f"{label} must be 0.0 to 60.0 in steps of 0.1")
    return round(value * 10)


def _individual(show: ShowFile, inner: Container, section: Section) -> list[dict[str, Any]]:
    """Channels with any individual fade setting; a stereo master is reported from its L entry."""
    found = []
    for target, (collection, count, stride) in FADE_TARGETS.items():
        for n in range(models.cap(show.model, target, count)):
            path = (("IndividualFading", 0), (collection, n * stride))
            values = {key: _read(inner, section, path, field) / 10 for key, field in INDIVIDUAL_KEYS.items()}
            values |= {key: bool(_read(inner, section, path + ((child, 0),), "On"))
                       for key, child in _switches(target).items()}
            if any(values.values()):
                found.append({"target": target, "number": n + 1, **values})
    return found


def _individual_values(show: ShowFile, items: list[dict[str, Any]]) -> list[tuple[tuple[tuple[str, int], ...], str, int]]:
    values, seen = [], set()
    for item in items:
        target, number = item.get("target"), item.get("number")
        if target not in FADE_TARGETS:
            raise ValueError(f"individual takes the targets {', '.join(FADE_TARGETS)}")
        collection, count, stride = FADE_TARGETS[target]
        if type(number) is not int or not 1 <= number <= count:
            raise ValueError(f"{target} needs a number from 1 to {count}")
        models.check_number(show.model, target, number)
        if (target, number) in seen:
            raise ValueError(f"{target} {number} is given twice")
        seen.add((target, number))
        switches = _switches(target)
        unknown = set(item) - {"target", "number", *INDIVIDUAL_KEYS, *switches}
        if unknown:
            raise ValueError(f"{target} has no {', '.join(sorted(unknown))}")
        if len(item) == 2:
            raise ValueError(f"{target} {number}: give fader, pan, seconds or offset")
        for i in range(stride):
            path = (("IndividualFading", 0), (collection, (number - 1) * stride + i))
            values += [(path, field, _tenths(item[key], key)) for key, field in INDIVIDUAL_KEYS.items() if key in item]
            values += [(path + ((child, 0),), "On", int(bool(item[key]))) for key, child in switches.items() if key in item]
    return values


def fade_settings(show: ShowFile, number: str) -> dict[str, Any]:
    """Fade and Individual Fade of one stored bank A scene. Read only."""
    _, scene = _stored(show, number)
    inner, section = _scene_info_section(show, scene["file"])
    base = (("Fading", 0),)
    channels = {}
    for target, (collection, count, stride) in FADE_TARGETS.items():
        count = models.cap(show.model, target, count)
        channels[target] = [n + 1 for n in range(count)
                            if any(_read(inner, section, base + ((collection, n * stride + i),), "On") for i in range(stride))]
    return {"scene": number, "title": scene["title"], "fade_on": bool(_read(inner, section, base, "On")),
            "seconds": _read(inner, section, base, "FadeTime") / 10, "channels": channels,
            "individual_on": bool(_read(inner, section, (("IndividualFading", 0),), "On")),
            "individual": _individual(show, inner, section)}


def set_fade(show: ShowFile, number: str, fade_on: bool | None = None, seconds: float | None = None,
             channels: dict[str, list[int]] | None = None, individual_on: bool | None = None,
             individual: list[dict[str, Any]] | None = None) -> tuple[ShowFile, dict[str, Any]]:
    """Set Fade and Individual Fade of a stored scene. A target in `channels` replaces its whole list; `individual`
    changes only the keys given for the channels named."""
    state, scene = _stored(show, number)
    _writable(number, scene)
    if fade_on is None and seconds is None and not channels and individual_on is None and not individual:
        raise ValueError("Give fade_on, seconds, channels, individual_on, individual or several")
    values: list[tuple[tuple[tuple[str, int], ...], str, int]] = []
    base = (("Fading", 0),)
    if fade_on is not None:
        values.append((base, "On", int(bool(fade_on))))
    if seconds is not None:
        values.append((base, "FadeTime", _tenths(seconds, "seconds")))
    if individual_on is not None:
        values.append(((("IndividualFading", 0),), "On", int(bool(individual_on))))
    values += _individual_values(show, individual or [])
    for target, numbers in (channels or {}).items():
        if target not in FADE_TARGETS:
            raise ValueError(f"channels takes {', '.join(FADE_TARGETS)}")
        collection, count, stride = FADE_TARGETS[target]
        if any(type(n) is not int or not 1 <= n <= count for n in numbers):
            raise ValueError(f"{target} needs numbers from 1 to {count}")
        for n in numbers:
            models.check_number(show.model, target, n)
        count = models.cap(show.model, target, count)
        for n in range(count):
            values += [(base + ((collection, n * stride + i),), "On", int(n + 1 in numbers)) for i in range(stride)]
    result, changed = _change_info(show, state, scene, values)
    after = fade_settings(result, number)
    return result, {**after, "changed_entries": changed, "status": "confirmed"}
