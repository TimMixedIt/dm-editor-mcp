"""Parameters of Premium Rack plug-ins, in the units DM Editor 2.0.0 shows.

A mounted module stores 64 unnamed integers per side (PremiumRack2/PlugIn/LR/Parameter/Value). Names, scales and limits
below were read from the Editor (fixtures m80 onwards, see docs/TESTING.md): test values written by the library and read off
the panels, limits found by turning the knobs to their stops and saving. Only the modules listed here are typed.

A value can be given as
- a number: what the Editor shows (dB, ms, Hz, ratio). Nonlinear controls only accept the values actually observed;
- {"raw": n}: the stored integer, inside the confirmed knob range;
- a string or bool for switches and selectors.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Callable

from .fields import FieldEdit, read_fields
from .rack import USABLE_RACKS, _block, _check
from .showfile import ShowFile


@dataclass(frozen=True)
class Parameter:
    index: int
    kind: str  # switch | choice | linear | table | frequency
    lo: int = 0
    hi: int = 1
    unit: str = ""
    step: float = 1.0  # linear: shown value per raw step
    offset: float = 0.0  # linear: shown value at raw 0
    labels: tuple[str, ...] = ()  # choice
    points: dict[int, float] = field(default_factory=dict)  # table: raw -> shown value, as observed
    linear_from: int | None = None  # table: from this raw up, shown = offset + raw * step
    also: tuple[int, ...] = ()  # further fields the Editor keeps equal to this one

    def describe(self) -> dict[str, Any]:
        out: dict[str, Any] = {"kind": self.kind}
        if self.unit:
            out["unit"] = self.unit
        if self.kind == "choice":
            out["values"] = list(self.labels)
        elif self.kind != "switch":
            out["raw_range"] = [self.lo, self.hi]
            if self.kind == "linear":
                out["range"] = sorted([self.shown(self.lo), self.shown(self.hi)])
                out["step"] = abs(self.step)
            elif self.kind == "frequency":
                out["range"] = [20.0, 20000.0]
            else:
                out["observed"] = {str(raw): value for raw, value in sorted(self.points.items())}
                if self.linear_from is not None:
                    out["linear_range"] = [self.shown(self.linear_from), self.shown(self.hi)]
        return out

    def writes(self, raw: int) -> list[tuple[int, int]]:
        """(field index, stored integer) pairs that setting this control to `raw` changes."""
        return [(i, raw) for i in (self.index, *self.also)]

    def shown(self, raw: int) -> Any:
        """The Editor's display for a stored value; None where it was never observed."""
        if self.kind == "switch":
            return bool(raw)
        if self.kind == "choice":
            return self.labels[raw] if 0 <= raw < len(self.labels) else None
        if not self.lo <= raw <= self.hi:
            return None
        if self.kind == "linear":
            return round(self.offset + raw * self.step, 3)
        if self.kind == "frequency":  # the Editor rounds to preferred numbers, within 0.6 %
            value = 20 * 10 ** (raw / 160)
            return round(value, 2 - int(math.floor(math.log10(value))))
        if raw in self.points:
            return self.points[raw]
        if self.linear_from is not None and raw >= self.linear_from:
            return round(self.offset + raw * self.step, 3)
        return None

    def raw(self, name: str, value: Any) -> int:
        if self.kind == "switch":
            if type(value) is not bool:
                raise ValueError(f"{name} must be true or false")
            return int(value)
        if self.kind == "choice":
            if value not in self.labels:
                raise ValueError(f"{name} must be one of {', '.join(self.labels)}")
            return self.labels.index(value)
        if isinstance(value, dict):
            raw = value.get("raw")
            if set(value) != {"raw"} or type(raw) is not int or not self.lo <= raw <= self.hi:
                raise ValueError(f"{name}: raw must be an integer {self.lo}-{self.hi}")
            return raw
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
            raise ValueError(f"{name} must be a number or {{'raw': n}}")
        if self.kind == "linear":
            low, high = sorted([self.shown(self.lo), self.shown(self.hi)])
            if not low <= value <= high:
                raise ValueError(f"{name} must be between {low} and {high} {self.unit}".rstrip())
            return round((value - self.offset) / self.step)
        if self.kind == "frequency":
            if not 20 <= value <= 20000:
                raise ValueError(f"{name} must be between 20 and 20000 Hz")
            return round(160 * math.log10(value / 20))
        for raw, shown in self.points.items():
            if abs(shown - value) < 1e-9:
                return raw
        if self.linear_from is not None and self.shown(self.linear_from) <= value <= self.shown(self.hi):
            return round((value - self.offset) / self.step)
        raise ValueError(f"{name}: {value} was not observed in the Editor. Use one of {sorted(self.points.values())}"
                         + (f", a value in {[self.shown(self.linear_from), self.shown(self.hi)]}" if self.linear_from is not None else "")
                         + f" or {{'raw': {self.lo}-{self.hi}}}")


