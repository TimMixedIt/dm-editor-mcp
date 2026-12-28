"""Dante setup and I/O device mounts (Setup section). Values read from DM Editor 2.0.0, DM7 V2.00 (m26, m27)."""

from __future__ import annotations

import json
from pathlib import Path
import re
from typing import Any

from .fields import FieldEdit, read_fields
from .showfile import ShowFile

SLOTS = 24
DEVICE_FILE = Path(__file__).with_name("dante_devices.json")
LATENCY_MS = (0.25, 0.5, 1.0, 2.0, 5.0)  # the Editor's choices; raw value = ms * 100
_UNIT_ID = re.compile(r"^Y[0-9A-F]{3}$")
_UNIT = "DanteRemoteControl/IOUnit[{i}]"


def load_devices() -> dict[str, dict[str, Any]]:
    return json.loads(DEVICE_FILE.read_text(encoding="utf-8")) if DEVICE_FILE.is_file() else {}


def _rd(show: ShowFile, path: str, field: str) -> Any:
    return read_fields(show, "Setup", path, field)[0]["value"]


def _slot(slot: int) -> int:
    if type(slot) is not int or not 1 <= slot <= SLOTS:
        raise ValueError(f"Dante device slot must be 1-{SLOTS}")
    return slot - 1


def capture_device(show: ShowFile, slot: int) -> dict[str, Any]:
    """Port counts and flags of the device mounted in `slot` (file perspective: in = the device's outputs from the console)."""
    path = _UNIT.format(i=_slot(slot))
    if not _rd(show, path, "DeviceMount"):
        raise ValueError(f"Slot {slot} is empty")
    return {"in_ports": _rd(show, path, "InPortNum"), "out_ports": _rd(show, path, "OutPortNum"), "with_recall": _rd(show, path, "WithRecall"),
            "meter_type": _rd(show, path, "MeterType"), "port_offset": _rd(show, path, "PortOffset")}


