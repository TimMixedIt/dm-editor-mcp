"""Local stdio MCP server for offline DM7 show files. One open show per process; nothing is written until save_show_as."""

from __future__ import annotations

from datetime import datetime, timezone
import functools
from importlib import metadata
import hashlib
import json
from pathlib import Path
from typing import Annotated, Any, Literal, Union

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictInt, StrictStr, StrictFloat

from . import compat
from .channel import TESTED_VERSIONS
from . import automixer, bus as bus_params, bus_setup, channel_eq, channel_input, custom_faders, insert as insert_params, channel_sends, dante, dynamics, fields, fx_params, fx_return, groups, presets, rack, rack_params, rack_presets, recall_filter, scenes, sub_in, switches, to_stereo, user_keys, FADER_OFF, FormatError, InputDifference, InputEdit, InputParameter as P, InputSource, PortKind, ShowFile
from .channel import StereoPair

MAX_BATCH = 500
READ_ONLY = {"readOnlyHint": True}


class PortRef(BaseModel):
    """Input patch source: omni 1-32, dante 1-144, aes 1-4, usb 1-18, py 1-64, mix 1-48, matrix 1-12, stereo 1-4 (ST A L, A R, B L, B R), cue 1-4 (CUE A L, A R, B L, B R), playback 1-2 (PB L, R). Rack outputs: fx port=slot 1-16 with side A|B (L|R), premium port=slot 1-16 with unit a-d and side A|B. unpatched takes no port."""

    model_config = ConfigDict(extra="forbid")
    kind: Literal["omni", "dante", "aes", "usb", "py", "mix", "matrix", "stereo", "cue", "playback", "fx", "premium", "unpatched"]
    port: StrictInt | None = None
    side: Literal["A", "B"] | None = None
    unit: Literal["a", "b", "c", "d"] | None = None


class Change(BaseModel):
    """One setting. Units: fader in 0.01 dB (-13800..1000, -32768 = off), pan -10..10, input_patch (input A) and input_patch_b (input B) = {"kind": ..., "port": n} as in PortRef or {"kind": "unpatched"}, a plain number means an OMNI port; input_bank = "A"|"B" selects the active input (unpaired channels only)."""

    model_config = ConfigDict(extra="forbid")
    channel: StrictInt
    parameter: Literal["name", "color", "icon", "fader", "on", "pan", "input_patch", "input_patch_b", "input_bank"]
    value: StrictStr | StrictBool | StrictInt | PortRef


class FieldChange(BaseModel):
    """One schema-addressed field. Path indices are zero-based, e.g. section Processing, path Dante/OutputPort[0]/Patch, field Source."""

    model_config = ConfigDict(extra="forbid")
    section: StrictStr
    path: StrictStr
    field: StrictStr
    value: StrictStr | StrictBool | StrictInt
    element: StrictInt = 0


class Source(BaseModel):
    """unpatched | raw (code) | stereo (port 1=ST A L, 2=ST A R, 3=ST B L, 4=ST B R) | ch_direct_out (1-120) | mix (1-48) | matrix (1-12) | omni_in (1-32) | aes_in (1-4) | dante_in (1-144) | usb_in (1-32) | py_in (1-64). Monitor sources: cue (1=A L, 2=A R, 3=B L, 4=B R), monitor (1=A L, 2=A R, 3=A C, 4=B L, 5=B R, 6=B C), surround_cue (1-6 = L, R, C, LFE, Ls, Rs), surround_monitor (1-12 = L, R, C, LFE, Ls, Rs, A1-A6). talkback (port 1), for output ports. Insert sources for rack inputs need point A-D: ins_ch (1-120), ins_mx (1-48), ins_mt (1-12), ins_st (1=ST A L, 2=ST A R, 3=ST B L, 4=ST B R); without point: ins_cue (1=A L, 2=A R, 3=B L, 4=B R), ins_mon (1=A L, 2=A R, 3=A C, 4=B L, 5=B R, 6=B C), ins_phones (1=L, 2=R)."""

    model_config = ConfigDict(extra="forbid")
    kind: Literal["unpatched", "raw", "stereo", "ch_direct_out", "mix", "matrix", "omni_in", "aes_in", "dante_in", "usb_in", "py_in",
                  "cue", "monitor", "surround_cue", "surround_monitor", "talkback",
                  "ins_ch", "ins_mx", "ins_mt", "ins_st", "ins_cue", "ins_mon", "ins_phones"]
    port: StrictInt | None = None
    point: Literal["A", "B", "C", "D"] | None = None
    code: StrictInt | None = None


class OutputPatch(BaseModel):
    """Patch one output port (one-based, as on the console) to a source."""

    model_config = ConfigDict(extra="forbid")
    point: Literal["omni_out", "aes_out", "py_out", "usb_out", "dante_out", "recorder_out"]
    port: StrictInt
    source: Source


class SubIn(BaseModel):
    """Sub In of one bus. stereo and cue numbers: 1=A L, 2=A R, 3=B L, 4=B R. Source kinds: unpatched, omni_in, aes_in, dante_in, usb_in, py_in. att_db: -96.0..24.0 in steps of 0.1. Only given fields change."""

    model_config = ConfigDict(extra="forbid")
    target: Literal["mix", "matrix", "stereo", "cue"]
    number: StrictInt
    source: Source | None = None
    att_db: StrictInt | StrictFloat | None = None


class RackSlot(BaseModel):
    """Premium Rack slot a-d, slot 1-16 (first slot unit of the module). module=null clears the slot. Optional input patches (L/R) use the Source model."""

    model_config = ConfigDict(extra="forbid")
    rack: Literal["a", "b", "c", "d"]
    slot: StrictInt
    module: StrictStr | None
    input_l: Source | None = None
    input_r: Source | None = None


class RackKeyIn(BaseModel):
    """Key in sources of one mounted DynamicEQ4. key_l/key_r are L/R on the stereo and side A/B on the Dual module. Only given keys change."""

    model_config = ConfigDict(extra="forbid")
    rack: Literal["a", "b", "c", "d"]
    slot: StrictInt
    key_l: Source | None = None
    key_r: Source | None = None


class RackParameters(BaseModel):
    """Plug-in parameters of one mounted Premium Rack module. side B only exists on Dual modules. parameters: name -> value (names and allowed values: list_rack_parameters)."""

    model_config = ConfigDict(extra="forbid")
    rack: Literal["a", "b", "c", "d"]
    slot: StrictInt
    side: Literal["A", "B"] = "A"
    parameters: dict[str, StrictBool | StrictInt | StrictFloat | StrictStr | dict[str, StrictInt]]


class FxParameters(BaseModel):
    """Plug-in parameters of the FX module starting at this slot. parameters: name -> value (names and allowed values: list_fx_parameters)."""

    model_config = ConfigDict(extra="forbid")
    slot: StrictInt
    parameters: dict[str, StrictBool | StrictInt | StrictFloat | StrictStr | dict[str, StrictInt]]


class TapTempo(BaseModel):
    """One of the four Tap Tempos."""

    model_config = ConfigDict(extra="forbid")
    tempo: StrictInt
    bpm: StrictInt


class FxSwitch(BaseModel):
    """Bypass and/or Tap Tempo assignment of the FX module starting at this slot. tempo: "off", 1-4 or "midi_clk"."""

    model_config = ConfigDict(extra="forbid")
    slot: StrictInt
    bypass: StrictBool | None = None
    tempo: StrictInt | Literal["off", "midi_clk"] | None = None


class PremiumSwitch(BaseModel):
    """Bypass and/or Tap Tempo assignment of one side of a Premium Rack module (side B only on Dual modules)."""

    model_config = ConfigDict(extra="forbid")
    rack: Literal["a", "b", "c", "d"]
    slot: StrictInt
    side: Literal["A", "B"] = "A"
    bypass: StrictBool | None = None
    tempo: StrictInt | Literal["off", "midi_clk"] | None = None


class FxSlot(BaseModel):
    """FX rack slot 1-16 (first slot unit of the module; stereo modules take two units). module=null clears the slot. Optional L/R input patches."""

    model_config = ConfigDict(extra="forbid")
    slot: StrictInt
    module: StrictStr | None
    input_l: Source | None = None
    input_r: Source | None = None


class EqSlot(BaseModel):
    """EQ rack slot 1-32 (sides A and B). module: Blank (or null), 31BandGEQ, Flex15GEQ or 8BandPEQ. Optional input patches for side A and B."""

    model_config = ConfigDict(extra="forbid")
    slot: StrictInt
    module: StrictStr | None
    input_a: Source | None = None
    input_b: Source | None = None


class _Eq(BaseModel):
    model_config = ConfigDict(extra="forbid")
    slot: StrictInt
    side: Literal["A", "B"] = "A"


class PeqBand(_Eq):
    """8BandPEQ band 1-8. freq_hz 20-20000, gain_db -18..18, q 0.1-16. Only given fields change."""

    kind: Literal["peq_band"]
    band: StrictInt
    freq_hz: float | None = None
    gain_db: float | None = None
    q: float | None = None
    bypass: StrictBool | None = None


class PeqShelf(_Eq):
    """8BandPEQ low or high shelving switch and Q (0.1-10)."""

    kind: Literal["peq_shelf"]
    shelf: Literal["low", "high"]
    on: StrictBool | None = None
    q: float | None = None


class PeqAttenuator(_Eq):
    """8BandPEQ attenuator, gain_db -18..0."""

    kind: Literal["peq_attenuator"]
    gain_db: float


class PeqNotch(_Eq):
    """8BandPEQ notch filter A-D: on, freq_hz 20-20000, q 0.1-63."""

    kind: Literal["peq_notch"]
    notch: Literal["A", "B", "C", "D"]
    on: StrictBool | None = None
    freq_hz: float | None = None
    q: float | None = None


class EqFilter(_Eq):
    """8BandPEQ high-pass or low-pass: on, freq_hz (20-20000), slope_db_oct (hpf 6, 12, 18, 24; lpf 6, 12)."""

    kind: Literal["hpf", "lpf"]
    on: StrictBool | None = None
    freq_hz: float | None = None
    slope_db_oct: StrictInt | None = None


class GeqBand(_Eq):
    """31BandGEQ or Flex15GEQ band 1-31 (20 Hz ... 20 kHz in third-octave steps), gain_db inside the side's limit (-15..15 by default). A Flex15GEQ side uses at most 15 bands."""

    kind: Literal["geq_band"]
    band: StrictInt
    gain_db: float


class GeqLimit(_Eq):
    """Gain limit of a 31BandGEQ or Flex15GEQ side: limit_db 15, 12, 6 (plus/minus) or -24 (cut only, -24..0). Gains outside the new limit must be set in the same call."""

    kind: Literal["geq_limit"]
    limit_db: StrictInt


EqSetting = Annotated[Union[PeqBand, PeqShelf, PeqNotch, PeqAttenuator, EqFilter, GeqBand, GeqLimit], Field(discriminator="kind")]


class DanteDevice(BaseModel):
    """Dante I/O device mount slot 1-24. model=null clears the slot. unit_id like Y003 (not needed for DVS)."""

    model_config = ConfigDict(extra="forbid")
    slot: StrictInt
    model: StrictStr | None
    unit_id: StrictStr | None = None


class DanteSetup(BaseModel):
    """Dante network setup. patch_by: console or dante_controller. bit_depth 24 or 32. latency_ms 0.25, 0.5, 1.0, 2.0 or 5.0. Only given fields change."""

    model_config = ConfigDict(extra="forbid")
    patch_by: Literal["console", "dante_controller"] | None = None
    bit_depth: Literal[24, 32] | None = None
    latency_ms: float | None = None
    preferred_leader: StrictBool | None = None


class DanteHeadAmp(BaseModel):
    """Remote head amp of a mounted Dante device (only Rio3224-D3 verified): slot 1-24, mic input port, gain_db -6..66, phantom (+48V), hpf_on."""

    model_config = ConfigDict(extra="forbid")
    slot: StrictInt
    port: StrictInt
    gain_db: float | None = None
    phantom: StrictBool | None = None
    hpf_on: StrictBool | None = None


class _ChEq(BaseModel):
    model_config = ConfigDict(extra="forbid")
    channel: StrictInt
    bank: Literal["A", "B"] = "A"


