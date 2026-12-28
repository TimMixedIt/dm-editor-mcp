"""Typed input edits for settings confirmed on DM7 in DM Editor 2.0.0."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from . import models
from .mbdf import FieldLocation, FormatError, Section


class InputParameter(StrEnum):
    NAME = "name"
    COLOR = "color"
    ICON = "icon"
    FADER = "fader"
    ON = "on"
    PAN = "pan"
    PATCH = "input_patch"
    PATCH_B = "input_patch_b"
    BANK = "input_bank"
    STEREO_PAIR = "stereo_pair"


class PortKind(StrEnum):
    OMNI = "omni"
    DANTE = "dante"
    AES = "aes"
    USB = "usb"
    PY = "py"
    MIX = "mix"
    MATRIX = "matrix"
    STEREO = "stereo"
    CUE = "cue"
    PLAYBACK = "playback"
    FX = "fx"
    PREMIUM = "premium"
    UNPATCHED = "unpatched"
    UNKNOWN = "unknown"


@dataclass(frozen=True, slots=True)
class InputSource:
    kind: PortKind
    port: int | None = None
    raw: int | None = None
    side: str | None = None  # fx and premium: "A" (L) or "B" (R)
    unit: str | None = None  # premium: rack "a".."d"

    @classmethod
    def omni(cls, port: int) -> InputSource:
        return cls(PortKind.OMNI, port)

    @classmethod
    def dante(cls, port: int) -> InputSource:
        return cls(PortKind.DANTE, port)


@dataclass(frozen=True, slots=True)
class StereoPair:
    """Current stereo link. An unrecognized relation has a nonzero code and no partner."""

    partner: int | None
    raw_relation: int


InputValue = str | int | bool | InputSource | StereoPair
FADER_OFF = -32768
DM7_V200 = b"V\x02\0\0"
# File versions checked in DM Editor (docs/TESTING.md) -> Editor version that writes them
TESTED_VERSIONS = {DM7_V200: "2.0.0", b"V\x02\x02\0": "2.0.2"}


@dataclass(frozen=True, slots=True)
class InputEdit:
    channel: int
    parameter: InputParameter
    value: InputValue


@dataclass(frozen=True, slots=True)
class InputDifference:
    channel: int
    parameter: InputParameter
    before: InputValue
    after: InputValue


@dataclass(frozen=True, slots=True)
class Capability:
    parameter: InputParameter
    status: str
    read: bool
    write: bool
    model: str
    format_version: str | None
    editor_version: str | None
    units: str | None = None
    bounds: tuple[int, int] | None = None
    choices: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class _Spec:
    collection: str
    field: str
    shape: tuple[int, int]
    units: str | None = None
    bounds: tuple[int, int] | None = None
    choices: tuple[str, ...] = ()


# Input patch sources of input channels: kind -> code of each port (port 1 first), as DM Editor 2.0.0 writes them
# (m290). USB has 18 sources. stereo = ST A L, A R, B L, B R; cue = CUE A L, A R, B L, B R; playback = PB L, R.
_PAIRS = (0x00, 0x01, 0x10, 0x11)
PATCH_CODES: dict[PortKind, tuple[int, ...]] = {
    kind: tuple(base + offset for offset in offsets) for kind, base, offsets in (
        (PortKind.OMNI, 0x01401000, range(32)), (PortKind.DANTE, 0x01A00000, range(144)),
        (PortKind.AES, 0x01601000, range(4)), (PortKind.USB, 0x01C00000, range(18)), (PortKind.PY, 0x02C00000, range(64)),
        (PortKind.MIX, 0x03E00000, range(48)), (PortKind.MATRIX, 0x04000000, range(12)),
        (PortKind.STEREO, 0x04200000, _PAIRS), (PortKind.CUE, 0x05000000, _PAIRS), (PortKind.PLAYBACK, 0x07801000, range(2)),
    )
}
# Rack outputs: code = base + (slot-1)*16 + side, Premium racks a-d a further 0x8000 apart. port = slot 1-16.
RACK_BASE = {PortKind.FX: 0x06C00000, PortKind.PREMIUM: 0x06600000}
RACK_UNITS, RACK_STRIDE, RACK_SLOTS, SIDES = "abcd", 0x8000, 16, "AB"
# Libraries before m290 wrote AES as 0x1600000..3: the Editor names it but does not treat it as the AES input.
LEGACY_AES = range(0x01600000, 0x01600004)
PATCH_CHOICES = ("unpatched", *(f"{kind} 1-{len(codes)}" for kind, codes in PATCH_CODES.items()),
                 "fx 1-16 side A|B", "premium 1-16 unit a-d side A|B")
BANK_CHOICES = ("A", "B")

_SPECS = {
    InputParameter.NAME: _Spec("Label", "Name", (0, 64)),
    InputParameter.COLOR: _Spec("Label", "Color", (0, 8), choices=(
        "Blue", "Orange", "Yellow", "Purple", "SkyBlue", "Pink", "Red", "Green", "LtGreen", "White", "OFF",
    )),
    InputParameter.ICON: _Spec("Label", "Icon", (0, 12), choices=(
        "Blank", "Kick", "Snare", "Hi-Hat", "Tom", "F.Tom", "Cymbal", "DrumKit", "Perc.",
        "E.Bass", "A.Guitar", "E.Guitar", "BassAmp", "GuitarAmp", "A.Bass", "Strings", "DI",
        "Trumpet", "Trombone", "Saxophone", "Flute", "Piano", "Organ", "Keyboard", "Mallet",
        "Male", "Female", "Choir", "BG Vocal", "Dynamic", "Condenser", "InstMic", "Wireless",
        "Headset", "Podium", "FoH", "Speaker", "Sub", "Wedge", "Video", "In-Ears", "Monitor",
        "Fx", "Media1", "Media2", "Media3", "Mixer", "PC", "Processor", "Audience", "L.Arrow",
        "R.Arrow", "Exclamation", "Smile", "Money", "Star1", "Star2",
    )),
    InputParameter.FADER: _Spec("Fader", "Level", (1, 2), "0.01 dB", (-13800, 1000)),
    InputParameter.ON: _Spec("Fader", "On", (2, 0)),
    InputParameter.PAN: _Spec("ToStereo", "Pan", (1, 1), "Pan steps", (-10, 10)),
    InputParameter.PATCH: _Spec("InPatch", "Source", (2, 4), "input port", choices=PATCH_CHOICES),
    InputParameter.PATCH_B: _Spec("InPatch", "Source", (2, 4), "input port", choices=PATCH_CHOICES),
    InputParameter.BANK: _Spec("InPatch", "Select", (2, 0), choices=BANK_CHOICES),
}


def input_capabilities(model: str, version: str | None, revision: bytes) -> tuple[Capability, ...]:
    # DM7 Compact, DM5 and DM5 Compact share the DM7 layout; their limits are enforced by models.py.
    supported = model in models.MODELS and revision in TESTED_VERSIONS
    # Any other later minor version (V2.01 ...) stays usable, but only as experimental; see compat.py.
    usable = supported or (model in models.MODELS and (revision in TESTED_VERSIONS or (
        revision[:2] == DM7_V200[:2] and revision[2] > 0 and revision[3] == 0)))
    capabilities = []
    for parameter, spec in _SPECS.items():
        capabilities.append(Capability(
            parameter, "confirmed" if supported else "experimental", usable or parameter is InputParameter.NAME,
            usable, model, version, TESTED_VERSIONS[revision] if supported else None, spec.units, spec.bounds, spec.choices,
        ))
    capabilities.append(Capability(
        InputParameter.STEREO_PAIR, "confirmed" if supported else "experimental",
        usable, False, model, version, TESTED_VERSIONS[revision] if supported else None,
    ))
    return tuple(capabilities)


def read_stereo_pair(section: Section, data: bytes, index: int, inputs: int) -> StereoPair:
    shape = (2, 1)
    path = (("InputChannel", index), ("Signal", 0))
    relation = int(section.locate(path, "Relation", shape).read(data))
    reciprocal_links = {0x80: (1, 0x01), 0x01: (-1, 0x80)}
    if relation in reciprocal_links:
        step, reciprocal = reciprocal_links[relation]
        partner = index + step
        if 0 <= partner < inputs:
            peer_path = (("InputChannel", partner), ("Signal", 0))
            if section.locate(peer_path, "Relation", shape).read(data) == reciprocal:
                return StereoPair(partner + 1, relation)
    return StereoPair(None, relation)


def locate_input(section: Section, data: bytes, index: int, parameter: InputParameter,
                 *, writing: bool = False) -> FieldLocation:
    spec = _SPECS[parameter]
    path = (("InputChannel", index), (spec.collection, 0))
    if parameter in (InputParameter.PATCH, InputParameter.PATCH_B):
        path += (("Bank", int(parameter is InputParameter.PATCH_B)),)
    elif parameter is InputParameter.BANK and writing:
        if section.locate((("InputChannel", index), ("Signal", 0)), "Relation", (2, 1), disjoint=True).read(data) != 0:
            raise FormatError("Input A/B edits require a channel that is not paired")
    elif parameter is InputParameter.PAN and writing:
        if section.locate(path, "PanType", (0, 12), disjoint=True).read(data) != "PAN":
            raise FormatError("Pan edits require a mono PAN channel")
    return section.locate(path, spec.field, spec.shape, disjoint=writing)


def decode_input(parameter: InputParameter, value: str | int) -> InputValue:
    if parameter is InputParameter.ON:
        return bool(value)
    if parameter is InputParameter.BANK:
        return BANK_CHOICES[int(value)]
    if parameter not in (InputParameter.PATCH, InputParameter.PATCH_B):
        return value
    code = int(value)
    if code == 0:
        return InputSource(PortKind.UNPATCHED)
    for kind, codes in PATCH_CODES.items():
        if code in codes:
            return InputSource(kind, codes.index(code) + 1)
    for kind, base in RACK_BASE.items():
        unit, offset = divmod(code - base, RACK_STRIDE)
        units = len(RACK_UNITS) if kind is PortKind.PREMIUM else 1
        if 0 <= unit < units and offset < RACK_SLOTS * 16 and offset % 16 < len(SIDES):
            return InputSource(kind, offset // 16 + 1, side=SIDES[offset % 16],
                               unit=RACK_UNITS[unit] if kind is PortKind.PREMIUM else None)
    return InputSource(PortKind.UNKNOWN, raw=code)


def _encode_source(value: InputValue) -> int:
    error = ValueError(f"Input patch must be one of: {', '.join(PATCH_CHOICES)}")
    if not isinstance(value, InputSource) or value.raw is not None:
        raise error
    if value == InputSource(PortKind.UNPATCHED):
        return 0
    rack = value.kind in RACK_BASE
    if (not rack and value.side is not None) or (value.kind is not PortKind.PREMIUM and value.unit is not None):
        raise error
    count = RACK_SLOTS if rack else len(PATCH_CODES.get(value.kind, ()))
    if type(value.port) is not int or not 1 <= value.port <= count:
        raise error
    if not rack:
        return PATCH_CODES[value.kind][value.port - 1]
    if value.side not in tuple(SIDES) or (value.kind is PortKind.PREMIUM and value.unit not in tuple(RACK_UNITS)):
        raise error
    unit = RACK_UNITS.index(value.unit) if value.kind is PortKind.PREMIUM else 0
    return RACK_BASE[value.kind] + unit * RACK_STRIDE + (value.port - 1) * 16 + SIDES.index(value.side)


def encode_input(parameter: InputParameter, value: InputValue) -> str | int:
    spec = _SPECS[parameter]
    if parameter is InputParameter.NAME:
        if not isinstance(value, str) or not 1 <= len(value) <= 8 or any(not " " <= char <= "~" for char in value):
            raise ValueError("Name must contain 1–8 printable ASCII characters")
        return value
    if parameter in (InputParameter.PATCH, InputParameter.PATCH_B):
        return _encode_source(value)
    if parameter is InputParameter.BANK:
        if value not in BANK_CHOICES:
            raise ValueError("input_bank must be A or B")
        return BANK_CHOICES.index(value)
    if spec.choices:
        if not isinstance(value, str) or value not in spec.choices:
            raise ValueError(f"{parameter} must be one of {', '.join(spec.choices)}")
        return value
    if parameter is InputParameter.ON:
        if type(value) is not bool:
            raise ValueError("ON must be a boolean")
        return int(value)
    if type(value) is not int:
        raise ValueError(f"{parameter} must be an integer in {spec.units}")
    if parameter is InputParameter.FADER and value == FADER_OFF:
        return value
    if spec.bounds is None or not spec.bounds[0] <= value <= spec.bounds[1]:
        raise ValueError(f"{parameter} is outside the confirmed range {spec.bounds} in {spec.units}")
    return value