def _switch(index: int) -> Parameter:
    return Parameter(index, "switch")


def _choice(index: int, *labels: str) -> Parameter:
    return Parameter(index, "choice", 0, len(labels) - 1, labels=labels)


def _linear(index: int, lo: int, hi: int, step: float, offset: float = 0.0, unit: str = "dB") -> Parameter:
    return Parameter(index, "linear", lo, hi, unit, step, offset)


def _table(index: int, hi: int, points: dict[int, float], unit: str = "", **linear: Any) -> Parameter:
    return Parameter(index, "table", 0, hi, unit, points=points, **linear)


# Ratio of a DynamicEQ / DynamicEQ4 band: below raw 50 it cuts (x:1), above it boosts (1:x, linear).
# Both tables were read value by value from DM Editor 2.0.0 (m244-dyneq-table).
_DYN_RATIO = (  # raw 0-49
    "∞:1", "114:1", "56.3:1", "37.0:1", "27.3:1", "21.5:1", "17.7:1", "14.9:1", "12.8:1", "11.2:1",
    "10.0:1", "8.9:1", "8.0:1", "7.3:1", "6.7:1", "6.1:1", "5.7:1", "5.2:1", "4.9:1", "4.5:1",
    "4.2:1", "4.0:1", "3.7:1", "3.5:1", "3.3:1", "3.1:1", "2.9:1", "2.7:1", "2.5:1", "2.4:1",
    "2.2:1", "2.1:1", "2.0:1", "1.87:1", "1.78:1", "1.70:1", "1.62:1", "1.55:1", "1.49:1", "1.43:1",
    "1.38:1", "1.33:1", "1.28:1", "1.24:1", "1.20:1", "1.16:1", "1.12:1", "1.09:1", "1.06:1", "1.03:1",
)
_Q = dict(enumerate((  # raw 0-74
    15.0, 14.4, 13.8, 13.1, 12.6, 12.0, 11.4, 10.9, 10.4, 10.0,
    9.5, 9.1, 8.7, 8.3, 7.9, 7.6, 7.2, 6.9, 6.6, 6.3,
    6.0, 5.7, 5.5, 5.2, 5.0, 4.8, 4.6, 4.3, 4.2, 4.0,
    3.8, 3.6, 3.5, 3.3, 3.2, 3.0, 2.9, 2.8, 2.6, 2.5,
    2.4, 2.3, 2.2, 2.1, 2.0, 1.9, 1.82, 1.73, 1.66, 1.58,
    1.51, 1.44, 1.38, 1.32, 1.26, 1.2, 1.15, 1.09, 1.04, 1.0,
    0.95, 0.91, 0.87, 0.83, 0.79, 0.76, 0.72, 0.69, 0.66, 0.63,
    0.6, 0.57, 0.55, 0.52, 0.5,
)))


class _Ratio(Parameter):
    def _labels(self) -> dict[int, str]:
        return {**dict(enumerate(_DYN_RATIO)),
                **{raw: f"{'1.00:1' if raw == 50 else f'1:{1 + (raw - 50) / 100:.2f}'}" for raw in range(50, 101)}}

    def describe(self) -> dict[str, Any]:
        return {"kind": "ratio", "raw_range": [0, 100], "observed": {str(k): v for k, v in self._labels().items()}}

    def shown(self, raw: int) -> Any:
        return self._labels().get(raw)

    def raw(self, name: str, value: Any) -> int:
        if isinstance(value, dict):
            return super().raw(name, value)
        for raw, label in self._labels().items():
            if value == label:
                return raw
        raise ValueError(f"{name} must be a label such as '4.2:1' or '1:1.10' (see list_rack_parameters) or {{'raw': 0-100}}")


@dataclass(frozen=True)
class _Curve(Parameter):
    """A control whose display follows a curve fitted to Editor readouts; observed readouts win over the curve.

    A number is turned into the raw step with the nearest display.
    """

    curve: Callable[[int], float] = float
    approximate: bool = False  # the Editor rounds to nominal values the curve only approximates

    def describe(self) -> dict[str, Any]:
        out: dict[str, Any] = {"kind": self.kind, "unit": self.unit, "raw_range": [self.lo, self.hi],
                               "range": [self.shown(self.lo), self.shown(self.hi)]}
        if self.approximate:
            out["approximate"] = True
        return out

    def shown(self, raw: int) -> Any:
        if not self.lo <= raw <= self.hi:
            return None
        return self.points[raw] if raw in self.points else self.curve(raw)

    def raw(self, name: str, value: Any) -> int:
        if isinstance(value, dict):
            return super().raw(name, value)
        low, high = self.shown(self.lo), self.shown(self.hi)
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or not low <= value <= high:
            raise ValueError(f"{name} must be between {low} and {high} {self.unit}".rstrip())
        return min(range(self.lo, self.hi + 1), key=lambda r: abs(self.shown(r) - value))


