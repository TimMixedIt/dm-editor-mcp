"""Which bytes a scene recall takes over when Focus Recall or Recall Safe is set (DM7).

Read from DM Editor 2.0.0 (m251 -> m252 Focus, m255 -> m257 Recall Safe, m251/m253 -> m256 factory state):
- With Focus on, only the selected parameters of the focused channels and DCAs are recalled. Recall Safe is the
  complement: everything is recalled except the selected parameters of the safe channels and DCAs.
- "patch" of a bus, matrix or stereo master is every output port that carries it now or in the scene; "direct out"
  also covers the ports carrying the channel's direct out.
- "HA" covers the OMNI ports in the channel's patch banks after the recall (48V, gain, phase).
Read from the same Editor in every recall (m262, m263), with or without Focus and Safe:
- input channels keep HPF/LPF 3+4, EQ banks 3+4, dynamics banks 3+4 and their key-ins;
- the selected fader banks stay ("Fader Bank" is safe in the factory state, m351);
- insert source patches stay, and in the factory state "Premium/FX/EQ Rack Allocation" is safe: rack input patches
  stay, and so does a slot that holds another module or EQ type than in the scene.
"""

from __future__ import annotations

from collections.abc import Iterable

from . import recall_filter as rf
from .fields import decode_source
from .mbdf import Section

COPIED = ("Mixing", "Processing", "FX", "PremiumRack")
OUTPUTS = ("Omni", "AES", "PY", "USB", "Dante", "Recorder")
MIXING = {"input": "InputChannel", "mix": "Mix", "matrix": "Matrix", "stereo": "Stereo", "dca": "DCA"}
# column -> child blocks of the Mixing object
COMMON = {"name": ("Label",), "eq": ("HPF", "LPF", "PEQ", "Proc"), "delay": ("Delay",), "insert": ("Insert",),
          "dca_assign": ("DCA",), "mute_assign": ("MuteGroup",), "to_matrix": ("ToMatrix",)}
BLOCKS = {
    "input": {**COMMON, "patch": ("InPatch",), "digital_gain": ("Input",), "direct_out": ("DirectOut",),
              "surround": ("Surround",), "pan": ("ToStereo",)},
    "mix": {**COMMON, "dyn1": ("Dynamics",), "pan": ("ToStereo", "Out")},
    "matrix": {**COMMON, "dyn1": ("Dynamics",), "pan": ("Out",)},
    "stereo": {**COMMON, "dyn1": ("Dynamics",), "pan": ("Out",)},
    "dca": {"name": ("Label",)},
}
Key = tuple[str, int]  # (target, number) as in recall_filter
# Virtual soundcheck patch of an input: recalled with a full selection (also with eq/fader/ha safe, m262), kept when the
# whole channel is safe (m263). Which column it belongs to is not known.
VSC_FREE = {"eq", "fader", "ha"}


# Racks and other objects with an Editor recall under Focus and Recall Safe (m342 ... m356)
OBJECTS = ("geq_rack", "effect_rack", "premium_rack", "channel_link", "automixer", "external_input", "sub_in")
MIXING_BLOCK = {"channel_link": "ChannelLink", "automixer": "DuganAutomixer", "external_input": "Dynamics"}
Obj = tuple[str, int | None, str | None]  # (target, number, rack)


def switched(data, section: Section, kind: str) -> set[Obj]:
    """Racks and other verified objects whose Focus or Recall Safe switch is on."""
    found: set[Obj] = set()
    for key in rf._all_objects():
        target, number, rack, side = key
        if target not in OBJECTS or side == "B":
            continue
        sides = [rf._on(data, section, kind, p) for p in rf._object_paths(target, number, rack, None)]
        if len(set(sides)) > 1:
            raise ValueError(f"{kind}: only one side of {target} {number} is on; that is not verified")
        if sides[0]:
            found.add((target, number, rack))
    return found


def selection(data, section: Section, kind: str) -> dict[Key, set[str]]:
    """Selected columns of every channel and DCA whose Focus or Recall Safe switch is on."""
    found: dict[Key, set[str]] = {}
    for key in rf._all_objects():
        target, number = key[0], key[1]
        if target not in rf.COLUMNS:
            continue
        path = rf._object_paths(*key)[0]
        if not rf._on(data, section, kind, path):
            continue
        full, partial = rf._selection(data, section, kind, target, path)
        if partial:
            raise ValueError(f"{kind}: {target} {number} has a partly selected column {partial}; not verified")
        if full:
            found[(target, number)] = set(full)
    return found


