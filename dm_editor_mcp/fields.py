"""Schema-driven access to every field of the Current and Setup backups of a DM7 show.

The show file carries its own schema (collections, parameters, widths), so any field can be located by a path such as
`Omni/OutputPort[3]/Patch`. Indices in paths are zero-based schema indices. Writes check type and width only and are
re-read after writing; semantic ranges are unknown, so an area is "confirmed" only after an Editor roundtrip
(see CONFIRMED_AREAS).
"""

from __future__ import annotations

from dataclasses import dataclass
from collections.abc import Iterable
import re
from typing import Any

from . import models
from .mbdf import Budget, Collection, Container, FILE_TAG, FormatError, MMS_TAGS, Parameter, Record, Section
from .showfile import ShowFile

GROUPS = ("Current", "Setup")
MAX_BATCH = 500
MAX_READ = 512
# (section, path prefix) areas whose generic writes were opened in DM Editor 2.0.0 on DM7 V2.00 and re-saved cleanly.
FULL_WIDTH_TEXT = frozenset({"SourceSelect", "ShortName"})  # the Editor fills these text fields to their full width without a terminator ("EXTERNAL INPUT 1", m49; key label "TO NOMINAL")
CONFIRMED_AREAS: tuple[tuple, ...] = (  # (section, path prefix[, fields])
    ("Processing", "Omni/OutputPort"), ("Processing", "Dante/OutputPort"),  # m2/m5 series, unpatched + OMNI sources; m221/m222
    ("Processing", "AES/OutputPort"), ("Processing", "USB/OutputPort"), ("Processing", "PY/OutputPort"),  # m221/m222
    ("PremiumRack", "PremiumRack2"), ("Mixing", "PremiumRack"),  # m10/m11 series, Premium Rack a-d modules and inputs
    ("FX", "FX"), ("Mixing", "EffectRack"),  # m17/m18 series, FX rack modules and inputs
    ("Mixing", "GEQRack2"),  # m20/m21 series, EQ rack slot types and inputs
    ("Setup", "DanteNetwork[0]"),  # m26: patch by, bit depth, latency, preferred leader (library output equals the Editor's file)
    ("Setup", "DanteRemoteControl/IOUnit[", ("DeviceMount", "ModelName", "DeviceLabel", "InPortNum", "OutPortNum", "WithRecall", "MeterType", "PortOffset")),
    ("Mixing", r"re:^Mixing/(InputChannel|Mix|Matrix|Stereo)\[\d+\]/(PEQ|HPF\[|LPF\[)"),  # m29-m31, m35-m40: input channel, bus, matrix and stereo master EQ, banks A/B, HPF/LPF
    ("Mixing", r"re:^Mixing/(Mix|Matrix|Stereo)\[\d+\]/(Label|Fader|Delay|Proc)(\[0\])?$", ("Name", "Color", "Icon", "Level", "On", "Time", "EQDynOrder")),  # m35-m40: name, fader, delay, EQ order; m53, m54: color, icon
    ("Mixing", r"re:^Mixing/Stereo\[\d+\]/Out(\[0\])?$", ("Balance",)),  # m38-m40: stereo master out balance
    ("Mixing", r"re:^Mixing/Stereo\[[23]\]$", ("Mono",)),  # m61-m63: ST B STEREO/MONO switch (written on both L and R)
    ("Mixing", r"re:^Mixing/DCA\[\d+\](/Label(\[0\])?|/Fader(\[0\])?)?$", ("Name", "Color", "Icon", "Level", "DCAMuteTarget")),  # m41-m43: DCA name, fader level, mute target; m53, m54: color, icon
    ("Mixing", r"re:^Mixing/Mute\[\d+\]/Label(\[0\])?$", ("Name",)),  # m41-m43: mute group name
    ("Mixing", r"re:^Mixing/(InputChannel|Mix|Matrix|Stereo)\[\d+\]/(DCA|MuteGroup)(\[0\])?$", ("Assign",)),  # m41-m43: DCA and mute group assignment
    # m44-m50: dynamics banks with the parameters of all eight types and the key-in. Status is per path; the value ranges of each type are enforced by dynamics.py
    ("Mixing", r"re:^Mixing/(InputChannel|Mix|Matrix|Stereo)\[\d+\]/Dynamics(\[\d+\])?(/Bank\[\d+\](/Parameter\[\d+\])?|/KeyIn(\[\d+\])?)?$",
     ("Type", "On", "MixBalance", "Select", "Value", "SourceSelect", "Source", "FilterType", "FilterQ", "FilterFrequency")),
    ("Mixing", r"re:^Mixing/Dynamics/KeyIn(\[0\])?/ExternalIn\[\d\]$", ("Source",)),  # m49, m50: shared EXT IN patches of the key-in
    ("Mixing", r"re:^Mixing/InputChannel\[\d+\]/(Input|Delay)(\[0\])?$", ("Phase", "Gain", "On", "Time")),  # m77-m79: polarity, digital gain, channel delay
    ("Mixing", r"re:^Mixing/InputChannel\[\d+\]/Delay(\[0\])?/Insert(\[0\])?$", ("Point",)),  # m430: delay point of input channels
    ("ConsoleSetup", r"re:^ConsoleSetup/Delay(\[0\])?$", ("Scale", "Frame")),  # m430-m439: Delay Scale and frame rate
    ("Mixing", r"re:^Mixing/InputChannel\[\d+\]/To(Mix|Matrix)\[", ("Level", "Pre", "On")),  # m32: input channel sends
    # m58–m60, m421, m424/m425: guarded typed operation only; generic single-sided writes remain experimental.
    ("Mixing", r"re:^Mixing/InputChannel\[\d+\]/To(Mix|Matrix)\[\d+\]$", ("Pan", "PrePoint", "PostPoint", "FollowOn", "FollowFader", "FollowDCA"), "stereo-pair-send"),
    ("Mixing", r"re:^Mixing/(Mix|Stereo)\[\d+\]/ToMatrix\[", ("Level", "Pre", "On")),  # m55, m56: bus and stereo master sends to matrices
    # m92-m94: user defined keys (Surface and Utility Screen), function, label lines and colour
    ("ConsoleSetup", r"re:^ConsoleSetup/UserDefined(\[0\])?/(Bank|GUIBank)\[\d\]/Keys\[\d+\](/Label(\[0\])?)?$", ("Setting", "ShortName", "Color")),
    # m510, m511: user defined knobs, Encoder Mode (bank 0 only) and the DM7 Control keys and knobs
    ("ConsoleSetup", r"re:^ConsoleSetup/UserDefined(\[0\])?/Bank\[\d\]/Knobs\[\d\](/Label(\[0\])?)?$", ("Setting", "ShortName", "Color")),
    ("ConsoleSetup", r"re:^ConsoleSetup/UserDefined(\[0\])?/Bank\[0\]/AssignableEncoder\[\d\]$", ("Setting",)),
    ("Setup", r"re:^Setup/DM7ControlUserDefined(\[0\])?/(KeyBank\[\d\]/Keys|Key[EF]Bank\[0\]/Keys|KnobBank\[0\]/Knobs)\[\d+\](/Label(\[0\])?)?$",
     ("Setting", "ShortName", "Color", "UDefSendAssign", "DirectPlayFile", "BookmarkViewName", "BookmarkOptionData")),
    # m510, m511: Main A-D and the DM7 Control faders E/F (plus-one stays experimental)
    ("Mixing", r"re:^Mixing/CustomFaderBank(\[0\])?/Master(\[0\])?/MasterFader(\[0\])?$", ("ChID",)),
    ("Setup", r"re:^Setup/DM7ControlCustomFader(\[0\])?/MasterFader(\[0\])?$", ("ChID",)),
    # m89-m91: custom fader banks (Bay C, Bay L), name and the channel on each fader
    ("Mixing", r"re:^Mixing/CustomFaderBank(\[0\])?/Course\[[01]\]/CustomFader\[\d\]/Bank\[\d\]$", ("ChID", "LabelName")),
    # m64-m66: Bus Setup (pairs, FIXED, Pan Link), To Stereo of channels and buses, insert on/point/patch; m360-m366: matrix and stereo inserts
    ("Mixing", r"re:^Mixing/(Mix|Matrix)\[\d+\](/Signal(\[0\])?)?$", ("Relation", "DelayGang", "BusType", "PanLink")),
    ("Mixing", r"re:^Mixing/InputChannel\[\d+\]/ToStereo(\[0\])?$", ("PanMode", "CSR", "Pan", "ToStereoA", "ToStereoB", "ToLCR")),
    ("Mixing", r"re:^Mixing/Mix\[\d+\]/ToStereo(\[0\])?$", ("Point", "Pan", "ToStereoA", "ToStereoB", "PanType", "PanMode", "CSR", "ToLCR")),  # m450, m451: LCR, CSR, TO LCR of buses; Follow stays experimental
    ("Mixing", r"re:^Mixing/InputChannel\[\d+\]/ToMix\[\d+\]$", ("Pan",), "pan-link"),  # send pans written by Pan Link only
    ("Mixing", r"re:^Mixing/(InputChannel|Mix|Matrix|Stereo)\[\d+\]/Insert(\[0\])?(/Module\[\d\]/Patch(\[0\])?)?$", ("On", "Point", "Source")),
    # m500-m503: Sub In patch and attenuator of mix, matrix, stereo and cue
    ("Mixing", r"re:^Mixing/(Mix|Matrix|Stereo)\[\d+\]/SubIn(\[0\])?/(Patch|Attenuator)(\[0\])?$", ("Source", "Gain")),
    ("Mixing", r"re:^Mixing/Cue\[\d\]/SubIn(\[0\])?/Line\[\d\]/(Patch|Attenuator)(\[0\])?$", ("Source", "Gain")),
    # m107-m109: FX returns (input patch of a channel)
    ("Mixing", r"re:^Mixing/InputChannel\[\d+\]/InPatch(\[0\])?/Bank\[[01]\]$", ("Source",)),
    # m600-m605: Dugan automixer, slot of each input channel, slot settings, group masters and meter
    ("Mixing", r"re:^Mixing/InputChannel\[\d+\]/Automixer(\[0\])?$", ("Assign",)),
    ("Mixing", r"re:^Mixing/DuganAutomixer(\[0\])?/Channel\[\d+\]$", ("Group", "ChMode", "ChModePreset", "Weight", "Override")),
    ("Setup", r"re:^Setup/DuganAutomixer(\[0\])?$", ("MeterType",)),
    ("Setup", r"re:^Setup/DuganAutomixer(\[0\])?/Master\[[0-4]\]$", ("Override", "Mute")),
    ("Mixing", r"re:^Mixing/Tempo\[[0-3]\]$", ("Bpm",)),  # m230-m238: Tap Tempo 1-4
    ("Mixing", "DanteRemoteControl/IOUnit[", ("Gain", "48V", "On")),  # m28: remote head amp gain (0.01 dB), phantom, HPF switch
)
_STEP = re.compile(r"([A-Za-z0-9_]+)(?:\[(\d+)(?::(\d+))?\])?$")
KIND = {0: "text", 1: "int", 2: "uint"}