def _curve(index: int, lo: int, hi: int, curve: Callable[[int], float], unit: str = "", **extra: Any) -> _Curve:
    return _Curve(index, "curve", lo, hi, unit, curve=curve, **extra)


def _nominal(value: float) -> float:
    return round(value, 2 - int(math.floor(math.log10(value))))


class _Labelled(Parameter):
    """A nonlinear control with a few observed readouts, some of them text (Portico5043 ratio "LIMIT")."""

    def describe(self) -> dict[str, Any]:
        return {"kind": "table", "unit": self.unit, "raw_range": [self.lo, self.hi],
                "observed": {str(raw): value for raw, value in sorted(self.points.items())}}

    def shown(self, raw: int) -> Any:
        return self.points.get(raw)

    def raw(self, name: str, value: Any) -> int:
        if isinstance(value, dict):
            return super().raw(name, value)
        for raw, shown in self.points.items():
            if not isinstance(value, bool) and shown == value:
                return raw
        raise ValueError(f"{name}: {value} was not observed in the Editor. Use one of {list(self.points.values())}"
                         f" or {{'raw': {self.lo}-{self.hi}}}")


# Comp276: input and output are one cubic law (raw 0 is shown as -180 dB); attack and release fit 16 readouts
# (attack within 0.002 ms).
def _comp276_db(raw: int) -> float:
    return round(60 * math.log10(raw / 200), 2) if raw else -180.0


def _comp276_attack(raw: int) -> float:
    value = 0.022 + 50.378 * (raw / 200) ** 2.5
    return round(value, 3 if value < 10 else 2)


def _comp276_release(raw: int) -> float:
    return math.floor((10.887 + raw * raw / 75) * 100) / 100


def _comp276() -> dict[str, Parameter]:
    return {
        "input_db": _curve(0, 0, 200, _comp276_db, "dB"),
        "ratio": _choice(1, "2:1", "4:1", "8:1", "12:1", "20:1"),
        "attack_ms": _curve(2, 0, 200, _comp276_attack, "ms"),
        "release_ms": _curve(3, 0, 200, _comp276_release, "ms"),
        "output_db": _curve(4, 0, 200, _comp276_db, "dB"),
        "auto_makeup": _switch(5),
        "sidechain_hpf": _switch(6),
        "vu_meter": _choice(7, "OFF", "-20", "-10", "GR"),
    }


def _eq1a() -> dict[str, Parameter]:
    return {
        "low_freq": _choice(0, "20 Hz", "30 Hz", "60 Hz", "100 Hz"),
        "low_boost": _linear(1, 0, 1000, 0.01, unit=""),
        "low_atten": _linear(2, 0, 1000, 0.01, unit=""),
        "high_freq": _choice(3, "3 kHz", "4 kHz", "5 kHz", "8 kHz", "10 kHz", "12 kHz", "16 kHz"),
        "bandwidth": _linear(4, 0, 1000, 0.01, unit=""),
        "high_boost": _linear(5, 0, 1000, 0.01, unit=""),
        "atten_sel": _choice(6, "5 kHz", "10 kHz", "20 kHz"),
        "high_atten": _linear(7, 0, 1000, 0.01, unit=""),
        "eq": _choice(8, "in", "out"),
    }


# Equalizer601 frequencies are the R40 preferred numbers from 16 Hz (raw 0) to 20 kHz (raw 124).
_R40 = (100, 106, 112, 118, 125, 132, 140, 150, 160, 170, 180, 190, 200, 212, 224, 236, 250, 265, 280, 300,
        315, 335, 355, 375, 400, 425, 450, 475, 500, 530, 560, 600, 630, 670, 710, 750, 800, 850, 900, 950)


def _eq601_hz(raw: int) -> float:
    decade, index = divmod(raw + 8, 40)
    return round(_R40[index] * 10 ** decade / 10, 1)


def _equalizer601() -> dict[str, Parameter]:
    out: dict[str, Parameter] = {}
    for n, band in enumerate(("low", "mid1", "mid2", "mid3", "mid4", "high")):
        base, p = 4 * n, band + "."
        if band == "low":
            out[p + "type"] = _choice(base, "HPF 2", "HPF 1", "LSH 1", "LSH 2")
        elif band == "high":
            out[p + "type"] = _choice(base, "LPF 2", "LPF 1", "HSH 1", "HSH 2")
        else:
            out[p + "q"] = _curve(base, 0, 60, lambda raw: round(0.5 * 2 ** (raw / 12), 2))
        out[p + "freq_hz"] = _curve(base + 1, 0, 124, _eq601_hz, "Hz")
        out[p + "gain_db"] = _linear(base + 2, -180, 180, 0.1)
        out[p + "on"] = _switch(base + 3)
    out["input_db"] = _linear(24, -180, 180, 0.1)
    out["output_db"] = _linear(25, -180, 180, 0.1)
    out["drive"] = _switch(26)
    return out


