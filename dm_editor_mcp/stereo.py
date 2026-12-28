"""Conservative Make Pair and Break Pair for the confirmed DM7 V2.00 layout."""

from dataclasses import replace
from typing import TYPE_CHECKING

from .channel import InputParameter, InputSource, PortKind, decode_input
from .fields import FieldDifference, FieldEdit, _Copy, _copies, _primary, _single, edit_fields, parse_path
from .mbdf import FormatError

if TYPE_CHECKING:
    from .showfile import ShowFile

_MIXING_SCHEMA = "f7ed2699c2e079861a34748aebedb21a"

# Each entry identifies one field and, for packed assignments, its tested array length.
_COPIED = (
    ("DirectOut[0]", "On", 1), ("DirectOut[0]", "Level", 1),
    ("HPF[0]", "On", 1), ("HPF[0]", "Frequency", 1), ("HPF[1]", "Frequency", 1),
    ("LPF[0]", "On", 1), ("LPF[0]", "Frequency", 1),
    ("PEQ[0]/Bank[0]/Band[0]", "Gain", 1), ("PEQ[0]/Bank[1]/Band[0]", "Gain", 1),
    ("Dynamics[0]/Bank[0]", "On", 1), ("Dynamics[1]/Bank[0]", "On", 1),
    ("Delay[0]", "On", 1), ("ToMix[0]", "Pre", 1), ("ToMix[0]", "Level", 1),
    ("ToMatrix[0]", "Level", 1), ("ToStereo[0]", "ToStereoA", 1), ("ToStereo[0]", "ToStereoB", 1),
    ("DCA[0]", "Assign", 24), ("MuteGroup[0]", "Assign", 12),
    ("Fader[0]", "Level", 1), ("Fader[0]", "On", 1),
)
_INDEPENDENT = (
    ("Label[0]", "Name", 1), ("Label[0]", "Color", 1), ("Label[0]", "Icon", 1),
    ("InPatch[0]/Bank[0]", "Source", 1), ("Input[0]", "Phase", 1), ("Input[0]", "Gain", 1),
    ("Delay[0]", "Time", 1), ("ToStereo[0]", "Pan", 1),
)


def _path(channel: int, subpath: str) -> str:
    return f"InputChannel[{channel - 1}]/{subpath}".rstrip("/")


def _plan(copy: _Copy, source: int, target: int, make: bool) -> list[FieldEdit]:
    section, data = copy.section, copy.container.data
    if section.schema_md5 != _MIXING_SCHEMA:
        raise FormatError("Stereo edits require the tested DM7 V2.00 Mixing schema")

    def get(channel: int, path: str, field: str, element: int = 0) -> str | int:
        steps = _single(parse_path(_path(channel, path)))
        location, _ = section.locate_field(steps, field, element, writing=True)
        return location.read(data)

    def edit(channel: int, path: str, field: str, value: str | int, element: int = 0) -> FieldEdit:
        return FieldEdit("Mixing", _path(channel, path), field, value, element)

    changes = []
    balances = []
    for channel, peer in ((source, target), (target, source)):
        relation = 0x80 if channel < peer else 0x01
        expected = (
            ("Signal[0]", "Relation", 0 if make else relation),
            ("Signal[0]", "StereoInputType", "STEREO"),
            ("ToStereo[0]", "PanType", "PAN" if make else "BALANCE"),
            ("ToStereo[0]", "PanMode", "ST/M"),
            ("", "GainGang", int(not make)), ("", "DelayGang", int(not make)),
            ("ChannelLink[0]", "GroupId", 0),
        )
        for path, field, value in expected:
            if get(channel, path, field) != value:
                raise FormatError(f"Unsupported stereo state on CH {channel}: {field}")
        changes.extend((
            edit(channel, "Signal[0]", "Relation", relation if make else 0),
            edit(channel, "ToStereo[0]", "PanType", "BALANCE" if make else "PAN"),
            edit(channel, "", "GainGang", int(make)),
            edit(channel, "", "DelayGang", int(make)),
        ))
        if make:
            if get(channel, "InPatch[0]", "Select") != 0 or get(channel, "PEQ[0]", "Select") != 0:
                raise FormatError("Make Pair requires active input and EQ bank A")
            patch = decode_input(InputParameter.PATCH, get(channel, "InPatch[0]/Bank[0]", "Source"))
            if not isinstance(patch, InputSource) or patch.kind is not PortKind.OMNI:
                raise FormatError("Make Pair requires two local OMNI input patches")
            changes.append(edit(channel, "ToStereo[0]", "Pan", 0))
        else:
            balance = get(channel, "ToStereo[0]", "Pan")
            if balance not in (0, 5):
                raise FormatError("Break Pair supports centered balance or R5")
            balances.append(balance)
            changes.append(edit(channel, "ToStereo[0]", "Pan", 0))

    if not make and balances[0] != balances[1]:
        raise FormatError("Break Pair requires matching balance values")

    if make:
        for i in range(4):
            path = f"PEQ[0]/Bank[0]/Band[{i}]"
            if int(get(source, path, "Gain")) % 10:
                raise FormatError("Make Pair requires source EQ gains on the Editor's 0.1 dB grid")
        for path, field, count in _COPIED:
            for element in range(count):
                value = get(source, path, field, element)
                changes.append(edit(target, path, field, value, element))

        def comparable(channel: int) -> bytearray:
            start, size = section.locate_block((("InputChannel", channel - 1),))
            block = bytearray(data[start:start + size])
            for path, field, count in _COPIED + _INDEPENDENT:
                for element in range(count):
                    steps = _single(parse_path(_path(channel, path)))
                    loc, _ = section.locate_field(steps, field, element, writing=True)
                    replace(loc, offset=loc.offset - start).write(block, "" if loc.kind == 0 else 0)
            return block

        if comparable(source) != comparable(target):
            raise FormatError("The channels differ in fields outside the tested Make Pair scope")
    return changes


def stage_pair(show: "ShowFile", source: int, target: int, *, make: bool) -> tuple["ShowFile", tuple[FieldDifference, ...]]:
    """Stage an Editor-equivalent pair operation and return its full field diff."""
    if type(make) is not bool:
        raise TypeError("paired must be a boolean")
    show._index(source)
    show._index(target)
    if abs(source - target) != 1:
        raise ValueError("Stereo edits require an adjacent input pair")
    if min(source, target) % 2 == 0 and {source, target} != {10, 11}:
        raise ValueError("Even/odd stereo edits are confirmed for CH 10/11")
    show._require_parameter(InputParameter.STEREO_PAIR)
    copies = _copies(show, "Mixing")
    if {copy.record for copy in copies} != {snapshot.record for snapshot in show._current}:
        raise FormatError("Stereo edits require Mixing sections in the Current backups only")
    # conditions and copied values come from Current; edit_fields writes the result to the .old backup as well
    candidate, differences = edit_fields(show, _plan(_primary(copies), source, target, make))
    return candidate, tuple(replace(difference, status="confirmed") for difference in differences)