def parse_path(text: str, *, allow_slice: bool = False) -> tuple[tuple[str, int, int | None], ...]:
    """'Omni/OutputPort[3]/Patch' -> (('Omni',0,None),('OutputPort',3,None),('Patch',0,None)). `[a:b]` is a half-open range."""
    steps = []
    for part in text.strip("/").split("/") if text.strip("/") else ():
        match = _STEP.match(part)
        if not match:
            raise ValueError(f"Bad path step {part!r}: use Name or Name[index], indices are zero-based")
        stop = int(match[3]) if match[3] else None
        if stop is not None and not allow_slice:
            raise ValueError("Ranges like [0:16] are only allowed when reading")
        steps.append((match[1], int(match[2] or 0), stop))
    return tuple(steps)


def _single(steps: tuple[tuple[str, int, int | None], ...]) -> tuple[tuple[str, int], ...]:
    return tuple((name, start) for name, start, _ in steps)


@dataclass(frozen=True, slots=True)
class _Copy:
    record: Record
    container: Container
    section: Section


def _copies(show: ShowFile, function: str) -> list[_Copy]:
    budget, found, known = Budget(), [], set()
    for record in show._outer.records:
        if record.tag != FILE_TAG or record.group not in GROUPS:
            continue
        inner = show._outer.open_entry(record, budget)
        for part in inner.records:
            if part.tag in MMS_TAGS:
                section = Section.parse(inner, part, budget)
                known.add(section.function)
                if section.function == function:
                    found.append(_Copy(record, inner, section))
    if not found:
        raise FormatError(f"Unknown section {function!r}. Available: {', '.join(sorted(known))}")
    return found