def _portico5033() -> dict[str, Parameter]:
    """Frequency and Q steps are 1/160 decade; the Editor rounds them, so only observed readouts are exact."""

    def freq(index: int, hi: int, start: float, points: dict[int, float]) -> _Curve:
        return _curve(index, 0, hi, lambda raw: _nominal(start * 10 ** (raw / 160)), "Hz", approximate=True,
                      points=points)

    def q(index: int) -> _Curve:
        return _curve(index, 0, 137, lambda raw: round(0.7 * 10 ** (raw / 160), 2), approximate=True,
                      points={0: 0.7, 40: 1.24, 72: 2.0, 137: 5.0})

    def gain(index: int) -> Parameter:
        return _linear(index, -120, 120, 0.1)

    return {
        "all_bypass": _switch(0),
        "trim_db": gain(1),
        "lf_freq_hz": freq(2, 160, 30, {0: 30.0, 50: 61.3, 68: 80.0, 90: 109.0, 160: 300.0}),
        "lf_gain_db": gain(3),
        "lmf_in": _switch(4),
        "lmf_q": q(5),
        "lmf_freq_hz": freq(6, 144, 50, {0: 50.0, 60: 118.0, 70: 137.0, 87: 175.0, 144: 400.0}),
        "lmf_gain_db": gain(7),
        "mf_in": _switch(8),
        "mf_q": q(9),
        "mf_freq_hz": freq(10, 140, 330, {0: 330.0, 140: 2500.0}),
        "mf_gain_db": gain(11),
        "hmf_in": _switch(12),
        "hmf_q": q(13),
        "hmf_freq_hz": freq(14, 152, 1800, {0: 1800.0, 152: 16000.0}),
        "hmf_gain_db": gain(15),
        "hf_freq_hz": freq(16, 160, 2500, {0: 2500.0, 160: 25000.0}),
        "hf_gain_db": gain(17),
        "lf_hf_in": _switch(18),
    }


def _portico5043() -> dict[str, Parameter]:
    return {
        "in": _switch(0),
        "feedback": _switch(1),
        "threshold_db": _linear(2, -500, 0, 0.1),
        "attack_ms": _linear(3, 20, 75, 1, unit="ms"),
        "release_ms": _Labelled(4, "table", 0, 55, "ms", points={0: 100, 3: 123, 5: 139, 8: 162, 11: 186, 15: 217,
                                                                 22: 292, 30: 413, 40: 655, 48: 1420, 55: 2500}),
        "ratio": _Labelled(5, "table", 0, 102, points={0: 1.1, 5: 1.18, 10: 1.28, 20: 1.48, 30: 1.8, 40: 2.13, 51: 2.5,
                                                       60: 2.8, 75: 6.0, 90: 17.9, 100: 28.3, 102: "LIMIT"}),
        "gain_db": _linear(6, -60, 200, 0.1),
    }


def _dynamic_eq4() -> dict[str, Parameter]:
    out: dict[str, Parameter] = {}
    for band, base in (("a", 0), ("b", 10), ("c", 19), ("d", 28)):
        out[f"band_{band}.on"] = _switch(base)
        if band in "ad":
            out[f"band_{band}.type"] = _choice(base + 1, "bell", "shelf")
            base += 1
        p = f"band_{band}."
        out[p + "freq_hz"] = Parameter(base + 1, "frequency", 0, 480, "Hz")
        out[p + "q"] = _table(base + 2, 74, _Q)
        out[p + "threshold_db"] = _linear(base + 3, 0, 900, 0.1, -80)
        out[p + "ratio"] = _Ratio(base + 4, "table", 0, 100)
        out[p + "mode"] = _choice(base + 5, "below", "above")
        out[p + "speed"] = _choice(base + 6, "fast", "slow", "auto")
        # base + 7 is CUE, which the Editor resets when the panel is opened, so it is not offered
        out[p + "key_in"] = _choice(base + 8, "int", "ext")
    return out


def _dynamic_eq() -> dict[str, Parameter]:
    out: dict[str, Parameter] = {}
    for band, base in (("1", 0), ("2", 10)):
        p = f"band_{band}."
        out[p + "on"] = _switch(base)
        out[p + "type"] = _choice(base + 1, "low_shelf", "bell", "high_shelf")
        out[p + "freq_hz"] = Parameter(base + 2, "frequency", 0, 480, "Hz")
        out[p + "q"] = _table(base + 3, 74, _Q)
        out[p + "threshold_db"] = _linear(base + 4, -800, 100, 0.1)
        out[p + "ratio"] = _Ratio(base + 5, "table", 0, 100)
        out[p + "mode"] = _choice(base + 6, "below", "above")
        out[p + "speed"] = _choice(base + 7, "fast", "slow", "auto")
        # base + 8 (CUE) and base + 9 (LISTEN) are monitoring keys the Editor does not keep in a saved file
    return out


# DaNSe frequencies are the R40 preferred numbers from 20 Hz (raw 0) to 20 kHz (raw 120).
def _danse_hz(raw: int) -> float:
    decade, index = divmod(raw + 12, 40)
    return round(_R40[index] * 10 ** decade / 10, 1)