class ChEqBand(_ChEq):
    """Input channel EQ band 1-4: freq_hz 20-20000, gain_db -18..18, q 0.1-16, bypass. Bands 1 and 4 are shelving by default: shelf switches it, shelf_q (0.1-10) is then the Q shown in the Editor. Only given fields change."""

    kind: Literal["band"]
    band: StrictInt
    freq_hz: float | None = None
    gain_db: float | None = None
    q: float | None = None
    bypass: StrictBool | None = None
    shelf: StrictBool | None = None
    shelf_q: float | None = None


class ChEqAttenuator(_ChEq):
    """EQ attenuator of the bank, gain_db -30..0."""

    kind: Literal["attenuator"]
    gain_db: float


class ChEqFilter(_ChEq):
    """HPF or LPF of the bank: on, freq_hz (20-20000), slope_db_oct (hpf 6, 12, 18, 24; lpf 6, 12)."""

    kind: Literal["hpf", "lpf"]
    on: StrictBool | None = None
    freq_hz: float | None = None
    slope_db_oct: StrictInt | None = None


class ChEqType(_ChEq):
    """EQ type of the bank: PRECISE, AGGRESSIVE, SMOOTH or LEGACY."""

    kind: Literal["type"]
    eq_type: Literal["PRECISE", "AGGRESSIVE", "SMOOTH", "LEGACY"]


class ChEqOn(_ChEq):
    """EQ switch of the bank (the Editor's EQ button)."""

    kind: Literal["eq_on"]
    on: StrictBool


class ChEqActiveBank(_ChEq):
    """Which bank (A or B) is active on the channel; the `bank` field is the one to activate."""

    kind: Literal["active_bank"]


ChannelEqSetting = Annotated[Union[ChEqBand, ChEqAttenuator, ChEqFilter, ChEqType, ChEqOn, ChEqActiveBank], Field(discriminator="kind")]


class SendSetting(BaseModel):
    """One send. Advanced fields require a mono input to a stereo pair (MX: VARI) with Pan Link off.
    pan -63..63; pre_point 30=Pre Filter, 60=Pre Dyna1, 200=Pre Proc, 210=Mid Proc, 100=Pre Fader;
    post_point 110=Post Fader or 120=Post ON. Follow options are booleans. Advanced fields update both buses of the pair.
    level_db -138..10 or "-inf"; pre and on switch the selected send. Only given fields change."""

    model_config = ConfigDict(extra="forbid")
    channel: StrictInt  # channel, bus or stereo master number (stereo: 1=ST A, 2=ST B; bus and stereo only target MT)
    target: Literal["MX", "MT"]
    number: StrictInt
    level_db: float | Literal["-inf"] | None = None
    pre: StrictBool | None = None
    on: StrictBool | None = None
    pan: StrictInt | None = None
    pre_point: StrictInt | None = None
    post_point: StrictInt | None = None
    follow_on: StrictBool | None = None
    follow_fader: StrictBool | None = None
    follow_dca: StrictBool | None = None


class _Group(BaseModel):
    model_config = ConfigDict(extra="forbid")
    number: StrictInt


class DcaSetting(_Group):
    """DCA group 1-24: name (1-8 ASCII characters), color and icon (the input channel lists from get_capabilities), fader_db (-70..10 or "-inf") and mute_target POST (Post Only) or PRE_POST (Pre & Post). Only given fields change."""

    kind: Literal["dca"]
    name: StrictStr | None = None
    color: StrictStr | None = None
    icon: StrictStr | None = None
    fader_db: float | Literal["-inf"] | None = None
    mute_target: Literal["POST", "PRE_POST"] | None = None


class MuteGroupSetting(_Group):
    """Mute group 1-12: name (1-8 ASCII characters)."""

    kind: Literal["mute"]
    name: StrictStr


class AssignSetting(_Group):
    """Put (assigned=true) or remove one member from group `number` of `group` (dca 1-24 or mute 1-12). member CH (input channel 1-120), MX (mix bus 1-48), MT (matrix 1-12) or ST (1 = ST A, 2 = ST B); index is its number. A member can be in several groups."""

    kind: Literal["assign"]
    group: Literal["dca", "mute"]
    member: Literal["CH", "MX", "MT", "ST"]
    index: StrictInt
    assigned: StrictBool


GroupSetting = Annotated[Union[DcaSetting, MuteGroupSetting, AssignSetting], Field(discriminator="kind")]


class KeyInSetting(BaseModel):
    """Key-in of the bank: source SELF, OTHER_PRE_DYN1 (needs channel 1-24), MIX_OUT (needs mix 1-48) or EXT1-EXT4; filter NONE, HPF, BPF or LPF with freq_hz 20-20000; q 0.1-10 (only BPF uses it)."""

    model_config = ConfigDict(extra="forbid")
    source: Literal["SELF", "OTHER_PRE_DYN1", "MIX_OUT", "EXT1", "EXT2", "EXT3", "EXT4"] | None = None
    channel: StrictInt | None = None
    mix: StrictInt | None = None
    filter: Literal["NONE", "HPF", "BPF", "LPF"] | None = None
    freq_hz: float | None = None
    q: float | None = None


class ExtPatch(BaseModel):
    """Shared patch of key-in input EXT1-EXT4, e.g. {"ext": 3, "source": {"kind": "omni_in", "port": 32}}; it is the same for every dynamics."""

    model_config = ConfigDict(extra="forbid")
    ext: StrictInt
    source: dict[str, Any]


class DynamicsSetting(BaseModel):
    """One dynamics bank. number is the channel (1-120), bus (1-48), matrix (1-12) or stereo master (1=ST A, 2=ST B); dyn 1 or 2 only for channels. Giving `type` (Gate, Legacy Comp, Comp 260, Expander, Ducking, De-Esser, FET Limiter, Diode Bridge Comp) resets the bank to that type's factory values first, then `params` apply. Params per type: Gate and Ducking threshold_db, attack_ms, range_db (or "-inf"), hold_ms, decay_ms; Legacy Comp and Expander threshold_db, attack_ms, release_ms, ratio (1-25.4 or "inf"), knee 0-5, out_gain_db; Comp 260 the same with ratio 1-100 and attack_ms 0.01-80; De-Esser threshold_db, freq_hz, q, filter BELL or H.SHELF; FET Limiter input_db and output_db (-54..0), ratio 4, 8, 12, 20 or "ALL", attack_ms 0.02-0.80, release_ms 50-1100, io_link true/false; Diode Bridge Comp threshold_db (-50..0), ratio 1.5, 2, 3, 4, 6, 12 or 20, recovery 100ms, 400ms, 800ms, 1500ms, auto1 or auto2, gain_db 0-20. key_in sets the key-in source and filter of the bank, ext_patch the shared EXT IN patches."""

    model_config = ConfigDict(extra="forbid")
    number: StrictInt
    dyn: StrictInt = 1
    bank: Literal["A", "B"] = "A"
    type: Literal["Gate", "Legacy Comp", "Comp 260", "Expander", "Ducking", "De-Esser", "FET Limiter", "Diode Bridge Comp"] | None = None
    on: StrictBool | None = None
    mix_balance: StrictInt | None = None
    active_bank: Literal["A", "B"] | None = None
    params: dict[str, float | str | bool] | None = None
    key_in: KeyInSetting | None = None
    ext_patch: ExtPatch | None = None


class BusSetting(BaseModel):
    """Basics of a mix bus MX1-48 (or, with target matrix/stereo, a matrix MT1-12 or stereo master 1=ST A, 2=ST B; `bus` is that number); only given fields change. name 1-8 ASCII characters, color and icon from get_capabilities (the input channel lists), fader_db -70..10 or "-inf", delay_ms 0-1000, eq_order EQ>DYN1 or DYN1>EQ, balance -63..63 (stereo masters only), mono true/false (ST B only: same signal on L and R of ST B)."""

    model_config = ConfigDict(extra="forbid")
    bus: StrictInt
    name: StrictStr | None = None
    color: StrictStr | None = None
    icon: StrictStr | None = None
    fader_db: float | Literal["-inf"] | None = None
    fader_on: StrictBool | None = None
    delay_on: StrictBool | None = None
    delay_ms: float | None = None
    eq_order: Literal["EQ>DYN1", "DYN1>EQ"] | None = None
    balance: StrictInt | None = None
    mono: StrictBool | None = None


class BusSetupSetting(BaseModel):
    """Setup of one bus pair by its first (odd) bus number: 3 is MX3/4 (MT3/4 with target matrix). signal_type "STEREO" or "MONO_X2" (a pair with Pan Link on needs pan_link false with it); bus_type "FIXED" or "VARI" (mix buses; the pair must be Mono x2; resets the input sends: FIXED 0 dB and off, VARI -inf and on); pan_link (mix buses; the pair must be stereo; true copies the ToStereo pans of all 120 inputs to the pair's sends, false keeps the send pans). Only given fields change."""

    model_config = ConfigDict(extra="forbid")
    pair: StrictInt
    signal_type: StrictStr | None = None
    bus_type: StrictStr | None = None
    pan_link: StrictBool | None = None

class ToStereoSetting(BaseModel):
    """To Stereo of one input channel (1-120) or mix bus (1-48; `number` is that number). Only given fields change. st_a/st_b switch ST A/ST B, to_lcr the LCR send, mode ST or LCR, csr 0-100, pan -63..63. point (bus only): ST A/B send point PRE_FILTER, PRE_PROC, MID_PROC, PRE_DELAY, PRE_FADER, POST_FADER or POST_ON (all seven confirmed in the Editor, m64-m66). follow_on/follow_fader/follow_dca (bus only, experimental): the Follow bits of the bus; DM Editor 2.0.0 shows no switch for them, so their effect is unverified. A bus in a stereo pair writes both entries; a channel's pan also writes its sends on linked pairs (Pan Link)."""

    model_config = ConfigDict(extra="forbid")
    number: StrictInt
    st_a: StrictBool | None = None
    st_b: StrictBool | None = None
    mode: Literal["ST", "LCR"] | None = None
    to_lcr: StrictBool | None = None
    csr: StrictInt | None = None
    pan: StrictInt | None = None
    point: StrictStr | None = None
    follow_on: StrictBool | None = None
    follow_fader: StrictBool | None = None
    follow_dca: StrictBool | None = None

class AutomixerSlot(BaseModel):
    """One of the 64 automixer slots (1-12 on DM5 and DM5 Compact). Give slot, channel or both; only given settings change. channel puts input channel 1-120 into the slot (it leaves its old slot, the slot's old channel leaves), 0 empties the slot; without slot the channel keeps its slot or takes the first free one. Settings stay with the slot when the channel moves. group a-e, mode and preset manual/auto/mute, weight_db -100..15 in steps of 0.5, override = channel override switch."""

    model_config = ConfigDict(extra="forbid")
    slot: StrictInt | None = None
    channel: StrictInt | None = None
    group: Literal["a", "b", "c", "d", "e"] | None = None
    mode: Literal["manual", "auto", "mute"] | None = None
    preset: Literal["manual", "auto", "mute"] | None = None
    weight_db: StrictFloat | StrictInt | None = None
    override: StrictBool | None = None

class AutomixerGroup(BaseModel):
    """Master of one automixer group a-e: override and mute switch. recall_preset true is the Editor's preset button: every slot of the group takes its preset mode, and the group's override and mute go off."""

    model_config = ConfigDict(extra="forbid")
    group: Literal["a", "b", "c", "d", "e"]
    override: StrictBool | None = None
    mute: StrictBool | None = None
    recall_preset: StrictBool | None = None

class ChannelInputSetting(BaseModel):
    """Polarity, digital gain, delay and delay point of one input channel (1-120). Only given fields change. gain_db -96..24 in steps of 0.1, delay_ms 0..1000 in steps of 0.01. On a stereo pair, ganged gain and delay are written to both channels, delay_point always, polarity never."""

    model_config = ConfigDict(extra="forbid")
    channel: StrictInt
    polarity: StrictBool | None = None
    gain_db: StrictFloat | StrictInt | None = None
    delay_on: StrictBool | None = None
    delay_ms: StrictFloat | StrictInt | None = None
    delay_point: Literal["PRE_FILTER", "PRE_DYN1", "PRE_FADER", "POST_FADER"] | None = None