def _primary(copies: list[_Copy]) -> _Copy:
    return next((c for c in copies if not c.record.name.endswith(".old")), copies[0])


def list_sections(show: ShowFile) -> list[dict[str, Any]]:
    budget, rows = Budget(), []
    for record in show._outer.records:
        if record.tag == FILE_TAG and record.group in GROUPS and not record.name.endswith(".old"):
            inner = show._outer.open_entry(record, budget)
            rows += [{"group": record.group, "entry": record.name,
                      "section": Section.parse(inner, part, budget).function}
                     for part in inner.records if part.tag in MMS_TAGS]
    return rows


def _collection(section: Section, steps: tuple[tuple[str, int], ...]) -> Collection:
    collection = section.root
    for name, index in steps:
        collection = collection.child(name)
        if not 0 <= index < collection.count:
            raise FormatError(f"Index {index} outside 0..{collection.count - 1} for {name}")
    return collection


def _area(section: str, path: str, field: str | None = None, *, context: str | None = None) -> str:
    full = f"{section}/{path}"
    for entry in CONFIRMED_AREAS:
        matches = re.search(entry[1][3:], full) if entry[1].startswith("re:") else full.startswith(f"{entry[0]}/{entry[1]}")
        if matches and (len(entry) < 3 or field in entry[2]) and (len(entry) < 4 or entry[3] == context):
            return "confirmed"
    return "experimental"