_DANSE_TIGHTNESS_MS = (2000, 1500, 1250, 1000, 800, 650, 500, 350, 250, 100, 50)
DANSE_MIN_SPAN = 24  # the Editor keeps the upper end of the frequency range at least this many raw steps above the lower


def _danse() -> dict[str, Parameter]:
    # Fields 19-30 repeat gains and thresholds (5-10, 12-17); the Editor writes both on every change.
    out: dict[str, Parameter] = {
        "freq_low_hz": _curve(0, 0, 96, _danse_hz, "Hz"),
        "freq_high_hz": _curve(1, DANSE_MIN_SPAN, 120, _danse_hz, "Hz"),
        "tightness_ms": _table(2, 10, dict(enumerate(_DANSE_TIGHTNESS_MS)), "ms"),
        # one fader on the panel; fields 12-17 (one per gain fader) follow it
        "threshold_db": Parameter(11, "linear", 0, 800, "dB", 0.1, -80.0, also=(*range(12, 18), *range(25, 31))),
    }
    for n in range(6):
        out[f"gain_{n + 1}_db"] = Parameter(5 + n, "linear", 0, 240, "dB", 0.1, -24.0, also=(19 + n,))
    return out


# MBC4 crossovers share one scale of 160 raw steps per decade; each knob starts at another position on it.
_MBC4_XOVER = ("xover_low_hz", "xover_mid_hz", "xover_high_hz")
_MBC4_XOVER_START = (0, 96, 272)


def _mbc4_hz(position: int) -> float:
    return _nominal(20 * 10 ** (position / 160))


def _mbc4() -> dict[str, Parameter]:
    out: dict[str, Parameter] = {}
    for index, (name, hi, points) in enumerate(zip(_MBC4_XOVER, (224, 336, 188), (
            {0: 20.0, 40: 35.5, 96: 80.0, 127: 124.0, 224: 500.0}, {0: 80.0, 128: 500.0, 176: 1000.0, 336: 10000.0},
            {0: 1000.0, 112: 5000.0, 144: 8000.0, 188: 15000.0}))):
        start = _MBC4_XOVER_START[index]
        out[name] = _curve(index, 0, hi, lambda raw, start=start: _mbc4_hz(start + raw), "Hz", approximate=True,
                           points=points)
    for n, band in enumerate(("low", "low_mid", "high_mid", "high")):
        base, p = 3 + 7 * n, band + "."
        out[p + "gain_db"] = _linear(base, -180, 120, 0.1)
        out[p + "threshold_db"] = _linear(base + 1, -800, 0, 0.1)
        out[p + "ratio"] = _curve(base + 2, 0, 130,
                                  lambda raw: round(1 + raw / 10 if raw <= 70 else 8 + (raw - 70) / 5, 1))
        out[p + "attack_ms"] = _curve(base + 3, 0, 210,
                                      lambda raw: max(0.1, raw / 10) if raw <= 100 else float(raw - 90), "ms")
        out[p + "release_ms"] = _linear(base + 4, 0, 995, 1, 5, "ms")
        out[p + "band"] = _choice(base + 5, "in", "out")
        # base + 6 is CUE, a monitoring key the Editor resets on save, so it is not offered
    out["gain_db"] = _linear(31, -180, 120, 0.1)
    out["knee"] = _choice(32, "hard", "1", "2", "3", "soft")
    out["flavour"] = _choice(33, "VCA", "OPTO")
    out["harmo"] = _choice(34, "on", "off")
    return out


def _max100() -> dict[str, Parameter]:
    # field 3 belongs to the tempo assignment and is not offered
    return {
        "mode": _choice(0, "1", "2", "3", "4"),
        "speed_hz": _curve(1, 0, 250, lambda raw: round(0.1 * 10 ** (raw / 125), 3), "Hz"),
        "footswitch": _switch(2),
    }


def _hq_pitch() -> dict[str, Parameter]:
    # field 5 is tempo sync, fields 6 and 7 are its note value and BPM; they are not offered
    return {
        "pitch": _linear(0, -12, 12, 1, unit="semitones"),
        "fine": _linear(1, -50, 50, 1, unit="cent"),
        "delay_ms": _linear(2, 10, 10000, 0.1, unit="ms"),  # the knob stops at 1.0 ms
        "feedback_percent": _linear(3, -99, 99, 1, unit="%"),
        "mode": _linear(4, 1, 10, 1, unit=""),
        "mix_percent": _linear(8, 0, 100, 1, unit="%"),
    }


class _DelayTime(Parameter):
    """Analog Delay time. The Editor stores the time range (field 0), the knob position (2) and the time in ms (3)."""

    def writes(self, raw: int) -> list[tuple[int, int]]:
        if raw <= 200:
            return [(3, raw), (2, 2 * raw), (0, 0)]
        time_range, start = (1, 200) if raw <= 600 else (2, 600)
        return [(3, raw), (2, raw - start), (0, time_range)]