class FaderContent(BaseModel):
    """What a fader carries. kind none clears it. number: channel 1-120, mix 1-48, matrix 1-12, stereo 1=ST A L / 2=ST A R / 3=ST B L / 4=ST B R, dca 1-24, monitor 1=A / 2=B, cue 1=A / 2=B. send_main, selected_ch, surround_monitor, immersive_main and immersive_reverb take no number. raw takes code (e.g. read from another bank)."""

    model_config = ConfigDict(extra="forbid")
    kind: Literal["none", "channel", "mix", "matrix", "stereo", "dca", "monitor", "cue", "send_main", "selected_ch",
                  "surround_monitor", "immersive_main", "immersive_reverb", "raw"]
    number: StrictInt | None = None
    code: StrictInt | None = None


class CustomFader(FaderContent):
    """One fader position (1-12) of a custom fader bank."""

    position: StrictInt


class CustomFaderBankSetting(BaseModel):
    """One custom fader bank: bay L or C, layer 1-4, row A-E. Only the given name and fader positions change."""

    model_config = ConfigDict(extra="forbid")
    bay: Literal["L", "C"]
    layer: StrictInt
    row: StrictStr
    name: StrictStr | None = None
    faders: list[CustomFader] = Field(default_factory=list)


class UserDefinedKeySetting(BaseModel):
    """One user defined key, knob or encoder. area with bank and key range: keys (Editor target Surface, A-D, 1-6), screen (Utility Screen, "1"-"4", 1-12), knobs ("1"-"4", 1-4 = knobs A-D), encoders (bank "1", 1-5 = Encoder Mode, function only), control_keys (DM7 Control, A-D, 1-12), control_e (keys E1-E4, bank "1"; "2" and "3" unconfirmed), control_f (keys F1-F2, same banks), control_knobs ("1", 1-4). function is a Setting text from list_user_defined_key_functions of the same kind. label: keys up to 4 lines of 10 characters, knobs up to 3 lines of 16. A new function brings its own label and color unless given."""

    model_config = ConfigDict(extra="forbid")
    area: Literal["keys", "screen", "knobs", "encoders", "control_keys", "control_e", "control_f", "control_knobs"]
    bank: StrictStr
    key: StrictInt
    function: StrictStr | None = None
    label: list[StrictStr] | None = None
    color: StrictStr | None = None


class InsertSetting(BaseModel):
    """Insert of an input channel (1-120), mix bus (1-48), matrix (1-12) or stereo master (1=ST A L, 2=ST A R, 3=ST B L, 4=ST B R), chosen by the tool's source; only given fields change. point: channel PRE_FILTER, PRE_DYN1, PRE_FADER, POST_ON; bus, matrix and stereo PRE_PROC, PRE_FILTER, PRE_DELAY, POST_FADER, POST_ON. on and point of a stereo master apply to both L and R. slots A-D each take {"rack":"none"}, {"rack":"premium","unit":"a"|"b"|"c"|"d","slot":1-16,"side":"A"|"B"}, {"rack":"fx","slot":1-16,"side":..}, {"rack":"eq","slot":1-32,"side":..} or {"rack":"outboard","send":{"kind":"omni_out"|"aes_out"|"dante_out"|"usb_out"|"py_out","port":n},"return":{"kind":"omni_in"|"aes_in"|"dante_in"|"usb_in"|"py_in","port":n}}. replace=true takes over a rack input, rack return or output port that is already in use."""

    model_config = ConfigDict(extra="forbid")
    number: StrictInt
    on: StrictBool | None = None
    point: Literal["PRE_FILTER", "PRE_DYN1", "PRE_FADER", "POST_ON", "PRE_PROC", "PRE_DELAY", "POST_FADER"] | None = None
    slots: dict[str, dict[str, Any]] | None = None
    replace: StrictBool = False


class FxReturn(BaseModel):
    """FX output into an input channel (1-120). fx: FX slot 1-16, null unpatches the channel input. side A = L, B = R. bank: the channel's input bank."""

    model_config = ConfigDict(extra="forbid")
    channel: StrictInt
    fx: StrictInt | None
    side: Literal["A", "B"] = "A"
    bank: Literal["A", "B"] = "A"


class Block(BaseModel):
    """A whole collection instance, e.g. section Mixing, path InputChannel[0] (zero-based)."""

    model_config = ConfigDict(extra="forbid")
    section: StrictStr
    path: StrictStr


def _plain(value: Any) -> Any:
    if isinstance(value, InputSource):
        return {"kind": value.kind.value, "port": value.port, "raw": value.raw,
                **({"side": value.side} if value.side else {}), **({"unit": value.unit} if value.unit else {})}
    if isinstance(value, StereoPair):
        return {"partner": value.partner, "raw_relation": value.raw_relation}
    return value


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _edit(change: Change) -> InputEdit:
    value = change.value
    if isinstance(value, PortRef):
        value = InputSource(PortKind(value.kind), value.port, side=value.side, unit=value.unit)
    elif change.parameter in ("input_patch", "input_patch_b") and type(value) is int:
        value = InputSource.omni(value)
    return InputEdit(change.channel, P(change.parameter), value)


def _diff(difference: InputDifference) -> dict[str, Any]:
    return {"channel": difference.channel, "parameter": difference.parameter.value,
            "before": _plain(difference.before), "after": _plain(difference.after)}


