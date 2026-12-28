"""Polarity, digital gain, channel delay and delay point of input channels 1-120, and the Delay Scale of the console.

Fields in section Mixing, read from a DM Editor 2.0.0 file (m77): InputChannel[n]/Input Phase and Gain (0.01 dB, the
Editor shows -96.0..+24.0), InputChannel[n]/Delay On and Time (microseconds, the Editor shows 0.00..1000.0 ms).
In a stereo pair the channel flags GainGang and DelayGang make the Editor apply gain, delay on and delay time to the
partner as well; polarity is not ganged. The Editor keeps an existing offset between two ganged channels, which is not
reproduced here: a ganged value is mirrored only while both channels hold the same value.
The delay point is InputChannel[n]/Delay/Insert/Point (m430); the Editor couples it on a stereo pair even with DelayGang off
(m443). Only input channels have a choice in the Editor. The Delay Scale is ConsoleSetup/Delay/Scale and Frame (m430-m439): a display unit, delay times stay in ms.
"""

from __future__ import annotations

from typing import Any

from .fields import FieldEdit, read_fields
from .showfile import ShowFile

SECTION = "Mixing"
CHANNELS = 120
GAIN_DB = (-96.0, 24.0)
DELAY_MS = (0.0, 1000.0)
DELAY_POINTS = {"PRE_FILTER": 30, "PRE_DYN1": 60, "PRE_FADER": 100, "POST_FADER": 110}
SCALES = {"meter": 0, "feet": 1, "sample": 2, "msec": 3, "frame": 4}
FRAME_RATES = {"30": 0, "29.97": 2, "25": 4, "24": 5, "60": 6, "59.94": 7, "50": 8}  # 1 and 3 were never written by the Editor
PAIR_RELATION = {128: 1, 1: -1}  # Signal Relation of the left/right channel -> offset of the partner
ALLOWED = {"channel", "polarity", "gain_db", "delay_on", "delay_ms", "delay_point"}
# item key -> (collection, field, gang flag)
FIELDS = {"polarity": ("Input", "Phase", None), "gain_db": ("Input", "Gain", "GainGang"),
          "delay_on": ("Delay", "On", "DelayGang"), "delay_ms": ("Delay", "Time", "DelayGang"),
          "delay_point": ("Delay/Insert", "Point", None)}
PAIRED = ("delay_point",)  # coupled on every stereo pair, with or without DelayGang (m443)


def _channel(number: Any) -> int:
    if type(number) is not int or not 1 <= number <= CHANNELS:
        raise ValueError(f"channel must be 1-{CHANNELS}")
    return number


def _stepped(key: str, value: Any, limits: tuple[float, float], per_unit: int, raw_step: int) -> int:
    """value in the Editor's display unit -> raw units, only on the Editor's grid."""
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not limits[0] <= value <= limits[1]:
        raise ValueError(f"{key} must be between {limits[0]} and {limits[1]}")
    raw = round(value * per_unit)
    if abs(value * per_unit - raw) > 1e-6 or raw % raw_step:
        raise ValueError(f"{key} must be a multiple of {raw_step / per_unit:g}")
    return raw


def _raw(key: str, value: Any) -> int:
    if key in ("polarity", "delay_on"):
        if type(value) is not bool:
            raise ValueError(f"{key} must be true or false")
        return int(value)
    if key == "delay_point":
        if value not in DELAY_POINTS:
            raise ValueError(f"delay_point must be one of {', '.join(DELAY_POINTS)}")
        return DELAY_POINTS[value]
    if key == "gain_db":
        return _stepped(key, value, GAIN_DB, 100, 10)
    return _stepped(key, value, DELAY_MS, 1000, 10)


def _read(show: ShowFile, channel: int, path: str, field: str) -> Any:
    steps = f"InputChannel[{channel - 1}]/{path}".rstrip("/")
    return read_fields(show, SECTION, steps, field)[0]["value"]


def _partner(show: ShowFile, channel: int) -> int | None:
    offset = PAIR_RELATION.get(_read(show, channel, "Signal", "Relation"))
    return None if offset is None else channel + offset


