"""Input channel and mix bus EQ (Mixing/InputChannel[n] or Mix[n], PEQ, HPF, LPF) in dB, Hz and Q. Raw units read from DM Editor 2.0.0 (m29):
gain 0.01 dB, frequency 0.1 Hz, Q 0.001. Bank A is PEQ/Bank[0], bank B is Bank[1]; HPF[i]/LPF[i] belong to bank i.
Bands 1 and 4 are shelving by default (LowShelving/HighShelving On); their Q is then the shelving Q, not the band Q."""

from __future__ import annotations

from typing import Any

from .fields import FieldEdit, read_fields
from .showfile import ShowFile

SECTION = "Mixing"
CHANNELS = 120
# scope -> (collection, count, bands, item key); the bus EQ has eight bands and is confirmed in m35, shelving is off by default there
# the stereo masters are stored as separate L and R entries ([2n], [2n+1]) that the Editor keeps equal, so each stereo number writes both
SCOPES = {"channel": ("InputChannel", CHANNELS, 4, "channel", 1), "bus": ("Mix", 48, 8, "bus", 1), "matrix": ("Matrix", 12, 8, "matrix", 1),
          "stereo": ("Stereo", 2, 8, "stereo", 2)}
BANKS = "AB"  # the Editor offers two banks; Bank[2] and Bank[3] exist in the file but are not reachable in the UI
TYPES = ("PRECISE", "AGGRESSIVE", "SMOOTH", "LEGACY")  # the Editor displays all four (m30/m31); the file holds the names in capitals
GAIN_DB = (-18.0, 18.0)
Q = (0.1, 16.0)
FREQ_HZ = (20.0, 20000.0)
SHELF_Q = (0.1, 10.0)  # the Editor shows a higher shelving Q as 10.0
ATTENUATOR_DB = (-30.0, 0.0)  # -30 dB was shown unclamped; lower values were not tried
SLOPES = {"hpf": (6, 12, 18, 24), "lpf": (6, 12)}  # dB/oct, the Editor's lists (m280, m281); the file holds the number as is


def slope_value(kind: str, value: Any) -> int:
    if type(value) is not int or value not in SLOPES[kind]:
        raise ValueError(f"slope_db_oct of the {kind} must be one of {', '.join(map(str, SLOPES[kind]))}")
    return value


def _check(number: int, bank: str, scope: str = "channel") -> tuple[int, int]:
    collection, count, _, key, stride = SCOPES[scope]
    if type(number) is not int or not 1 <= number <= count:
        raise ValueError(f"{key} must be 1-{count}")
    if bank not in tuple(BANKS):
        raise ValueError("bank must be A or B")
    return (number - 1) * stride, BANKS.index(bank)


def _num(name: str, value: Any, limits: tuple[float, float]) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not limits[0] <= value <= limits[1]:
        raise ValueError(f"{name} must be between {limits[0]} and {limits[1]}")
    return float(value)