def add_device(show: ShowFile, slot: int, model: str | None = None) -> str:
    name = model or _rd(show, _UNIT.format(i=_slot(slot)), "ModelName")
    DEVICE_FILE.write_text(json.dumps(load_devices() | {name: capture_device(show, slot)}, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    return name


def mounted(show: ShowFile) -> list[dict[str, Any]]:
    out = []
    for slot in range(1, SLOTS + 1):
        path = _UNIT.format(i=slot - 1)
        if _rd(show, path, "DeviceMount"):
            out.append({"slot": slot, "model": _rd(show, path, "ModelName"), "unit_id": _rd(show, path, "DeviceLabel"),
                        "in_ports": _rd(show, path, "InPortNum"), "out_ports": _rd(show, path, "OutPortNum")})
    return out


def mount_edits(show: ShowFile, items: list[dict[str, Any]]) -> list[FieldEdit]:
    """item = {slot, model (None clears), unit_id}. Unit ids are Y + 3 hex digits and must be unique across the 24 slots."""
    catalog = {name.lower(): (name, d) for name, d in load_devices().items()}
    state = {m["slot"]: m["unit_id"] for m in mounted(show)}
    edits: list[FieldEdit] = []
    for item in items:
        i = _slot(item["slot"])
        path = _UNIT.format(i=i)
        state.pop(item["slot"], None)
        model = item.get("model")
        if model is None:
            values = {"DeviceMount": 0, "ModelName": "", "DeviceLabel": "", "InPortNum": 0, "OutPortNum": 0, "WithRecall": 1, "MeterType": 0, "PortOffset": 0}
        else:
            if model.lower() not in catalog:
                raise ValueError(f"Unknown Dante device {model!r}. See list_dante_devices.")
            model, d = catalog[model.lower()]
            unit_id = item.get("unit_id", "")
            if model != "DVS":
                if not _UNIT_ID.match(unit_id):
                    raise ValueError("unit_id must look like Y003 (Y and three hex digits)")
                if unit_id in state.values():
                    raise ValueError(f"Unit id {unit_id} is already used")
                state[item["slot"]] = unit_id
            else:
                unit_id = ""
            values = {"DeviceMount": 1, "ModelName": model, "DeviceLabel": unit_id, "InPortNum": d["in_ports"], "OutPortNum": d["out_ports"],
                      "WithRecall": d["with_recall"], "MeterType": d["meter_type"], "PortOffset": d["port_offset"]}
        edits += [FieldEdit("Setup", path, field, value) for field, value in values.items()]
    return edits


# ---- network setup (DanteNetwork[0]) ----
def setup_settings(show: ShowFile) -> dict[str, Any]:
    cfg = "DanteNetwork[0]/Config"
    return {"patch_by": "console" if _rd(show, "DanteNetwork[0]", "PatchFromThisConsole") else "dante_controller",
            "bit_depth": _rd(show, cfg, "BitDepth"), "latency_ms": _rd(show, cfg, "ReceiveLatency") / 100,
            "preferred_leader": bool(_rd(show, cfg, "PreferredMaster")), "sync_to_external": bool(_rd(show, cfg, "EnableSyncToExternal")),
            "control_id": _rd(show, cfg, "DeviceID"), "secondary_port": _rd(show, cfg, "SoundNetworkMode"), "sample_rate": _rd(show, cfg, "NetworkFs")}


def setup_edits(settings: dict[str, Any]) -> list[FieldEdit]:
    edits: list[FieldEdit] = []
    cfg = "DanteNetwork[0]/Config"
    if settings.get("patch_by") is not None:
        if settings["patch_by"] not in ("console", "dante_controller"):
            raise ValueError("patch_by must be console or dante_controller")
        edits.append(FieldEdit("Setup", "DanteNetwork[0]", "PatchFromThisConsole", int(settings["patch_by"] == "console")))
    if settings.get("bit_depth") is not None:
        if settings["bit_depth"] not in (24, 32):
            raise ValueError("bit_depth must be 24 or 32")
        edits.append(FieldEdit("Setup", cfg, "BitDepth", settings["bit_depth"]))
    if settings.get("latency_ms") is not None:
        if settings["latency_ms"] not in LATENCY_MS:
            raise ValueError(f"latency_ms must be one of {', '.join(map(str, LATENCY_MS))}")
        edits.append(FieldEdit("Setup", cfg, "ReceiveLatency", round(settings["latency_ms"] * 100)))
    if settings.get("preferred_leader") is not None:
        edits.append(FieldEdit("Setup", cfg, "PreferredMaster", int(bool(settings["preferred_leader"]))))
    if not edits:
        raise ValueError("No Dante setting given")
    return edits


# ---- remote head amp (Mixing/DanteRemoteControl). Gain unit 0.01 dB (m28). The range was only seen on the Rio3224-D3. ----
HEADAMP_MODELS = {"Rio3224-D3": (-6.0, 66.0)}  # model -> gain range in dB as shown by the Editor
_HA = "DanteRemoteControl/IOUnit[{i}]/InputPort[{p}]"


def _device(show: ShowFile, slot: int) -> dict[str, Any]:
    found = next((m for m in mounted(show) if m["slot"] == slot), None)
    if found is None:
        raise ValueError(f"Slot {slot} is empty")
    return found


def headamp_edits(show: ShowFile, items: list[dict[str, Any]]) -> list[FieldEdit]:
    """item = {slot, port, gain_db?, phantom?, hpf_on?}. Port 1..number of mic inputs of the mounted device."""
    edits: list[FieldEdit] = []
    for item in items:
        device = _device(show, item["slot"])
        if device["model"] not in HEADAMP_MODELS:
            raise ValueError(f"Head amp ranges are only verified for {', '.join(HEADAMP_MODELS)}; use apply_field_changes for {device['model']}")
        port = item["port"]
        if type(port) is not int or not 1 <= port <= device["out_ports"]:
            raise ValueError(f"port must be 1-{device['out_ports']} for {device['model']}")
        path = _HA.format(i=item["slot"] - 1, p=port - 1)
        if item.get("gain_db") is not None:
            low, high = HEADAMP_MODELS[device["model"]]
            g = item["gain_db"]
            if isinstance(g, bool) or not isinstance(g, (int, float)) or not low <= g <= high:
                raise ValueError(f"gain_db must be between {low} and {high}")
            edits.append(FieldEdit("Mixing", f"{path}/HeadAmp", "Gain", round(g * 100)))
        if item.get("phantom") is not None:
            edits.append(FieldEdit("Mixing", f"{path}/HeadAmp", "48V", int(bool(item["phantom"]))))
        if item.get("hpf_on") is not None:
            edits.append(FieldEdit("Mixing", f"{path}/HPF", "On", int(bool(item["hpf_on"]))))
    if not edits:
        raise ValueError("No head amp setting given")
    return edits


def headamp_settings(show: ShowFile, slot: int, first: int = 1, last: int = 8) -> list[dict[str, Any]]:
    device = _device(show, slot)
    if not 1 <= first <= last <= min(device["out_ports"], 128):
        raise ValueError(f"Range must satisfy 1 <= first <= last <= {min(device['out_ports'], 128)}")
    rd = lambda p, fld: read_fields(show, "Mixing", p, fld)[0]["value"]
    rows = []
    for port in range(first, last + 1):
        base = _HA.format(i=slot - 1, p=port - 1)
        rows.append({"port": port, "gain_db": rd(base + "/HeadAmp", "Gain") / 100, "phantom": bool(rd(base + "/HeadAmp", "48V")),
                     "hpf_on": bool(rd(base + "/HPF", "On")), "hpf_freq_hz": rd(base + "/HPF", "Frequency") / 10})
    return rows
