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
OBJECTS = ("geq_rack", "effect_rack", "premium_rack", "channel_link", "automixer", "external_input", "sub_in",
           "custom_fader_bank", "mix_bus_type", "port_patch", "port_ha")
TAP_TEMPOS = 4  # the Editor's Tap Tempo 1-4; the fifth entry is not verified
# output patch sources that are input ports ("port to port"), and the ones whose HA a recall can carry over
INPUT_SOURCES = ("omni_in", "aes_in", "dante_in", "usb_in", "py_in")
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
            if target != "geq_rack":
                raise ValueError(f"{kind}: only one side of {target} {number} is on; that is not verified")
            found.add((target, number, "AB"[sides.index(1)]))  # (rack, number) of a GEQ: the side that is on
        elif sides[0]:
            found.add((target, number, rack))
    for n in range(TAP_TEMPOS):
        if rf._get(data, section, ((kind, 0), ("TapTempo", n)), "On"):
            found.add(("tap_tempo", n + 1, None))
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
        if target == "fader_bank":  # DM Editor never recalls the selected banks, whatever the switches say
            continue
        if on != (target in factory):
            bad.add(target)
    base = ((kind, 0),)
    if rf._get(data, section, base + (("TapTempo", TAP_TEMPOS),), "On"):
        bad.add("tap_tempo 5")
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
            if target == "geq_rack" and rack:  # one side
                path = (("GEQRack2", number - 1), ("AB", "AB".index(rack)))
                regions.append(("Mixing", self.block("Mixing", path)))
            elif target == "geq_rack":
                regions.append(("Mixing", self.block("Mixing", (("GEQRack2", number - 1),))))
            elif target == "tap_tempo":
                regions.append(("Mixing", self.block("Mixing", (("Tempo", number - 1),))))
            elif target == "custom_fader_bank":
                if self._differs("Mixing", self.block("Mixing", (("DM7ControlCustomFader", 0),))):
                    raise ValueError("The DM7 Control faders differ from the scene; their recall with Focus or "
                                     "Recall Safe of the custom fader banks is not verified")
                regions.append(("Mixing", self.block("Mixing", (("CustomFaderBank", 0),))))
            elif target == "mix_bus_type":
                for bus in (2 * number - 2, 2 * number - 1):
                    relation = (("Mix", bus), ("Signal", 0))
                    if (self.value(self.now, "Mixing", relation, "Relation")
                            != self.value(self.scene, "Mixing", relation, "Relation")):
                        raise ValueError(f"The signal type of mix {bus + 1} differs from the scene; its recall with "
                                         "Focus or Recall Safe of the bus type is not verified")
                    regions.append(("Mixing", self.field("Mixing", (("Mix", bus),), "BusType")))
            elif target in ("port_patch", "port_ha"):
                continue  # they depend on the output patches, see _port_to_port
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

    def _unallocated(self, objects: set[Obj]) -> set[Obj]:
        """Safe racks that stay when Rack Allocation is not safe: a slot with another module than in the scene is
        recalled although the rack is safe, a GEQ with the same type stays (m346). An effect or premium rack with the
        same module and other content is not verified."""
        kept = set()
        for obj in objects:
            target, number, rack = obj
            if target == "geq_rack":
                name, path, field = "Mixing", (("GEQRack2", number - 1),), "Type"
                block = path
            elif target == "effect_rack":
                name, path, field = "FX", (("FX", number - 1), ("Param", 0)), "PluginName"
                block = (("FX", number - 1),)
            elif target == "premium_rack":
                name, field = "PremiumRack", "PluginName"
                path = block = (("PremiumRack2", rf.RACKS.index(rack)), ("PlugIn", number - 1))
            else:
                kept.add(obj)
                continue
            if self.value(self.now, name, path, field) != self.value(self.scene, name, path, field):
                continue
            if target != "geq_rack" and self._differs(name, self.block(name, block)):
                raise ValueError(f"{target} {number} is safe and differs from the scene while Rack Allocation is not "
                                 "safe; that is not verified")
            kept.add(obj)
        return kept

    def _insert_patches(self) -> list[tuple[str, slice]]:
        root = self.now["Mixing"][1].root
        return [("Mixing", self.block("Mixing", ((name, i), ("Insert", 0), ("Module", m))))
                for name in ("InputChannel", "Mix", "Matrix", "Stereo") for i in range(root.child(name).count)
                for m in range(4)]

    def _never_recalled(self, allocation_safe: bool = True) -> list[tuple[str, slice]]:
        """Regions every recall leaves as they are."""
        root = self.now["Mixing"][1].root
        paths = []
        for i in range(root.child("InputChannel").count):
            base = (("InputChannel", i),)
            for bank in (2, 3):
                paths += [base + (("HPF", bank),), base + (("LPF", bank),), base + (("PEQ", 0), ("Bank", bank))]
                paths += [base + (("Dynamics", d), (child, bank)) for d in (0, 1) for child in ("Bank", "KeyIn")]
        inserts = self._insert_patches() if allocation_safe else []
        racks = [(("EffectRack", 0),)] + [(("PremiumRack", r),) for r in range(root.child("PremiumRack").count)]
        for rack in racks if allocation_safe else []:
            collection = root
            for name, _ in rack:
                collection = collection.child(name)
            slots = collection.child("Slot")
            ports = slots.child("InputPort").count
            paths += [rack + (("Slot", s), ("InputPort", p)) for s in range(slots.count) for p in range(ports)]
        for i in range(root.child("GEQRack2").count):
            if allocation_safe and (self.value(self.now, "Mixing", (("GEQRack2", i),), "Type")
                                    != self.value(self.scene, "Mixing", (("GEQRack2", i),), "Type")):
                paths.append((("GEQRack2", i),))
        # the selected fader banks stay: in the factory state they are safe (m351), and DM Editor keeps them offline
        # also without that switch and with Fader Bank Select in Focus (m720, m721); a console is not verified
        console = root.child("Console").child("Course")
        paths += [(("Console", 0), ("Course", c), ("FaderBank", b)) for c in range(console.count)
                  for b in range(console.child("FaderBank").count)]
        return [("Mixing", self.block("Mixing", path)) for path in paths] + inserts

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

    def _output_ports(self):
        """(output point, index, path of its patch)."""
        for point in OUTPUTS:
            for i in range(self.now["Processing"][1].root.child(point).child("OutputPort").count):
                yield point, i, ((point, 0), ("OutputPort", i), ("Patch", 0))

    def _port_to_port(self, channel_ports: list) -> list[tuple[str, slice]]:
        """Patches of output ports that are fed by an input port now (Port Patch of Focus and Recall Safe)."""
        taken = {region.start for name, region in channel_ports if name == "Processing"}
        regions = []
        for point, _, path in self._output_ports():
            region = self.block("Processing", path)
            if not self._differs("Processing", region):
                continue
            now, then = (decode_source(self.value(side, "Processing", path, "Source"))["kind"]
                         for side in (self.now, self.scene))
            if now not in INPUT_SOURCES:
                if then in INPUT_SOURCES:
                    raise ValueError("An output port is patched to an input port in the scene only; its recall with "
                                     "Focus or Recall Safe of the port patch is not verified")
                continue
            if point == "Recorder" or region.start in taken:
                raise ValueError("A port to port patch would also follow a channel selection; that is not verified")
            regions.append(("Processing", region))
        return regions

    def _port_ha(self, result: dict[str, bytearray]) -> list[tuple[str, slice]]:
        """HA of the input ports that feed output ports after the recall (Port HA of Focus and Recall Safe)."""
        processing = self.now["Processing"][1]
        patched = bytes(processing.data_start) + result["Processing"]
        regions = {}
        for _, _, path in self._output_ports():
            source = decode_source(processing.locate_field(path, "Source")[0].read(patched))
            if source["kind"] == "omni_in":
                region = self.block("Processing", (("Omni", 0), ("InputPort", source["port"] - 1)))
                regions[region.start] = ("Processing", region)
            elif source["kind"] == "aes_in":
                path = (("AES", 0), ("InputPort", source["port"] - 1))
                if self._differs("Processing", self.block("Processing", path)):
                    raise ValueError("HA of a port to port AES input differs from the scene; that is not verified")
            elif source["kind"] == "dante_in":
                if self._differs("Mixing", self.block("Mixing", (("DanteRemoteControl", 0),))):
                    raise ValueError("Remote head amps differ from the scene; their recall with Port HA is not verified")
        return list(regions.values())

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
              focus_objects: set[Obj] = frozenset(), safe_objects: set[Obj] = frozenset(),
              allocation_safe: bool = True) -> dict[str, bytes]:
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
        if not allocation_safe:
            if focus is not None:
                raise ValueError("Focus Recall while Rack Allocation is not safe is not verified")
            objects = self._unallocated(objects)
        result = {name: bytearray(self._payload(base, name)) for name in COPIED}
        source = {name: self._payload(other, name) for name in COPIED}
        take = self._virtual_soundcheck(focus, safe)
        ports = self._port_regions(chosen)
        if ("port_patch", None, None) in objects:
            ports += self._port_to_port(ports)
        regions = self._channel_regions(chosen) + ports + self._object_regions(objects) + take
        for name, region in regions:
            result[name][region] = source[name][region]
        port_ha = self._port_ha(result) if ("port_ha", None, None) in objects else []
        for name, region in self._ha_regions(chosen, result) + port_ha:
            result[name][region] = source[name][region]
        if not allocation_safe:  # the insert source patches follow the scene even on a safe channel (m715)
            for name, region in self._insert_patches():
                result[name][region] = self._payload(self.scene, name)[region]
        current = {name: self._payload(self.now, name) for name in COPIED}
        # With Rack Allocation safe (the factory state) a slot with another module than in the scene stays, and so
        # do the rack input patches; without it both are recalled
        for name, region in self._never_recalled(allocation_safe) + (self._allocation() if allocation_safe else []):
            result[name][region] = current[name][region]
        return {name: bytes(payload) for name, payload in result.items()}