# Modulation frequency of Analog Delay: three linear stretches, fitted to 17 readouts.
def _analog_delay_hz(raw: int) -> float:
    if raw <= 40:
        return round(raw * 0.05, 2)
    return round(2 + (raw - 40) * 0.1, 2) if raw <= 100 else round(8 + (raw - 100) * 0.5, 2)


def _analog_delay() -> dict[str, Parameter]:
    # field 1 is the BPM of tempo sync, 12, 14 and 15 belong to it too; 13 is sync (0 = on). Not offered.
    return {
        "delay_ms": _DelayTime(3, "linear", 1, 1000, "ms"),
        "input": _linear(4, 0, 1000, 0.01, unit=""),
        "bass": _linear(5, -1500, 1500, 0.01, unit=""),
        "treble": _linear(6, -1500, 1500, 0.01, unit=""),
        "feedback": _linear(7, 0, 1000, 0.01, unit=""),
        "mod_frequency_hz": _curve(8, 0, 124, _analog_delay_hz, "Hz"),
        "mod_depth": _linear(9, 0, 1000, 0.01, unit=""),
        "mix": _linear(10, 0, 1000, 0.01, unit=""),
        "bbd_type": _choice(11, "A", "B", "C", "D", "E"),
    }


# Dual Phaser LFO rates follow no simple law: Editor readouts, interpolated in between.
_LFO_RATES = (
    {0: .067, 5: .104, 10: .135, 15: .167, 20: .201, 25: .239, 26: .247, 30: .281, 35: .327, 40: .377, 50: .494,
     60: .636, 70: .807, 80: 1.012, 90: 1.256, 100: 1.547, 110: 1.891, 120: 2.297, 130: 2.775, 140: 3.336,
     150: 3.992, 160: 4.757, 170: 5.647, 180: 6.68, 190: 7.876, 200: 9.259, 210: 10.86, 220: 12.69, 230: 14.8,
     240: 17.23, 250: 20.0},
    {0: .111, 5: .167, 10: .211, 15: .256, 20: .304, 25: .355, 30: .411, 35: .472, 40: .538, 45: .61, 50: .689,
     60: .866, 70: 1.076, 80: 1.322, 90: 1.609, 100: 1.945, 110: 2.336, 120: 2.788, 130: 3.312, 140: 3.916,
     150: 4.611, 160: 5.409, 170: 6.324, 180: 7.369, 190: 8.562, 200: 9.921, 210: 11.47, 220: 13.22, 230: 15.21,
     240: 17.46, 250: 20.0},
)


def _lfo_rate(index: int, points: dict[int, float]) -> _Curve:
    steps = sorted(points)

    def curve(raw: int) -> float:
        low = max(s for s in steps if s <= raw)
        high = min(s for s in steps if s >= raw)
        return points[low] if low == high else round(points[low] + (points[high] - points[low]) * (raw - low) / (high - low), 3)

    return _curve(index, 0, 250, curve, "Hz", approximate=True, points=points)


def _dual_phaser() -> dict[str, Parameter]:
    # fields 13 and 14 are tempo and sync, not offered
    out: dict[str, Parameter] = {}
    for n, points in enumerate(_LFO_RATES):
        out[f"lfo{n + 1}_rate_hz"] = _lfo_rate(2 * n, points)
        out[f"lfo{n + 1}_shape"] = _choice(2 * n + 1, "sine", "square")
    for side, base in (("a", 4), ("b", 7)):
        out[f"{side}_depth"] = _curve(base, 0, 250, lambda raw: round(1 + raw * 9 / 250, 2))
        out[f"{side}_feedback"] = _linear(base + 1, 0, 1000, 0.01, unit="")
        out[f"{side}_on"] = _switch(base + 2)
    out["sweep"] = _choice(10, "LFO1", "LFO2")
    out["direction"] = _choice(11, "norm", "rev")
    out["mode"] = _choice(12, "1", "2", "3", "4")
    return out


def _vintage_phaser() -> dict[str, Parameter]:
    # fields 8, 9 and 11 are tempo, note and sync, not offered
    return {
        "speed_hz": _curve(0, 0, 250, lambda raw: round(0.1 * 10 ** (raw / 125), 3), "Hz", also=(10,)),
        "manual": _linear(1, 0, 1000, 0.01, unit=""),
        "depth": _linear(2, 0, 1000, 0.01, unit=""),
        "feedback": _linear(3, 0, 1000, 0.01, unit=""),
        "color": _linear(4, 0, 1000, 0.01, unit=""),
        "mode": _choice(5, "I", "II"),
        "stages": _choice(6, "4", "6", "8", "10", "12", "16"),
        "footswitch": _switch(7),
    }