def unsupported(data, section: Section, kind: str, factory: Iterable[str]) -> list[str]:
    """Objects switched on (or off, for the factory ones of Recall Safe) whose effect on a recall is not verified."""
    bad = set()
    factory = set(factory)
    for key in rf._all_objects():
        target = key[0]
        if target in rf.COLUMNS or target in OBJECTS:
            continue
        on = any(rf._on(data, section, kind, p) for p in rf._object_paths(*key))
        if kind == "Focus" and target == "fader_bank":  # on in the factory state, changes nothing (m252)
            continue
        if on != (target in factory):
            bad.add(target)
    base = ((kind, 0),)
    if any(rf._get(data, section, base + (("TapTempo", n),), "On") for n in range(5)):
        bad.add("tap_tempo")
    if kind == "Focus" and any(rf._get(data, section, base + (("Console", 0), ("Course", c), ("FaderBank", 0)),
                                       "SelectedBank") for c in range(2)):
        bad.add("fader_bank selection")
    return sorted(bad)


class Recall:
    """Regions of the Current sections and the values they get. `now`/`scene`: section name -> (data, Section)."""

    def __init__(self, now: dict, scene: dict):
        for name in COPIED:
            if now[name][1].schema_md5 != scene[name][1].schema_md5:
                raise ValueError(f"Schema of {name} differs between scene and current")
        self.now, self.scene = now, scene
        self._cache: dict[tuple[int, str], bytes] = {}

    def _payload(self, side: dict, name: str) -> bytes:
        key = (id(side), name)
        if key not in self._cache:
            data, section = side[name]
            self._cache[key] = bytes(data[section.data_start:section.data_start + section.root.size * section.root.count])
        return self._cache[key]

    def block(self, name: str, path) -> slice:
        section = self.now[name][1]
        start, size = section.locate_block(path)
        return slice(start - section.data_start, start - section.data_start + size)

    def field(self, name: str, path, field: str) -> slice:
        section = self.now[name][1]
        region = section.locate_field(path, field)[0].region
        return slice(region.start - section.data_start, region.stop - section.data_start)

    def value(self, side: dict, name: str, path, field: str):
        data, section = side[name]
        return section.locate_field(path, field)[0].read(data)

    def _channel_regions(self, chosen: dict[Key, set[str]]) -> list[tuple[str, slice]]:
        """Regions of the channel blocks themselves (ports are handled separately)."""
        regions = []
        for (target, number), columns in chosen.items():
            stride = rf.CHANNELS[target][2]
            for entry in range((number - 1) * stride, number * stride):
                base = ((MIXING[target], entry),)
                counts = {c.name: c.count for c in self.now["Mixing"][1].root.child(MIXING[target]).children}
                for column in columns:
                    for child in BLOCKS[target].get(column, ()):
                        regions += [("Mixing", self.block("Mixing", base + ((child, i),))) for i in range(counts[child])]
                    if column in ("dyn1", "dyn2") and target == "input":
                        regions.append(("Mixing", self.block("Mixing", base + (("Dynamics", int(column == "dyn2")),))))
                    if column.startswith("to_mix_"):
                        first = int(column.split("_")[2]) - 1
                        regions += [("Mixing", self.block("Mixing", base + (("ToMix", i),)))
                                    for i in range(first, first + 12)]
                    if column in ("ch_on", "fader"):
                        regions.append(("Mixing", self.field("Mixing", base + (("Fader", 0),),
                                                             "On" if column == "ch_on" else "Level")))
        return regions

    def _virtual_soundcheck(self, focus, safe: dict[Key, set[str]]) -> list:
        """Regions to take from the other side for the virtual soundcheck patch."""
        every = set(rf.COLUMNS["input"])
        take = []
        for number in range(1, rf.CHANNELS["input"][1] + 1):
            selected, protected = None if focus is None else focus.get(("input", number), set()), safe.get(("input", number), set())
            if not protected and selected is None:
                continue
            region = ("Mixing", self.block("Mixing", (("InputChannel", number - 1), ("VirtualSC", 0))))
            if protected == every or selected == set():
                if focus is None:
                    take.append(region)  # base is the scene, keep the current patch
            elif (selected is None or selected == every) and protected <= VSC_FREE:
                if focus is not None:
                    take.append(region)
            elif self._payload(self.now, "Mixing")[region[1]] != self._payload(self.scene, "Mixing")[region[1]]:
                raise ValueError(f"The virtual soundcheck patch of input {number} differs from the scene; its recall "
                                 "with a partial Focus or Recall Safe selection is not verified")
        return take

    def _object_regions(self, objects: set[Obj]) -> list[tuple[str, slice]]:
        """Regions of switched racks and other objects."""
        regions = []
        for target, number, rack in objects:
            if target == "geq_rack":
                regions.append(("Mixing", self.block("Mixing", (("GEQRack2", number - 1),))))
            elif target == "effect_rack":
                regions.append(("FX", self.block("FX", (("FX", number - 1),))))
            elif target == "premium_rack":
                index = rf.RACKS.index(rack)
                keys = ("Mixing", self.block("Mixing", (("PremiumRack", index), ("Slot", number - 1))))
                if self._differs(*keys):
                    patches = [self.block("Mixing", (("PremiumRack", index), ("Slot", number - 1), ("KeyInInput", k)))
                               for k in range(2)]
                    if any(self._differs("Mixing", region) for region in patches):
                        raise ValueError(f"The key-in patch of premium rack {rack} {number} differs from the scene; "
                                         "its recall with Focus or Recall Safe is not verified")
                regions.append(("PremiumRack", self.block("PremiumRack", (("PremiumRack2", index), ("PlugIn", number - 1)))))
            elif target == "sub_in":
                root = self.now["Mixing"][1].root
                for name in ("Mix", "Matrix", "Stereo"):
                    counts = {c.name: c.count for c in root.child(name).children}
                    regions += [("Mixing", self.block("Mixing", ((name, i), ("SubIn", j))))
                                for i in range(root.child(name).count) for j in range(counts["SubIn"])]
            else:
                regions.append(("Mixing", self.block("Mixing", ((MIXING_BLOCK[target], 0),))))
        return regions

    def _never_recalled(self) -> list[tuple[str, slice]]:
        """Regions every recall leaves as they are."""
        root = self.now["Mixing"][1].root
        paths = []
        for i in range(root.child("InputChannel").count):
            base = (("InputChannel", i),)
            for bank in (2, 3):
                paths += [base + (("HPF", bank),), base + (("LPF", bank),), base + (("PEQ", 0), ("Bank", bank))]
                paths += [base + (("Dynamics", d), (child, bank)) for d in (0, 1) for child in ("Bank", "KeyIn")]
        for name in ("InputChannel", "Mix", "Matrix", "Stereo"):
            paths += [((name, i), ("Insert", 0), ("Module", m)) for i in range(root.child(name).count) for m in range(4)]
        racks = [(("EffectRack", 0),)] + [(("PremiumRack", r),) for r in range(root.child("PremiumRack").count)]
        for rack in racks:
            collection = root
            for name, _ in rack:
                collection = collection.child(name)
            slots = collection.child("Slot")
            ports = slots.child("InputPort").count
            paths += [rack + (("Slot", s), ("InputPort", p)) for s in range(slots.count) for p in range(ports)]
        for i in range(root.child("GEQRack2").count):
            if self.value(self.now, "Mixing", (("GEQRack2", i),), "Type") != self.value(self.scene, "Mixing", (("GEQRack2", i),), "Type"):
                paths.append((("GEQRack2", i),))
        # "Fader Bank" is safe in the factory state (required by the caller): the selected banks stay (m351)
        console = root.child("Console").child("Course")
        paths += [(("Console", 0), ("Course", c), ("FaderBank", b)) for c in range(console.count)
                  for b in range(console.child("FaderBank").count)]
        return [("Mixing", self.block("Mixing", path)) for path in paths]

    def _port_regions(self, chosen: dict[Key, set[str]]) -> list[tuple[str, slice]]:
        """Output ports that carry a selected bus, matrix, stereo master or direct out, now or in the scene."""
        def selected(code: int) -> bool:
            source = decode_source(code)
            kind, port = source["kind"], source.get("port")
            if kind == "ch_direct_out":
                return "direct_out" in chosen.get(("input", port), ())
            if kind in ("mix", "matrix"):
                return "patch" in chosen.get((kind, port), ())
            return kind == "stereo" and "patch" in chosen.get(("stereo", (port + 1) // 2), ())

        regions = []
        for point in OUTPUTS:
            ports = self.now["Processing"][1].root.child(point).child("OutputPort").count
            for i in range(ports):
                path = ((point, 0), ("OutputPort", i), ("Patch", 0))
                codes = [self.value(side, "Processing", path, "Source") for side in (self.now, self.scene)]
                if codes[0] != codes[1] and any(selected(code) for code in codes):
                    if point == "Recorder":
                        raise ValueError("A recorder output would be affected; that is not verified")
                    regions.append(("Processing", self.block("Processing", path)))
        return regions

    def _ha_regions(self, chosen: dict[Key, set[str]], result: dict[str, bytearray]) -> list[tuple[str, slice]]:
        """HA of the ports in the patch banks (in `result`) of the selected channels."""
        regions = []
        mixing = self.now["Mixing"][1]
        patched = bytes(mixing.data_start) + result["Mixing"]  # the payload at its offsets in the schema
        for (target, number), columns in chosen.items():
            if target != "input" or "ha" not in columns:
                continue
            base = (("InputChannel", number - 1), ("InPatch", 0))
            sources = [decode_source(mixing.locate_field(base + (("Bank", bank),), "Source")[0].read(patched))
                       for bank in (0, 1)]
            for bank, source in enumerate(sources):
                if source["kind"] == "omni_in":
                    region = self.block("Processing", (("Omni", 0), ("InputPort", source["port"] - 1)))
                    # seen for bank A, and for a channel switched to bank B while bank A held the OMNI port
                    if bank and source != sources[0] and self._differs("Processing", region):
                        raise ValueError(f"HA of the B patch of input {number} differs from the scene; not verified")
                    regions.append(("Processing", region))
                elif source["kind"] == "aes_in":
                    path = (("AES", 0), ("InputPort", source["port"] - 1))
                    if self._differs("Processing", self.block("Processing", path)):
                        raise ValueError("HA of an AES input differs from the scene; that is not verified")
                elif source["kind"] == "dante_in":
                    if self._differs("Mixing", self.block("Mixing", (("DanteRemoteControl", 0),))):
                        raise ValueError("Remote head amps differ from the scene; their recall with HA selected is not verified")
        return regions

    def _differs(self, name: str, region: slice) -> bool:
        return self._payload(self.now, name)[region] != self._payload(self.scene, name)[region]

    def _check_pairs(self, chosen: dict[Key, set[str]]) -> None:
        for (target, number), columns in chosen.items():
            if target not in ("input", "mix", "matrix"):
                continue
            partner = number + 1 if number % 2 else number - 1
            for side in (self.now, self.scene):
                if (self.value(side, "Mixing", ((MIXING[target], number - 1), ("Signal", 0)), "Relation")
                        and chosen.get((target, partner)) != columns):
                    raise ValueError(f"{target} {number} is paired; select the same parameters on {target} {partner}")

    def _allocation(self) -> list[tuple[str, slice]]:
        """Rack slots that hold another module than in the scene; they stay as they are."""
        regions = []
        slots = [("FX", (("FX", i), ("Param", 0))) for i in range(16)]
        slots += [("PremiumRack", (("PremiumRack2", r), ("PlugIn", i))) for r in range(6) for i in range(16)]
        for name, path in slots:
            if self.value(self.now, name, path, "PluginName") != self.value(self.scene, name, path, "PluginName"):
                regions.append((name, self.block(name, path)))
        return regions

    def merge(self, focus: dict[Key, set[str]] | None, safe: dict[Key, set[str]],
              focus_objects: set[Obj] = frozenset(), safe_objects: set[Obj] = frozenset()) -> dict[str, bytes]:
        """New payloads. `focus` is None when the scene recalls everything."""
        self._check_pairs(safe)
        if focus is None:
            base, other = self.scene, self.now
            chosen, objects = safe, safe_objects
        else:
            self._check_pairs(focus)
            base, other = self.now, self.scene
            chosen = {key: columns - safe.get(key, set()) for key, columns in focus.items()}
            objects = focus_objects - safe_objects
        result = {name: bytearray(self._payload(base, name)) for name in COPIED}
        source = {name: self._payload(other, name) for name in COPIED}
        take = self._virtual_soundcheck(focus, safe)
        regions = self._channel_regions(chosen) + self._port_regions(chosen) + self._object_regions(objects) + take
        for name, region in regions:
            result[name][region] = source[name][region]
        for name, region in self._ha_regions(chosen, result):
            result[name][region] = source[name][region]
        current = {name: self._payload(self.now, name) for name in COPIED}
        # Rack Allocation is safe (checked by the caller): a slot with another module than in the scene stays
        for name, region in self._never_recalled() + self._allocation():
            result[name][region] = current[name][region]
        return {name: bytes(payload) for name, payload in result.items()}
