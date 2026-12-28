"""DCA groups (DCA1-24) and mute groups (Mute1-12): names, DCA fader and mute target, and which channels, buses, matrices and stereo masters belong to them.
Read from DM Editor 2.0.0 (m41, m42). Bit n of Assign on a channel is group n+1. DCAMuteTarget 0 = "Post Only", 1 = "Pre & Post".
A stereo master is stored as an L and an R entry; both are written. Not in the Mixing section: mute group state and dimmer."""

from __future__ import annotations

from typing import Any

from .bus import COLORS, ICONS
from .fields import FieldEdit, read_fields
from .showfile import ShowFile

SECTION = "Mixing"
GROUPS = {"dca": ("DCA", 24), "mute": ("MuteGroup", 12)}
MEMBERS = {"CH": ("InputChannel", 120, 1), "MX": ("Mix", 48, 1), "MT": ("Matrix", 12, 1), "ST": ("Stereo", 2, 2)}  # prefix -> (collection, count, entries per number)
MUTE_TARGETS = {"POST": 0, "PRE_POST": 1}
FADER_DB = (-70.0, 10.0)
MINUS_INF = -32768


def _number(kind: str, number: Any) -> int:
    count = {"dca": 24, "mute": 12}[kind]
    if type(number) is not int or not 1 <= number <= count:
        raise ValueError(f"{kind} must be 1-{count}")
    return number - 1


def _name(name: Any) -> str:
    if not isinstance(name, str) or not 1 <= len(name) <= 8 or not name.isascii() or not name.isprintable():
        raise ValueError("name must contain 1-8 printable ASCII characters")
    return name


def edits(items: list[dict[str, Any]]) -> list[FieldEdit]:
    """item = {kind: dca, number, name?, color?, icon?, fader_db?, mute_target?} | {kind: mute, number, name?} | {kind: assign, group: dca|mute, number, member: CH|MX|MT|ST, index, assigned}."""
    out: list[FieldEdit] = []
    for item in items:
        kind = item["kind"]
        if kind in ("dca", "mute"):
            i, before = _number(kind, item["number"]), len(out)
            path = f"{'DCA' if kind == 'dca' else 'Mute'}[{i}]"
            if item.get("name") is not None:
                out.append(FieldEdit(SECTION, f"{path}/Label", "Name", _name(item["name"])))
            for key, field, choices in (("color", "Color", COLORS), ("icon", "Icon", ICONS)):
                if kind == "dca" and item.get(key) is not None:
                    if item[key] not in choices:
                        raise ValueError(f"{key} must be one of {', '.join(choices)}")
                    out.append(FieldEdit(SECTION, f"{path}/Label", field, item[key]))
            if kind == "dca" and item.get("fader_db") is not None:
                level = item["fader_db"]
                if level == "-inf":
                    raw = MINUS_INF
                elif isinstance(level, bool) or not isinstance(level, (int, float)) or not FADER_DB[0] <= level <= FADER_DB[1]:
                    raise ValueError(f"fader_db must be between {FADER_DB[0]} and {FADER_DB[1]} or '-inf'")
                else:
                    raw = round(level * 100)
                out.append(FieldEdit(SECTION, f"{path}/Fader", "Level", raw))
            if kind == "dca" and item.get("mute_target") is not None:
                if item["mute_target"] not in MUTE_TARGETS:
                    raise ValueError("mute_target must be POST or PRE_POST")
                out.append(FieldEdit(SECTION, path, "DCAMuteTarget", MUTE_TARGETS[item["mute_target"]]))
            if len(out) == before:
                raise ValueError("Give at least one setting for each group")
        elif kind == "assign":
            group, member = item["group"], item["member"]
            if group not in GROUPS or member not in MEMBERS:
                raise ValueError("group must be dca or mute, member CH, MX, MT or ST")
            g = _number(group, item["number"])
            collection, count, stride = MEMBERS[member]
            index = item["index"]
            if type(index) is not int or not 1 <= index <= count:
                raise ValueError(f"{member} index must be 1-{count}")
            for k in range(stride):
                out.append(FieldEdit(SECTION, f"{collection}[{(index - 1) * stride + k}]/{GROUPS[group][0]}", "Assign", int(bool(item["assigned"])), g))
        else:
            raise ValueError(f"Unknown group setting {kind!r}")
    if not out:
        raise ValueError("No group setting given")
    return out


def settings(show: ShowFile, kind: str = "dca") -> list[dict[str, Any]]:
    """All 24 DCAs or 12 mute groups with name and members (CH1.., MX1.., MT1.., ST A/ST B); a stereo master counts when its L entry is a member."""
    count = GROUPS[kind][1]
    rd = lambda path, field, e=0: [r["value"] for r in read_fields(show, SECTION, path, field, e)]
    names = rd(f"{'DCA' if kind == 'dca' else 'Mute'}[0:{count}]/Label", "Name")
    members: list[list[str]] = [[] for _ in range(count)]
    for prefix, (collection, n, stride) in MEMBERS.items():
        for g in range(count):
            bits = rd(f"{collection}[0:{n * stride}]/{GROUPS[kind][0]}", "Assign", g)[::stride]
            members[g] += [f"{prefix}{i + 1}" if prefix != "ST" else ("ST A", "ST B")[i] for i, b in enumerate(bits) if b]
    rows = [{"number": g + 1, "name": names[g], "members": members[g]} for g in range(count)]
    if kind == "dca":
        fader, colors, icons = rd("DCA[0:24]/Fader", "Level"), rd("DCA[0:24]/Label", "Color"), rd("DCA[0:24]/Label", "Icon")
        target = rd("DCA[0:24]", "DCAMuteTarget")
        for g, row in enumerate(rows):
            row |= {"color": colors[g], "icon": icons[g], "fader_db": "-inf" if fader[g] == MINUS_INF else fader[g] / 100, "mute_target": next(k for k, v in MUTE_TARGETS.items() if v == target[g])}
    return rows
