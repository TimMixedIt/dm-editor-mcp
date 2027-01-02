"""Inventory of DM Editor operations and how far the MCP server covers them (roadmap package 0).

Built only from sources in this repo: the tools in server.py, CONFIRMED_AREAS in fields.py, docs/TESTING.md and the
docs per area, and the fixture tests. `confirmed` means an Editor roundtrip is documented; `experimental` means the
library writes it but no roundtrip backs it; `unbekannt` means no tool or no evidence. The list of open operations is
what the repo names as open, so the total is a lower bound until the Editor is inventoried page by page.

Run `python -m dm_editor_mcp.inventory` to regenerate docs/INVENTORY.md.
"""

from __future__ import annotations

from collections import Counter
from pathlib import Path

C, E, U = "confirmed", "experimental", "unbekannt"
MODEL, VERSION = "DM7", "DMXF V2.00 und V2.02 / DM Editor 2.0.0 und 2.0.2"

# (gruppe, vorgang, tools, lesen, schreiben, status, bereich, getestete_werte, fixture, test, offen)
_ROWS: tuple[tuple, ...] = (
    # Sitzung und Werkzeuge ohne eigenen Bedienvorgang
    ("Sitzung", "Show öffnen, Info, Validierung, Capabilities", "open_show, get_show_info, validate_show, get_capabilities",
     True, False, C, "Current/Setup", "alle Container und Checksummen", "p1-roundtrip", "test_server.py", ""),
    ("Sitzung", "Batch-Vorschau, Anwenden, Rollback, Speichern als neue Datei", "preview_changes, apply_changes, rollback_changes, save_show_as",
     True, True, C, "Current", "ungültiger Batch lässt Ausgangszustand stehen", "p1-roundtrip", "test_server.py", ""),
    ("Sitzung", "Schema und Felder lesen", "list_sections, describe_schema, read_fields",
     True, False, C, "Current/Setup", "", "01-base", "test_fields.py", ""),
    ("Sitzung", "Beliebiges Feld schreiben", "apply_field_changes",
     True, True, E, "Current/Setup", "Typ und Breite", "m5-editor-select", "test_fields.py",
     "nur in CONFIRMED_AREAS bestätigt, sonst experimentell"),
    ("Sitzung", "Blöcke aus Vorlagendatei kopieren", "copy_blocks_from_show",
     True, True, E, "Current", "", "", "test_fields.py", "kein eigener Editor-Roundtrip im Testprotokoll"),
    ("Sitzung", "Wissensbasis Showfile-Bau", "get_build_guide",
     True, False, C, "-", "", "", "test_knowledge.py", ""),
    # Inputs
    ("Inputs", "Kanalname", "get_channels, apply_changes", True, True, C, "Current",
     "1–8 ASCII-Zeichen", "04-name-ch01, p1-roundtrip", "test_input_edits.py", ""),
    ("Inputs", "Kanalfarbe", "get_channels, apply_changes", True, True, C, "Current",
     "10 Farben + OFF", "catalog-final-rt", "test_catalog_roundtrip.py", "SkyBlue zeigt der Editor als Cyan, Pink als Magenta"),
    ("Inputs", "Kanal-Icon", "get_channels, apply_changes", True, True, C, "Current",
     "57 Icons inkl. Blank", "catalog-final-rt", "test_catalog_roundtrip.py", ""),
    ("Inputs", "Kanalfader", "get_channels, apply_changes", True, True, C, "Current",
     "−∞, +3,90, −5,00 dB; Grenzen −138..+10 dB in Python", "p1-roundtrip", "test_input_edits.py", ""),
    ("Inputs", "Kanal ON", "get_channels, apply_changes", True, True, C, "Current", "", "p1-roundtrip", "test_input_edits.py", ""),
    ("Inputs", "Kanal-Pan", "apply_changes, apply_to_stereo", True, True, C, "Current",
     "L10..R10 (apply_changes), −63..+63 (apply_to_stereo)", "p1-roundtrip, m65-setup-lib, m66-setup-rt",
     "test_input_edits.py, test_setup_roundtrip.py", ""),
    ("Inputs", "Input-Patch OMNI, Bank A", "get_channels, apply_changes", True, True, C, "Current",
     "OMNI 4, 13 und 20; Python 1–32", "p1-roundtrip, m75-dante-rt", "test_input_edits.py", ""),
    ("Inputs", "Input-Patch Dante, Bank A", "get_channels, apply_changes", True, True, C, "Current",
     "DANTE 49, 97, 100, 144; Python 1–144", "m73-dante-patch, m74-dante-lib, m75-dante-rt", "test_input_edits.py", ""),
    ("Inputs", "Input-Patch AES, USB, PY und unbelegt, Bank A", "get_channels, apply_changes", True, True, C, "Current",
     "AES 1/3/4, USB 1/18, PY 1/64, unbelegt; Python AES 1–4, USB 1–18", "m221-patch-lib, m222-patch-rt, m291-aesusb-look, m292-insrc-lib, m293-insrc-rt",
     "test_patch_outputs.py, test_input_sources.py", ""),
    ("Inputs", "Input-Patch Bank B, A/B-Umschaltung und übrige Quellen (MIX, Matrix, Stereo, CUE, Playback, FX, Premium)",
     "get_channels, apply_changes", True, True, C, "Current",
     "MIX 1–48, Matrix 1–12, Stereo A/B L/R, CUE A/B L/R, PB L/R, FX 1–16 L/R, Premium a–d 1–16 L/R",
     "m290-inpatch-work, m292-insrc-lib, m293-insrc-rt", "test_input_sources.py",
     "A/B-Umschaltung an Stereo-Paaren gesperrt (nicht geprüft)"),
    ("Inputs", "Stereo-Paar bilden und auflösen", "edit_stereo_pair", True, True, C, "Current",
     "CH 9/10 mit R5, CH 10/11, Entpaaren 11/12", "p1-pair-rt, p1-editor-pair", "test_input_edits.py, test_stereo.py",
     "Varianten außerhalb der dokumentierten Freigabe"),
    # Patch und Ausgänge
    ("Patch/Output", "Output-Patch OMNI, AES, Dante, USB, PY", "apply_output_patches", True, True, C, "Current",
     "unbelegt, Mix, Matrix, Stereo, Direct Out, OMNI/AES/Dante/USB/PY-Eingänge, CUE, Monitor, Surround Cue/Monitor, Talkback, Insert-Sends", "m2-patch-probe, m221-patch-lib, m222-patch-rt, m270-src-probe, m271-monitor-lib, m272-monitor-rt, m502-patchrest-lib, m503-patchrest-rt",
     "test_fields.py, test_patch_outputs.py, test_sub_in.py", "Oszillator und Phones bietet der Editor nicht als Quelle an (nur Rohcode); eine Kaskaden-Seite hat sein Patch nicht"),
    ("Patch/Output", "Sub In von Mix, Matrix, Stereo und CUE: Quelle und Dämpfung", "get_sub_in, apply_sub_in", True, True, C, "Current",
     "OMNI, AES, Dante, USB, PY und unbelegt; ATT −96,0..+24,0 dB; MIX 1–48, Matrix 1–12, Stereo A/B L/R, CUE A/B L/R", "m500-patchrest-work, m501-patchrest-probe, m502-patchrest-lib, m503-patchrest-rt",
     "test_sub_in.py", "Surround CUE ohne Zeile im Editor; ob der Editor bei Stereo-Paaren die andere Seite mitzieht"),
    ("Patch/Output", "Output-Patch Recorder", "apply_output_patches", True, True, E, "Current",
     "", "m222-patch-rt", "test_patch_outputs.py", "DM Editor 2.0.0 bietet keine Recorder-Seite an (\"not available in editor software\"), Anzeige nur am Pult prüfbar"),
    # Routing
    ("Routing", "Kanal-Sends zu Mix/Matrix: Pegel, Pre, On", "get_channel_sends, apply_channel_sends", True, True, C, "Current",
     "−138..+10 dB, −∞; Stereo-Paare koppelnd", "m32-sends, m34-sends-rt, m417-bs-levels, m422-bs-mtpair, m425-bs-rt", "test_channel_sends.py", ""),
    ("Routing", "Bus- und Stereo-Sends zu Matrizen", "get_channel_sends, apply_channel_sends", True, True, C, "Current",
     "", "m55-bussend-lib, m56-buss", "test_channel_sends.py", ""),
    ("Routing", "Send-Pan, Pre/Post-Abgriff, Follow (Mono → Stereo-VARI-MX und Stereo-MT)", "apply_channel_sends", True, True, C, "Current",
     "Pan −63..+63; MX1/2, MX11/12, MX47/48, MT3/4, MT7/8", "m58-send-ref, m59-send-lib, m60-send-rt, m421-bs-sendpan-rt, m425-bs-rt", "test_send_advanced.py",
     "Pan Link an, gekoppelte Eingänge, Szenen"),
    ("Routing", "To Stereo am Kanal (A/B, ST/M-LCR, CSR, Pan)", "get_to_stereo, apply_to_stereo", True, True, C, "Current",
     "CSR 0/100, Pan ±63", "m64-setup, m65-setup-lib, m66-setup-rt", "test_to_stereo.py, test_setup_roundtrip.py", ""),
    ("Routing", "To Stereo am Bus (A/B, ST/M-LCR, TO LCR, CSR, Pan, Abgriff)", "get_to_stereo, apply_to_stereo", True, True, C, "Current",
     "alle 7 Abgriffpunkte, CSR 0/35/70/100", "m64-setup, m65-setup-lib, m66-setup-rt, m450-tostereo-lib, m451-tostereo-rt", "test_to_stereo.py, test_setup_roundtrip.py",
     "Follow ON/Fader/DCA experimentell (der Editor zeigt keine Schalter dafür)"),
    ("Routing", "Bus Setup: Stereo-Paar, FIXED, Pan Link", "get_bus_setup, apply_bus_setup", True, True, C, "Setup/Current",
     "Stereo/Mono x2, Fixed/Vari, Pan Link ein/aus", "m64-setup, m65-setup-lib, m66-setup-rt, m424-bs-lib, m425-bs-rt", "test_bus_setup.py, test_setup_roundtrip.py",
     "Mix Minus (Broadcast Package), Pan Link auf Matrix-Paaren"),
    ("Routing", "Dugan Automixer: Kanalzuweisung, Gewicht, Gruppe, Modus, Preset, Override, Gruppen-Master, Anzeige", "get_automixer, apply_automixer", True, True, C, "Setup/Current",
     "64 Slots (DM5 und DM5 Compact 12), Gruppen a–e, Gewicht −100,0..+15,0 dB in 0,5-Schritten", "m600-am-base, m601-am-probe, m602-am-preset, m603-am-lib, m604-am-rt, m605-am-rt2, m620–m643 (Compact, DM5)", "test_automixer.py, test_server.py",
     "Reset des Automixers, Wirkung am Pult"),
    ("Routing", "ST B STEREO/MONO", "get_buses, apply_buses", True, True, C, "Current",
     "", "m61-mono, m62-mono-lib, m63-mono-rt", "test_stereo_mono.py", ""),
    # Busse
    ("Busse", "Mix/Matrix/Stereo: Name, Farbe, Icon, Fader, Delay, EQ-Reihenfolge", "get_buses, apply_buses", True, True, C, "Current",
     "Fader −70..+10, Delay 0–1000 ms", "m35-bus, m37-bus-rt, m38-mtx, m40-mtx-rt, m54-color-rt",
     "test_bus.py, test_matrix_stereo.py, test_output_colors.py", ""),
    ("Busse", "Stereo-Master Balance", "apply_buses", True, True, C, "Current", "−63..63", "m38-mtx, m40-mtx-rt", "test_matrix_stereo.py", ""),
    ("Busse", "Bus-, Matrix- und Stereo-EQ", "get_bus_eq, apply_bus_eq", True, True, C, "Current",
     "Bank A/B", "m35-bus, m37-bus-rt, m40-mtx-rt", "test_bus.py, test_matrix_stereo.py", ""),
    # Gruppen
    ("Gruppen", "DCA: Name, Farbe, Icon, Fader, Mute-Ziel, Zuweisung", "get_groups, apply_groups", True, True, C, "Current",
     "", "m41-dca, m43-dca-rt, m54-color-rt", "test_groups.py, test_output_colors.py", ""),
    ("Gruppen", "Mute-Gruppen: Name und Zuweisung", "get_groups, apply_groups", True, True, C, "Current",
     "", "m41-dca, m43-dca-rt", "test_groups.py", ""),
    # Kanalbearbeitung
    ("Kanalbearbeitung", "Kanal-EQ mit HPF/LPF, Bank A/B", "get_channel_eq, apply_channel_eq", True, True, C, "Current",
     "", "m29-ch-eq, m31-ch-eq-rt", "test_channel_eq.py", ""),
    ("Kanalbearbeitung", "HPF/LPF-Flankensteilheit", "apply_channel_eq, apply_bus_eq, apply_eq_settings", True, True, C, "Current",
     "HPF 6/12/18/24, LPF 6/12 dB/Okt", "m280-slope-probe, m283-eq-rest-lib, m284-eq-rest-rt", "test_eq_rest.py", "–"),
    ("Kanalbearbeitung", "Dynamics (8 Typen) und Key-In", "get_dynamics, apply_dynamics", True, True, C, "Current",
     "alle 8 Typen, EXT IN", "m44-dyn, m46-dyn-lim, m48-dyn-rt, m50-fet-lib, m52-dyn2-rt", "test_dynamics.py", ""),
    ("Kanalbearbeitung", "Polarität", "get_channel_input, apply_channel_input", True, True, C, "Current",
     "ein/aus, CH 1–120", "m76-chproc-base, m77-chproc-ref, m78-chproc-lib, m79-chproc-rt", "test_channel_input.py", "Ausschalten nur in der Bibliothek geprüft"),
    ("Kanalbearbeitung", "Digital Gain", "get_channel_input, apply_channel_input", True, True, C, "Current",
     "−96,0..+24,0 dB, Schritt 0,1", "m76-chproc-base, m77-chproc-ref, m78-chproc-lib, m79-chproc-rt", "test_channel_input.py", "Gang mit unterschiedlichen Werten der Paarkanäle nicht nachgebildet"),
    ("Kanalbearbeitung", "Kanal-Delay", "get_channel_input, apply_channel_input", True, True, C, "Current",
     "On, 0,00..1000,0 ms", "m76-chproc-base, m77-chproc-ref, m78-chproc-lib, m79-chproc-rt", "test_channel_input.py", "Gang wie bei Digital Gain"),
    ("Kanalbearbeitung", "Delay Point der Eingangskanäle", "get_channel_input, apply_channel_input", True, True, C, "Current",
     "Pre Filter, Pre DYN1, Pre Fader, Post Fader; bei Stereo-Paaren immer für beide Kanäle", "m430-delaypt-probe, m440-delaypt-lib, m442-delaypt-rt-saved, m443-delaypt-gangoff", "test_channel_input.py", ""),
    ("Kanalbearbeitung", "Delay-Scale", "get_delay_scale, apply_delay_scale", True, True, C, "Setup",
     "meter, feet, sample, msec, frame; Frame Rate 30, 29.97, 25, 24, 60, 59.94, 50", "m431, m432, m433–m439, m440-delaypt-lib, m442-delaypt-rt-saved", "test_channel_input.py", "Reine Anzeigeeinheit; geprüft mit „Load with System Setting“"),
    # Inserts und Racks
    ("Inserts/Racks", "Insert On, Punkt, Patch (Kanal, Bus) samt Hinweg zum Rack", "get_insert, apply_insert", True, True, C, "Current",
     "Premium a–d, FX, EQ, Outboard", "m64-setup, m66-setup-rt, m107-ins-ref, m108-ins-lib, m109-ins-rt, m363, m365, m366", "test_insert.py, test_setup_roundtrip.py",
     ""),
    ("Inserts/Racks", "Insert On, Punkt, Patch an Matrix und Stereo", "get_insert, apply_insert", True, True, C, "Current",
     "Matrix 1–12, ST A/B (On und Punkt für L/R gemeinsam, Slots je Seite)", "m360-ins-ms-lib, m362-ins-ms-rt, m363-ins-ms-ref, m364-ins-st-off, m365, m366", "test_insert.py",
     "Ob der Editor beim Ändern eines Slots die andere Stereo-Seite mitzieht"),
    ("Inserts/Racks", "FX-Returns (FX-Ausgang auf Kanaleingang A/B)", "get_fx_returns, apply_fx_returns", True, True, C, "Current",
     "FX1–16 L/R auf CH1–120", "m107-ins-ref, m108-ins-lib, m109-ins-rt", "test_insert.py",
     "FX-Ausgänge auf Output-Ports (Dialog „Output Port“ bietet keine Rack-Ausgänge, Rack-Seite noch nicht geprüft). Premium-Ausgänge auf Kanäle laufen über input_patch (m292/m293), EQ-Rack-Ausgänge bietet der Kanal-Dialog nicht an"),
    ("Inserts/Racks", "Premium-Rack: Module und Eingänge", "list_rack_modules, get_racks, apply_rack_slots", True, True, C, "Current",
     "33 Module, 64 DSP", "m6-rack, m11-rack-roundtrip", "test_rack.py", ""),
    ("Inserts/Racks", "Premium-Plugin-Parameter", "list_rack_parameters, get_rack_parameters, apply_rack_parameters", True, True, C, "Current",
     "MBC4, Max100, DynamicEQ, DaNSe, DynamicEQ4, Opt-2A, U76, Portico5045, BussComp369, Comp276, Comp276S, EQ-1A, Equalizer601, Portico5033, Portico5043, Analog Delay, HQ.Pitch, Dual Phaser, Vintage Phaser", "m81-prm-probe, m87-prm-all, m88-prm-all-rt, m111-m115, m117-m120, m122-m141", "test_rack_params.py",
     "Übrige 2 von 33 Modulen (OpenDeck, REV-X); nichtlineare Regler außer DynamicEQ-Q und -Ratio nur mit beobachteten Anzeigewerten oder als Rohwert; CUE/Listen der Dynamic EQs, DaNSe und MBC4 Link, DaNSe Learn/Revert, Max100 Tap Tempo; die Panels von OpenDeck und REV-X beenden den DM Editor 2.0.0; Tempo-Sync mit Note und BPM"),
    ("Inserts/Racks", "Premium-Plugin-Key-In (Quelle)", "get_rack_key_in, apply_rack_key_in", True, True, C, "Current",
     "DynamicEQ4 (Stereo L/R, Dual A/B), das einzige Modul mit Key In", "m240-m243", "test_key_in.py", "–"),
    ("Inserts/Racks", "FX-Rack: Module und Eingänge", "list_fx_modules, get_fx, apply_fx_slots", True, True, C, "Current",
     "41 Module", "m12-fx-1, m18-fx-roundtrip", "test_rack.py", "Auto Synth und Ens. Detune stürzen den Editor ab"),
    ("Inserts/Racks", "FX-Parameter (Reverb, Modulation, Pitch, Delay mit Tempo, Sync, Notenwert)", "list_fx_parameters, get_fx_parameters, apply_fx_parameters", True, True, C, "Current",
     "Rev. HD/R3 Hall/Plate/Room, Rev. N2 Hall/Room/Stage, Early Ref., Gate Reverb, Reverse Gate, Space Simulator, Mono Delay, Stereo Delay, Delay LCR, Ping Pong Delay, Cross Delay, Echo, Chorus, G Chorus, Symphonic, Flanger, Classic Flanger, Vintage Flanger, Phaser, Dyna. Phaser, Dual Pitch, Tremolo, Auto Pan, Rotary Speaker, An. Delay Modern/Retro, MBC3, Isolator, Amp Simulator, Comp Distortion, Dyna. Filter, Ring Mod., Dyna. Ring Mod., Vintage Wah", "m95-m99, m142-m147, m150-m155, m160-m167, m170-m181", "test_fx_params.py",
     "Nur beobachtete Werte: Analog-Delay-Zeit, Ring-Mod.-OSC, Attack/Release Dyna. Filter und Dyna. Ring Mod., Vintage-Wah-Speed; MBC3 Link ATK; Classic Flanger Mod Delay, Vintage Flanger Speed, Dyna. Phaser Attack/Release"),
    ("Inserts/Racks", "Bypass, Tap-Tempo-Zuordnung und Tap Tempo 1-4 (FX- und Premium-Rack)", "get_plugin_switches, apply_plugin_switches, get_tap_tempo, apply_tap_tempo", True, True, C, "Current",
     "Off, Tempo 1-4, MIDI CLK; 25-300 BPM; BPM wird in die zugeordneten Module übernommen", "m230-m233, m235-switch-lib, m238-switch-rt", "test_switches.py",
     "Aus Tempo und Note abgeleitete Zeiten werden nicht nachgerechnet; MIDI CLK nur als Zuordnung"),
    ("Inserts/Racks", "EQ-Rack: Typen und Eingänge", "list_eq_modules, get_eq, apply_eq_slots", True, True, C, "Current",
     "", "m19-eq, m21-eq-roundtrip", "test_rack.py", ""),
    ("Inserts/Racks", "EQ-Rack-Werte in dB/Hz/Q", "get_eq_settings, apply_eq_settings", True, True, C, "Current",
     "Gain 0,01 dB, Frequenz 0,1 Hz, Q 0,001", "m23-eq-values, m25-eq-roundtrip", "test_rack.py", ""),
    ("Inserts/Racks", "Flex15GEQ, GEQ-Limit, Notch, Shelving-Q-Bereich", "get_eq_settings, apply_eq_settings", True, True, C, "Current",
     "Flex15 höchstens 15 Bänder; Limit ±15/±12/±6/−24 dB; Notch 20 Hz–20 kHz, Q 0,1–63; Shelving-Q 0,1–10", "m281-eqrack-probe, m282-eqrack-limits, m283-eq-rest-lib, m284-eq-rest-rt", "test_eq_rest.py",
     "EQ-Typ und A/B-Link des Rack-EQ"),
    # Dante
    ("Dante", "Dante-Setup (Patch by, Bit-Tiefe, Latenz, Leader)", "get_dante, apply_dante_setup", True, True, C, "Setup",
     "", "m26-dante", "test_dante.py", ""),
    ("Dante", "Geräte-Mount", "list_dante_devices, get_dante, apply_dante_devices", True, True, C, "Setup",
     "23 Geräte, 24 Slots", "m27-dante", "test_dante.py", ""),
    ("Dante", "Remote-HA: Gain, +48V, HPF-Schalter", "get_dante_headamp, apply_dante_headamp", True, True, C, "Current",
     "Gain 0,01 dB", "m28-ha", "test_dante.py", "nur Rio3224-D3"),
    ("Dante", "Ausgangsports der Geräte (Gain, Delay, Phase)", "", False, False, U, "Setup", "", "", "", ""),
    ("Dante", "Wireless, Secondary Port, Fremdgeräte, HPF-Frequenz", "", False, False, U, "Setup", "", "", "", ""),
    # Szenen und Bedienoberfläche
    ("Szenen/Bedienung", "Szenenliste, Titel, zuletzt abgerufen, EditFlag lesen", "get_scenes", True, False, C, "Szene/Setup",
     "1 Szene in Bank A, EditFlag 0 und 1", "p1-scene-stored, p1-flag1", "test_scenes.py", "Bank B nur vermutet"),
    ("Szenen/Bedienung", "Szene abrufen (Recall, Bank A)", "recall_scene", True, True, C, "Szene/Current/Setup",
     "1.00 und 2.00, Bibliothek = Editor-Recall", "m67-scn-store, m68-scn-recall, m69-scn-lib, m70-scn-rt, p1-recall0",
     "test_scenes.py", "Focus und Recall Safe: m250–m263, Racks, Channel Link, Automixer, External Input und Sub In: m342, m343, m351–m356; Custom Fader Bank, Port Patch, Port HA, eine GEQ-Seite, Mix-Bus-Typ, Tap Tempo, Faderbank und ohne Rack Allocation: m710–m721; Fade: m312; Bank B offen"),
    ("Szenen/Bedienung", "Neue Szene speichern (Store, Bank A) mit Titel und Kommentar", "store_scene", True, True, C, "Szene/Current/Setup",
     "freie Nummern 1.00–499.99; Titel bis 16, Kommentar bis 32 Zeichen; Focus, Fade und Individual Fade der letzten Szene werden übernommen", "m67-scn-store, m71-scn-lib, m72-scn-rt, m313-scnx-store-after-recall, m320-scnx-lib, m321-scnx-rt",
     "test_scenes.py, test_scene_extra.py, test_server.py", ""),
    ("Szenen/Bedienung", "Szene überschreiben (Update, Bank A)", "update_scene", True, True, C, "Szene/Current/Setup",
     "1.00 und 3.00; Titel und Kommentar bleiben", "m191-scn-update, m201-scn-edit-lib, m202-scn-edit-rt",
     "test_scenes.py, test_server.py", "Focus und Fade der Szene bleiben (m253, m315)"),
    ("Szenen/Bedienung", "Szenentitel und Kommentar ändern", "rename_scene", True, True, C, "Szene/Current/Setup",
     "Titel bis 16, Kommentar bis 32 Zeichen; aktuelle und andere Szene", "m192-scn-rename, m200-scn-rename-current, m202-scn-edit-rt",
     "test_scenes.py, test_server.py", ""),
    ("Szenen/Bedienung", "Szene löschen (Bank A)", "delete_scene", True, True, C, "Szene/Current/Setup",
     "erste, aktuelle und letzte verbliebene Szene; danach neu speichern", "m194-scn-delete, m195-scn-delete-current, m197-scn-delete-all, m202-scn-edit-rt",
     "test_scenes.py, test_server.py", "Undo des Editors ist keine Dateifunktion; rollback_changes nimmt in der Sitzung zurück"),
    ("Szenen/Bedienung", "Szenenschutz setzen und aufheben", "protect_scene", True, True, C, "Szene/Current/Setup",
     "geschützte Szene: Update, Titel, Löschen gesperrt", "m193-scn-protect, m196-scn-unprotect, m199-scn-protect-current, m202-scn-edit-rt",
     "test_scenes.py, test_server.py", ""),
    ("Szenen/Bedienung", "Szene duplizieren (Bank A)", "duplicate_scene", True, True, C, "Szene",
     "erste freie ganze Nummer nach der Quelle oder eigene Nummer; geschützte Quelle bleibt geschützt", "m301-scnx-duplicate, m316-scnx-delete-dup-protected, m320-scnx-lib, m321-scnx-rt",
     "test_scene_extra.py, test_server.py", ""),
    ("Szenen/Bedienung", "Szenennummer ändern (Bank A)", "renumber_scene", True, True, C, "Szene/Current/Setup",
     "1.00–499.99 in 0.01-Schritten; vergebene Nummer wird abgelehnt", "m302-scnx-renumber, m303-scnx-renumber-current, m304-scnx-renumber-850, m321-scnx-rt",
     "test_scene_extra.py, test_server.py", ""),
    ("Szenen/Bedienung", "Fade Time je Szene lesen und setzen (Bank A)", "get_fade, set_fade", True, True, C, "Szene/Current",
     "Ein/Aus, 0–60 s (Editor: 11,0, 12,3 und 60,0 s), Input, Mix, Matrix, ST und DCA; Individual Fade je Kanal mit Zeit und Start Offset 0–60 s, Fader und (nur Input) Pan", "m305-scnx-fade, m314-scnx-fade-off-current, m320-scnx-lib, m321-scnx-rt, m701-indfade-editor, m702-indfade-rt",
     "test_scene_extra.py, test_server.py", ""),
    ("Szenen/Bedienung", "Recall Safe lesen und setzen", "get_recall_safe, set_recall_safe", True, True, C, "Setup",
     "Schalter je Objekt, geschützte Parameter von Kanälen, Bussen, Matrix, ST und DCA", "m210-base, m210-recallsafe, m214-recall-focus-lib, m215-recall-focus-rt", "test_recall_filter.py, test_server.py",
     "Tap Tempo und Faderbank-Auswahl nur lesen; im Roundtrip: Input, Mix, ST A, DCA, Premium-Rack"),
    ("Szenen/Bedienung", "Focus Recall je Szene lesen und setzen (Bank A)", "get_focus, set_focus", True, True, C, "Szene/Current",
     "Ein/Aus, Parameter von Input, Mix, Matrix, ST und DCA", "m210-base, m211-focus, m213-focus-dca, m214-recall-focus-lib, m215-recall-focus-rt", "test_recall_filter.py, test_server.py",
     "Racks und übrige Objekte: nur Schalter (m342, m343); Anzeige in der Szenenliste dafür nicht geprüft"),
    ("Szenen/Bedienung", "Anwender-Presets der Input-Kanäle: auflisten, speichern, umbenennen, löschen", "list_input_presets, store_input_preset, rename_input_preset, delete_input_preset", True, True, C, "Library",
     "Mono-Kanal oder Stereo-Paar an OMNI-Eingängen, Titel bis 16 Zeichen, Fokus All/EQ/DYN1/DYN2", "m460-preset-probe, m464-preset-lib, m465-preset-rt, m468-preset-recall-lib, m469-preset-recall-rt, m471-stpreset-stored, m477-stpreset-lib-rt", "test_presets.py, test_presets_stereo.py, test_server.py",
     "Channel-Link, andere Eingangsquellen und Kategorie 2 offen"),
    ("Szenen/Bedienung", "Anwender-Preset in einen Input-Kanal abrufen", "recall_input_preset", True, True, C, "Current/Setup",
     "Mono und Stereo-Paar, Fokus All, EQ, DYN1, DYN2 wie im Editor, Head Amp bei All", "m461-preset-src, m462-preset-recalled, m465-preset-rt, m467-preset-ref, m469-preset-recall-rt, m473-stpreset-recalled, m475-stpreset-eq-saved", "test_presets.py, test_presets_stereo.py, test_server.py",
     "Kombinierter Fokus experimentell; Abweichungen in ungeprüften Feldern und Mono/Stereo gemischt werden abgelehnt"),
    ("Szenen/Bedienung", "Anwender-Presets PEQ und FX: auflisten, speichern, umbenennen, löschen", "list_rack_presets, store_rack_preset, rename_rack_preset, delete_rack_preset", True, True, C, "Library",
     "8BandPEQ (Seite A oder B) und FX-Rack-Module, Titel bis 16 Zeichen", "m479-peqfx-stored, m482-peqfx-one, m483-peqfx-rt", "test_rack_presets.py, test_server.py",
     "GEQ-Presets nicht gebaut"),
    ("Szenen/Bedienung", "Anwender-Preset in einen EQ- oder FX-Rack-Slot abrufen", "recall_rack_preset", True, True, C, "Current",
     "PEQ auf Seite A oder B; FX auf einen belegten Slot gleicher Breite, Bypass des Slots bleibt", "m479-peqfx-stored, m480-peqfx-recalled, m483-peqfx-rt", "test_rack_presets.py, test_server.py",
     "FX-Abruf an Echo und Mono Delay geprüft; abweichende Tempo-Zuordnung und andere Slot-Breite werden abgelehnt"),
    ("Szenen/Bedienung", "Anwender-Presets anderer Libraries (Output, GEQ, Premium, Dante-Patch)", "", False, False, U, "Library", "", "", "", ""),
    ("Szenen/Bedienung", "Custom Fader Banks: Name und Faderbelegung (Bay L/C)", "get_custom_fader_banks, apply_custom_fader_banks", True, True, C, "Current",
     "Kanal, Mix, Matrix, ST A/B L/R, DCA, Monitor, Cue, Send Main, Selected CH, Surround Monitor, Immersive; Main A-D und DM7-Control E/F; Namen bis 8 Zeichen",
     "m89-cfb-probe, m90-cfb-lib, m91-cfb-rt, m510–m513", "test_custom_faders.py",
     "Plus-One schreibt experimentell (der Editor zeigt ihn nicht)"),
    ("Szenen/Bedienung", "User Defined Keys (z. B. Tap Tempo): Funktion, Beschriftung, Farbe", "get_user_defined_keys, list_user_defined_key_functions, apply_user_defined_keys", True, True, C, "Setup",
     "Surface und Utility Screen; nur Funktionen aus Katalog und geöffneter Show", "m92-udk-start, m93-udk-lib, m94-udk-rt", "test_user_keys.py",
     "weitere Funktionen nur nach Editor-Referenz; Glass-Keys nur lesen"),
    ("Szenen/Bedienung", "User Defined Knobs (Bank 1–4, A–D) und Encoder Mode 1–5", "get_user_defined_keys, list_user_defined_key_functions, apply_user_defined_keys", True, True, C, "Setup",
     "Funktion und Farbe der Knobs, Funktion der Encoder; nur Funktionen aus Katalog und geöffneter Show", "m510-surface-lib, m511-surface-editor", "test_user_keys.py",
     "weitere Funktionen nur nach Editor-Referenz; eigene Knob-Beschriftung offline nicht sichtbar (Edit Label ausgegraut)"),
    ("Szenen/Bedienung", "DM7-Control-Tasten (Bank A–D, E1–E4, F1–F2) und -Knobs", "get_user_defined_keys, list_user_defined_key_functions, apply_user_defined_keys", True, True, C, "Setup",
     "Funktion und Farbe; nur Funktionen aus Katalog und geöffneter Show", "m510-surface-lib, m511-surface-editor", "test_user_keys.py",
     "E/F-Bänke 2 und 3 experimentell (der Editor zeigte nur Bank 1, Jog Wheel Target DAW)"),
    # Formate
    ("Formate", "DM7 Compact", "open_show, save_show_as", True, True, C, "Current/Setup/Scn/Lib",
     "alle Schreibwerkzeuge inkl. Grenzwerten, Rack und FX mit Parametern (DM Editor 2.0.2); Ports im Editor nachgesehen", "m600-compact-lib, m700–m704, m710, m711", "test_compact.py",
     "Status je Funktion wie beim DM7; nichts am Pult geprüft"),
    ("Formate", "DM5", "open_show, save_show_as", True, True, C, "Current/Setup/Scn/Lib",
     "alle Schreibwerkzeuge inkl. Grenzwerten, FX mit Parametern (DM Editor 2.0.2)", "m611-dm5-lib, m800–m804", "test_dm5.py",
     "Status je Funktion wie beim DM7; Premium Rack (PY-DSP-Karte) wird nicht geschrieben; nichts am Pult geprüft"),
    ("Formate", "DM5 Compact", "open_show, save_show_as", True, True, C, "Current/Setup/Scn/Lib",
     "alle Schreibwerkzeuge inkl. Grenzwerten, FX mit Parametern (DM Editor 2.0.2)", "m610-dm5c-lib, m850–m854", "test_dm5.py",
     "Status je Funktion wie beim DM7; Premium Rack (PY-DSP-Karte) wird nicht geschrieben; nichts am Pult geprüft"),
    ("Formate", ".dm7f und andere Versionen", "", False, False, U, "-", "", "", "", ""),
)