def edits(show: ShowFile, items: list[dict[str, Any]]) -> list[FieldEdit]:
    """item = {channel, polarity?, gain_db? (-96..24, step 0.1), delay_on?, delay_ms? (0..1000, step 0.01), delay_point?}; only given fields change.
    Ganged values of a stereo pair are also written to the partner, unless the partner is given its own value;
    delay_point is always shared by a stereo pair."""
    if not items:
        raise ValueError("No channel given")
    wanted: dict[tuple[int, str], int] = {}
    for item in items:
        unknown = set(item) - ALLOWED
        if unknown:
            raise ValueError(f"Unknown keys: {', '.join(sorted(unknown))}")
        channel = _channel(item.get("channel"))
        given = [key for key in FIELDS if item.get(key) is not None]
        if not given:
            raise ValueError("Give at least one setting for each channel")
        for key in given:
            if (channel, key) in wanted:
                raise ValueError(f"Repeated {key} for CH {channel}")
            wanted[channel, key] = _raw(key, item[key])
    mirrored: dict[tuple[int, str], int] = {}
    for (channel, key), value in wanted.items():
        collection, field, gang = FIELDS[key]
        partner = _partner(show, channel) if gang or key in PAIRED else None
        if partner is not None and key in PAIRED:
            if wanted.get((partner, key), value) != value:
                raise ValueError(f"CH {channel} and CH {partner} are a stereo pair and share one {key}")
            if (partner, key) not in wanted:
                mirrored[partner, key] = value
            continue
        if partner is None or (partner, key) in wanted or not _read(show, channel, "", gang):
            continue
        if _read(show, channel, collection, field) != _read(show, partner, collection, field):
            raise ValueError(f"CH {channel} and CH {partner} are ganged but differ in {key}; give {key} for both channels")
        mirrored[partner, key] = value
    return [FieldEdit(SECTION, f"InputChannel[{channel - 1}]/{FIELDS[key][0]}", FIELDS[key][1], value)
            for (channel, key), value in {**wanted, **mirrored}.items()]


def mirrored(show: ShowFile, edits: list[FieldEdit]) -> list[FieldEdit]:
    """Channel edits plus the same value on the stereo partner, as the Editor does for EQ, dynamics and sends
    (m102/m103). A field the caller sets on the partner keeps the caller's value."""
    given = {(edit.section, edit.path, edit.field, edit.element) for edit in edits}
    partners: dict[int, int | None] = {}
    out = list(edits)
    for edit in edits:
        head, bracket, tail = edit.path.partition("]")
        if not (bracket and head.startswith("InputChannel[")):
            continue
        channel = int(head.removeprefix("InputChannel[")) + 1
        if channel not in partners:
            partners[channel] = _partner(show, channel)
        if partners[channel] is None:
            continue
        path = f"InputChannel[{partners[channel] - 1}]{tail}"
        if (edit.section, path, edit.field, edit.element) not in given:
            out.append(FieldEdit(edit.section, path, edit.field, edit.value, edit.element))
    return out


def settings(show: ShowFile, channel: int | None = None) -> list[dict[str, Any]]:
    """Polarity, gain, delay and delay point of one channel, or of all when channel is None; partner is the other channel of a stereo pair."""
    span = f"InputChannel[{_channel(channel) - 1}]" if channel is not None else f"InputChannel[0:{CHANNELS}]"
    rd = lambda path, field: [row["value"] for row in read_fields(show, SECTION, f"{span}{path}", field)]
    phase, gain, on, time = rd("/Input", "Phase"), rd("/Input", "Gain"), rd("/Delay", "On"), rd("/Delay", "Time")
    point = rd("/Delay/Insert", "Point")
    points = {code: name for name, code in DELAY_POINTS.items()}
    relation, gain_gang, delay_gang = rd("/Signal", "Relation"), rd("", "GainGang"), rd("", "DelayGang")
    first = channel if channel is not None else 1
    rows = []
    for i in range(len(phase)):
        offset = PAIR_RELATION.get(relation[i])
        rows.append({"channel": first + i, "polarity": bool(phase[i]), "gain_db": gain[i] / 100, "delay_on": bool(on[i]),
                     "delay_ms": time[i] / 1000, "delay_point": points.get(point[i], point[i]), "partner": None if offset is None else first + i + offset,
                     "gain_gang": bool(gain_gang[i]), "delay_gang": bool(delay_gang[i])})
    return rows


def delay_scale(show: ShowFile) -> dict[str, Any]:
    """Delay Scale of the console; frame_rate is the stored rate, which the Editor uses only with scale "frame"."""
    scale, frame = (read_fields(show, "ConsoleSetup", "Delay", name)[0]["value"] for name in ("Scale", "Frame"))
    return {"scale": next((n for n, c in SCALES.items() if c == scale), scale),
            "frame_rate": next((n for n, c in FRAME_RATES.items() if c == frame), frame)}


def delay_scale_edits(show: ShowFile, scale: str | None = None, frame_rate: str | None = None) -> list[FieldEdit]:
    """Set the display unit of delay times. A frame rate can only be chosen with scale "frame", as in the Editor."""
    if scale is None and frame_rate is None:
        raise ValueError("Give scale or frame_rate")
    if scale is not None and scale not in SCALES:
        raise ValueError(f"scale must be one of {', '.join(SCALES)}")
    out = [] if scale is None else [FieldEdit("ConsoleSetup", "Delay", "Scale", SCALES[scale])]
    if frame_rate is not None:
        if frame_rate not in FRAME_RATES:
            raise ValueError(f"frame_rate must be one of {', '.join(FRAME_RATES)}")
        if (scale or delay_scale(show)["scale"]) != "frame":
            raise ValueError('frame_rate needs scale "frame"')
        out.append(FieldEdit("ConsoleSetup", "Delay", "Frame", FRAME_RATES[frame_rate]))
    return out
