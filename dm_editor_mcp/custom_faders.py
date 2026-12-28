"""Custom Fader Banks of a DM7 show (section Mixing, CustomFaderBank).

The Editor shows them under Setup > User Setup > Custom Fader: tabs Bay L and Bay C with layers 1-4 (L1-L4, C1-C4),
each with rows A-E of 12 faders, and the tab Main with the faders Main A-D.

Schema: CustomFaderBank/Course[2] (index 0 = Bay C, 1 = Bay L, m89) holds PlusOneFader/ChID and
CustomFader[4]/Bank[5] (layer, row), each with ChID[12] and LabelName (factory names "Custom1A" .. "Custom4E").
CustomFaderBank/Master/MasterFader/ChID[4] are Main A-D (m511). The same Editor page shows the two DM7 Control
faders E and F: Setup section, DM7ControlCustomFader/MasterFader/ChID[2]. The plus-one faders are not shown there.

A ChID is the channel kind in the top byte and the zero-based index in the next byte (m89: assignments made in the
Editor); stereo channels also have 1 in the lowest byte. Send Main, Selected CH, Surround Monitor and the two Immersive faders
were assigned in the Editor (m511). Codes not in this table are reported and written as raw. The Editor shows the first 8 characters of a bank name (m91).
"""

from __future__ import annotations

from typing import Any

from .fields import FieldEdit, read_fields
from .showfile import ShowFile

SECTION = "Mixing"
ROOT = "CustomFaderBank[0]"
LAYERS, ROWS, FADERS = 4, "ABCDE", 12
NAME_MAX = 8
BAYS = {"C": 0, "L": 1}  # bay -> Course index
# kind -> (code of number 1, highest number)
KINDS = {"channel": (0x0C000000, 120), "mix": (0x10000000, 48), "matrix": (0x14000000, 12),
         "stereo": (0x18000001, 4), "dca": (0x1C000000, 24), "monitor": (0x20000000, 2), "cue": (0x24000000, 2),
         "send_main": (0x04000000, 1), "selected_ch": (0x30000000, 1), "surround_monitor": (0x3C000000, 1),
         "immersive_main": (0x40000000, 1), "immersive_reverb": (0x44000000, 1)}
NUMBERING = {"stereo": "1=ST A L, 2=ST A R, 3=ST B L, 4=ST B R", "monitor": "1=MON A, 2=MON B", "cue": "1=CUE A, 2=CUE B"}
ALLOWED = {"bay", "layer", "row", "name", "faders"}


def encode(channel: dict[str, Any]) -> int:
    kind, number = channel.get("kind"), channel.get("number")
    if kind == "none":
        return 0
    if kind == "raw":
        code = channel.get("code")
        if type(code) is not int or not 0 <= code <= 0xFFFFFFFF:
            raise ValueError("raw needs an integer code 0..4294967295")
        return code
    if kind in KINDS:
        base, count = KINDS[kind]
        if number is None and count == 1:
            number = 1
        if type(number) is not int or not 1 <= number <= count:
            raise ValueError(f"{kind} needs number 1-{count}" + (f" ({NUMBERING[kind]})" if kind in NUMBERING else ""))
        return base + ((number - 1) << 16)
    raise ValueError(f"kind must be one of none, {', '.join(KINDS)}, raw")


def decode(code: int) -> dict[str, Any]:
    if code == 0:
        return {"kind": "none"}
    for kind, (base, count) in KINDS.items():
        index, rest = divmod(code - base, 0x10000)
        if rest == 0 and 0 <= index < count:
            return {"kind": kind} if count == 1 else {"kind": kind, "number": index + 1}
    return {"kind": "raw", "code": code}


def _one_of(value: Any, label: str, high: int) -> int:
    if type(value) is not int or not 1 <= value <= high:
        raise ValueError(f"{label} must be 1-{high}")
    return value - 1


def _row(value: Any) -> int:
    if not isinstance(value, str) or len(value) != 1 or value not in ROWS:
        raise ValueError("row must be A, B, C, D or E")
    return ROWS.index(value)


def _bay(value: Any) -> int:
    if value not in BAYS:
        raise ValueError("bay must be L or C")
    return BAYS[value]


