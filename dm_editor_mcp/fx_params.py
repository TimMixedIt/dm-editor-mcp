"""Parameters of FX rack plug-ins, in the units DM Editor 2.0.0 shows.

A mounted FX module stores 64 unnamed integers (FX/Param/Bank/Value). Indices, scales and limits below were read from the
Editor (fixtures m95-m97, see docs/TESTING.md): test values written by the library and read off the panels, limits found
by turning the knobs to their stops and saving. Only the modules listed here are typed.

A value can be given as
- a number: what the Editor shows (s, ms, Hz, %, bpm). Frequencies and reverb times are stepped; the nearest step is stored;
- "Thru" for a filter that is off, a label for note values, true/false for tempo sync;
- {"raw": n}: the stored integer, inside the confirmed knob range.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, replace
from typing import Any

from .fields import FieldEdit, read_fields
from .rack import fx_occupancy
from .rack_params import Parameter, _choice, _linear, _switch, _table
from .showfile import ShowFile

THRU = "Thru"

# Preferred numbers R40; a stored frequency step i is 20 Hz * 10^(i/40), shown rounded to this series.
_R40 = (100, 106, 112, 118, 125, 132, 140, 150, 160, 170, 180, 190, 200, 212, 224, 236, 250, 265, 280, 300,
        315, 335, 355, 375, 400, 425, 450, 475, 500, 530, 560, 600, 630, 670, 710, 750, 800, 850, 900, 950)


def _hz(step: int) -> float:
    decade, index = divmod(step + 12, 40)  # step 0 = 20 Hz = 200 in the series
    return round(_R40[index] * 10 ** decade / 10, 1)


_REVERB_TIMES = tuple([round(0.3 + 0.1 * i, 1) for i in range(48)]  # 0.3 .. 5.0 s
                      + [5.5 + 0.5 * i for i in range(10)]          # 5.5 .. 10 s
                      + [11.0 + i for i in range(10)]               # 11 .. 20 s
                      + [25.0, 30.0])


@dataclass(frozen=True)
class _Stepped(Parameter):
    """A control with a fixed list of shown values per raw step; thru is the raw step that switches a filter off."""

    values: tuple[float, ...] = ()  # shown value of raw lo, lo+1, ...
    thru: int | None = None
    floor: int | None = None  # raw values from here up to lo are stored by the knob but shown as values[0]
    off: str = THRU  # the text shown at the thru step

    def describe(self) -> dict[str, Any]:
        out: dict[str, Any] = {"kind": self.kind, "unit": self.unit,
                               "raw_range": [min(x for x in (self.lo, self.thru, self.floor) if x is not None),
                                             max(x for x in (self.hi, self.thru) if x is not None)],
                               "range": [min(self.values), max(self.values)]}
        if self.thru is not None:
            out["thru" if self.off == THRU else "off"] = True if self.off == THRU else self.off
        return out

    def shown(self, raw: int) -> Any:
        if raw == self.thru:
            return self.off
        if self.floor is not None and self.floor <= raw < self.lo:
            return self.values[0]
        return self.values[raw - self.lo] if self.lo <= raw <= self.hi else None

    def raw(self, name: str, value: Any) -> int:
        if isinstance(value, dict):
            raw = value.get("raw")
            if set(value) != {"raw"} or type(raw) is not int or self.shown(raw) is None:
                raise ValueError(f"{name}: raw must be an integer in {self.describe()['raw_range']}")
            return raw
        if value == self.off and self.thru is not None:
            return self.thru
        low, high = min(self.values), max(self.values)  # some scales fall, like the EQ Q
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or not low <= value <= high:
            raise ValueError(f"{name} must be between {low} and {high} {self.unit}"
                             + (f' or "{self.off}"' if self.thru is not None else ""))
        return self.lo + min(range(len(self.values)), key=lambda i: abs(self.values[i] - value))


def _stepped(index: int, lo: int, values: list[float] | tuple[float, ...], unit: str, **extra: Any) -> _Stepped:
    return _Stepped(index, "steps", lo, lo + len(values) - 1, unit, values=tuple(values), **extra)


def _hpf(index: int) -> _Stepped:
    return _stepped(index, 1, [_hz(i) for i in range(1, 105)], "Hz", thru=0)  # 21.2 Hz .. 8 kHz


def _lpf(index: int) -> _Stepped:
    return _stepped(index, 16, [_hz(i) for i in range(16, 117)], "Hz", thru=117)  # 50 Hz .. 16 kHz


def _reverb(second: str, second_max: int) -> dict[str, Parameter]:
    return {
        "reverb_time_s": _stepped(0, 0, _REVERB_TIMES, "s"),
        second: _linear(1, 0, second_max, 1, unit=""),
        "pre_delay_ms": _predelay(2),
        # one R20 step per raw; the knob goes down to raw 10, but the Editor shows 1.00 kHz for everything below raw 34
        "high_damp_hz": _stepped(3, 34, [_hz(2 * i) for i in range(34, 61)], "Hz", floor=10),
        "high_ratio": _linear(4, 1, 10, 0.1, unit=""),
        "hpf_hz": _hpf(5),
        "lpf_hz": _lpf(6),
        "low_ratio": _linear(7, 1, 24, 0.1, unit=""),
        "mix_percent": _linear(8, 0, 100, 1, unit="%"),
    }


# Space Simulator room dimensions, raw 0..104; every value was read off the panel (m145a-d and m144).
_ROOM_M = tuple(float(x) for x in """
0.5 0.8 1.0 1.3 1.5 1.8 2.0 2.3 2.6 2.8 3.1 3.3 3.6 3.9 4.1 4.4 4.6 4.9 5.2 5.4 5.7 5.9 6.2 6.5 6.7 7.0 7.2 7.5 7.8 8.0
8.3 8.6 8.8 9.1 9.4 9.6 9.9 10.2 10.4 10.7 11.0 11.2 11.5 11.8 12.1 12.3 12.6 12.9 13.1 13.4 13.7 14.0 14.2 14.5 14.8
15.1 15.4 15.6 15.9 16.2 16.5 16.8 17.1 17.3 17.6 17.9 18.2 18.5 18.8 19.1 19.4 19.7 20.0 20.2 20.5 20.8 21.1 21.4 21.7
22.0 22.4 22.7 23.0 23.3 23.6 23.9 24.2 24.5 24.9 25.2 25.5 25.8 26.1 26.5 26.8 27.1 27.5 27.8 28.1 28.5 28.8 29.2 29.5
29.9 30.2
""".split())

# Early/reverb balance, raw 0..126: "E63>R" (early reflections only) .. "E=R" .. "E<R63" (reverb only).
_BALANCE = tuple("E=R" if i == 63 else f"E<R{i - 63}" if i > 63 else f"E{63 - i}>R" for i in range(127))


@dataclass(frozen=True)
class _Balance(Parameter):
    """A choice with 127 labels; the catalogue names the pattern instead of listing them."""

    def describe(self) -> dict[str, Any]:
        return {"kind": "balance", "raw_range": [0, 126], "values": '"E63>R" .. "E1>R", "E=R", "E<R1" .. "E<R63"'}


def _predelay(index: int) -> _Stepped:
    return _stepped(index, 0, [round(0.1 + i * 199.9 / 127, 1) for i in range(128)], "ms")


def _balance(index: int) -> _Balance:
    return _Balance(index, "choice", 0, len(_BALANCE) - 1, labels=_BALANCE)


def _late_reverb(low_ratio: Parameter) -> dict[str, Parameter]:
    """Rev. R3 and Rev. N2, which differ only in the low ratio."""
    return {
        "reverb_time_s": _stepped(0, 0, _REVERB_TIMES, "s"),
        "pre_delay_ms": _predelay(1),
        "high_ratio": _linear(2, 1, 10, 0.1, unit=""),
        "diffusion": _linear(3, 0, 10, 1, unit=""),
        "density": _linear(4, 0, 4, 1, unit=""),
        "hpf_hz": _hpf(5),
        "lpf_hz": _lpf(6),
        "er_delay_ms": _predelay(7),
        "er_balance": _balance(8),
        "fb_gain_percent": _linear(9, -99, 99, 1, unit="%"),
        "low_ratio": low_ratio,
        "mix_percent": _linear(11, 0, 100, 1, unit="%"),
    }


_R3 = _late_reverb(_linear(10, 1, 24, 0.1, unit=""))
# N2 steps in 0.05 up to 1.0 and in 0.1 above.
_N2 = _late_reverb(_stepped(10, 1, [round(0.05 * r + 0.05, 2) for r in range(1, 20)]
                            + [round((r - 9) / 10, 1) for r in range(20, 34)], ""))


def _early(*types: str) -> dict[str, Parameter]:
    """Early Ref., Gate Reverb and Reverse Gate, which differ only in the type list."""
    return {
        "type": _choice(0, *types),
        "room_size_m": _stepped(1, 0, [round(0.1 + i * 19.9 / 127, 1) for i in range(128)], "m"),
        "liveness": _linear(2, 0, 10, 1, unit=""),
        "initial_delay_ms": _predelay(3),
        "diffusion": _linear(4, 0, 10, 1, unit=""),
        "density": _linear(5, 0, 3, 1, unit=""),
        "fb_gain_percent": _linear(6, -99, 99, 1, unit="%"),
        "high_ratio": _linear(7, 1, 10, 0.1, unit=""),
        "hpf_hz": _hpf(8),
        "lpf_hz": _lpf(9),
        "low_ratio": _linear(10, 1, 10, 0.1, unit=""),
        "mix_percent": _linear(11, 0, 100, 1, unit="%"),
    }


_SPACE = {
    "reverb_time_s": _stepped(0, 0, _REVERB_TIMES, "s"),
    "width_m": _stepped(1, 0, _ROOM_M, "m"),
    "height_m": _stepped(2, 0, _ROOM_M, "m"),
    "depth_m": _stepped(3, 0, _ROOM_M, "m"),
    "wall_vary": _linear(4, 0, 30, 1, unit=""),
    "space_type": _choice(5, "Canyon", "White Room"),
    "initial_delay_ms": _predelay(6),
    "high_ratio": _linear(7, 1, 10, 0.1, unit=""),
    "diffusion": _linear(8, 0, 10, 1, unit=""),
    "density": _linear(9, 0, 4, 1, unit=""),
    "hpf_hz": _hpf(10),
    "lpf_hz": _lpf(11),
    "er_delay_ms": _predelay(12),
    "er_balance": _balance(13),
    "fb_gain_percent": _linear(14, -99, 99, 1, unit="%"),
    "mix_percent": _linear(15, 0, 100, 1, unit="%"),
}


NOTES = ("time", "1/32T", "1/16T", "1/16", "1/8T", "1/16D", "1/8", "1/4T", "1/8D", "1/4", "1/4D", "1/2", "1/2D", "1/1")

def _time(index: int, max_raw: int = 13500) -> Parameter:
    return _linear(index, 1, max_raw, 0.1, unit="ms")


def _percent(index: int, lo: int = -99, hi: int = 99) -> Parameter:
    return _linear(index, lo, hi, 1, unit="%")


def _delay_tail(first: int, *notes: str) -> dict[str, Parameter]:
    """Sync switch, one note value per delay time, tempo and mix, stored in that order."""
    return {
        "sync": _switch(first),
        **{name: _choice(first + 1 + i, *NOTES) for i, name in enumerate(notes)},
        "tempo_bpm": _linear(first + 1 + len(notes), 25, 300, 1, unit="bpm"),
        "mix_percent": _percent(first + 2 + len(notes), 0, 100),
    }


# The Editor stops the FB gain of Delay LCR and Cross Delay at +94 %.
_DELAY_LCR = {
    "delay_l_ms": _time(0),
    "delay_c_ms": _time(1),
    "delay_r_ms": _time(2),
    "fb_delay_ms": _time(3),
    "fb_gain_percent": _percent(4, -99, 94),
    "high_ratio": _linear(5, 1, 10, 0.1, unit=""),
    "hpf_hz": _hpf(6),
    "lpf_hz": _lpf(7),
    "level_l_percent": _percent(8, 0, 100),
    "level_c_percent": _percent(9, 0, 100),
    "level_r_percent": _percent(10, 0, 100),
    **_delay_tail(11, "note_l", "note_c", "note_r", "note_fb"),
}

_PING_PONG = {
    "delay_ms": _time(0, 16383),
    "fb_gain_percent": _percent(1),
    "high_ratio": _linear(2, 1, 10, 0.1, unit=""),
    "hpf_hz": _hpf(3),
    "lpf_hz": _lpf(4),
    **_delay_tail(5, "note"),
}

_CROSS = {
    "delay_l_to_r_ms": _time(0),
    "delay_r_to_l_ms": _time(1),
    "fb_gain_percent": _percent(2, -99, 94),
    "type": _choice(3, "R first", "L first", "L cross R", "R first 2", "L first 2"),
    "high_ratio": _linear(4, 1, 10, 0.1, unit=""),
    "hpf_hz": _hpf(5),
    "lpf_hz": _lpf(6),
    **_delay_tail(7, "note_l_to_r", "note_r_to_l"),
}

_ECHO = {
    "delay_l_ms": _time(0),
    "delay_r_ms": _time(1),
    "fb_delay_l_ms": _time(2),
    "fb_delay_r_ms": _time(3),
    "fb_gain_l_percent": _percent(4),
    "fb_gain_r_percent": _percent(5),
    "cross_fb_gain_percent": _percent(6),
    "high_ratio": _linear(7, 1, 10, 0.1, unit=""),
    "hpf_hz": _hpf(8),
    "lpf_hz": _lpf(9),
    **_delay_tail(10, "note_l", "note_r", "note_fb_l", "note_fb_r"),
}


# Modulation LFO frequency, raw 0..127; every value was read off the Rotary Speaker panels (m162a, m162b).
_LFO_HZ = tuple(float(x) for x in """
0.00 0.04 0.08 0.13 0.17 0.21 0.25 0.29 0.34 0.38 0.42 0.46 0.51 0.55 0.59 0.63 0.67 0.72 0.76 0.80 0.84 0.88 0.93 0.97
1.01 1.05 1.09 1.14 1.18 1.22 1.26 1.30 1.35 1.39 1.43 1.47 1.51 1.56 1.60 1.64 1.68 1.72 1.77 1.81 1.85 1.89 1.94 1.98
2.02 2.06 2.10 2.15 2.19 2.23 2.27 2.31 2.36 2.40 2.44 2.48 2.52 2.57 2.61 2.65 2.69 2.78 2.86 2.94 3.03 3.11 3.20 3.28
3.37 3.45 3.53 3.62 3.70 3.87 4.04 4.21 4.37 4.54 4.71 4.88 5.05 5.22 5.38 5.55 5.72 6.06 6.39 6.73 7.07 7.40 7.74 8.08
8.41 8.75 9.08 9.42 9.76 10.1 10.8 11.4 12.1 12.8 13.5 14.1 14.8 15.5 16.2 16.8 17.5 18.2 19.5 20.9 22.2 23.6 24.9 26.2
27.6 28.9 30.3 31.6 33.0 34.3 37.0 39.7
""".split())

# Modulation delay: 0.1 ms per step up to 10 ms, wider steps above.
_MOD_DELAY_MS = tuple(round(0.1 * i, 1) for i in range(101)) + (
    11.1, 12.2, 13.3, 14.4, 15.5, 17.1, 18.6, 20.2, 21.8, 23.3, 24.9, 26.5, 28.0, 29.6, 31.2, 32.8, 34.3, 35.9, 37.5,
    39.0, 40.6, 42.2, 43.7, 45.3, 46.9, 48.4, 50.0)

_EQ_Q = (10.0, 9.0, 8.0, 7.0, 6.3, 5.6, 5.0, 4.5, 4.0, 3.5, 3.2, 2.8, 2.5, 2.2, 2.0, 1.8, 1.6, 1.4, 1.2, 1.1, 1.0, 0.9,
         0.8, 0.7, 0.63, 0.56, 0.5, 0.45, 0.4, 0.35, 0.32, 0.28, 0.25, 0.22, 0.2, 0.18, 0.16, 0.14, 0.12, 0.11, 0.1)


def _lfo(index: int, lo: int = 0, hi: int = 127) -> _Stepped:
    return _stepped(index, lo, _LFO_HZ[lo:hi + 1], "Hz")


def _mod_delay(index: int) -> _Stepped:
    return _stepped(index, 0, _MOD_DELAY_MS, "ms")


def _gain(index: int) -> Parameter:
    return _linear(index, -24, 24, 0.5)


def _plain(index: int, lo: int = 0, hi: int = 100, step: float = 1, offset: float = 0.0) -> Parameter:
    return _linear(index, lo, hi, step, offset, unit="")


def _shelves(first: int) -> dict[str, Parameter]:
    """Low shelf and high shelf, four stored values in a row."""
    return {
        "low_shelf_hz": _stepped(first, 1, [_hz(i) for i in range(1, 105)], "Hz"),
        "low_shelf_gain_db": _gain(first + 1),
        "high_shelf_hz": _stepped(first + 2, 16, [_hz(i) for i in range(16, 117)], "Hz"),
        "high_shelf_gain_db": _gain(first + 3),
    }


def _three_band(first: int) -> dict[str, Parameter]:
    """Low shelf, one bell and high shelf, seven stored values in a row."""
    shelves = _shelves(0)
    return {
        "low_shelf_hz": replace(shelves["low_shelf_hz"], index=first),
        "low_shelf_gain_db": _gain(first + 1),
        "eq_hz": _stepped(first + 2, 28, [_hz(i) for i in range(28, 105)], "Hz"),
        "eq_gain_db": _gain(first + 3),
        "eq_q": _stepped(first + 4, 0, _EQ_Q, ""),
        "high_shelf_hz": replace(shelves["high_shelf_hz"], index=first + 5),
        "high_shelf_gain_db": _gain(first + 6),
    }


def _percent_up(index: int) -> Parameter:
    return _percent(index, 0, 100)


def _modulation(*middle: str) -> dict[str, Parameter]:
    """Chorus, Symphonic and Flanger: frequency, depths and delay, then sync, note, tempo and mix."""
    kinds = {"mod_delay_ms": _mod_delay, "fb_gain_percent": _percent}
    params = {"frequency_hz": _lfo(0)}
    for i, name in enumerate(middle, 1):
        params[name] = kinds.get(name, _percent_up)(i)
    return {**params, **_delay_tail(len(middle) + 1, "note")}


_G_CHORUS = {
    "frequency_hz": _lfo(0),
    "pm_depth_percent": _percent_up(1),
    "fb_gain_percent": _percent(2),
    "mod_delay_ms": _mod_delay(3),
    **_three_band(4),
    "input_mode": _choice(11, "Mono", "Stereo"),
    **_delay_tail(12, "note"),
}

# The Mod Delay of Classic Flanger follows its own curve and is not typed yet.
_CLASSIC_FLANGER = {
    "frequency_hz": _lfo(0),
    "depth_percent": _percent_up(1),
    "fb_gain_percent": _percent(3),
    "wave": _choice(4, "Triangle", "Sine", "Random"),
    "mod_phase_deg": _linear(5, 0, 16, 22.5, -180, unit="deg"),
    "high_ratio": _linear(6, 1, 10, 0.1, unit=""),
    "analog_feel": _plain(7, 0, 10),
    **{name: replace(p, index=p.index + 8) for name, p in _three_band(0).items()},
    **_delay_tail(15, "note"),
}

# Speed has its own curve (indices 0 and 10) and is not typed yet.
_VINTAGE_FLANGER = {
    "manual_percent": _percent_up(1),
    "depth_percent": _percent_up(2),
    "feedback_percent": _percent(3),
    "type": _plain(4, 0, 2, 1, 1),
    "spread": _plain(5),
    "sync": _switch(6),
    "note": _choice(7, *NOTES),
    "tempo_bpm": _linear(8, 25, 300, 1, unit="bpm"),
    "mix_percent": _percent_up(9),
    "on": _switch(11),
}

_PHASER = {
    "frequency_hz": _lfo(0),
    "depth_percent": _percent_up(1),
    "fb_gain_percent": _percent(2),
    "stage": _plain(3, 3, 11),
    "hpf_hz": _hpf(4),
    "lpf_hz": _lpf(5),
    **_delay_tail(6, "note"),
}

# Attack and release (indices 3 and 4) follow their own curves and are not typed yet.
_DYNA_PHASER = {
    "sensitivity": _plain(0),
    "fb_gain_percent": _percent(1),
    "stage": _plain(2, 4, 6),
    "direction": _choice(5, "Up", "Down"),
    "level_offset": _plain(6),
    **_shelves(7),
    "mix_percent": _percent_up(11),
}


def _voice(first: int, number: int) -> dict[str, Parameter]:
    delays = [round(0.1 + i * 399.9 / 127, 1) for i in range(128)]
    return {
        f"pitch_{number}": _plain(first, -24, 24),
        f"fine_{number}": _plain(first + 1, -50, 50),
        f"level_{number}": _plain(first + 2),
        f"pan_{number}": _plain(first + 3, 0, 126, 1, -63),  # -63 = L63, 63 = R63
        f"delay_{number}_ms": _stepped(first + 4, 0, delays, "ms"),
        f"fb_gain_{number}_percent": _percent(first + 5),
    }


_DUAL_PITCH = {**_voice(0, 1), **_voice(6, 2), **_delay_tail(12, "note_1", "note_2")}

_TREMOLO = {
    "frequency_hz": _lfo(0),
    "am_depth_percent": _percent_up(1),
    "pm_depth_percent": _percent_up(2),
    "lfo_diff_deg": _linear(3, 0, 120, 3, -180, unit="deg"),
    **_three_band(4),
    "input_mode": _choice(11, "Mono", "Stereo"),
    **_delay_tail(12, "note"),
}

_AUTO_PAN = {
    "frequency_hz": _lfo(0),
    "lr_depth_percent": _percent_up(1),
    "fr_depth_percent": _percent_up(2),
    "pan_direction": _choice(3, "L<>R", "L>>R", "L<<R", "L Turn", "R Turn", "L/R"),
    "pan_curve": _plain(4, 0, 28),
    **_three_band(5),
    "input_mode": _choice(12, "Mono", "Stereo"),
    **_delay_tail(13, "note"),
}

# The fast speeds start where the slow ones end.
_ROTARY = {
    "rotor_slow_hz": _lfo(0, 0, 63),
    "horn_slow_hz": _lfo(1, 0, 63),
    "rotor_fast_hz": _lfo(2, 64, 127),
    "horn_fast_hz": _lfo(3, 64, 127),
    "accel_rotor": _plain(4),
    "accel_horn": _plain(5),
    "drive_rotor": _plain(6),
    "drive_horn": _plain(7),
    "rotor_horn_balance": _plain(8, 0, 126, 1, -63),  # -63 = R63, 63 = H63
    **_shelves(9),
    "mic_angle_deg": _linear(13, 0, 60, 3, unit="deg"),
    "speed": _choice(14, "Slow", "Fast"),
    "mix_percent": _percent_up(15),
}


# Attack (ms) and release (ms) steps of Comp Distortion and MBC3. Comp Distortion stops at 40 ms and 680 ms.
_ATTACK_MS = (*range(1, 11), 12, 14, 16, 18, 20, 23, 26, 30, 35, 40, 50, 60, 70, 80, 100, 120, 140, 160, 180, 200)
_RELEASE_MS = (10, 15, 25, 35, 45, 55, 65, 75, 85, 100, 115, 140, 170, 230, 340, 680, 850, 1000, 1200, 1500, 1700,
               2000, 2400, 3000)
_RATIOS = (1.0, 1.5, 2.0, 3.0, 5.0, 7.0, 10.0, 20.0)

# Low band gain: 3 dB steps from -60 dB (raw 1) up to -24 dB (raw 13), 1 dB steps above; raw 0 is off.
_MBC_GAIN_DB = tuple(-63 + 3 * r for r in range(1, 14)) + tuple(r - 37 for r in range(14, 56))


def _analog_delay(times: dict[int, float], lowest: int, *styles: str) -> dict[str, Parameter]:
    """The delay time follows its own curve: only the readouts seen in the Editor are known."""
    return {
        "delay_ms": _table(0, 127, times, "ms"),
        "feedback_percent": _percent(1, lowest, 94),
        "input": _plain(2),
        "style": _choice(3, *styles),
        "mix_percent": _percent_up(4),
        "sync": _switch(5),
        "note": _choice(6, *NOTES),
        "tempo_bpm": _linear(7, 25, 300, 1, unit="bpm"),
    }


def _mbc3() -> dict[str, Parameter]:
    params: dict[str, Parameter] = {}
    for first, band in ((0, "low"), (4, "mid"), (8, "high")):
        params[f"{band}_attack_ms"] = _stepped(first, 0, _ATTACK_MS, "ms")
        params[f"{band}_threshold_db"] = _linear(first + 1, -54, -6, 1)
        params[f"{band}_ratio"] = _stepped(first + 2, 0, _RATIOS, "")
        params[f"{band}_gain_db"] = _stepped(first + 3, 1, _MBC_GAIN_DB, "dB", thru=0, off="-inf")
    crossover = [_hz(i) for i in range(13, 121)]  # 42.5 Hz .. 20 kHz
    return {
        **params,
        "crossover_low_hz": _stepped(12, 17, crossover, "Hz"),
        "crossover_high_hz": _stepped(13, 17, crossover, "Hz"),
        "release_ms": _stepped(14, 0, _RELEASE_MS, "ms"),
        # the knob stops at raw 50, which the Editor shows like raw 49
        "main_gain_db": _stepped(15, 31, [*range(-6, 13), 12], "dB"),
        "mix_percent": _percent_up(16),
    }


_ISOLATOR = {
    "low_level": _plain(0, -63, 63),
    "mid_level": _plain(1, -63, 63),
    "high_level": _plain(2, -63, 63),
    "low_mute": _switch(3),
    "mid_mute": _switch(4),
    "high_mute": _switch(5),
    "crossover_low_hz": _stepped(6, 26, [_hz(i) for i in range(26, 96)], "Hz"),  # 90 Hz .. 4.75 kHz
    "crossover_high_hz": _stepped(7, 26, [_hz(i) for i in range(26, 117)], "Hz"),  # 90 Hz .. 16 kHz
    "mix_percent": _percent_up(8),
}

_AMP = {
    "drive": _plain(0),
    "type": _choice(1, "Transistor", "VNTG Tube", "DST 1", "DST 2", "Fuzz"),
    "speaker": _choice(2, "Flat", "Stack", "Combo", "Twin", "Radio", "Megaphone"),
    "presence": _plain(3, 0, 20),
    "output": _plain(4),
    "mix_percent": _percent_up(5),
}

_COMP_DISTORTION = {
    "attack_ms": _stepped(0, 0, _ATTACK_MS[:20], "ms"),
    "release_ms": _stepped(1, 0, _RELEASE_MS[:16], "ms"),
    "threshold_db": _linear(2, -48, -6, 1),
    "ratio": _stepped(3, 0, _RATIOS, ""),
    "drive": _plain(4),
    "edge": _plain(5),
    "output": _plain(6),
    "lpf_hz": _stepped(7, 68, [_hz(i) for i in range(68, 117)], "Hz", thru=117),  # 1 kHz .. 16 kHz
    **{name: replace(p, index=p.index + 8) for name, p in _three_band(0).items()
       if not name.startswith("high_shelf")},
    "mix_percent": _percent_up(13),
}

_DYNA_FILTER = {
    "type": _choice(0, "LPF(12dB)", "LPF(18dB)", "LPF(24dB)", "HPF", "BPF", "BEF"),
    "sensitivity": _plain(1),
    "level_offset": _plain(2),
    "resonance": _plain(3, -16, 111),
    "attack_ms": _table(4, 127, {0: 0.3, 127: 227.0}, "ms"),
    "release_ms": _table(5, 127, {0: 2.6, 64: 369.0, 127: 2171.0}, "ms"),
    "direction": _choice(6, "Up", "Down"),
    "low_shelf_hz": _stepped(7, 1, [_hz(i) for i in range(1, 105)], "Hz"),
    "low_shelf_gain_db": _linear(8, -12, 12, 0.5),
    "high_shelf_hz": _stepped(9, 16, [_hz(i) for i in range(16, 117)], "Hz"),
    "high_shelf_gain_db": _linear(10, -12, 12, 0.5),
    "mix_percent": _percent_up(11),
}

_RING_MOD = {
    "osc_coarse_hz": _table(0, 127, {0: 0.5, 80: 368.0, 98: 1000.0, 127: 5000.0}, "Hz"),
    "osc_fine": _plain(1),
    "frequency_hz": _lfo(2),
    "depth_percent": _percent_up(3),
    "wave": _choice(4, "Triangle", "Sine"),
    "hpf_hz": _hpf(5),
    "lpf_hz": _lpf(6),
    **_shelves(7),
    "mix_percent": _percent_up(11),
}

_DYNA_RING_MOD = {
    "sensitivity": _plain(0),
    "attack_ms": _table(1, 127, {0: 0.3}, "ms"),
    "release_ms": _table(2, 127, {64: 369.0}, "ms"),
    "direction": _choice(3, "Up", "Down"),
    "level_offset": _plain(4),
    "hpf_hz": _hpf(5),
    "lpf_hz": _lpf(6),
    **_shelves(7),
    "mix_percent": _percent_up(11),
}

# Speed follows its own curve; the Editor keeps index 12 equal to it. Values below raw 100 were never verified.
_VINTAGE_WAH = {
    "speed_hz": replace(_table(0, 254, {100: 0.82, 138: 1.808}, "Hz"), lo=100, also=(12,)),
    "bottom": _plain(1),
    "top": _plain(2),
    "resonance_offset": _linear(3, -24, 24, 0.5, unit=""),
    "wave": _choice(4, "Sine", "Tri"),
    "type": _choice(5, "High", "Low", "Mid", "Bass"),
    "drive_db": _linear(6, 0, 80, 0.5),
    "output_db": _linear(7, -40, 20, 0.5),
    "sync": _switch(8),
    "note": _choice(9, *NOTES),
    "tempo_bpm": _linear(10, 25, 300, 1, unit="bpm"),
    "mix_percent": _percent_up(11),
}


MODULES: dict[str, dict[str, Parameter]] = {
    "An. Delay Modern": _analog_delay({0: 50.0, 40: 128.5, 67: 242.9, 127: 999.9}, -99,
                                      "URBAN", "DUB", "NARROW", "SOFT", "DARK"),
    "An. Delay Retro": _analog_delay({0: 25.0, 45: 85.4, 83: 240.8, 127: 800.0}, -94,
                                     "MELLOW", "DUB", "NARROW", "SOFT", "DARK"),
    "MBC3": _mbc3(),
    "Isolator": _ISOLATOR,
    "Amp Simulator": _AMP,
    "Comp Distortion": _COMP_DISTORTION,
    "Dyna. Filter": _DYNA_FILTER,
    "Ring Mod.": _RING_MOD,
    "Dyna. Ring Mod.": _DYNA_RING_MOD,
    "Vintage Wah": _VINTAGE_WAH,
    "Rev. HD Hall": _reverb("room_size", 4),
    "Rev. HD Plate": _reverb("plate_type", 2),
    "Rev. HD Room": _reverb("room_size", 4),
    "Rev. R3 Hall": _R3,
    "Rev. R3 Plate": _R3,
    "Rev. R3 Room": _R3,
    "Rev. N2 Hall": _N2,
    "Rev. N2 Room": _N2,
    "Rev. N2 Stage": _N2,
    "Early Ref.": _early("S-Hall", "L-Hall", "Random", "Reverse", "Plate", "Spring"),
    "Gate Reverb": _early("Type-A", "Type-B"),
    "Reverse Gate": _early("Type-A", "Type-B"),
    "Space Simulator": _SPACE,
    "Delay LCR": _DELAY_LCR,
    "Ping Pong Delay": _PING_PONG,
    "Cross Delay": _CROSS,
    "Echo": _ECHO,
    "Chorus": _modulation("am_depth_percent", "pm_depth_percent", "mod_delay_ms"),
    "G Chorus": _G_CHORUS,
    "Symphonic": _modulation("depth_percent", "mod_delay_ms"),
    "Flanger": _modulation("depth_percent", "mod_delay_ms", "fb_gain_percent"),
    "Classic Flanger": _CLASSIC_FLANGER,
    "Vintage Flanger": _VINTAGE_FLANGER,
    "Phaser": _PHASER,
    "Dyna. Phaser": _DYNA_PHASER,
    "Dual Pitch": _DUAL_PITCH,
    "Tremolo": _TREMOLO,
    "Auto Pan": _AUTO_PAN,
    "Rotary Speaker": _ROTARY,
    # With sync on, the note value sets the time; note "time" keeps delay_ms.
    "Mono Delay": {
        "delay_ms": _linear(0, 1, 27000, 0.1, unit="ms"),
        "feedback_percent": _linear(1, -99, 99, 1, unit="%"),
        "high_ratio": _linear(2, 1, 10, 0.1, unit=""),
        "hpf_hz": _hpf(3),
        "lpf_hz": _lpf(4),
        "sync": _switch(5),
        "note": _choice(6, *NOTES),
        "tempo_bpm": _linear(7, 25, 300, 1, unit="bpm"),
        "mix_percent": _linear(8, 0, 100, 1, unit="%"),
    },
    "Stereo Delay": {
        "delay_l_ms": _linear(0, 1, 13500, 0.1, unit="ms"),
        "delay_r_ms": _linear(1, 1, 13500, 0.1, unit="ms"),
        "feedback_l_percent": _linear(2, -99, 99, 1, unit="%"),
        "feedback_r_percent": _linear(3, -99, 99, 1, unit="%"),
        "high_ratio": _linear(4, 1, 10, 0.1, unit=""),
        "hpf_hz": _hpf(5),
        "lpf_hz": _lpf(6),
        "sync": _switch(7),
        "note_l": _choice(8, *NOTES),
        "note_r": _choice(9, *NOTES),
        "tempo_bpm": _linear(10, 25, 300, 1, unit="bpm"),
        "mix_percent": _linear(11, 0, 100, 1, unit="%"),
    },
}


def catalog() -> dict[str, dict[str, Any]]:
    return {module: {name: p.describe() for name, p in params.items()} for module, params in MODULES.items()}


def _mounted(show: ShowFile, slot: int) -> tuple[str, dict[str, Parameter]]:
    if slot not in {s for s, _, _ in fx_occupancy(show)}:
        raise ValueError(f"No FX module starts at FX{slot} (use get_fx; stereo modules start at their first slot)")
    library = read_fields(show, "FX", f"FX[{slot - 1}]/Param", "LibraryName")[0]["value"]
    if library not in MODULES:
        raise ValueError(f"Parameters of {library!r} are not typed yet. Supported: {', '.join(MODULES)}")
    return library, MODULES[library]


def read(show: ShowFile, slot: int) -> dict[str, Any]:
    library, params = _mounted(show, slot)
    values = {p.index: read_fields(show, "FX", f"FX[{slot - 1}]/Param/Bank", "Value", p.index)[0]["value"] for p in params.values()}
    return {"slot": slot, "module": library,
            "parameters": {name: {"value": p.shown(values[p.index]), "raw": values[p.index]} for name, p in params.items()}}


def edits(show: ShowFile, settings: list[dict[str, Any]]) -> tuple[list[FieldEdit], list[dict[str, Any]]]:
    """Validated edits. item = {slot, parameters: {name: value}}."""
    result: list[FieldEdit] = []
    summary: list[dict[str, Any]] = []
    seen: set[int] = set()
    for item in settings:
        slot = item["slot"]
        library, params = _mounted(show, slot)
        if slot in seen:
            raise ValueError(f"FX{slot} appears twice")
        seen.add(slot)
        if not item["parameters"]:
            raise ValueError("No parameter given")
        if "tempo_bpm" in item["parameters"]:
            assigned = read_fields(show, "FX", f"FX[{slot - 1}]/Param", "TempoAssign")[0]["value"]
            if 1 <= assigned <= 4:
                raise ValueError(f"FX{slot} follows Tap Tempo {assigned}: set it with apply_tap_tempo, "
                                 "or unassign it with apply_plugin_switches first")
        applied = {}
        for name, value in item["parameters"].items():
            if name not in params:
                raise ValueError(f"{library} has no parameter {name!r}. Parameters: {', '.join(params)}")
            p = params[name]
            raw = p.raw(name, value)
            result.extend(FieldEdit("FX", f"FX[{slot - 1}]/Param/Bank", "Value", v, i) for i, v in p.writes(raw))
            applied[name] = {"value": p.shown(raw), "raw": raw}
        summary.append({"slot": slot, "module": library, "parameters": applied})
    if not result:
        raise ValueError("No parameter given")
    return result, summary
