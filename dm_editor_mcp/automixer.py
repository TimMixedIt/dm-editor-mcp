"""Dugan automixer: which input channel sits in which of the 64 slots (DM5 and DM5 Compact: 12), the settings of each slot and the group masters a-e.

Belegt in m600-m605 (DM Editor 2.0.2, DM7) and m620-m643 (DM7 Compact: 64 slots, DM5 and DM5 Compact: 12 slots,
although their files keep 64):
- InputChannel[n]/Automixer Assign holds the slot number (1-64, 0 = none). The Editor allows one slot per channel.
- DuganAutomixer/Channel[slot]: Group 0-4 = a-e, ChMode and ChModePreset 0 = manual, 1 = auto, 2 = mute,
  Override switch, Weight in steps of 0.5 dB (-200..30 = -100.0..+15.0 dB).
- Setup DuganAutomixer/Master[group]: Override and Mute. The master preset button writes the preset of every
  slot of the group into its mode and clears the group's override and mute.
- Setup DuganAutomixer MeterType: 0 gain, 1 input, 2 output.
Slot settings belong to the slot, not to the channel: they stay when the channel leaves. Bypass is not touched.
"""

from __future__ import annotations

from typing import Any

from .fields import FieldEdit, read_fields
from .models import LIMITS
from .showfile import ShowFile

SLOTS = 64
GROUPS = "abcde"
MODES = {"manual": 0, "auto": 1, "mute": 2}
MODE_NAMES = {raw: name for name, raw in MODES.items()}
METERS = {"gain": 0, "input": 1, "output": 2}
METER_NAMES = {raw: name for name, raw in METERS.items()}
WEIGHT = (-100.0, 15.0)
SLOT_KEYS = {"slot", "channel", "group", "mode", "preset", "weight_db", "override"}
MASTER_KEYS = {"group", "override", "mute", "recall_preset"}


def _values(show: ShowFile, section: str, path: str, field: str) -> list[Any]:
    return [row["value"] for row in read_fields(show, section, path, field)]


def _assignments(show: ShowFile) -> list[int]:
    """Slot of every input channel (index 0 = CH 1), 0 = not in the automixer."""
    return _values(show, "Mixing", f"InputChannel[0:{len(show.input_channel_names)}]/Automixer", "Assign")


def _slots(show: ShowFile) -> list[dict[str, Any]]:
    rd = lambda field: _values(show, "Mixing", f"DuganAutomixer/Channel[0:{SLOTS}]", field)
    group, mode, preset, weight, override = (rd(f) for f in ("Group", "ChMode", "ChModePreset", "Weight", "Override"))
    return [{"slot": i + 1, "group": GROUPS[group[i]] if group[i] < len(GROUPS) else group[i],
             "mode": MODE_NAMES.get(mode[i], mode[i]), "preset": MODE_NAMES.get(preset[i], preset[i]),
             "weight_db": weight[i] / 2, "override": bool(override[i])} for i in range(SLOTS)]


def settings(show: ShowFile, all_slots: bool = False) -> dict[str, Any]:
    """The automixer as the Editor shows it. Without all_slots only slots with a channel or changed settings."""
    names = show.input_channel_names
    channels: dict[int, list[int]] = {}
    for index, slot in enumerate(_assignments(show)):
        if slot:
            channels.setdefault(slot, []).append(index + 1)
    default = {"group": "a", "mode": "auto", "preset": "auto", "weight_db": 0.0, "override": False}
    limit = LIMITS[show.model].automixer_slots
    slots = []
    for row in _slots(show):
        found = channels.get(row["slot"], [])
        if row["slot"] > limit:  # stored, but the model does not have it: only report a channel left there
            if not found:
                continue
            row["hidden"] = True
        elif not (all_slots or found or any(row[key] != value for key, value in default.items())):
            continue
        row["channel"] = found[0] if found else None
        row["channel_name"] = names[found[0] - 1] if found else None
        if len(found) > 1:
            row["extra_channels"] = found[1:]
        slots.append(row)
    override = _values(show, "Setup", f"DuganAutomixer/Master[0:{len(GROUPS)}]", "Override")
    mute = _values(show, "Setup", f"DuganAutomixer/Master[0:{len(GROUPS)}]", "Mute")
    meter = _values(show, "Setup", "DuganAutomixer", "MeterType")[0]
    return {"meter": METER_NAMES.get(meter, meter),
            "groups": [{"group": g, "override": bool(override[i]), "mute": bool(mute[i])} for i, g in enumerate(GROUPS)],
            "slots": slots}


def _choice(item: dict[str, Any], key: str, choices: dict[str, int]) -> int:
    if item[key] not in choices:
        raise ValueError(f"{key} must be one of {', '.join(choices)}")
    return choices[item[key]]


def _flag(item: dict[str, Any], key: str) -> int:
    if type(item[key]) is not bool:
        raise ValueError(f"{key} must be true or false")
    return int(item[key])


def _weight(value: Any) -> int:
    if type(value) not in (int, float) or not WEIGHT[0] <= value <= WEIGHT[1] or value * 2 != int(value * 2):
        raise ValueError(f"weight_db must be between {WEIGHT[0]} and {WEIGHT[1]} in steps of 0.5")
    return int(value * 2)


def _free_slot(used: set[int], limit: int) -> int:
    for slot in range(1, limit + 1):
        if slot not in used:
            return slot
    raise ValueError(f"All {limit} automixer slots are taken")