def _path(course: int, layer: int, row: int) -> str:
    return f"{ROOT}/Course[{course}]/CustomFader[{layer}]/Bank[{row}]"


def _value(show: ShowFile, path: str, field: str, element: int = 0) -> Any:
    return read_fields(show, SECTION, path, field, element)[0]["value"]


def _main(letter: str) -> tuple[str, str, int]:
    if letter in "EF":
        return "Setup", "DM7ControlCustomFader[0]/MasterFader[0]", "EF".index(letter)
    return SECTION, f"{ROOT}/Master[0]/MasterFader[0]", "ABCD".index(letter)


def settings(show: ShowFile, bay: str | None = None, layer: int | None = None, row: str | None = None) -> dict[str, Any]:
    """Name and faders 1-12 of the custom fader banks (all, or filtered), plus-one fader per bay and Main A-F."""
    bays = ["L", "C"] if bay is None else [bay]
    layers = range(LAYERS) if layer is None else [_one_of(layer, "layer", LAYERS)]
    rows = range(len(ROWS)) if row is None else [_row(row)]
    banks, plus_one = [], {}
    for name in bays:
        course = _bay(name)
        plus_one[name] = decode(_value(show, f"{ROOT}/Course[{course}]/PlusOneFader[0]", "ChID"))
        for lay in layers:
            for index in rows:
                path = _path(course, lay, index)
                banks.append({"bay": name, "layer": lay + 1, "row": ROWS[index], "name": _value(show, path, "LabelName"),
                              "faders": [decode(_value(show, path, "ChID", e)) for e in range(FADERS)]})
    return {"banks": banks, "plus_one": plus_one,
            "main": {letter: decode(read_fields(show, section, path, "ChID", element)[0]["value"])
                     for letter in "ABCDEF" for section, path, element in (_main(letter),)}}


def edits(items: list[dict[str, Any]], main: dict[str, dict[str, Any]] | None = None,
          plus_one: dict[str, dict[str, Any]] | None = None) -> list[FieldEdit]:
    """item = {bay L|C, layer 1-4, row A-E, name?, faders?: [{position 1-12, kind, number?, code?}]}.
    main maps a Main fader A-F to a channel, plus_one maps a bay L|C to the channel of its plus-one fader.
    Only what is given changes."""
    if not items and not main and not plus_one:
        raise ValueError("No custom fader bank, main fader or plus-one fader given")
    out: dict[tuple[str, str, int], FieldEdit] = {}
    for item in items:
        unknown = set(item) - ALLOWED
        if unknown:
            raise ValueError(f"Unknown keys: {', '.join(sorted(unknown))}")
        path = _path(_bay(item.get("bay")), _one_of(item.get("layer"), "layer", LAYERS), _row(item.get("row")))
        changes = []
        if item.get("name") is not None:
            if not isinstance(item["name"], str) or len(item["name"]) > NAME_MAX:
                raise ValueError(f"name must have at most {NAME_MAX} characters (the Editor shows no more)")
            changes.append(FieldEdit(SECTION, path, "LabelName", item["name"]))
        for fader in item.get("faders") or []:
            element = _one_of(fader.get("position"), "position", FADERS)
            changes.append(FieldEdit(SECTION, path, "ChID", encode(fader), element))
        if not changes:
            raise ValueError("Give a name or at least one fader for each bank")
        for edit in changes:
            key = (edit.path, edit.field, edit.element)
            if key in out:
                raise ValueError(f"Repeated {edit.field} for bay {item['bay']} layer {item['layer']} row {item['row']}")
            out[key] = edit
    extra = []
    for letter, channel in (main or {}).items():
        if letter not in tuple("ABCDEF"):
            raise ValueError("main takes the faders A to D and the DM7 Control faders E and F")
        section, path, element = _main(letter)
        extra.append(FieldEdit(section, path, "ChID", encode(channel), element))
    for bay, channel in (plus_one or {}).items():
        extra.append(FieldEdit(SECTION, f"{ROOT}/Course[{_bay(bay)}]/PlusOneFader[0]", "ChID", encode(channel)))
    return list(out.values()) + extra
