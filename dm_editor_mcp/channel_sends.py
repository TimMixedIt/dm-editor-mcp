"""Sends to matrices and mix buses: level, pre, on. Raw units read from DM Editor 2.0.0 (m32):
Level 0.01 dB, -32768 = -inf, Pre and On are bits. Advanced input sends to stereo VARI MX1/2 with Pan Link off support Pan, send points and Follow ON/Fader/DCA (m58–m60);
the other stereo VARI mix pairs and the stereo matrix pairs take the same settings (m418, m421).

Sources: channel (input channel 1-120 to MX1-48 or MT1-12), bus (mix bus 1-48 to MT1-12) and stereo
(stereo master 1=ST A, 2=ST B to MT1-12). Stereo writes always go to both L and R entries (Stereo[0]/[1] for ST A, [2]/[3] for ST B);
reads take the L entry. Level, pre and on of a send to a stereo mix or matrix pair go to both buses, as the Editor does
(m104, m422, m423). Bus and stereo sends to matrices are Editor-confirmed (m55, m56)."""

from __future__ import annotations

from typing import Any

from .fields import FieldEdit, read_fields, _copies, _primary, _single, parse_path
from .showfile import ShowFile

SECTION = "Mixing"
SOURCES = {"channel": 120, "bus": 48, "stereo": 2}  # highest source number per source
TARGETS = {"MX": ("ToMix", 48), "MT": ("ToMatrix", 12)}
LEVEL_DB = (-138.0, 10.0)  # the Editor shows and keeps finite levels down to -138 dB (m417), +10 is its maximum; -inf is "-inf"
MINUS_INF = -32768
ADVANCED = (
    ("pan", "Pan", range(-63, 64), 0),
    ("pre_point", "PrePoint", (30, 60, 100, 200, 210), 100),
    ("post_point", "PostPoint", (110, 120), 120),
    ("follow_on", "FollowOn", (False, True), 1),
    ("follow_fader", "FollowFader", (False, True), 0),
    ("follow_dca", "FollowDCA", (False, True), 0),
)


def _value(copy, path: str, field: str):
    location, _ = copy.section.locate_field(_single(parse_path(path)), field)
    return location.read(copy.container.data)


def _advanced_supported(show: ShowFile, copies, channel: int, target: str, dest: int) -> bool:
    """Mono input to a stereo pair (MX: VARI) with Pan Link off."""
    if {copy.record for copy in copies} != {snapshot.record for snapshot in show._current}:
        return False
    current = _primary(copies)  # the .old backup may be one change behind
    if _value(current, f"InputChannel[{channel - 1}]/Signal[0]", "Relation") != 0:
        return False
    collection = "Mix" if target == "MX" else "Matrix"
    for bus, relation in zip(_pair(dest), (128, 1)):
        if (_value(current, f"{collection}[{bus}]/Signal[0]", "Relation") != relation
                or (target == "MX" and _value(current, f"Mix[{bus}]", "BusType") != "VARI")
                or _value(current, f"{collection}[{bus}]/Signal[0]", "PanLink") != 0):
            return False
    return True


def _pair(dest: int) -> tuple[int, int]:
    """Zero-based indices of the odd/even bus pair that contains bus number dest."""
    left = (dest - 1) // 2 * 2
    return left, left + 1


def _level(value: Any) -> int:
    if value == "-inf":
        return MINUS_INF
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not LEVEL_DB[0] <= value <= LEVEL_DB[1]:
        raise ValueError(f"level_db must be between {LEVEL_DB[0]} and {LEVEL_DB[1]} or '-inf'")
    return round(value * 100)


def _paths(source: str, number: int, target: str, dest: int) -> list[str]:
    """Field paths of one send. number = source number (channel, bus or stereo), dest = destination number on target."""
    if source not in SOURCES:
        raise ValueError("source must be channel, bus or stereo")
    if target not in TARGETS:
        raise ValueError("target must be MX (mix bus) or MT (matrix)")
    if source != "channel" and target != "MT":
        raise ValueError(f"{source} sends go to matrices only: target must be MT")
    kind, count = TARGETS[target]
    if type(dest) is not int or not 1 <= dest <= count:
        raise ValueError(f"{target} number must be 1-{count}")
    limit = SOURCES[source]
    if type(number) is not int or not 1 <= number <= limit:
        raise ValueError(f"{source} number must be 1-{limit}")
    if source == "channel":
        return [f"InputChannel[{number - 1}]/{kind}[{dest - 1}]"]
    if source == "bus":
        return [f"Mix[{number - 1}]/ToMatrix[{dest - 1}]"]
    return [f"Stereo[{2 * (number - 1) + side}]/ToMatrix[{dest - 1}]" for side in (0, 1)]