def describe(show: ShowFile, section: str, path: str = "") -> dict[str, Any]:
    """Children and parameters of the collection at `path`."""
    steps = _single(parse_path(path))
    collection = _collection(_primary(_copies(show, section)).section, steps)
    return {
        "section": section, "path": path, "count": collection.count, "bytes_per_item": collection.size,
        "write_status": _area(section, path),
        "parameters": [{"name": p.name, "type": "bit" if not p.size else KIND[p.kind], "bytes": p.size, "elements": p.count}
                       for p in collection.parameters],
        "children": [{"name": c.name, "count": c.count, "bytes_per_item": c.size,
                      "has_parameters": bool(c.parameters)} for c in collection.children],
    }


def _expand(section: Section, steps: tuple[tuple[str, int, int | None], ...]) -> list[tuple[tuple[str, int], ...]]:
    """Concrete zero-based paths for a path with at most one range."""
    ranged = [i for i, step in enumerate(steps) if step[2] is not None]
    if len(ranged) > 1:
        raise ValueError("Only one range per path")
    if not ranged:
        return [_single(steps)]
    i = ranged[0]
    collection = section.root
    for name, _, _ in steps[:i + 1]:
        collection = collection.child(name)
    start, stop = steps[i][1], steps[i][2]
    if not 0 <= start < stop <= collection.count:
        raise ValueError(f"Range {start}:{stop} outside 0..{collection.count}")
    return [_single(steps[:i]) + ((steps[i][0], k),) + _single(steps[i + 1:]) for k in range(start, stop)]


def read_block(show: ShowFile, section: str, path: str) -> bytes:
    """Raw bytes of one collection instance (primary backup copy)."""
    source = _primary(_copies(show, section))
    start, size = source.section.locate_block(_single(parse_path(path)))
    return source.container.data[start:start + size]


def schema_md5(show: ShowFile, section: str) -> str:
    return _primary(_copies(show, section)).section.schema_md5