_KEYS = ("gruppe", "vorgang", "tool", "lesen", "schreiben", "status", "bereich", "getestete_werte", "fixture", "test", "offen")


def build_inventory() -> list[dict]:
    """One dict per operation. Library and MCP release are the same here: every write goes through a tool."""
    rows = []
    for row in _ROWS:
        entry = dict(zip(_KEYS, row), modell=MODEL, dateiversion=VERSION)
        entry["bibliothek"] = entry["mcp"] = entry["status"] if entry["tool"] else U
        rows.append(entry)
    return rows


def coverage(inventory: list[dict]) -> tuple[int, int]:
    """(confirmed, total) over operations, without the session tools."""
    ops = [e for e in inventory if e["gruppe"] != "Sitzung"]
    return sum(e["status"] == C for e in ops), len(ops)


def to_markdown(inventory: list[dict]) -> str:
    done, total = coverage(inventory)
    counts = Counter(e["status"] for e in inventory if e["gruppe"] != "Sitzung")
    lines = [
        "# Inventar der Bedienvorgänge",
        "",
        f"Modell {MODEL}, {VERSION}. Erzeugt mit `python -m dm_editor_mcp.inventory` aus `dm_editor_mcp/inventory.py`.",
        "",
        f"**Abdeckung: {done} von {total} Bedienvorgängen bestätigt ({round(100 * done / total)} %)**, "
        f"{counts[E]} experimentell, {counts[U]} unbekannt. Die Zählung enthält nur, was das Repo als offen nennt. "
        "Editor-Seiten, die noch niemand angesehen hat, fehlen, die Gesamtzahl ist also eine Untergrenze.",
        "",
        "`confirmed` = Editor-Roundtrip belegt, `experimental` = Bibliothek schreibt, kein Roundtrip, `unbekannt` = kein Tool oder kein Beleg.",
    ]
    group = None
    for e in inventory:
        if e["gruppe"] != group:
            group = e["gruppe"]
            lines += ["", f"## {group}", "", "| Vorgang | Tool | Status | Bereich | Getestet | Fixture | Test | Offen |",
                      "| --- | --- | --- | --- | --- | --- | --- | --- |"]
        cells = [e["vorgang"], e["tool"] or "–", e["status"], e["bereich"], e["getestete_werte"] or "–",
                 e["fixture"] or "–", e["test"] or "–", e["offen"] or "–"]
        lines.append("| " + " | ".join(cells) + " |")
    lines += ["", "## Rückfragen / Änderungswünsche", "",
              "- Paket 0 verlangt eine Seite-für-Seite-Inventur im Editor. Erst danach ist die Gesamtzahl vollständig.", ""]
    return "\n".join(lines)


if __name__ == "__main__":
    target = Path(__file__).resolve().parent.parent / "docs" / "INVENTORY.md"
    target.write_text(to_markdown(build_inventory()), encoding="utf-8")
    print(target, coverage(build_inventory()))