def edits(items: list[dict[str, Any]], scope: str = "channel") -> list[FieldEdit]:
    """item = {kind, channel (or bus for scope "bus"), bank?, ...}. Kinds: band, attenuator, hpf, lpf, type, eq_on, active_bank."""
    collection, _, bands, key, stride = SCOPES[scope]
    out: list[FieldEdit] = []
    for item in items:
        kind = item["kind"]
        c0, b = _check(item[key], item.get("bank", "A"), scope)
        for c in range(c0, c0 + stride):
            ch, bank = f"{collection}[{c}]", f"{collection}[{c}]/PEQ/Bank[{b}]"

            def put(path: str, field: str, value: int | str) -> None:
                out.append(FieldEdit(SECTION, path, field, value))

            if kind == "band":
                band = item["band"]
                if type(band) is not int or not 1 <= band <= bands:
                    raise ValueError(f"band must be 1-{bands}")
                path = f"{bank}/Band[{band - 1}]"
                if item.get("freq_hz") is not None:
                    put(path, "Frequency", round(_num("freq_hz", item["freq_hz"], FREQ_HZ) * 10))
                if item.get("gain_db") is not None:
                    put(path, "Gain", round(_num("gain_db", item["gain_db"], GAIN_DB) * 100))
                if item.get("q") is not None:
                    put(path, "Q", round(_num("q", item["q"], Q) * 1000))
                if item.get("bypass") is not None:
                    put(path, "Bypass", int(bool(item["bypass"])))
                if item.get("shelf") is not None or item.get("shelf_q") is not None:
                    if band not in (1, bands):
                        raise ValueError(f"Only bands 1 (low) and {bands} (high) can be shelving")
                    shelf = f"{bank}/{'LowShelving' if band == 1 else 'HighShelving'}"
                    if item.get("shelf") is not None:
                        put(shelf, "On", int(bool(item["shelf"])))
                    if item.get("shelf_q") is not None:
                        put(shelf, "Q", round(_num("shelf_q", item["shelf_q"], SHELF_Q) * 1000))
            elif kind == "attenuator":
                put(f"{bank}/Attenuator", "Gain", round(_num("gain_db", item["gain_db"], ATTENUATOR_DB) * 100))
            elif kind in ("hpf", "lpf"):
                path = f"{ch}/{kind.upper()}[{b}]"
                if item.get("on") is not None:
                    put(path, "On", int(bool(item["on"])))
                if item.get("freq_hz") is not None:
                    put(path, "Frequency", round(_num("freq_hz", item["freq_hz"], FREQ_HZ) * 10))
                if item.get("slope_db_oct") is not None:
                    put(path, "Slope", slope_value(kind, item["slope_db_oct"]))
            elif kind == "type":
                if item["eq_type"] not in TYPES:
                    raise ValueError(f"eq_type must be one of {', '.join(TYPES)}")
                put(bank, "Type", item["eq_type"])
            elif kind == "eq_on":
                put(bank, "On", int(bool(item["on"])))
            elif kind == "active_bank":
                put(f"{ch}/PEQ", "Select", b)
            else:
                raise ValueError(f"Unknown channel EQ setting {kind!r}")
    if not out:
        raise ValueError("No channel EQ setting given")
    return out


def settings(show: ShowFile, number: int, bank: str = "A", scope: str = "channel") -> dict[str, Any]:
    collection, _, bands, key, _ = SCOPES[scope]
    c, b = _check(number, bank, scope)
    ch, base = f"{collection}[{c}]", f"{collection}[{c}]/PEQ/Bank[{b}]"
    rd = lambda path, field: read_fields(show, SECTION, path, field)[0]["value"]
    select = rd(f"{ch}/PEQ", "Select")
    result: dict[str, Any] = {key: number, "bank": bank, "active_bank": BANKS[select] if select < len(BANKS) else "?",
                              "type": rd(base, "Type"), "eq_on": bool(rd(base, "On")), "attenuator_db": rd(f"{base}/Attenuator", "Gain") / 100, "bands": []}
    for k in range(bands):
        band = {"band": k + 1, "freq_hz": rd(f"{base}/Band[{k}]", "Frequency") / 10, "gain_db": rd(f"{base}/Band[{k}]", "Gain") / 100,
                "q": rd(f"{base}/Band[{k}]", "Q") / 1000, "bypass": bool(rd(f"{base}/Band[{k}]", "Bypass"))}
        if k in (0, bands - 1):
            shelf = f"{base}/{'LowShelving' if k == 0 else 'HighShelving'}"
            band |= {"shelf": bool(rd(shelf, "On")), "shelf_q": rd(shelf, "Q") / 1000}
        result["bands"].append(band)
    for name in ("HPF", "LPF"):
        path = f"{ch}/{name}[{b}]"
        result[name.lower()] = {"on": bool(rd(path, "On")), "freq_hz": rd(path, "Frequency") / 10, "slope_db_oct": rd(path, "Slope")}
    return result
