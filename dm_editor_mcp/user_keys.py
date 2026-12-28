"""User Defined Keys, Knobs and Encoders of a DM7 show (Setup backup).

Areas (bank = schema index):
  keys             UserDefined/Bank[4]/Keys[6]               Editor: Target Surface, banks A-D (m92)
  screen           UserDefined/GUIBank[4]/Keys[12]           Editor: Target Utility Screen, banks 1-4 (m92)
  glass            UserDefined/GlassKeyBank[2]/Keys[6]       not offered on the Editor page; read only
  knobs            UserDefined/Bank[4]/Knobs[4]              User Defined Knobs: banks 1-4, keys 1-4 = knobs A-D
  encoders         UserDefined/Bank[0]/AssignableEncoder[5]  Encoder Mode 1-5, one set (m510); function only
  control_keys     DM7ControlUserDefined/KeyBank[4]/Keys[12]   banks A-D (m510)
  control_e        DM7ControlUserDefined/KeyEBank[3]/Keys[4]   keys E1-E4; the Editor showed bank 1 (Jog Wheel: DAW)
  control_f        DM7ControlUserDefined/KeyFBank[3]/Keys[2]   keys F1-F2, banks as for E
  control_knobs    DM7ControlUserDefined/KnobBank[1]/Knobs[4]

A key or knob stores its function as text in Setting ("TAP TEMPO,1,,": function and up to three parameters), label
lines and a colour. Only Setting strings that a DM7 file is known to contain can be written, separately for keys, knobs
and encoders: the catalog files (factory assignments and assignments made in the Editor) and the strings already
present in the open show. Nothing else is composed. The stored text can differ from the Editor's wording (Bay L of
Sends on Fader is stored as "BAY B").
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
import json
from pathlib import Path
from typing import Any

from .fields import FieldEdit, _copies, _primary, parse_path
from .showfile import ShowFile

@dataclass(frozen=True)
class Area:
    section: str
    root: str
    collection: str
    banks: str
    child: str
    count: int
    kind: str  # key, knob or encoder: which catalog applies

    @property
    def label(self) -> tuple[int, int]:  # lines, characters per line
        return {"key": (LINES, LINE_MAX), "knob": (KNOB_LINES, KNOB_LINE_MAX), "encoder": (0, 0)}[self.kind]


LINES, LINE_MAX = 4, 10
KNOB_LINES, KNOB_LINE_MAX = 3, 16
_USER = ("ConsoleSetup", "UserDefined[0]")
_CONTROL = ("Setup", "DM7ControlUserDefined[0]")
AREAS = {
    "keys": Area(*_USER, "Bank", "ABCD", "Keys", 6, "key"),
    "screen": Area(*_USER, "GUIBank", "1234", "Keys", 12, "key"),
    "glass": Area(*_USER, "GlassKeyBank", "AB", "Keys", 6, "key"),
    "knobs": Area(*_USER, "Bank", "1234", "Knobs", 4, "knob"),
    "encoders": Area(*_USER, "Bank", "1", "AssignableEncoder", 5, "encoder"),
    "control_keys": Area(*_CONTROL, "KeyBank", "ABCD", "Keys", 12, "key"),
    "control_e": Area(*_CONTROL, "KeyEBank", "123", "Keys", 4, "key"),
    "control_f": Area(*_CONTROL, "KeyFBank", "123", "Keys", 2, "key"),
    "control_knobs": Area(*_CONTROL, "KnobBank", "1", "Knobs", 4, "knob"),
}
READ_ONLY = ("glass",)
SEND_ASSIGN = ("keys", "control_keys", "control_e", "control_f")  # key blocks with UDefSendAssign
KINDS = ("key", "knob", "encoder")
EXTRA_TEXT = ("DirectPlayFile", "BookmarkViewName", "BookmarkOptionData")
ALLOWED = {"area", "bank", "key", "function", "label", "color"}


@lru_cache(maxsize=1)
def _catalogs() -> dict[str, dict[str, dict[str, Any]]]:
    return json.loads(Path(__file__).with_name("user_keys.json").read_text(encoding="utf-8"))


def catalog(kind: str = "key") -> dict[str, dict[str, Any]]:
    """Setting -> {label, color} (empty for encoders) as found in Editor files."""
    return _catalogs()[kind]


def _area(area: Any) -> Area:
    if area not in AREAS:
        raise ValueError(f"area must be one of {', '.join(AREAS)}")
    return AREAS[area]


def _path(area: str, bank: Any, key: Any) -> str:
    spec = _area(area)
    if bank not in tuple(spec.banks):
        raise ValueError(f"bank of area {area} must be one of {', '.join(spec.banks)}")
    if type(key) is not int or not 1 <= key <= spec.count:
        raise ValueError(f"key of area {area} must be 1-{spec.count}")
    return f"{spec.root}/{spec.collection}[{spec.banks.index(bank)}]/{spec.child}[{key - 1}]"


class _Reader:
    """Reads many fields of one show and parses each section only once."""

    def __init__(self, show: ShowFile):
        self.show, self._sections = show, {}

    def value(self, section: str, path: str, field: str, element: int = 0) -> Any:
        if section not in self._sections:
            self._sections[section] = _primary(_copies(self.show, section))
        copy = self._sections[section]
        steps = tuple((name, index) for name, index, _ in parse_path(path))
        location, _ = copy.section.locate_field(steps, field, element)
        return location.read(copy.container.data)


def _key(read: _Reader, area: str, bank: str, key: int) -> dict[str, Any]:
    spec, path = AREAS[area], _path(area, bank, key)
    row = {"area": area, "bank": bank, "key": key, "function": read.value(spec.section, path, "Setting")}
    if lines := spec.label[0]:
        label = f"{path}/Label[0]"
        row["label"] = [read.value(spec.section, label, "ShortName", i) for i in range(lines)]
        row["color"] = read.value(spec.section, label, "Color")
    if spec.child == "Keys":
        for field in EXTRA_TEXT:
            if value := read.value(spec.section, path, field):
                row[field] = value
    return row


def settings(show: ShowFile, area: str | None = None, bank: str | None = None) -> list[dict[str, Any]]:
    """Function, label lines and colour of the user defined keys, knobs and encoders (all areas and banks, or filtered)."""
    read, rows = _Reader(show), []
    for name in AREAS if area is None else [area]:
        spec = _area(name)
        if bank is not None and bank not in tuple(spec.banks):
            if area is None:
                continue
            raise ValueError(f"bank of area {name} must be one of {', '.join(spec.banks)}")
        rows += [_key(read, name, each, key) for each in (spec.banks if bank is None else (bank,))
                 for key in range(1, spec.count + 1)]
    if not rows:
        raise ValueError("bank must be A-D or 1-4")
    return rows


def functions(show: ShowFile, kind: str = "key",
              rows: list[dict[str, Any]] | None = None) -> dict[str, dict[str, Any]]:
    """Every writable function of one kind: the catalog plus those of this show, with default label and colour."""
    if kind not in KINDS:
        raise ValueError(f"kind must be one of {', '.join(KINDS)}")
    found = dict(catalog(kind))
    for row in settings(show) if rows is None else rows:
        # A key with extra data (file, bookmark) is not reproducible from the Setting text alone.
        if AREAS[row["area"]].kind == kind and not any(field in row for field in EXTRA_TEXT):
            found.setdefault(row["function"], {k: row[k] for k in ("label", "color") if k in row})
    return found


def edits(show: ShowFile, items: list[dict[str, Any]]) -> list[FieldEdit]:
    """item = {area, bank, key, function?, label?: lines, color?}.
    A new function brings its own label and colour unless they are given, and clears the key's extra data."""
    if not items:
        raise ValueError("No user defined key given")
    rows, read = settings(show), _Reader(show)
    known = {kind: functions(show, kind, rows) for kind in KINDS}
    colors = {entry["color"] for kind in ("key", "knob") for entry in known[kind].values()}
    out: dict[str, list[FieldEdit]] = {}
    for item in items:
        unknown = set(item) - ALLOWED
        if unknown:
            raise ValueError(f"Unknown keys: {', '.join(sorted(unknown))}")
        name = item.get("area")
        if name not in AREAS or name in READ_ONLY:
            raise ValueError(f"area must be one of {', '.join(a for a in AREAS if a not in READ_ONLY)} to write "
                             "(glass is read only)")
        spec, path = AREAS[name], _path(name, item.get("bank"), item.get("key"))
        if path in out:
            raise ValueError(f"Repeated key: area {name} bank {item['bank']} key {item['key']}")
        function, label, color = item.get("function"), item.get("label"), item.get("color")
        if function is None and label is None and color is None:
            raise ValueError("Give a function, a label or a color for each key")
        lines, width = spec.label
        if not lines and (label is not None or color is not None):
            raise ValueError("Encoders take only a function")
        changes: list[FieldEdit] = []
        if function is not None:
            available = known[spec.kind]
            if function not in available:
                raise ValueError(f"Unknown {spec.kind} function {function!r}: use one listed by list_user_defined_key_functions")
            current = read.value(spec.section, path, "Setting")
            changes.append(FieldEdit(spec.section, path, "Setting", function))
            if function != current:
                if lines:
                    label = available[function]["label"] if label is None else label
                    color = available[function]["color"] if color is None else color
                if spec.child == "Keys":
                    changes += [FieldEdit(spec.section, path, field, "") for field in EXTRA_TEXT]
                if name in SEND_ASSIGN:
                    changes += [FieldEdit(spec.section, path, "UDefSendAssign", 0, i) for i in range(2)]
        if label is not None:
            if not isinstance(label, list) or len(label) > lines or any(
                    not isinstance(line, str) or len(line) > width for line in label):
                raise ValueError(f"label takes up to {lines} lines of at most {width} characters")
            changes += [FieldEdit(spec.section, f"{path}/Label[0]", "ShortName", line, i)
                        for i, line in enumerate(label + [""] * (lines - len(label)))]
        if color is not None:
            if color not in colors:
                raise ValueError(f"color must be one of {', '.join(sorted(colors))}")
            changes.append(FieldEdit(spec.section, f"{path}/Label[0]", "Color", color))
        out[path] = changes
    return [edit for changes in out.values() for edit in changes]