def edits(show: ShowFile, slots: list[dict[str, Any]] | None = None, groups: list[dict[str, Any]] | None = None,
          meter: str | None = None) -> list[FieldEdit]:
    """slot item = {slot?, channel?, group?, mode?, preset?, weight_db?, override?}; only given fields change.

    channel puts that input channel into the slot (it leaves its old slot, and the slot's old channel leaves);
    channel 0 empties the slot. Without slot the channel keeps its slot or takes the first free one.
    group item = {group, override?, mute?, recall_preset?}.
    """
    assigned = _assignments(show)
    before = list(assigned)
    count = len(assigned)
    limit = LIMITS[show.model].automixer_slots
    current = _slots(show)[:limit]
    changed: dict[int, dict[str, int]] = {}
    seen_slots: set[int] = set()
    seen_channels: set[int] = set()
    pending: list[tuple[dict[str, Any], int | None, int | None]] = []
    for item in slots or []:
        unknown = set(item) - SLOT_KEYS
        if unknown:
            raise ValueError(f"Unknown keys: {', '.join(sorted(unknown))}")
        channel, slot = item.get("channel"), item.get("slot")
        if channel is not None:
            if type(channel) is not int or not 0 <= channel <= count:
                raise ValueError(f"channel must be 1-{count}, or 0 to empty the slot")
            if channel in seen_channels and channel:
                raise ValueError(f"CH {channel} is given twice")
            seen_channels.add(channel)
        if slot is not None:
            # A channel left in a slot the model does not have can still be taken out.
            emptying = channel == 0 and not set(item) - {"slot", "channel"}
            if type(slot) is not int or not 1 <= slot <= (SLOTS if emptying else limit):
                raise ValueError(f"slot must be 1-{limit}")
            if slot in seen_slots:
                raise ValueError(f"Slot {slot} is given twice")
            seen_slots.add(slot)
        elif not channel:
            raise ValueError("Give slot or channel for each entry")
        if not set(item) - {"slot"}:
            raise ValueError("Give at least one setting for each slot")
        pending.append((item, channel, slot))

    # Explicit slots first, so that automatically chosen ones do not collide with them.
    pending.sort(key=lambda entry: entry[2] is None)
    for item, channel, slot in pending:
        if slot is None:
            slot = assigned[channel - 1]
            if not 0 < slot <= limit:
                slot = _free_slot(set(assigned) | seen_slots, limit)
            if slot in seen_slots:
                raise ValueError(f"CH {channel} sits in slot {slot}, which is given separately; name the slot")
            seen_slots.add(slot)
        if channel is not None:
            assigned = [0 if value == slot else value for value in assigned]
            if channel:
                assigned[channel - 1] = slot
        if slot > limit:
            continue
        values = changed.setdefault(slot, {})
        if item.get("group") is not None:
            values["Group"] = _choice(item, "group", {g: i for i, g in enumerate(GROUPS)})
        if item.get("mode") is not None:
            values["ChMode"] = _choice(item, "mode", MODES)
        if item.get("preset") is not None:
            values["ChModePreset"] = _choice(item, "preset", MODES)
        if item.get("weight_db") is not None:
            values["Weight"] = _weight(item["weight_db"])
        if item.get("override") is not None:
            values["Override"] = _flag(item, "override")

    masters: list[FieldEdit] = []
    seen_groups: set[str] = set()
    for item in groups or []:
        unknown = set(item) - MASTER_KEYS
        if unknown:
            raise ValueError(f"Unknown keys: {', '.join(sorted(unknown))}")
        name = item.get("group")
        if name not in list(GROUPS) or name in seen_groups:
            raise ValueError("group must be one of a-e, each at most once")
        seen_groups.add(name)
        index = GROUPS.index(name)
        values = {field: _flag(item, key) for key, field in (("override", "Override"), ("mute", "Mute")) if item.get(key) is not None}
        recall = item.get("recall_preset") is not None and _flag(item, "recall_preset")
        if recall:
            if values:
                raise ValueError("recall_preset clears the group's override and mute; do not set them in the same step")
            values = {"Override": 0, "Mute": 0}
            for row in current:
                slot = row["slot"]
                new = changed.get(slot, {})
                if new.get("Group", GROUPS.find(str(row["group"]))) != index:
                    continue
                preset = new.get("ChModePreset", MODES.get(row["preset"], row["preset"]))
                if "ChMode" in new and new["ChMode"] != preset:
                    raise ValueError(f"Slot {slot}: recall_preset and a different mode in one step")
                changed.setdefault(slot, {})["ChMode"] = preset
        if not values:
            raise ValueError("Give at least one setting for each group")
        masters += [FieldEdit("Setup", f"DuganAutomixer/Master[{index}]", field, value) for field, value in values.items()]

    out = [FieldEdit("Mixing", f"InputChannel[{i}]/Automixer", "Assign", new)
           for i, (old, new) in enumerate(zip(before, assigned)) if old != new]
    out += [FieldEdit("Mixing", f"DuganAutomixer/Channel[{slot - 1}]", field, value)
            for slot, values in sorted(changed.items()) for field, value in values.items()]
    out += masters
    if meter is not None:
        if meter not in METERS:
            raise ValueError(f"meter must be one of {', '.join(METERS)}")
        out.append(FieldEdit("Setup", "DuganAutomixer", "MeterType", METERS[meter]))
    if not out and not slots:
        raise ValueError("Nothing to change")
    return out