class Session:
    def __init__(self) -> None:
        self.path: Path | None = None
        self.source_hash = ""
        self.history: list[ShowFile] = []  # history[0] = as opened, history[-1] = candidate
        self.log: list[dict[str, Any]] = []  # applied change batches, parallel to history[1:]

    @property
    def show(self) -> ShowFile:
        if not self.history:
            raise ValueError("No show is open. Call open_show first.")
        return self.history[-1]

    def info(self) -> dict[str, Any]:
        show = self.show
        return {"path": str(self.path), "source_sha256": self.source_hash, "model": show.model,
                "format_version": show.header.version, "input_channels": len(show.input_channel_names),
                "validation": {"containers": show.validation.containers,
                               "compressed_entries": show.validation.compressed_entries,
                               "schema_checksums": show.validation.schema_checksums},
                "compatibility": compat.check(show),
                "applied_batches": len(self.log)}

    def open(self, path: str) -> dict[str, Any]:
        target = Path(path).expanduser()
        show = ShowFile.open(target)
        self.path, self.source_hash, self.history, self.log = target.resolve(), _sha256(target), [show], []
        return self.info()

    def stage(self, result: ShowFile, entry: dict[str, Any], preview: bool) -> dict[str, Any]:
        """Return the entry; unless previewing, make `result` the new candidate and log it."""
        entry = _for_version(entry)
        if not preview and result is not self.show:
            self.history.append(result)
            self.log.append(entry)
        return {"preview": preview, "applied_batches": len(self.log), **entry}

    def edits(self, changes: list[Change]) -> list[InputEdit]:
        if not 1 <= len(changes) <= MAX_BATCH:
            raise ValueError(f"A batch needs 1 to {MAX_BATCH} changes")
        return [_edit(change) for change in changes]

    def save(self, destination: str) -> dict[str, Any]:
        show = self.show
        target = Path(destination).expanduser()
        if target.suffix.lower() != ".dmxf":
            raise ValueError("The destination must end in .dmxf")
        if target.exists():
            raise FileExistsError(f"Refusing to overwrite {target}")
        if _sha256(self.path) != self.source_hash:
            raise FormatError("The source file changed on disk since open_show. Reopen it first.")
        written = show.save_as(target)
        again = ShowFile.open(written)  # re-read what actually landed on disk
        if again.to_bytes() != show.to_bytes():
            raise FormatError(f"Written file differs from the candidate: {written}")
        capabilities = {c.parameter.value: c.status for c in show.capabilities()}
        record = {
            "time": datetime.now(timezone.utc).isoformat(timespec="seconds"), "source": str(self.path),
            "source_sha256": self.source_hash, "target": str(written.resolve()), "target_sha256": _sha256(written),
            "model": show.model, "format_version": show.header.version, "batches": self.log,
            "compatibility": compat.check(show),
            "status": {"file_written_and_reread": True,
                       "editor_roundtrip": "not run for this file; field status below refers to the local test series",
                       "fields": capabilities,
                       "generic_fields": "experimental unless the area is listed as confirmed in each change"},
        }
        audit = written.with_name(written.name + ".audit.json")
        audit.write_text(json.dumps(record, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        return record | {"audit_file": str(audit)}


session = Session()
server = MCPServer("dm-editor-mcp", version=metadata.version("dm-editor-mcp"), instructions=(
    "Offline Yamaha DM7, DM7 Compact, DM5 and DM5 Compact showfile editing (a status is confirmed or experimental per function, the same for all four models). Open a .dmxf, preview_changes, apply_changes, then save_show_as to a NEW file. "
    "The source file is never modified. Channel numbers are one-based. "
    "Ask instead of guessing: when a choice is unclear or a matter of taste, ask the user "
    "(at most four questions per round, recommendation first). "
    "Before building a showfile from an input list, read get_build_guide (workflow, DM7 limits, template, tool mapping). "
    "Its skill topic also suggests colors per instrument group."))


def _downgrade(value: Any) -> Any:
    """Copy of a tool result in which every "confirmed" status reads "experimental"."""
    if isinstance(value, dict):
        return {key: "experimental" if key == "status" and item == "confirmed" else _downgrade(item)
                for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_downgrade(item) for item in value]
    return value


def _for_version(value: Any) -> Any:
    """The Editor evidence covers TESTED_VERSIONS only, so no other version is "confirmed"."""
    if session.history and session.show.header.version_bytes not in TESTED_VERSIONS:
        return _downgrade(value)
    return value


def tool(**options):
    """Register a tool; expected failures reach the client with their message instead of a generic error."""
    def register(function):
        @functools.wraps(function)
        def call(*args, **kwargs):
            try:
                return _for_version(function(*args, **kwargs))
            except (ValueError, TypeError, OSError, FormatError) as error:
                raise ToolError(f"{type(error).__name__}: {error}") from error
        return server.tool(**options)(call)
    return register


@tool(annotations=READ_ONLY)
def open_show(path: str) -> dict[str, Any]:
    """Open a DM7 or DM5 (full or Compact) .dmxf (read-only) and make it the working show. Replaces any previously opened show."""
    return session.open(path)


@tool(annotations=READ_ONLY)
def get_show_info() -> dict[str, Any]:
    """Model, format version, validation counts and source hash of the open show."""
    return session.info()


@tool(annotations=READ_ONLY)
def get_capabilities() -> list[dict[str, Any]]:
    """Per input parameter: confirmed/experimental status, read/write support, units, bounds and choices for the open show."""
    return [{"parameter": c.parameter.value, "status": c.status, "read": c.read, "write": c.write, "model": c.model,
             "format_version": c.format_version, "editor_version": c.editor_version, "units": c.units,
             "bounds": c.bounds, "choices": c.choices,
             **({"dedicated_tool": "edit_stereo_pair", "dedicated_tool_apply_enabled": c.read}
                if c.parameter == P.STEREO_PAIR else {})} for c in session.show.capabilities()]


@tool(annotations=READ_ONLY)
def get_channels(first: int = 1, last: int = 8) -> list[dict[str, Any]]:
    """Current (candidate) values of input channels first..last (one-based, inclusive, at most 120)."""
    show = session.show
    if not 1 <= first <= last <= len(show.input_channel_names):
        raise ValueError(f"Range must satisfy 1 <= first <= last <= {len(show.input_channel_names)}")
    parameters = [c.parameter for c in show.capabilities() if c.read]
    rows = []
    for channel in range(first, last + 1):
        row: dict[str, Any] = {"channel": channel}
        for parameter in parameters:
            row[parameter.value] = _plain(show.input_value(channel, parameter))
        if row.get("fader") is not None:
            row["fader_db"] = None if row["fader"] == FADER_OFF else row["fader"] / 100
        rows.append(row)
    return rows


@tool(annotations=READ_ONLY)
def validate_show() -> dict[str, Any]:
    """Re-parse the candidate from its bytes and check every container, checksum and section."""
    show = ShowFile.from_bytes(session.show.to_bytes())
    return {"ok": True, "model": show.model, "format_version": show.header.version,
            "containers": show.validation.containers, "schema_checksums": show.validation.schema_checksums}


@tool(annotations=READ_ONLY)
def preview_changes(changes: list[Change]) -> dict[str, Any]:
    """Validate the whole batch against the candidate and return before/after per setting. Writes nothing. One invalid entry rejects the batch."""
    differences = session.show.preview_input_edits(session.edits(changes))
    return {"changes": [_diff(d) for d in differences], "unchanged": len(changes) - len(differences)}


@tool(annotations={"destructiveHint": False, "idempotentHint": False})
def apply_changes(changes: list[Change]) -> dict[str, Any]:
    """Apply the batch to the in-memory candidate (all or nothing). Nothing reaches disk until save_show_as."""
    edits = session.edits(changes)
    before = session.show
    after = before.edit_inputs(edits)
    if after is not before:
        session.history.append(after)
        session.log.append({"changes": [c.model_dump() for c in changes],
                            "result": [_diff(d) for d in before.preview_input_edits(edits)]})
    return {"applied": len(session.log), "info": session.info()}


@tool(annotations=READ_ONLY)
def list_sections() -> list[dict[str, Any]]:
    """All data sections of the open show (Mixing, Processing, FX, PremiumRack, SceneInfo, PresetInfo, Setup, ConsoleSetup)."""
    return fields.list_sections(session.show)


@tool(annotations=READ_ONLY)
def describe_schema(section: str, path: str = "") -> dict[str, Any]:
    """Children (with counts) and parameters (type, width) at a schema path, e.g. section Processing, path Dante. Indices are zero-based. Start with path empty."""
    return fields.describe(session.show, section, path)


@tool(annotations=READ_ONLY)
def read_fields(section: str, path: str, field: str, element: int = 0) -> list[dict[str, Any]]:
    """Read a field, optionally over a range: path 'Omni/OutputPort[0:16]/Patch', field 'Source'. At most 512 values. Patch sources show kind unpatched/omni or raw with hex."""
    return fields.read_fields(session.show, section, path, field, element)


def _field_result(result: ShowFile, differences: tuple[fields.FieldDifference, ...], preview: bool) -> dict[str, Any]:
    entry = {"kind": "fields", "result": [{"section": d.section, "path": d.path, "field": d.field, "element": d.element,
                                           "before": d.before, "after": d.after, "status": d.status} for d in differences]}
    return session.stage(result, entry, preview)


@tool(annotations={"destructiveHint": False, "idempotentHint": False})
def edit_stereo_pair(source: StrictInt, partner: StrictInt, paired: StrictBool, preview: StrictBool = True) -> dict[str, Any]:
    """Preview pairing from source to partner or breaking their pair. Use preview=false to stage a validated edit in Current. Explicitly unpair occupied channels first."""
    result, differences = session.show.edit_stereo_pair(source, partner, paired=paired)
    entry = {"kind": "stereo_pair", "source": source, "partner": partner, "paired": paired,
             "result": [{"section": d.section, "path": d.path,
                         "channel": int(d.path.removeprefix("InputChannel[").partition("]")[0]) + 1,
                         "field": d.field,
                         "element": d.element, "before": d.before, "after": d.after,
                         "status": d.status} for d in differences],
             "note": "Only changed fields are listed; copied fields already equal are omitted. Stored scenes are unchanged."}
    return session.stage(result, entry, preview)


@tool(annotations={"destructiveHint": False, "idempotentHint": False})
def apply_field_changes(changes: list[FieldChange], preview: bool = False) -> dict[str, Any]:
    """Write schema-addressed fields (all or nothing; type and width checked, then re-read). Experimental: semantic ranges are unknown, so check the result in DM Editor. preview=true changes nothing."""
    result, differences = fields.edit_fields(session.show, [fields.FieldEdit(**c.model_dump()) for c in changes])
    return _field_result(result, differences, preview)


@tool(annotations={"destructiveHint": False, "idempotentHint": False})
def apply_output_patches(patches: list[OutputPatch], preview: bool = False) -> dict[str, Any]:
    """Patch output ports (OMNI/AES/PY/USB/Dante/Recorder outputs, ports one-based). Source kinds: see the Source model (unpatched, mix, matrix, stereo, ch_direct_out, omni_in, dante_in, usb_in, py_in, aes_in, cue, monitor, surround_cue, surround_monitor, talkback, the ins_* insert sends, raw). recorder_out cannot be checked in DM Editor, which has no Recorder screen. preview=true changes nothing."""
    counts = fields.output_counts(session.show)
    edits = [fields.output_edit(p.point, p.port, p.source.model_dump(exclude_none=True), counts) for p in patches]
    return _field_result(*fields.edit_fields(session.show, edits), preview)


@tool(annotations=READ_ONLY)
def get_sub_in(target: Literal["mix", "matrix", "stereo", "cue"] | None = None) -> list[dict[str, Any]]:
    """Sub In patch and attenuator. With target: every entry of that kind. Without: only patched or attenuated entries of all kinds."""
    return sub_in.read_all(session.show, target)


@tool(annotations={"destructiveHint": False, "idempotentHint": True})
def apply_sub_in(sub_ins: list[SubIn], preview: bool = False) -> dict[str, Any]:
    """Patch the Sub In of mix, matrix, stereo and cue buses and set its attenuator. Paired buses are not mirrored: give both entries. preview=true changes nothing."""
    items = [{k: v for k, v in item.model_dump(exclude_none=True).items()} for item in sub_ins]
    return _field_result(*fields.edit_fields(session.show, sub_in.edits(items)), preview)


@tool(annotations={"destructiveHint": False, "idempotentHint": False})
def copy_blocks_from_show(donor_path: str, blocks: list[Block], preview: bool = False) -> dict[str, Any]:
    """Copy whole parameter blocks (e.g. a rack slot with its module and settings) from another show with an identical schema. Build the block once in DM Editor, save it, and use that file as donor. preview=true changes nothing."""
    donor = ShowFile.open(Path(donor_path).expanduser())
    result, report = fields.copy_blocks(session.show, donor, [fields.BlockCopy(b.section, b.path) for b in blocks])
    entry = {"kind": "blocks", "donor": str(Path(donor_path).expanduser().resolve()), "donor_sha256": _sha256(Path(donor_path).expanduser()),
             "result": list(report)}
    return session.stage(result, entry, preview)


@tool(annotations=READ_ONLY)
def list_rack_modules() -> list[dict[str, Any]]:
    """Premium Rack modules that can be mounted: name, slot units (= DSP cost) and channel count (1 = mono/stereo, 2 = dual)."""
    return [{"module": name, "slot_units": t["slot_size"], "items": t["item_num"]} for name, t in sorted(rack.load_templates().items())]


@tool(annotations=READ_ONLY)
def get_racks() -> dict[str, Any]:
    """Mounted Premium Rack modules per rack (a-d) and the DSP used of 64."""
    racks, catalog = rack.occupancy(session.show), rack.load_templates()
    return {"racks": {r: [{"slot": s, "module": rack.catalog_name(n, catalog), "slot_units": u} for s, u, n in mounted] for r, mounted in racks.items()},
            "dsp_used": sum(u for mounted in racks.values() for _, u, _ in mounted), "dsp_total": rack.MAX_DSP}


@tool(annotations={"destructiveHint": False, "idempotentHint": False})
def apply_rack_slots(slots: list[RackSlot], preview: bool = False) -> dict[str, Any]:
    """Mount or clear Premium Rack modules and set their inputs (all or nothing; checks fit, overlaps and the 64 DSP budget). preview=true changes nothing."""
    items = [{"rack": s.rack, "slot": s.slot, "module": s.module,
              "input_l": s.input_l.model_dump(exclude_none=True) if s.input_l else None,
              "input_r": s.input_r.model_dump(exclude_none=True) if s.input_r else None} for s in slots]
    edits, summary, used = rack.plan(session.show, items)
    result, differences = fields.edit_fields(session.show, edits, limit=8000)  # a module is ~140 fields
    status = {d.status for d in differences} or {"unchanged"}
    entry = {"kind": "rack", "slots": summary, "dsp_used": used, "fields_changed": len(differences),
             "status": "confirmed" if status == {"confirmed"} else "experimental" if differences else "unchanged"}
    return session.stage(result, entry, preview)


@tool(annotations=READ_ONLY)
def get_rack_key_in() -> list[dict[str, Any]]:
    """Key in sources of every mounted DynamicEQ4 (the only Premium module with a key in). key_l/key_r are L/R on the stereo and side A/B on the Dual module."""
    return rack.key_ins(session.show)


@tool(annotations={"destructiveHint": False, "idempotentHint": False})
def apply_rack_key_in(slots: list[RackKeyIn], preview: bool = False) -> dict[str, Any]:
    """Patch the key in of mounted DynamicEQ4 modules (all or nothing). Sources: unpatched, mix 1-48, matrix 1-12, stereo 1-4, omni_in 1-32, aes_in 1-4, dante_in 1-144, usb_in 1-18, py_in 1-64, ins_ch 1-120 at point A. A band listens to it only when its band_x.key_in is set to ext (apply_rack_parameters). preview=true changes nothing."""
    items = [{"rack": s.rack, "slot": s.slot,
              "key_l": s.key_l.model_dump(exclude_none=True) if s.key_l else None,
              "key_r": s.key_r.model_dump(exclude_none=True) if s.key_r else None} for s in slots]
    edits, summary = rack.key_in_edits(session.show, items)
    result, differences = fields.edit_fields(session.show, edits, limit=8000)
    entry = {"kind": "rack_key_in", "settings": summary, "fields_changed": len(differences),
             "status": "confirmed" if differences else "unchanged"}
    return session.stage(result, entry, preview)


@tool(annotations=READ_ONLY)
def list_rack_parameters(module: str | None = None) -> dict[str, Any]:
    """Typed plug-in parameters (MBC4, Max100, DynamicEQ, DaNSe, DynamicEQ4, Opt-2A, U76, Portico5045, BussComp369 and its stereo variant "BussComp369 St", Comp276, Comp276S, EQ-1A, Equalizer601, Analog Delay, HQ.Pitch, Dual Phaser, Vintage Phaser, Portico5033, Portico5043): names, units, ranges and, for nonlinear controls, the values observed in DM Editor. Pass module (e.g. "Opt-2A") for one of them; without it only the module names and parameter names."""
    catalog = rack_params.catalog()
    if module is None:
        return {"modules": {name: list(params) for name, params in catalog.items()}}
    if module not in catalog:
        raise ValueError(f"No typed parameters for {module!r}. Supported: {', '.join(catalog)}")
    return {"module": module, "parameters": catalog[module]}


@tool(annotations=READ_ONLY)
def get_rack_parameters(rack: Literal["a", "b", "c", "d"], slot: StrictInt, side: Literal["A", "B"] = "A") -> dict[str, Any]:
    """Plug-in parameters of the module starting at this slot: shown value (null where the Editor value was never observed) and stored raw value."""
    return rack_params.read(session.show, rack, slot, side)


@tool(annotations={"destructiveHint": False, "idempotentHint": False})
def apply_rack_parameters(settings: list[RackParameters], preview: bool = False) -> dict[str, Any]:
    """Set plug-in parameters of mounted Premium Rack modules (all or nothing). A number is the value the Editor shows (nonlinear controls accept only observed values), {"raw": n} sets the stored integer inside the knob range, switches take true/false, selectors take the label. preview=true changes nothing."""
    edits, summary = rack_params.edits(session.show, [s.model_dump() for s in settings])
    result, differences = fields.edit_fields(session.show, edits, limit=8000)
    entry = {"kind": "rack_parameters", "settings": summary, "fields_changed": len(differences),
             "status": "confirmed" if differences else "unchanged"}
    return session.stage(result, entry, preview)


@tool(annotations=READ_ONLY)
def list_fx_modules() -> dict[str, Any]:
    """FX rack modules that can be mounted (name, slot units). Auto Synth and Ens. Detune crash DM Editor 2.0.0 when mounted, so they are not available."""
    return {"modules": [{"module": n, "slot_units": t["slot_size"]} for n, t in sorted(rack.load_fx_templates().items())],
            "unavailable": ["Auto Synth", "Ens. Detune"]}


@tool(annotations=READ_ONLY)
def get_fx() -> dict[str, Any]:
    """Mounted FX rack modules (slot, module, slot units) and the 16 slot units used."""
    mounted, catalog = rack.fx_occupancy(session.show), rack.load_fx_templates()
    return {"fx": [{"slot": s, "module": rack.catalog_name(n, catalog), "slot_units": u} for s, u, n in mounted], "units_used": sum(u for _, u, _ in mounted), "units_total": rack.FX_SLOTS}


@tool(annotations={"destructiveHint": False, "idempotentHint": False})
def apply_fx_slots(slots: list[FxSlot], preview: bool = False) -> dict[str, Any]:
    """Mount or clear FX rack modules and set their inputs (all or nothing; checks fit, overlaps and that two-slot modules start on an odd slot, within the 16 slot units). preview=true changes nothing."""
    items = [{"slot": s.slot, "module": s.module,
              "input_l": s.input_l.model_dump(exclude_none=True) if s.input_l else None,
              "input_r": s.input_r.model_dump(exclude_none=True) if s.input_r else None} for s in slots]
    edits, summary, used = rack.fx_plan(session.show, items)
    result, differences = fields.edit_fields(session.show, edits, limit=8000)
    status = {d.status for d in differences} or {"unchanged"}
    entry = {"kind": "fx", "slots": summary, "units_used": used, "fields_changed": len(differences),
             "status": "confirmed" if status == {"confirmed"} else "experimental" if differences else "unchanged"}
    return session.stage(result, entry, preview)


@tool(annotations=READ_ONLY)
def list_fx_parameters(module: str | None = None) -> dict[str, Any]:
    """Typed FX plug-in parameters (all reverbs: Rev. HD/R3 Hall, Plate, Room, Rev. N2 Hall, Room, Stage, Early Ref., Gate Reverb, Reverse Gate, Space Simulator; delays: Mono Delay, Stereo Delay, Delay LCR, Ping Pong Delay, Cross Delay, Echo; modulation and pitch: Chorus, G Chorus, Symphonic, Flanger, Classic Flanger, Vintage Flanger, Phaser, Dyna. Phaser, Dual Pitch, Tremolo, Auto Pan, Rotary Speaker; others: Analog Delay Modern and Retro (as An. Delay Modern, An. Delay Retro), MBC3, Isolator, Amp Simulator, Comp Distortion, Dyna. Filter, Ring Mod., Dyna. Ring Mod., Vintage Wah): names, units and ranges. Pass module for one of them; without it only the module names and parameter names."""
    catalog = fx_params.catalog()
    if module is None:
        return {"modules": {name: list(params) for name, params in catalog.items()}}
    if module not in catalog:
        raise ValueError(f"No typed parameters for {module!r}. Supported: {', '.join(catalog)}")
    return {"module": module, "parameters": catalog[module]}


@tool(annotations=READ_ONLY)
def get_fx_parameters(slot: StrictInt) -> dict[str, Any]:
    """Plug-in parameters of the FX module starting at this slot (1-16): shown value and stored raw value."""
    return fx_params.read(session.show, slot)


@tool(annotations={"destructiveHint": False, "idempotentHint": False})
def apply_fx_parameters(settings: list[FxParameters], preview: bool = False) -> dict[str, Any]:
    """Set plug-in parameters of mounted FX modules (all or nothing). A number is the value the Editor shows (frequencies and reverb times snap to the nearest step), filters also take "Thru", note values take the label, sync takes true/false, {"raw": n} sets the stored integer inside the knob range. preview=true changes nothing."""
    edits, summary = fx_params.edits(session.show, [s.model_dump() for s in settings])
    result, differences = fields.edit_fields(session.show, edits, limit=8000)
    entry = {"kind": "fx_parameters", "settings": summary, "fields_changed": len(differences),
             "status": "confirmed" if differences else "unchanged"}
    return session.stage(result, entry, preview)


@tool(annotations=READ_ONLY)
def get_plugin_switches() -> dict[str, Any]:
    """Bypass and Tap Tempo assignment ("off", 1-4, "midi_clk") of every mounted FX and Premium Rack module; tempo_sync_capable says whether a tempo can be assigned."""
    return {"fx": switches.fx_units(session.show), "premium": switches.premium_units(session.show)}


@tool(annotations={"destructiveHint": False, "idempotentHint": False})
def apply_plugin_switches(fx: list[FxSwitch] | None = None, premium: list[PremiumSwitch] | None = None, preview: bool = False) -> dict[str, Any]:
    """Set bypass and/or the Tap Tempo assignment of mounted FX and Premium Rack modules (all or nothing). Only modules with tempo sync take a tempo; assigning Tap Tempo 1-4 also copies its BPM into the module, as DM Editor does. preview=true changes nothing."""
    edits, summary = switches.switch_edits(session.show, [s.model_dump() for s in fx or []], [s.model_dump() for s in premium or []])
    result, differences = fields.edit_fields(session.show, edits, limit=8000)
    entry = {"kind": "plugin_switches", "settings": summary, "fields_changed": len(differences),
             "status": "confirmed" if differences else "unchanged"}
    return session.stage(result, entry, preview)


@tool(annotations=READ_ONLY)
def get_tap_tempo() -> list[dict[str, Any]]:
    """The four Tap Tempos: BPM and the modules assigned to each."""
    return switches.tap_tempos(session.show)


@tool(annotations={"destructiveHint": False, "idempotentHint": False})
def apply_tap_tempo(tempos: list[TapTempo], preview: bool = False) -> dict[str, Any]:
    """Set Tap Tempo 1-4 in BPM (25-300) and copy it into every module assigned to it, as DM Editor does (all or nothing). preview=true changes nothing."""
    edits, summary = switches.tempo_edits(session.show, [t.model_dump() for t in tempos])
    result, differences = fields.edit_fields(session.show, edits, limit=8000)
    entry = {"kind": "tap_tempo", "tempos": summary, "fields_changed": len(differences),
             "status": "confirmed" if differences else "unchanged"}
    return session.stage(result, entry, preview)


@tool(annotations=READ_ONLY)
def list_eq_modules() -> list[str]:
    """EQ rack types that can be set on a slot."""
    return sorted(rack.load_eq_templates())


@tool(annotations=READ_ONLY)
def get_eq() -> list[dict[str, Any]]:
    """Type of each of the 32 EQ rack slots."""
    return [{"slot": s, "module": m} for s, m in rack.eq_occupancy(session.show)]


@tool(annotations={"destructiveHint": False, "idempotentHint": False})
def apply_eq_slots(slots: list[EqSlot], preview: bool = False) -> dict[str, Any]:
    """Set EQ rack slot types (resets the slot to the type's defaults) and inputs. All or nothing. preview=true changes nothing."""
    items = [{"slot": s.slot, "module": s.module, "input_a": s.input_a.model_dump(exclude_none=True) if s.input_a else None,
              "input_b": s.input_b.model_dump(exclude_none=True) if s.input_b else None} for s in slots]
    result, summary, changed = rack.eq_apply(session.show, items)
    entry = {"kind": "eq", "slots": summary, "changed": changed, "status": fields._area("Mixing", "GEQRack2") if changed else "unchanged"}
    return session.stage(result, entry, preview)


@tool(annotations=READ_ONLY)
def get_eq_settings(slot: int, side: Literal["A", "B"] = "A") -> dict[str, Any]:
    """EQ values of one rack slot side in dB, Hz and Q (8BandPEQ: bands, shelving, attenuator, HPF/LPF with slope, notch filters; 31BandGEQ and Flex15GEQ: limit and 31 band gains)."""
    return rack.eq_settings(session.show, slot, side)


@tool(annotations={"destructiveHint": False, "idempotentHint": False})
def apply_eq_settings(settings: list[EqSetting], preview: bool = False) -> dict[str, Any]:
    """Set EQ values in dB, Hz and Q (all or nothing, limits enforced). The slot must already hold the matching type (apply_eq_slots). preview=true changes nothing."""
    edits = rack.eq_settings_edits(session.show, [s.model_dump(exclude_none=True) for s in settings])
    return _field_result(*fields.edit_fields(session.show, edits), preview)


@tool(annotations=READ_ONLY)
def list_dante_devices() -> dict[str, Any]:
    """Dante I/O devices that can be mounted (Yamaha Rio/Tio/RUio/RMio/RSio/Ri/Ro, XMV, QL, DVS). Other devices are not in the catalog yet."""
    return {"devices": [{"model": n, "in_ports": d["in_ports"], "out_ports": d["out_ports"]} for n, d in sorted(dante.load_devices().items())]}


@tool(annotations=READ_ONLY)
def get_dante() -> dict[str, Any]:
    """Dante network setup and the mounted I/O devices (24 slots)."""
    return {"setup": dante.setup_settings(session.show), "devices": dante.mounted(session.show)}


@tool(annotations={"destructiveHint": False, "idempotentHint": False})
def apply_dante_devices(slots: list[DanteDevice], preview: bool = False) -> dict[str, Any]:
    """Mount or clear Dante I/O devices (unit ids must be unique). All or nothing. preview=true changes nothing."""
    edits = dante.mount_edits(session.show, [s.model_dump() for s in slots])
    return _field_result(*fields.edit_fields(session.show, edits), preview)


@tool(annotations={"destructiveHint": False, "idempotentHint": False})
def apply_dante_setup(setup: DanteSetup, preview: bool = False) -> dict[str, Any]:
    """Change the Dante network setup (patch by, bit depth, latency, preferred leader). On a real network this affects all devices; this server only edits the offline file. preview=true changes nothing."""
    return _field_result(*fields.edit_fields(session.show, dante.setup_edits(setup.model_dump(exclude_none=True))), preview)


@tool(annotations=READ_ONLY)
def get_dante_headamp(slot: int, first: int = 1, last: int = 8) -> list[dict[str, Any]]:
    """Remote head amp values (gain in dB, +48V, HPF) of mic inputs first..last of the Dante device in `slot`."""
    return dante.headamp_settings(session.show, slot, first, last)


@tool(annotations={"destructiveHint": False, "idempotentHint": False})
def apply_dante_headamp(settings: list[DanteHeadAmp], preview: bool = False) -> dict[str, Any]:
    """Set remote head amp gain (dB), +48V and HPF on/off of a mounted Dante device (Rio3224-D3). All or nothing. preview=true changes nothing."""
    edits = dante.headamp_edits(session.show, [s.model_dump(exclude_none=True) for s in settings])
    return _field_result(*fields.edit_fields(session.show, edits), preview)


@tool(annotations=READ_ONLY)
def get_channel_eq(channel: int, bank: Literal["A", "B"] = "A") -> dict[str, Any]:
    """Input channel EQ of one bank in dB, Hz and Q: type, attenuator, four bands (bands 1 and 4 with shelving), HPF and LPF, and the active bank."""
    return channel_eq.settings(session.show, channel, bank)


@tool(annotations={"destructiveHint": False, "idempotentHint": False})
def apply_channel_eq(settings: list[ChannelEqSetting], preview: bool = False) -> dict[str, Any]:
    """Set input channel EQ values (dB, Hz, Q), all or nothing, limits enforced. On a stereo pair the partner gets the same values. preview=true changes nothing."""
    edits = channel_input.mirrored(session.show, channel_eq.edits([s.model_dump(exclude_none=True) for s in settings]))
    return _field_result(*fields.edit_fields(session.show, edits), preview)


@tool(annotations=READ_ONLY)
def get_channel_sends(channel: int, target: Literal["MX", "MT"] | None = None, source: Literal["channel", "bus", "stereo"] = "channel") -> dict[str, Any]:
    """Sends that differ from the factory state (-inf, post, on) of one source. source channel: input channel 1-120 to MX/MT; bus: mix bus 1-48 to MT (target MT only); stereo: 1=ST A, 2=ST B to MT. channel = the source number."""
    return channel_sends.settings(session.show, channel, target, source)


@tool(annotations={"destructiveHint": False, "idempotentHint": False})
def apply_channel_sends(sends: list[SendSetting], preview: bool = False, source: Literal["channel", "bus", "stereo"] = "channel") -> dict[str, Any]:
    """Set send level, pre and on. For mono inputs to a stereo pair with Pan Link off (MX: VARI), also set pan (-63..63), pre_point (30,60,100,200,210), post_point (110,120) and follow_on/fader/dca; Level, pre, on and the advanced settings of a send to a stereo MX or MT pair update both buses of the pair. A stereo input pair gets the same values on both channels. A send that is switched on but stays at -inf is listed in warnings. preview=true changes nothing."""
    items = [s.model_dump(exclude_none=True) for s in sends]
    edits = channel_input.mirrored(session.show, channel_sends.edits(items, source, session.show))
    result, differences = fields.edit_fields(session.show, edits, context="stereo-pair-send")
    warnings = channel_sends.silent(result, items, source)
    return _field_result(result, differences, preview) | ({"warnings": warnings} if warnings else {})


@tool(annotations=READ_ONLY)
def get_buses(bus: int | None = None, target: Literal["bus", "matrix", "stereo"] = "bus") -> list[dict[str, Any]]:
    """Mix buses MX1-48, matrices MT1-12 or stereo masters (1=ST A, 2=ST B), one with `bus` or all: name, fader dB and on, delay on and ms, EQ/dynamics order, stereo balance."""
    return bus_params.settings(session.show, bus, target)


@tool(annotations={"destructiveHint": False, "idempotentHint": False})
def apply_buses(settings: list[BusSetting], target: Literal["bus", "matrix", "stereo"] = "bus", preview: bool = False) -> dict[str, Any]:
    """Set name, fader, delay and EQ order of mix buses, matrices or stereo masters (target), all or nothing, limits enforced. A stereo master writes both its L and R entry. preview=true changes nothing."""
    edits = bus_params.edits([s.model_dump(exclude_none=True) for s in settings], target)
    return _field_result(*fields.edit_fields(session.show, edits), preview)


@tool(annotations=READ_ONLY)
def get_bus_setup(target: Literal["bus", "matrix"] = "bus") -> list[dict[str, Any]]:
    """Signal type of each bus pair (MX1/2..MX47/48) or matrix pair (MT1/2..MT11/12): STEREO, MONO_X2 or OTHER with raw relation. Mix buses also show bus type (VARI or FIXED) and Pan Link of the odd bus."""
    return bus_setup.settings(session.show, target)


@tool(annotations={"destructiveHint": False, "idempotentHint": False})
def apply_bus_setup(settings: list[BusSetupSetting], target: Literal["bus", "matrix"] = "bus", preview: bool = False) -> dict[str, Any]:
    """Set signal type, bus type and Pan Link of bus pairs (target bus) or matrix pairs (target matrix), all or nothing. Each step writes what the DM Editor writes for it. Mix Minus and Pan Link of matrix pairs are not supported. preview=true changes nothing."""
    edits = bus_setup.edits(session.show, [s.model_dump(exclude_none=True) for s in settings], target)
    return _field_result(*fields.edit_fields(session.show, edits, limit=8000, context="pan-link"), preview)  # FIXED writes 482 fields


@tool(annotations=READ_ONLY)
def get_to_stereo(number: int | None = None, source: Literal["channel", "bus"] = "channel") -> list[dict[str, Any]]:
    """To Stereo of input channels (1-120) or mix buses (1-48), one with `number` or all: st_a, st_b, mode (ST/LCR), to_lcr, csr, pan. Buses add point, follow_on, follow_fader, follow_dca and paired (part of a stereo pair)."""
    return to_stereo.settings(session.show, source, number)


@tool(annotations={"destructiveHint": False, "idempotentHint": False})
def apply_to_stereo(settings: list[ToStereoSetting], source: Literal["channel", "bus"] = "channel", preview: bool = False) -> dict[str, Any]:
    """Set To Stereo of input channels or mix buses (all or nothing, limits enforced). Only given fields change. preview=true changes nothing."""
    edits = to_stereo.edits(session.show, [s.model_dump(exclude_none=True) for s in settings], source)
    return _field_result(*fields.edit_fields(session.show, edits, context="pan-link"), preview)


@tool(annotations=READ_ONLY)
def get_automixer(all_slots: bool = False) -> dict[str, Any]:
    """Dugan automixer: meter type, the group masters a-e and the slots (1-64, DM5 and DM5 Compact 1-12) with their input channel, group, mode, preset, weight_db and override. Without all_slots only slots with a channel or changed settings are listed."""
    return automixer.settings(session.show, all_slots)


@tool(annotations={"destructiveHint": False, "idempotentHint": False})
def apply_automixer(slots: list[AutomixerSlot] | None = None, groups: list[AutomixerGroup] | None = None,
                    meter: Literal["gain", "input", "output"] | None = None, preview: bool = False) -> dict[str, Any]:
    """Set up the Dugan automixer (all or nothing): assign input channels to slots, set slot settings, group masters and meter type. Channels of a stereo pair are assigned separately, as in the DM Editor. preview=true changes nothing."""
    edits = automixer.edits(session.show, [s.model_dump(exclude_none=True) for s in slots or []],
                            [g.model_dump(exclude_none=True) for g in groups or []], meter)
    if not edits:  # every requested assignment is already there
        return _field_result(session.show, (), preview)
    return _field_result(*fields.edit_fields(session.show, edits), preview)


@tool(annotations=READ_ONLY)
def get_channel_input(channel: int | None = None) -> list[dict[str, Any]]:
    """Polarity, digital gain (dB), delay (on, ms) and delay point of one input channel (1-120) or all. partner is the other channel of a stereo pair, gain_gang/delay_gang tell whether the Editor links these values."""
    return channel_input.settings(session.show, channel)


@tool(annotations={"destructiveHint": False, "idempotentHint": False})
def apply_channel_input(settings: list[ChannelInputSetting], preview: bool = False) -> dict[str, Any]:
    """Set polarity, digital gain, delay and delay point of input channels (all or nothing, limits enforced). Only given fields change. preview=true changes nothing."""
    edits = channel_input.edits(session.show, [s.model_dump(exclude_none=True) for s in settings])
    return _field_result(*fields.edit_fields(session.show, edits), preview)


@tool(annotations=READ_ONLY)
def get_delay_scale() -> dict[str, Any]:
    """Delay Scale of the console (meter, feet, sample, msec or frame) and the stored frame rate. It only changes how the console shows delay times; the tools always use ms."""
    return channel_input.delay_scale(session.show)


@tool(annotations={"destructiveHint": False, "idempotentHint": False})
def apply_delay_scale(scale: Literal["meter", "feet", "sample", "msec", "frame"] | None = None,
                      frame_rate: Literal["30", "29.97", "25", "24", "60", "59.94", "50"] | None = None, preview: bool = False) -> dict[str, Any]:
    """Set the Delay Scale of the console; frame_rate only together with scale frame. Delay times do not change. preview=true changes nothing."""
    edits = channel_input.delay_scale_edits(session.show, scale, frame_rate)
    return _field_result(*fields.edit_fields(session.show, edits), preview)


@tool(annotations=READ_ONLY)
def get_custom_fader_banks(bay: Literal["L", "C"] | None = None, layer: int | None = None, row: str | None = None) -> dict[str, Any]:
    """Custom fader banks (bay L/C, layer 1-4, row A-E; all if omitted): name and the channel on each of the 12 faders, plus-one fader and Main A-F (E and F are the DM7 Control faders). Unknown channel codes show as raw."""
    return custom_faders.settings(session.show, bay, layer, row)


@tool(annotations={"destructiveHint": False, "idempotentHint": False})
def apply_custom_fader_banks(settings: list[CustomFaderBankSetting] | None = None, main: dict[Literal["A", "B", "C", "D", "E", "F"], FaderContent] | None = None,
                             plus_one: dict[Literal["L", "C"], FaderContent] | None = None, preview: bool = False) -> dict[str, Any]:
    """Name custom fader banks (at most 8 characters) and put channels, mixes, matrices, stereo masters, DCAs, monitor or cue on their faders (all or nothing). main sets Main A-D and the DM7 Control faders E and F, plus_one the plus-one fader of bay L or C. Editor roundtrip confirmed except plus_one. preview=true changes nothing."""
    edits = custom_faders.edits([s.model_dump(exclude_none=True) for s in settings or []],
                                {k: v.model_dump(exclude_none=True) for k, v in (main or {}).items()},
                                {k: v.model_dump(exclude_none=True) for k, v in (plus_one or {}).items()})
    return _field_result(*fields.edit_fields(session.show, edits), preview)


@tool(annotations=READ_ONLY)
def get_user_defined_keys(area: Literal["keys", "screen", "glass", "knobs", "encoders", "control_keys", "control_e", "control_f", "control_knobs"] | None = None,
                          bank: str | None = None) -> list[dict[str, Any]]:
    """User Defined Keys, Knobs and encoders, DM7 Control included (all areas and banks, or filtered): function as stored in the file ("TAP TEMPO,1,,"), label lines and color."""
    return user_keys.settings(session.show, area, bank)


@tool(annotations=READ_ONLY)
def list_user_defined_key_functions(kind: Literal["key", "knob", "encoder"] = "key") -> dict[str, dict[str, Any]]:
    """Functions apply_user_defined_keys can write for keys, knobs or encoders, each with its default label and color. Only these are known to be valid."""
    return user_keys.functions(session.show, kind)


@tool(annotations={"destructiveHint": False, "idempotentHint": False})
def apply_user_defined_keys(settings: list[UserDefinedKeySetting], preview: bool = False) -> dict[str, Any]:
    """Assign functions, labels and colors to User Defined Keys (all or nothing). Editor roundtrip confirmed. preview=true changes nothing."""
    edits = user_keys.edits(session.show, [s.model_dump(exclude_none=True) for s in settings])
    return _field_result(*fields.edit_fields(session.show, edits), preview)


@tool(annotations=READ_ONLY)
def get_insert(number: int | None = None, source: Literal["channel", "bus", "matrix", "stereo"] = "channel") -> list[dict[str, Any]]:
    """Insert of input channels (1-120), mix buses (1-48), matrices (1-12) or stereo masters (1-4 = ST A L, A R, B L, B R), one with `number` or all: on, point and slots A-D (premium a-d, fx, eq or outboard with send and return, or none)."""
    return insert_params.settings(session.show, source, number)


@tool(annotations={"destructiveHint": False, "idempotentHint": False})
def apply_insert(settings: list[InsertSetting], source: Literal["channel", "bus", "matrix", "stereo"] = "channel", preview: bool = False) -> dict[str, Any]:
    """Set insert on, point and slot patches of input channels, mix buses, matrices or stereo masters (source), all or nothing. Like DM Editor, patching a slot also patches the input of the rack slot (or the outboard output port) with that insert point, and releases what the slot used before. Racks: Premium a-d, FX, EQ, Outboard. preview=true changes nothing."""
    items = [s.model_dump(exclude_none=True) for s in settings]
    edits = insert_params.edits(session.show, items, source)
    result = _field_result(*fields.edit_fields(session.show, edits), preview)
    notes = insert_params.warnings(session.show, items)
    return {**result, "warnings": notes} if notes else result


@tool(annotations=READ_ONLY)
def get_fx_returns() -> list[dict[str, Any]]:
    """Input channel inputs that are fed by an FX rack output (channel, bank, FX slot, side)."""
    return fx_return.settings(session.show)


@tool(annotations={"destructiveHint": False, "idempotentHint": True})
def apply_fx_returns(returns: list[FxReturn], preview: bool = False) -> dict[str, Any]:
    """Patch FX rack outputs into input channels (the FX return), all or nothing. This replaces the channel's input patch. preview=true changes nothing."""
    items = [r.model_dump() for r in returns]
    result = _field_result(*fields.edit_fields(session.show, fx_return.edits(items)), preview)
    notes = fx_return.warnings(session.show, items)
    return {**result, "warnings": notes} if notes else result


@tool(annotations=READ_ONLY)
def get_bus_eq(bus: int, bank: Literal["A", "B"] = "A", target: Literal["bus", "matrix", "stereo"] = "bus") -> dict[str, Any]:
    """EQ of a mix bus, matrix or stereo master (target) for one bank in dB, Hz and Q: type, attenuator, eight bands (1 and 8 with shelving), HPF and LPF, active bank."""
    return channel_eq.settings(session.show, bus, bank, target)


@tool(annotations={"destructiveHint": False, "idempotentHint": False})
def apply_bus_eq(settings: list[ChannelEqSetting], target: Literal["bus", "matrix", "stereo"] = "bus", preview: bool = False) -> dict[str, Any]:
    """Set EQ values of mix buses, matrices or stereo masters (target) like apply_channel_eq, but `channel` is the bus (1-48), matrix (1-12) or stereo master (1=ST A, 2=ST B) number and band is 1-8 (bands 1 and 8 can be shelving). A stereo master writes both entries. All or nothing. preview=true changes nothing."""
    key = channel_eq.SCOPES[target][3]
    items = [{(key if k == "channel" else k): v for k, v in s.model_dump(exclude_none=True).items()} for s in settings]
    return _field_result(*fields.edit_fields(session.show, channel_eq.edits(items, target)), preview)


class RecallSafeObject(BaseModel):
    model_config = ConfigDict(extra="forbid")
    target: Literal["input", "mix", "matrix", "stereo", "dca", "mix_bus_type", "geq_rack", "effect_rack", "premium_rack",
                    "channel_link", "external_input", "rack_allocation", "automixer", "custom_fader_bank", "fader_bank",
                    "sub_in", "port_patch", "port_ha"]
    number: StrictInt | None = None
    rack: StrictStr | None = None
    side: StrictStr | None = None
    on: StrictBool | None = None
    parameters: Literal["all"] | list[StrictStr] | None = None


class IndividualFade(BaseModel):
    model_config = ConfigDict(extra="forbid")
    target: Literal["input", "mix", "matrix", "stereo", "dca"]
    number: StrictInt
    fader: StrictBool | None = None
    pan: StrictBool | None = None
    seconds: float | None = None
    offset: float | None = None


class FocusObject(BaseModel):
    model_config = ConfigDict(extra="forbid")
    target: Literal["input", "mix", "matrix", "stereo", "dca", "mix_bus_type", "geq_rack", "effect_rack", "premium_rack",
                    "channel_link", "external_input", "rack_allocation", "automixer", "custom_fader_bank", "fader_bank",
                    "sub_in", "port_patch", "port_ha"]
    number: StrictInt | None = None
    rack: StrictStr | None = None
    side: StrictStr | None = None
    on: StrictBool | None = None
    parameters: Literal["all"] | list[StrictStr] | None = None


@tool(annotations=READ_ONLY)
def get_recall_safe() -> dict[str, Any]:
    """Recall Safe of the show: every object whose switch is on (or whose protected parameters differ from the factory) and the Tap Tempos that are safe. Read only."""
    return recall_filter.safe_settings(session.show)


@tool(annotations={"destructiveHint": False, "idempotentHint": True})
def set_recall_safe(objects: list[RecallSafeObject], preview: bool = False) -> dict[str, Any]:
    """Switch Recall Safe on or off per object (on) and, for input, mix, matrix, stereo and dca, choose which parameters are protected (parameters: "all" or a list; input: patch, name, ha, digital_gain, eq, dyn1, dyn2, delay, direct_out, insert, dca_assign, mute_assign, to_mix_1_12, to_mix_13_24, to_mix_25_36, to_mix_37_48, to_matrix, surround, ch_on, fader, pan; mix/matrix/stereo: patch, name, eq, dyn1, delay, insert, dca_assign, mute_assign, to_matrix (not matrix), ch_on, fader, pan; dca: name, ch_on, fader). Without parameters the selection stays (factory: all). number: input 1-120, mix 1-48, matrix 1-12, stereo 1-2 (ST A, ST B), dca 1-24, mix_bus_type 1-24 (pair), geq_rack 1-32, effect_rack 1-16, premium_rack slot 1-16 with rack a-f; side A or B for geq_rack and premium_rack (default both). Confirmed by Editor roundtrip. All or nothing; preview=true changes nothing."""
    result, entry = recall_filter.set_safe(session.show, [o.model_dump(exclude_none=True) for o in objects])
    return session.stage(result, {"kind": "set_recall_safe", **entry}, preview)


@tool(annotations=READ_ONLY)
def get_focus(number: StrictStr) -> dict[str, Any]:
    """Focus Recall of stored scene `number` of bank A: switch, the indicators of the scene list and the selected objects with their parameters. Read only."""
    return recall_filter.focus_settings(session.show, number)


@tool(annotations={"destructiveHint": False, "idempotentHint": True})
def set_focus(number: StrictStr, objects: list[FocusObject] | None = None, focus_on: StrictBool | None = None,
              preview: bool = False) -> dict[str, Any]:
    """Set Focus Recall of stored scene `number` of bank A: focus_on switches it, objects choose which parameters of input, mix, matrix, stereo and dca channels a recall of the scene changes (parameters as in set_recall_safe; "all" or a list, an empty list removes the object). Racks and other objects (targets as in set_recall_safe) take on instead of parameters (mix_bus_type, fader_bank and rack_allocation are experimental); recall_scene says which of them it can follow. The indicator of the scene list is not verified for them. Protected scenes are refused. recall_scene and update_scene follow the Focus; store_scene carries it over from the last recalled scene. Confirmed by Editor roundtrip. preview=true changes nothing."""
    items = None if objects is None else [o.model_dump(exclude_none=True) for o in objects]
    result, entry = recall_filter.set_focus(session.show, number, items, focus_on)
    return session.stage(result, {"kind": "set_focus", **entry}, preview)


PresetFocus = list[Literal["all", "eq", "dyn1", "dyn2"]]


@tool(annotations=READ_ONLY)
def list_input_presets() -> dict[str, Any]:
    """User presets of the input channel library: number, title, category, type (MONO or STEREO), source channel (left one of a pair), protect and focus. Read only."""
    return {"presets": presets.listing(session.show)}


@tool(annotations={"destructiveHint": False, "idempotentHint": False})
def store_input_preset(channel: StrictInt, title: StrictStr, number: StrictInt | None = None, category: StrictStr = "",
                       focus: PresetFocus | None = None, preview: bool = False) -> dict[str, Any]:
    """Store input channel `channel` as a NEW user preset of the input channel library, like the DM Editor's Store: the whole channel and the head amp of its OMNI port. title has 1-16 ASCII characters, category 0-11 (the Editor's list, e.g. Kick). number is a free library number; without it the first free one. focus limits what a later recall takes over (all, or any of eq, dyn1, dyn2). A channel of a stereo pair stores both channels as one STEREO preset. Only inputs patched to an OMNI input with patch bank A are supported. preview=true changes nothing."""
    result, entry = presets.store(session.show, channel, title, number, category, focus)
    return session.stage(result, {"kind": "store_input_preset", **entry}, preview)


@tool(annotations={"destructiveHint": True, "idempotentHint": True})
def recall_input_preset(number: StrictInt, channel: StrictInt, focus: PresetFocus | None = None, preview: bool = False) -> dict[str, Any]:
    """Recall user input preset `number` into input channel `channel`, like the DM Editor. A STEREO preset needs a stereo pair (give either channel) and writes both, a MONO preset needs a mono channel. With focus all: gain, polarity, HPF/LPF, EQ, dynamics, delay, sends, To Stereo, DCA, mute groups, fader, direct out, insert on and the head amp of the channel's OMNI port; name, colour, icon, patch and automixer stay. eq takes HPF, LPF and EQ bank A without the EQ on switch; dyn1 / dyn2 take that dynamics' bank A without its on switch. focus defaults to the preset's own. Refused when the preset differs from the channel in a setting whose recall was never checked. Recall Safe is not taken into account. preview=true changes nothing."""
    result, entry = presets.recall(session.show, number, channel, focus)
    return session.stage(result, {"kind": "recall_input_preset", **entry}, preview)


@tool(annotations={"destructiveHint": False, "idempotentHint": True})
def rename_input_preset(number: StrictInt, title: StrictStr, preview: bool = False) -> dict[str, Any]:
    """Give user input preset `number` a new title (1-16 ASCII characters). Refused for protected presets. preview=true changes nothing."""
    result, entry = presets.rename(session.show, number, title)
    return session.stage(result, {"kind": "rename_input_preset", **entry}, preview)


@tool(annotations={"destructiveHint": True, "idempotentHint": False})
def delete_input_preset(number: StrictInt, preview: bool = False) -> dict[str, Any]:
    """Delete user input preset `number`; the other presets keep their numbers. Refused for protected presets. The source file is not touched, and rollback_changes undoes it. preview=true changes nothing."""
    result, entry = presets.delete(session.show, number)
    return session.stage(result, {"kind": "delete_input_preset", **entry}, preview)


RackLibrary = Literal["peq", "fx"]


@tool(annotations=READ_ONLY)
def list_rack_presets(library: RackLibrary) -> dict[str, Any]:
    """User presets of the EQ rack's 8BandPEQ library (library=peq) or the FX rack library (library=fx): number, title, module, protect. Read only."""
    return {"presets": rack_presets.listing(session.show, library)}


@tool(annotations={"destructiveHint": False, "idempotentHint": False})
def store_rack_preset(library: RackLibrary, slot: StrictInt, title: StrictStr, number: StrictInt | None = None,
                      side: Literal["A", "B"] = "A", preview: bool = False) -> dict[str, Any]:
    """Store one rack slot as a new user preset: library=peq stores side A or B of an 8BandPEQ in EQ rack slot 1-32 (bands, shelves, attenuator, HPF, LPF, notches), library=fx stores the module and parameters of FX rack slot 1-16. title at most 16 ASCII characters; number defaults to the first free one and a taken number is refused. preview=true changes nothing."""
    result, entry = rack_presets.store(session.show, library, slot, title, number, side)
    return session.stage(result, {"kind": "store_rack_preset", **entry}, preview)


@tool(annotations={"destructiveHint": False, "idempotentHint": False})
def recall_rack_preset(library: RackLibrary, number: StrictInt, slot: StrictInt, side: Literal["A", "B"] = "A",
                       preview: bool = False) -> dict[str, Any]:
    """Recall user preset `number` into a rack slot the way the Editor does. library=peq needs an 8BandPEQ in the EQ slot and writes the chosen side. library=fx replaces the module and parameters of a mounted FX slot of the same width; patching stays. preview=true changes nothing."""
    result, entry = rack_presets.recall(session.show, library, number, slot, side)
    return session.stage(result, {"kind": "recall_rack_preset", **entry}, preview)


@tool(annotations={"destructiveHint": False, "idempotentHint": False})
def rename_rack_preset(library: RackLibrary, number: StrictInt, title: StrictStr, preview: bool = False) -> dict[str, Any]:
    """Change the title of user PEQ or FX preset `number` (at most 16 ASCII characters). Refused for protected presets. preview=true changes nothing."""
    result, entry = rack_presets.rename(session.show, library, number, title)
    return session.stage(result, {"kind": "rename_rack_preset", **entry}, preview)


@tool(annotations={"destructiveHint": True, "idempotentHint": False})
def delete_rack_preset(library: RackLibrary, number: StrictInt, preview: bool = False) -> dict[str, Any]:
    """Delete user PEQ or FX preset `number`; the other presets keep their numbers. Refused for protected presets. The source file is not touched, and rollback_changes undoes it. preview=true changes nothing."""
    result, entry = rack_presets.delete(session.show, library, number)
    return session.stage(result, {"kind": "delete_rack_preset", **entry}, preview)


@tool(annotations=READ_ONLY)
def get_scenes() -> dict[str, Any]:
    """Stored scenes (bank, number, title, comment, protect, time stamp, focus on), the last recalled scene per bank and whether the current state was edited since the last recall. Read only."""
    return scenes.settings(session.show)


@tool(annotations={"destructiveHint": False, "idempotentHint": True})
def recall_scene(number: StrictStr, preview: bool = False) -> dict[str, Any]:
    """Recall stored scene `number` (as get_scenes lists it, e.g. "1.00") of bank A into the current state, byte for byte like the DM Editor: mixing, processing, FX and Premium Rack, scene info, last recalled number and EditFlag 0. With Focus on only the focused parameters of input, mix, matrix, stereo and DCA channels are taken over; Recall Safe of those channels keeps the protected parameters. Like the Editor, a recall keeps the input banks 3 and 4 of HPF/LPF, EQ and dynamics, the insert source patches, the rack input patches and every rack slot that holds another module than in the scene (unless Rack Allocation is not safe). Focus and Recall Safe also work for GEQ racks (also one side), FX and Premium racks (both sides together), channel_link, automixer, external_input, sub_in, custom_fader_bank, mix_bus_type, port_patch, port_ha and Tap Tempo 1-4. The selected fader banks always stay (DM Editor does not recall them offline; a console is not verified). Refused for cases no Editor recall has shown. Unsaved current edits are overwritten. preview=true changes nothing."""
    result, entry = scenes.recall(session.show, number)
    return session.stage(result, {"kind": "recall_scene", **entry}, preview)


@tool(annotations={"destructiveHint": False, "idempotentHint": False})
def store_scene(title: StrictStr, number: StrictStr | None = None, comment: StrictStr = "", preview: bool = False) -> dict[str, Any]:
    """Store the current state as a NEW scene in bank A, like the DM Editor's Store: mixing, processing, FX and Premium Rack, title (1-16 ASCII characters), comment (0-32) and UTC time stamp. number is any free number from "1.00" to "499.99"; without it the next whole one after the highest is used (the DM Editor proposes the next free one after the current scene). Existing scenes are never overwritten (use update_scene). Focus, Fade and Individual Fade of the last recalled scene carry over, as in the Editor. Bank B is not supported. preview=true changes nothing."""
    result, entry = scenes.store(session.show, title, number, comment)
    return session.stage(result, {"kind": "store_scene", **entry}, preview)


@tool(annotations={"destructiveHint": True, "idempotentHint": False})
def update_scene(number: StrictStr, preview: bool = False) -> dict[str, Any]:
    """Overwrite stored scene `number` of bank A with the current state, like the DM Editor's Update: title and comment stay, the time stamp is new and it becomes the last recalled scene. The old content of the scene is gone in the saved copy. The Focus, Fade and Individual Fade settings of the scene stay. Refused for protected scenes. preview=true changes nothing."""
    result, entry = scenes.update(session.show, number)
    return session.stage(result, {"kind": "update_scene", **entry}, preview)


@tool(annotations={"destructiveHint": False, "idempotentHint": True})
def rename_scene(number: StrictStr, title: StrictStr | None = None, comment: StrictStr | None = None, preview: bool = False) -> dict[str, Any]:
    """Change the title (1-16 ASCII characters) and/or comment (0-32) of stored scene `number` of bank A; what is left out stays. Content and time stamp stay. Refused for protected scenes. preview=true changes nothing."""
    result, entry = scenes.rename(session.show, number, title, comment)
    return session.stage(result, {"kind": "rename_scene", **entry}, preview)


@tool(annotations={"destructiveHint": True, "idempotentHint": False})
def delete_scene(number: StrictStr, preview: bool = False) -> dict[str, Any]:
    """Delete stored scene `number` of bank A like the DM Editor: the other scenes keep their numbers. Refused for protected scenes. The source file is not touched, and rollback_changes undoes it. preview=true changes nothing."""
    result, entry = scenes.delete(session.show, number)
    return session.stage(result, {"kind": "delete_scene", **entry}, preview)


@tool(annotations={"destructiveHint": False, "idempotentHint": True})
def protect_scene(number: StrictStr, protect: StrictBool = True, preview: bool = False) -> dict[str, Any]:
    """Protect stored scene `number` of bank A against update, rename and delete (protect=false removes the protection). preview=true changes nothing."""
    result, entry = scenes.protect(session.show, number, protect)
    return session.stage(result, {"kind": "protect_scene", **entry}, preview)


@tool(annotations={"destructiveHint": False})
def duplicate_scene(number: StrictStr, new_number: StrictStr | None = None, preview: bool = False) -> dict[str, Any]:
    """Copy stored scene `number` of bank A like the DM Editor's Duplicate: same content, title, comment, time stamp, protection, Focus and Fade. new_number ("1.00" to "499.99", free) defaults to the first free whole number after the source. The current state does not change. preview=true changes nothing."""
    result, entry = scenes.duplicate(session.show, number, new_number)
    return session.stage(result, {"kind": "duplicate_scene", **entry}, preview)


@tool(annotations={"destructiveHint": False})
def renumber_scene(number: StrictStr, new_number: StrictStr, preview: bool = False) -> dict[str, Any]:
    """Give stored scene `number` of bank A the number new_number ("1.00" to "499.99", steps of 0.01, not taken). The scene list is shown by number. Refused for protected scenes. preview=true changes nothing."""
    result, entry = scenes.renumber(session.show, number, new_number)
    return session.stage(result, {"kind": "renumber_scene", **entry}, preview)


@tool(annotations=READ_ONLY)
def get_fade(number: StrictStr) -> dict[str, Any]:
    """Fade Time of stored scene `number` of bank A: switch, seconds and the faded input, mix, matrix, stereo and dca channels, and Individual Fade (switch and every channel with a setting). Read only."""
    return scenes.fade_settings(session.show, number)


@tool(annotations={"destructiveHint": False, "idempotentHint": True})
def set_fade(number: StrictStr, fade_on: StrictBool | None = None, seconds: float | None = None,
             channels: dict[str, list[StrictInt]] | None = None, individual_on: StrictBool | None = None,
             individual: list[IndividualFade] | None = None, preview: bool = False) -> dict[str, Any]:
    """Set Fade Time of stored scene `number` of bank A: fade_on is the Fade button, seconds 0.0 to 60.0 in steps of 0.1, channels maps input (1-120), mix (1-48), matrix (1-12), stereo (1-2: ST A, ST B) or dca (1-24) to the numbers that fade; a given list replaces that target (empty list: none), other targets stay. individual_on is the Individual button; individual sets single channels: fader (and pan, input only) switch it on for the channel, seconds is its fade time and offset its start offset, both 0.0 to 60.0; only the keys given change. A recall ends on the same values with or without fade. Refused for protected scenes. preview=true changes nothing."""
    items = None if individual is None else [i.model_dump(exclude_none=True) for i in individual]
    result, entry = scenes.set_fade(session.show, number, fade_on, seconds, channels, individual_on, items)
    return session.stage(result, {"kind": "set_fade", **entry}, preview)


@tool(annotations=READ_ONLY)
def get_groups(kind: Literal["dca", "mute"] = "dca") -> list[dict[str, Any]]:
    """All 24 DCA groups (name, fader dB, mute target, members) or all 12 mute groups (name, members). Members read CH1.., MX1.., MT1.., ST A / ST B."""
    return groups.settings(session.show, kind)


@tool(annotations={"destructiveHint": False, "idempotentHint": False})
def apply_groups(settings: list[GroupSetting], preview: bool = False) -> dict[str, Any]:
    """Name DCA and mute groups, set the DCA fader and mute target, and assign channels, buses, matrices and stereo masters to groups. All or nothing, limits enforced. preview=true changes nothing."""
    edits = groups.edits([s.model_dump(exclude_none=True) for s in settings])
    return _field_result(*fields.edit_fields(session.show, edits), preview)


@tool(annotations=READ_ONLY)
def get_dynamics(number: int, dyn: int = 1, bank: Literal["A", "B"] = "A", target: Literal["channel", "bus", "matrix", "stereo"] = "channel") -> dict[str, Any]:
    """One dynamics bank of a channel (dyn 1 or 2), bus, matrix or stereo master with type, on, mix balance, active bank, typed parameters, key-in and the shared EXT IN patches."""
    return dynamics.settings(session.show, number, dyn, bank, target)


@tool(annotations={"destructiveHint": False, "idempotentHint": False})
def apply_dynamics(settings: list[DynamicsSetting], target: Literal["channel", "bus", "matrix", "stereo"] = "channel", preview: bool = False) -> dict[str, Any]:
    """Set dynamics type, on, mix balance, active bank and typed parameters of channels, buses, matrices or stereo masters (target), all or nothing, limits enforced. A stereo master writes both its L and R entry. On a stereo input pair the partner gets the same values. preview=true changes nothing."""
    edits = dynamics.edits(session.show, [s.model_dump(exclude_none=True) for s in settings], target)
    if target == "channel":
        edits = channel_input.mirrored(session.show, edits)
    return _field_result(*fields.edit_fields(session.show, edits), preview)


@tool(annotations={"destructiveHint": False})
def rollback_changes(steps: int = 1) -> dict[str, Any]:
    """Undo the last `steps` applied batches in the candidate. Already saved copies are unaffected."""
    if not 1 <= steps <= len(session.history) - 1:
        raise ValueError(f"Nothing to roll back: {len(session.history) - 1} applied batch(es)")
    del session.history[-steps:], session.log[-steps:]
    return session.info()


@tool(annotations={"destructiveHint": False, "idempotentHint": False})
def save_show_as(destination: str) -> dict[str, Any]:
    """Write the candidate to a NEW .dmxf (never overwrites), re-read it, and write a `<file>.audit.json` next to it."""
    return session.save(destination)


# ---- knowledge base from the dm7-showfile-builder skill: resources dm7://knowledge/<file>, the get_build_guide tool and the build_show prompt ----
KNOWLEDGE = Path(__file__).with_name("knowledge")
GUIDES = {path.stem.lower(): path for path in sorted(KNOWLEDGE.glob("*")) if path.suffix in (".md", ".yaml")}


def _reader(path: Path):
    return lambda: path.read_text(encoding="utf-8")


for _topic, _path in GUIDES.items():
    server.resource(f"dm7://knowledge/{_path.name}", name=_topic, description=f"DM7 showfile builder: {_path.name}",
                    mime_type="application/yaml" if _path.suffix == ".yaml" else "text/markdown")(_reader(_path))


@tool(annotations=READ_ONLY)
def get_build_guide(topic: str = "") -> dict[str, Any]:
    """Knowledge for building a DM7 showfile from an input list (German). Without topic: the topic list. Topics: skill (workflow and hard rules),
    dm7-architektur (limits, read before planning), effekte-und-startwerte, build-workflow, fragenkatalog, tool-mapping (YAML block -> tool, open points),
    band-example (complete example as YAML), editor-gui-automation (DM Editor clicks, background only)."""
    if not topic:
        return {"topics": [{"topic": t, "uri": f"dm7://knowledge/{p.name}"} for t, p in GUIDES.items()]}
    if topic.lower() not in GUIDES:
        raise ValueError(f"Unknown topic {topic!r}. Topics: {', '.join(GUIDES)}")
    path = GUIDES[topic.lower()]
    return {"topic": topic.lower(), "uri": f"dm7://knowledge/{path.name}", "text": path.read_text(encoding="utf-8")}


@server.prompt(title="DM7-Showfile aus Input-Liste bauen")
def build_show(input_liste: str) -> str:
    """Start the dm7-showfile-builder workflow: question rounds, check the plan against the hardware, then build."""
    return (f"Baue ein DM7-Showfile aus dieser Input-Liste:\n\n{input_liste}\n\n"
            "Ablauf (Skill dm7-showfile-builder):\n"
            "1. get_build_guide mit den Themen skill, dm7-architektur und tool-mapping lesen.\n"
            "2. Kanäle in Gruppen sortieren. Dann Fragerunden aus fragenkatalog: höchstens vier Fragen pro Runde, Empfehlung als erste Option, nur Fragen, die das Setup ändern.\n"
            "3. Plan gegen die Hardware prüfen (64 DSP im Premium Rack, Stereo-FX auf ungeraden Slots, Insert-Ausgang nur ein Ziel). Konflikte vor dem Bauen lösen.\n"
            "4. Bauen in der Reihenfolge aus build-workflow, mit den Tools aus tool-mapping. Erst preview=true, dann anwenden, nach jedem Block zurücklesen. Was tool-mapping als offen führt, nicht raten, sondern melden.\n"
            "5. Mit save_show_as als neue Datei speichern und zusammenfassen: gesetzt, Startwerte, offen, Abweichungen vom Plan.")


def main() -> None:
    server.run("stdio")


if __name__ == "__main__":
    main()