MODULES: dict[str, dict[str, Parameter]] = {
    "Analog Delay": _analog_delay(),
    "HQ.Pitch": _hq_pitch(),
    "Dual Phaser": _dual_phaser(),
    "Vintage Phaser": _vintage_phaser(),
    "MBC4": _mbc4(),
    "Max100": _max100(),
    "DynamicEQ": _dynamic_eq(),
    "DaNSe": _danse(),
    "DynamicEQ4": _dynamic_eq4(),
    "Comp276": _comp276(),
    "Comp276S": _comp276(),
    "EQ-1A": _eq1a(),
    "Equalizer601": _equalizer601(),
    "Portico5033": _portico5033(),
    "Portico5043": _portico5043(),
    "Opt-2A": {
        "peak_reduction": _table(0, 476, {0: -48.0, 10: -17.8, 20: -11.4, 40: -4.4, 50: -2.0, 60: 0.0, 70: 2.0, 100: 6.9,
                                          300: 29.9, 476: 48.0}, "dB"),
        "ratio": _table(1, 200, {0: 2.0, 10: 2.19, 20: 2.35, 40: 2.76, 50: 2.99, 60: 3.24, 80: 3.84, 100: 4.5, 200: 10.0}),
        "gain": _table(2, 401, {0: -56.0, 10: -18.1, 30: -7.6, 50: -2.1, 60: 0.0, 70: 1.9, 90: 5.3, 100: 6.6, 300: 29.8,
                                401: 40.0}, "dB"),
        "vu_meter": _choice(3, "+10", "GR", "+4"),
    },
    "U76": {
        "input": _table(0, 560, {0: -96.0, 48: -57.9, 96: -48.8, 192: -36.8, 210: -35.0, 336: -22.4, 420: -14.0, 480: -8.0,
                                 560: 0.0}, "dB", linear_from=210, step=0.1, offset=-56.0),
        "output": _table(1, 400, {0: -96.0, 54: -40.9, 108: -30.4, 216: -18.4, 270: -13.0, 360: -4.0, 400: 0.0}, "dB",
                         linear_from=270, step=0.1, offset=-40.0),
        "attack_ms": _table(2, 250, {0: 5.5, 16: 5.19, 32: 4.84, 64: 4.15, 93: 3.51, 120: 2.92, 127: 2.76, 140: 2.48,
                                     160: 2.06, 200: 1.18, 221: 0.7, 250: 0.1}, "ms"),
        "release_ms": _table(3, 250, {0: 1100.0, 60: 880.2, 93: 738.3, 120: 621.0, 200: 271.3, 221: 175.3,
                                      240: 95.8, 250: 56.4}, "ms"),
        "ratio": _choice(4, "4", "8", "12", "20", "ALL"),
        "vu_meter": _choice(5, "OFF", "+4", "+8", "GR"),
    },
    "Portico5045": {
        "process_engage": _switch(0),
        "rms_peak": _switch(1),
        "time_constant": _choice(2, "A", "B", "C", "D", "E", "F"),
        "threshold_db": _linear(3, -420, -120, 0.1),
        "depth_db": _linear(4, 0, 200, -0.1),
    },
    # Thresholds are the panel knobs in dBm. The Editor's readout in dBFS is knob - 20 - input_adjust_db.
    "BussComp369": {
        "input_adjust_db": _linear(0, -150, 150, 0.1),
        "vu_meter": _choice(2, "in", "out"),
        "compress_on": _switch(3),
        "comp_ratio": _choice(4, "1.5:1", "2:1", "3:1", "4:1", "6:1"),
        "comp_gain_db": _linear(5, 0, 200, 0.1),
        "comp_recovery": _choice(6, "100 ms", "400 ms", "800 ms", "1500 ms", "a1", "a2"),
        "comp_threshold_dbm": _linear(7, 0, 70, 0.5, -20, "dBm"),
        "limit_on": _switch(8),
        "limit_attack": _choice(9, "fast", "slow"),
        "limit_recovery": _choice(10, "50 ms", "100 ms", "200 ms", "800 ms", "a1", "a2"),
        "limit_threshold_dbm": _linear(11, 0, 22, 0.5, 4, "dBm"),
    },
}


# The stereo BussComp369 panel has a link switch and a three-way meter; the Dual panel has neither.
MODULES["BussComp369 St"] = {**MODULES["BussComp369"], "link": _switch(1), "vu_meter": _choice(2, "gr", "in", "out")}


def catalog() -> dict[str, dict[str, Any]]:
    return {module: {name: p.describe() for name, p in params.items()} for module, params in MODULES.items()}


def _read(show: ShowFile, path: str, name: str) -> Any:
    return read_fields(show, "PremiumRack", path, name)[0]["value"]