def _stereo_partner(show: ShowFile, target: str, bus: int) -> int | None:
    """The other bus of a stereo mix bus or matrix pair (Signal Relation 128 = left, 1 = right), None for a mono one."""
    collection = "Mix" if target == "MX" else "Matrix"
    relation = read_fields(show, SECTION, f"{collection}[{bus - 1}]/Signal[0]", "Relation")[0]["value"]
    return {128: bus + 1, 1: bus - 1}.get(relation)


def edits(items: list[dict[str, Any]], source: str = "channel", show: ShowFile | None = None) -> list[FieldEdit]:
    """item = {channel (source number), target (MX/MT), number (destination), level_db?, pre?, on?}; only given fields change.
    With show, a send to a stereo mix bus or matrix pair writes both buses, as the Editor does, unless the other
    bus has its own item."""
    out: list[FieldEdit] = []
    given = {(item["channel"], item["target"], item["number"]) for item in items}
    for item in items:
        paths, changed = _paths(source, item["channel"], item["target"], item["number"]), False
        if any(item.get(key) is not None for key, _, _, _ in ADVANCED):
            if (show is None or source != "channel"
                    or not _advanced_supported(show, _copies(show, SECTION), item["channel"], item["target"], item["number"])):
                raise ValueError("Advanced send settings require a mono input and a stereo pair (MX: VARI) with Pan Link off")
            pair_paths = [f"InputChannel[{item['channel'] - 1}]/{TARGETS[item['target']][0]}[{bus}]" for bus in _pair(item["number"])]
            for key, field, choices, _ in ADVANCED:
                value = item.get(key)
                if value is not None:
                    if value not in choices or type(value) is not (bool if key.startswith("follow_") else int):
                        raise ValueError(f"Unsupported {key} value")
                    changed = True
                    out.extend(FieldEdit(SECTION, path, field, int(value)) for path in pair_paths)
        if show is not None:
            partner = _stereo_partner(show, item["target"], item["number"])
            if partner is not None and (item["channel"], item["target"], partner) not in given:
                paths = paths + _paths(source, item["channel"], item["target"], partner)
        if item.get("level_db") is not None:
            changed = True
            out += [FieldEdit(SECTION, path, "Level", _level(item["level_db"])) for path in paths]
        for key, field in (("pre", "Pre"), ("on", "On")):
            if item.get(key) is not None:
                changed = True
                out += [FieldEdit(SECTION, path, field, int(bool(item[key]))) for path in paths]
        if not changed:
            raise ValueError("Give at least one send setting")
    if not out:
        raise ValueError("No send given")
    return out


def silent(show: ShowFile, items: list[dict[str, Any]], source: str = "channel") -> list[str]:
    """Sends an item switches on without a level while they stand at -inf, e.g. to stereo VARI buses."""
    out = []
    for item in items:
        if item.get("on") is not True or item.get("level_db") is not None:
            continue
        path = _paths(source, item["channel"], item["target"], item["number"])[0]
        if read_fields(show, SECTION, path, "Level")[0]["value"] == MINUS_INF:
            out.append(f"{source} {item['channel']} -> {item['target']}{item['number']}: on, but level is -inf, "
                       "so no signal arrives. Set level_db (0 for a group bus).")
    return out


def settings(show: ShowFile, number: int, target: str | None = None, source: str = "channel") -> dict[str, Any]:
    """Sends of one source that differ from the factory state (-inf, post, on). target limits it to MX or MT;
    bus and stereo sources only have MT, so target None means MT for them."""
    targets = [target] if target else (list(TARGETS) if source == "channel" else ["MT"])
    rows = []
    _paths(source, number, targets[0], 1)
    copies = _copies(show, SECTION) if source == "channel" else []
    primary = _primary(copies) if copies else None
    for tgt in targets:
        for dest in range(1, TARGETS[tgt][1] + 1):
            path = _paths(source, number, tgt, dest)[0]
            rd = lambda field: read_fields(show, SECTION, path, field)[0]["value"]
            level, pre, on = rd("Level"), bool(rd("Pre")), bool(rd("On"))
            row = {"target": tgt, "number": dest, "level_db": "-inf" if level == MINUS_INF else level / 100, "pre": pre, "on": on}
            advanced_changed = False
            if copies and _advanced_supported(show, copies, number, tgt, dest):
                for key, field, _, default in ADVANCED:
                    value = _value(primary, path, field)
                    row[key] = bool(value) if key.startswith("follow_") else value
                    advanced_changed |= value != default
            if level != MINUS_INF or pre or not on or advanced_changed:
                rows.append(row)
    return {"source": source, "number": number, "sends": rows}