def put_blocks(show: ShowFile, items: list[tuple[str, str, bytes, str | None]]) -> tuple[ShowFile, tuple[dict[str, Any], ...]]:
    """Write whole collection instances. item = (section, path, payload, expected schema md5 or None)."""
    if not 1 <= len(items) <= MAX_BATCH:
        raise ValueError(f"A batch needs 1 to {MAX_BATCH} blocks")
    replacements: dict[Record, bytearray] = {}
    report: list[dict[str, Any]] = []
    claimed: dict[tuple[str, str], list[tuple[int, int]]] = {}
    for section, path, payload, md5 in items:
        steps = _single(parse_path(path))
        if not steps:
            raise ValueError("Writing a whole section is not allowed; name a collection instance")
        changed = 0
        for copy in _copies(show, section):
            if md5 is not None and copy.section.schema_md5 != md5:
                raise FormatError(f"Schema of {section} differs from the template (other firmware or model)")
            start, size = copy.section.locate_block(steps)
            if size != len(payload):
                raise FormatError("Block sizes differ between template and target")
            taken = claimed.setdefault((section, copy.record.name), [])
            if any(start < b and a < start + size for a, b in taken):
                raise ValueError(f"Overlapping blocks in {section}/{path}")
            taken.append((start, start + size))
            old = copy.container.data[start:start + size]
            if old != payload:
                replacements.setdefault(copy.record, bytearray(copy.container.data))[start:start + size] = payload
                changed = sum(x != y for x, y in zip(old, payload))
        report.append({"section": section, "path": path, "bytes": len(payload), "bytes_changed": changed, "status": _area(section, path)})
    if not replacements:
        return show, tuple(report)
    entries = {record: bytes(data) for record, data in replacements.items()}
    result = ShowFile.from_bytes(show._outer.replace_entries(entries))
    show._verify_replacement(result, entries)
    return result, tuple(report)


# Patch source codebook. Codes are type<<20 + index. Families below were read in DM Editor 2.0.0 (DM7 V2.00):
# factory defaults, codes the Editor itself writes, and codes written by this library and displayed by the Editor.
# Odd type numbers (0x3D, 0x3F, ...) display the same name as their even neighbour; their meaning is unknown, so they stay raw.
SOURCE_FAMILIES: dict[str, tuple[int, int]] = {  # kind -> (code of port 1, number of ports)
    "ch_direct_out": (0x3C08000, 120), "mix": (0x3E00000, 48), "matrix": (0x4000000, 12),
    "omni_in": (0x1401000, 32), "aes_in": (0x1601000, 4), "dante_in": (0x1A00000, 144),
    "usb_in": (0x1C00000, 18), "py_in": (0x2C00000, 64),
}
STEREO_SOURCES = {1: 0x4200000, 2: 0x4200001, 3: 0x4200010, 4: 0x4200011}  # ST A L, ST A R, ST B L, ST B R
# Raw-only families seen in the Editor (type<<20): 0x50 CUE A L/R, 0x52 MON A L/R, 0x54 OSC, 0x5A PHONES L/R,
# 0x5E S.CUE, 0x60 S.MON, 0x66 PRa1A.., 0x68 EQ1A.., 0x6C FX1A.., 0x70 (MAIN L/R), 0x78 PB L/R, 0x7A BT L/R.


# Insert sources (as offered for rack inputs): code = base + (insert point A-D << 12) + index. Read from DM Editor 2.0.0 (m22).
INSERT_FAMILIES: dict[str, tuple[int, int]] = {"ins_ch": (0x13C00000, 120), "ins_mx": (0x13E00000, 48), "ins_mt": (0x14000000, 12)}
INSERT_ST = (0x14200000, {1: 0x00, 2: 0x01, 3: 0x10, 4: 0x11})  # ST A L, ST A R, ST B L, ST B R, each with insert points A-D
INSERT_OTHER: dict[str, tuple[int, dict[int, int]]] = {  # no insert point
    "ins_cue": (0x15000000, {1: 0x00, 2: 0x01, 3: 0x10, 4: 0x11}),  # CUE A L, A R, B L, B R
    "ins_mon": (0x15200000, {1: 0x00, 2: 0x01, 3: 0x02, 4: 0x10, 5: 0x11, 6: 0x12}),  # MON A L, A R, A C, B L, B R, B C
    "ins_phones": (0x15400000, {1: 0x00, 2: 0x01}),  # Phones L, R
}