def _mounted(show: ShowFile, rack: str, slot: int, side: str) -> tuple[str, str, dict[str, Parameter]]:
    """(library name, field path of the side, its parameter table) of the module starting at (rack, slot)."""
    if rack not in USABLE_RACKS:
        raise ValueError(f"rack must be one of {', '.join(USABLE_RACKS)}")
    _check(rack, slot)
    block = _block(rack, slot)
    if not _read(show, block, "PluginName"):
        raise ValueError(f"Premium {rack}{slot} is empty (use the first slot unit of a module)")
    if side not in ("A", "B"):
        raise ValueError("side must be A or B")
    if side == "B" and _read(show, block, "ItemNum") != 2:
        raise ValueError(f"Premium {rack}{slot} is not a Dual module; it has side A only")
    path = f"{block}/LR[{'AB'.index(side)}]"
    library = _read(show, path, "LibraryName")
    if library == "BussComp369" and _read(show, block, "ItemNum") == 1:
        return "BussComp369 St", path, MODULES["BussComp369 St"]
    if library not in MODULES:
        raise ValueError(f"Parameters of {library!r} are not typed yet. Supported: {', '.join(MODULES)}")
    return library, path, MODULES[library]


def read(show: ShowFile, rack: str, slot: int, side: str = "A") -> dict[str, Any]:
    library, path, params = _mounted(show, rack, slot, side)
    values = [r["value"] for r in read_fields(show, "PremiumRack", f"{path}/Parameter[0:64]", "Value")]
    return {"rack": rack, "slot": slot, "side": side, "module": library,
            "parameters": {name: {"value": p.shown(values[p.index]), "raw": values[p.index]} for name, p in params.items()}}


def _check_span(show: ShowFile, path: str, applied: dict[str, Any]) -> None:
    low, high = (applied[name]["raw"] if name in applied else
                 read_fields(show, "PremiumRack", f"{path}/Parameter[{index}]", "Value")[0]["value"]
                 for index, name in enumerate(("freq_low_hz", "freq_high_hz")))
    if high - low < DANSE_MIN_SPAN:
        raise ValueError(f"DaNSe: freq_high_hz must be at least {DANSE_MIN_SPAN} steps above freq_low_hz "
                         f"({_danse_hz(low)} Hz needs {_danse_hz(low + DANSE_MIN_SPAN)} Hz or more)")


def _check_crossovers(show: ShowFile, path: str, applied: dict[str, Any]) -> None:
    positions = [start + (applied[name]["raw"] if name in applied else
                          read_fields(show, "PremiumRack", f"{path}/Parameter[{index}]", "Value")[0]["value"])
                 for index, (name, start) in enumerate(zip(_MBC4_XOVER, _MBC4_XOVER_START))]
    if positions != sorted(positions):
        raise ValueError("MBC4: the crossovers must stay in order low <= mid <= high (would be "
                         + " / ".join(f"{_mbc4_hz(p)} Hz" for p in positions) + ")")


# Controls the Editor drives from the tempo while sync is on: name -> (field, stored value that means "synced").
_SYNCED = {
    "Analog Delay": {"delay_ms": (13, 0)},
    "HQ.Pitch": {"delay_ms": (5, 1)},
    "Dual Phaser": {"lfo1_rate_hz": (0, -1), "lfo2_rate_hz": (2, -1)},
    "Vintage Phaser": {"speed_hz": (0, -1)},
}


def _check_sync(show: ShowFile, path: str, library: str, names: dict[str, Any]) -> None:
    for name, (index, synced) in _SYNCED.get(library, {}).items():
        if name in names and read_fields(show, "PremiumRack", f"{path}/Parameter[{index}]", "Value")[0]["value"] == synced:
            raise ValueError(f"{library}: tempo sync is on, so {name} follows the tempo. Switch sync off in the Editor first")


def edits(show: ShowFile, settings: list[dict[str, Any]]) -> tuple[list[FieldEdit], list[dict[str, Any]]]:
    """Validated edits. item = {rack, slot, side?, parameters: {name: value}}."""
    result: list[FieldEdit] = []
    summary: list[dict[str, Any]] = []
    seen: set[tuple[str, int, str]] = set()
    for item in settings:
        rack, slot, side = item["rack"], item["slot"], item.get("side") or "A"
        library, path, params = _mounted(show, rack, slot, side)
        if (rack, slot, side) in seen:
            raise ValueError(f"Premium {rack}{slot} side {side} appears twice")
        seen.add((rack, slot, side))
        if not item["parameters"]:
            raise ValueError("No parameter given")
        _check_sync(show, path, library, item["parameters"])
        applied = {}
        for name, value in item["parameters"].items():
            if name not in params:
                raise ValueError(f"{library} has no parameter {name!r}. Parameters: {', '.join(params)}")
            p = params[name]
            raw = p.raw(name, value)
            result += [FieldEdit("PremiumRack", f"{path}/Parameter[{i}]", "Value", v) for i, v in p.writes(raw)]
            applied[name] = {"value": p.shown(raw), "raw": raw}
        if library == "DaNSe":
            _check_span(show, path, applied)
        if library == "MBC4":
            _check_crossovers(show, path, applied)
        summary.append({"rack": rack, "slot": slot, "side": side, "module": library, "parameters": applied})
    if not result:
        raise ValueError("No parameter given")
    return result, summary