# Monitor and talkback sources the Output Port dialog offers. Code = base + index, ports one-based (m270/m271).
MONITOR_FAMILIES: dict[str, tuple[int, tuple[int, ...]]] = {
    "cue": (0x5000000, (0x00, 0x01, 0x10, 0x11)),  # CUE A L, A R, B L, B R
    "monitor": (0x5200000, (0x00, 0x01, 0x02, 0x10, 0x11, 0x12)),  # MON A L, A R, A C, B L, B R, B C
    "surround_cue": (0x5E00000, tuple(range(6))),  # S.CUE L, R, C, LFE, Ls, Rs
    "surround_monitor": (0x6000000, tuple(range(12))),  # S.MON L, R, C, LFE, Ls, Rs, A1-A6
    "talkback": (0x5600000, (0x00,)),  # TB (m500)
}


def decode_source(code: int) -> dict[str, Any]:
    if code == 0:
        return {"kind": "unpatched", "raw": 0, "hex": "0x0"}
    for kind, (base, count) in SOURCE_FAMILIES.items():
        if base <= code < base + count:
            return {"kind": kind, "port": code - base + 1, "raw": code, "hex": hex(code)}
    for port, value in STEREO_SOURCES.items():
        if code == value:
            return {"kind": "stereo", "port": port, "raw": code, "hex": hex(code)}
    for kind, (base, indices) in MONITOR_FAMILIES.items():
        if code - base in indices:
            return {"kind": kind, "port": indices.index(code - base) + 1, "raw": code, "hex": hex(code)}
    for kind, (base, count) in INSERT_FAMILIES.items():
        point, index = divmod(code - base, 0x1000) if base <= code < base + 0x4000 else (4, 0)
        if point < 4 and index < count:
            return {"kind": kind, "port": index + 1, "point": "ABCD"[point], "raw": code, "hex": hex(code)}
    base, table = INSERT_ST
    point, sub = divmod(code - base, 0x1000) if base <= code < base + 0x4000 else (4, 0)
    if point < 4 and sub in table.values():
        return {"kind": "ins_st", "port": next(p for p, v in table.items() if v == sub), "point": "ABCD"[point], "raw": code, "hex": hex(code)}
    offset = code - 0x6C00000  # FX rack outputs (and the FX returns of inserts): (slot-1)*16 + side
    if 0 <= offset < 16 * 16 and offset % 16 in (0, 1):
        return {"kind": "fx_out", "port": offset // 16 + 1, "side": "AB"[offset % 16], "raw": code, "hex": hex(code)}
    for kind, (base, table) in INSERT_OTHER.items():
        if code - base in table.values():
            return {"kind": kind, "port": next(p for p, v in table.items() if v == code - base), "raw": code, "hex": hex(code)}
    return {"kind": "raw", "raw": code, "hex": hex(code)}


def _port_value(parameter: Parameter, value: str | int) -> Any:
    if parameter.name == "Source" and parameter.size == 4 and isinstance(value, int):
        return decode_source(value)
    return value


def read_fields(show: ShowFile, section: str, path: str, field: str, element: int = 0) -> list[dict[str, Any]]:
    steps = parse_path(path, allow_slice=True)
    primary = _primary(_copies(show, section))
    rows = []
    for concrete in _expand(primary.section, steps):
        location, parameter = primary.section.locate_field(concrete, field, element)
        value = location.read(primary.container.data)
        label = "/".join(f"{n}[{i}]" for n, i in concrete)
        rows.append({"path": label, "field": field, "value": _port_value(parameter, value)})
        if len(rows) > MAX_READ:
            raise ValueError(f"More than {MAX_READ} values requested")
    return rows


@dataclass(frozen=True, slots=True)
class FieldEdit:
    section: str
    path: str
    field: str
    value: str | int | bool
    element: int = 0


@dataclass(frozen=True, slots=True)
class FieldDifference:
    section: str
    path: str
    field: str
    element: int
    before: str | int
    after: str | int
    status: str


def _coerce(parameter: Parameter, value: Any) -> str | int:
    if not parameter.size:
        if isinstance(value, str) or value not in (0, 1, True, False):
            raise ValueError(f"{parameter.name} is a single bit: use true/false or 0/1")
        return int(value)
    if parameter.kind == 0:
        if not isinstance(value, str) or len(value) >= parameter.size + (parameter.name in FULL_WIDTH_TEXT) or any(not " " <= c <= "~" for c in value):
            raise ValueError(f"{parameter.name} needs printable ASCII text shorter than {parameter.size} characters")
        return value
    if type(value) is not int:
        raise ValueError(f"{parameter.name} needs an integer")
    bits = parameter.size * 8
    low, high = (-(1 << bits - 1), (1 << bits - 1) - 1) if parameter.kind == 1 else (0, (1 << bits) - 1)
    if not low <= value <= high:
        raise ValueError(f"{parameter.name} must be in {low}..{high} ({parameter.size} byte(s))")
    return value


def edit_fields(show: ShowFile, edits: Iterable[FieldEdit], *, limit: int = MAX_BATCH, context: str | None = None) -> tuple[ShowFile, tuple[FieldDifference, ...]]:
    edits = list(edits)
    if not 1 <= len(edits) <= limit:
        raise ValueError(f"A batch needs 1 to {limit} changes")
    models.check_edits(show.model, edits)
    replacements: dict[Record, bytearray] = {}
    differences: list[FieldDifference] = []
    targets: set[tuple[str, str, str, int]] = set()
    for edit in edits:
        steps = _single(parse_path(edit.path))
        key = (edit.section, "/".join(f"{n}[{i}]" for n, i in steps), edit.field, edit.element)
        if key in targets:
            raise ValueError(f"Repeated change for {key}")
        targets.add(key)
        # Current decides what the value was: the Editor's .old backup may be one change behind. Both get the new value.
        copies = _copies(show, edit.section)
        primary = _primary(copies)
        for copy in copies:
            location, parameter = copy.section.locate_field(steps, edit.field, edit.element, writing=True)
            new = _coerce(parameter, edit.value)
            original = location.read(copy.container.data)
            if copy is primary:
                before = original
            if original == new:
                continue
            location.write(replacements.setdefault(copy.record, bytearray(copy.container.data)), new)
        if before != new:
            differences.append(FieldDifference(edit.section, key[1], edit.field, edit.element, before, new,
                                               _area(edit.section, edit.path, edit.field, context=context)))
    if not differences:
        return show, ()
    entries = {record: bytes(data) for record, data in replacements.items()}
    result = ShowFile.from_bytes(show._outer.replace_entries(entries))
    show._verify_replacement(result, entries)
    for diff in differences:
        again = read_fields(result, diff.section, diff.path, diff.field, diff.element)[0]["value"]
        raw = again["raw"] if isinstance(again, dict) else again
        if raw != diff.after:
            raise FormatError(f"Re-read did not verify {diff.section}/{diff.path}/{diff.field}")
    return result, tuple(differences)


@dataclass(frozen=True, slots=True)
class BlockCopy:
    section: str
    path: str


def copy_blocks(show: ShowFile, donor: ShowFile, blocks: Iterable[BlockCopy]) -> tuple[ShowFile, tuple[dict[str, Any], ...]]:
    """Copy whole collection instances (all their fields and children) from a donor show with an identical schema."""
    blocks = list(blocks)
    if not 1 <= len(blocks) <= MAX_BATCH:
        raise ValueError(f"A batch needs 1 to {MAX_BATCH} blocks")
    replacements: dict[Record, bytearray] = {}
    report: list[dict[str, Any]] = []
    claimed: dict[tuple[str, str], list[tuple[int, int]]] = {}
    for block in blocks:
        steps = _single(parse_path(block.path))
        if not steps:
            raise ValueError("Copying a whole section is not allowed; name a collection instance")
        source = _primary(_copies(donor, block.section))
        s_start, size = source.section.locate_block(steps)
        payload = source.container.data[s_start:s_start + size]
        changed = 0
        for copy in _copies(show, block.section):
            if copy.section.schema_md5 != source.section.schema_md5:
                raise FormatError(f"Donor schema for {block.section} differs from the target (other firmware or model)")
            start, own = copy.section.locate_block(steps)
            if own != size:
                raise FormatError("Block sizes differ between donor and target")
            taken = claimed.setdefault((block.section, copy.record.name), [])
            if any(start < b and a < start + size for a, b in taken):
                raise ValueError(f"Overlapping blocks in {block.section}/{block.path}")
            taken.append((start, start + size))
            old = copy.container.data[start:start + size]
            if old != payload:
                replacements.setdefault(copy.record, bytearray(copy.container.data))[start:start + size] = payload
                changed = sum(x != y for x, y in zip(old, payload))
        report.append({"section": block.section, "path": block.path, "bytes": size, "bytes_changed": changed,
                       "status": _area(block.section, block.path)})
    if not replacements:
        return show, tuple(report)
    entries = {record: bytes(data) for record, data in replacements.items()}
    result = ShowFile.from_bytes(show._outer.replace_entries(entries))
    show._verify_replacement(result, entries)
    return result, tuple(report)


# Output patch points (Processing section). Sources: see SOURCE_FAMILIES; anything else via {"kind": "raw", "code": n}.
OUTPUT_POINTS = {
    "omni_out": ("Processing", "Omni/OutputPort[{i}]/Patch"), "aes_out": ("Processing", "AES/OutputPort[{i}]/Patch"),
    "py_out": ("Processing", "PY/OutputPort[{i}]/Patch"), "usb_out": ("Processing", "USB/OutputPort[{i}]/Patch"),
    "dante_out": ("Processing", "Dante/OutputPort[{i}]/Patch"), "recorder_out": ("Processing", "Recorder/OutputPort[{i}]/Patch"),
}


def encode_source(source: dict[str, Any]) -> int:
    kind, port, point = source.get("kind"), source.get("port"), source.get("point")
    if kind == "unpatched":
        return 0
    if kind == "raw":
        code = source.get("code")
        if type(code) is not int or not 0 <= code <= 0xFFFFFFFF:
            raise ValueError("raw needs an integer code 0..4294967295")
        return code
    if kind == "stereo":
        if port not in STEREO_SOURCES:
            raise ValueError("stereo port: 1=ST A L, 2=ST A R, 3=ST B L, 4=ST B R")
        return STEREO_SOURCES[port]
    if kind in SOURCE_FAMILIES:
        base, count = SOURCE_FAMILIES[kind]
        if type(port) is not int or not 1 <= port <= count:
            raise ValueError(f"{kind} needs port 1-{count}")
        return base + port - 1
    if kind in MONITOR_FAMILIES:
        base, indices = MONITOR_FAMILIES[kind]
        if type(port) is not int or not 1 <= port <= len(indices):
            raise ValueError(f"{kind} needs port 1-{len(indices)}")
        return base + indices[port - 1]
    if kind in INSERT_FAMILIES or kind == "ins_st":
        if point not in tuple("ABCD"):
            raise ValueError(f"{kind} needs point A, B, C or D")
        if kind == "ins_st":
            base, table = INSERT_ST
            if port not in table:
                raise ValueError("ins_st port: 1=ST A L, 2=ST A R, 3=ST B L, 4=ST B R")
            return base + ("ABCD".index(point) << 12) + table[port]
        base, count = INSERT_FAMILIES[kind]
        if type(port) is not int or not 1 <= port <= count:
            raise ValueError(f"{kind} needs port 1-{count}")
        return base + ("ABCD".index(point) << 12) + port - 1
    if kind in INSERT_OTHER:
        base, table = INSERT_OTHER[kind]
        if port not in table:
            raise ValueError(f"{kind} port must be one of {', '.join(map(str, table))}")
        return base + table[port]
    known = ["unpatched", "stereo", "raw", *SOURCE_FAMILIES, *MONITOR_FAMILIES, *INSERT_FAMILIES, "ins_st", *INSERT_OTHER]
    raise ValueError(f"source.kind must be one of {', '.join(known)}")


def output_edit(point: str, port: int, source: dict[str, Any], count: dict[str, int]) -> FieldEdit:
    if point not in OUTPUT_POINTS:
        raise ValueError(f"Unknown output point {point!r}; use one of {', '.join(OUTPUT_POINTS)}")
    if type(port) is not int or not 1 <= port <= count[point]:
        raise ValueError(f"{point} port must be 1-{count[point]}")
    section, template = OUTPUT_POINTS[point]
    return FieldEdit(section, template.format(i=port - 1), "Source", encode_source(source))


def output_counts(show: ShowFile) -> dict[str, int]:
    return {point: _collection(_primary(_copies(show, section)).section,
                               _single(parse_path(template.format(i=0)))[:-1]).count
            for point, (section, template) in OUTPUT_POINTS.items()}

