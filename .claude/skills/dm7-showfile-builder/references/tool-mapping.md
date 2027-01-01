# YAML-Vorlage → MCP-Tools (dm-editor-mcp)

Stand 25. Dezember 2026, 70 Tools. Der MCP schreibt direkt in die `.dmxf`, ohne DM Editor. Reihenfolge: `open_show` → Tools mit `preview=true` prüfen → anwenden → `save_show_as` auf eine **neue** Datei.

## Mapping

| YAML-Block | Tool | Format |
| --- | --- | --- |
| `channels[].name`, `color`, `meta.input_fader` | `apply_changes` | `{channel, parameter: name/color/fader, value}`, Fader −∞ = `-32768` |
| `stereo_pairs` | `edit_stereo_pair` | `{source, partner, paired: true, preview: false}`; vor EQ/Dynamics/Sends ausführen, weil `source` seine Werte kopiert |
| Polarität, Digital Gain, Kanal-Delay, Delay Point | `apply_channel_input` | `{channel, polarity, gain_db, delay_on, delay_ms, delay_point}` (`PRE_FILTER`, `PRE_DYN1`, `PRE_FADER`, `POST_FADER`); bei Stereo-Paaren werden Gain und Delay unter Gang und Delay Point immer auf beide Kanäle geschrieben, Polarität nicht. EQ, Dynamics und Sends gelten immer für beide Kanäle eines Paares |
| Delay-Scale (Anzeigeeinheit) | `apply_delay_scale` | `scale` = meter, feet, sample, msec oder frame; `frame_rate` nur mit frame. Die Tools rechnen immer in ms |
| `channels[].hpf`, `eq` | `apply_channel_eq` | `{channel, kind: hpf, on: true, freq_hz, slope_db_oct}` (HPF 6/12/18/24, LPF 6/12), `{channel, kind: band, band, freq_hz, gain_db, shelf}` |
| `channels[].dyn` | `apply_dynamics` | `{number: ch, dyn, type, on, params}`; `type` setzt zuerst den Werksstand |
| `channels[].routing` | `apply_channel_sends` | `{channel, target: MX, number, on: true, level_db: 0}`. Ohne `level_db` bleibt ein Send auf VARI-Busse auf −∞ (Hinweis in `warnings`). Bei Stereo-Bussen reicht eine der beiden Nummern |
| `channels[].sends` | `apply_channel_sends` | `{channel, target: MX, number, level_db, on: true}` |
| `buses`, `meta.bus_fader_db` | `apply_buses` | `{bus, name, color, fader_db}` |
| Bus Setup (vor dem Routing) | `apply_bus_setup` | `{pair: 1, signal_type: STEREO}`; Rückweg `MONO_X2`; `bus_type: FIXED` oder `VARI` nur auf Mono-x2-Paaren (setzt die Sends zurück), `pan_link` nur auf Stereo-Paaren |
| To Stereo A | `apply_to_stereo` | `{number, st_a}`, Busse mit `source: bus`; bei einem Stereo-Buspaar nur eine der beiden Nummern angeben |
| Dugan Automixer | `apply_automixer` | `{slots: [{channel, slot, group: a–e, mode, preset, weight_db, override}], groups: [{group, override, mute, recall_preset}], meter}`; ohne `slot` erster freier Slot, `channel: 0` leert einen Slot. DM5 und DM5 Compact haben nur 12 Slots. Kanäle eines Stereo-Paares einzeln zuweisen. Zurücklesen: `get_automixer` |
| Insert am Kanal oder Bus | `apply_insert` | `{number, on: true, point, slots: {A: {rack: premium, unit: b, slot, side}}}`; `rack`: premium (`unit` a–d), fx, eq, outboard (`send`, `return`). Patcht den Rack-Eingang mit; `replace: true` übernimmt belegte Patches |
| FX-Werte | `apply_fx_parameters` | `{slot, parameters}` für alle Reverbs (HD, R3, N2, Early Ref., Gate, Reverse Gate, Space Simulator), Mono Delay, Stereo Delay, Delay LCR, Ping Pong, Cross Delay, Echo sowie Chorus, G Chorus, Symphonic, Flanger, Classic/Vintage Flanger, Phaser, Dyna. Phaser, Dual Pitch, Tremolo, Auto Pan, Rotary Speaker sowie An. Delay Modern/Retro, MBC3, Isolator, Amp Simulator, Comp Distortion, Dyna. Filter, Ring Mod., Dyna. Ring Mod., Vintage Wah; Namen: `list_fx_parameters` |
| `fx` | `apply_fx_slots` | `{slot, module, input_l: {kind: mix, port}}` |
| `premium_rack` | `apply_rack_slots` | `{rack, slot, module, input_l, input_r}` mit Insert-Quellen `{kind: ins_ch/ins_mx, port, point: A–D}` |
| Plugin-Werte im Premium Rack | `apply_rack_parameters` | `{rack, slot, side, parameters}`; Namen und erlaubte Werte: `list_rack_parameters`. Zahl = Anzeige, `{"raw": n}` = Rohwert |
| Custom Fader Banks | `apply_custom_fader_banks` | `{bay: L/C, layer: 1–4, row: A–E, name, faders: [{position: 1–12, kind: channel/mix/matrix/stereo/dca/monitor/cue/send_main/selected_ch/surround_monitor/immersive_main/immersive_reverb/none, number}]}`; Name bis 8 Zeichen; Main A–F über `main` |
| `dcas` | `apply_groups` | `{kind: dca, number, name, color}` und je Mitglied `{kind: assign, group: dca, member: CH, index, assigned: true}` |
| `fx_returns` (Name, Fader, DCA) | `apply_changes`, `apply_groups` | wie Kanäle |
| `fx_returns` (Eingang) | `apply_fx_returns` | `{channel, fx: 1–16, side: A/B, bank: A/B}`; ersetzt den Eingangs-Patch des Kanals |
| Sonderfälle ohne typisiertes Tool | `apply_field_changes` | schemagetrieben, Status `experimental` außerhalb von `CONFIRMED_AREAS` |

Namen und Werte vorher nachschlagen: `list_rack_modules`, `list_fx_modules`, `get_capabilities` (Farben, Icons). Zurücklesen nach jedem Block: `get_channels`, `get_channel_eq`, `get_dynamics`, `get_channel_sends`, `get_buses`, `get_racks`, `get_fx`, `get_groups`.

Plugin-Key-In (nur DynamicEQ4): `apply_rack_key_in` (`{rack, slot, key_l, key_r}`, Stereo L/R bzw. Dual A/B, z. B. `{kind: "mix", port: 4}`); das Band hört erst mit `band_x.key_in: ext` darauf.

Bypass und Tap Tempo: `apply_plugin_switches` (`bypass`, `tempo: 1–4 | "midi_clk" | "off"`, nur Module mit Sync) und `apply_tap_tempo` (`{tempo: 1–4, bpm: 25–300}`, übernimmt die BPM in die zugeordneten Module).

## Offen (Tools decken es nicht ab, nicht raten)

- **Bus Setup:** Stereo-Gruppen als FIXED (FIXED ist nur auf Mono-x2-Paaren bestätigt).
- **Premium-Plugin-Parameter** außer DynamicEQ4, Opt-2A, U76, Portico5045 und BussComp369. `apply_rack_slots` setzt Module mit Werkseinstellungen.
- **Die noch nicht belegten Kurven einzelner FX-Regler.**
- **Pan außerhalb −10..10** (Vorlage: FX-Returns L63/R63).
- **Dual-Seiten:** `input_l`/`input_r` sind InputPort 1/2. Dass das bei Dual-Modulen Seite A/B ist, ist eine Annahme.
- **Dynamics-Typ „Comp“** ohne Zusatz im Original: Legacy Comp oder Comp 260.
- **EQ-Band und Q:** im Original nur Frequenz und Gain.
- **Farbe „cyan“:** kein Tool-Wert.

User Defined Keys (Surface und Utility Screen, z. B. Tap Tempo), User Defined Knobs, Encoder Mode und DM7-Control-Tasten gehen über `apply_user_defined_keys`; Funktionen vorher mit `list_user_defined_key_functions` nachschlagen.\n\nAbgedeckt (anders als vorher angenommen): DCA-Namen, -Farben und -Zuweisung (`apply_groups`, bestätigt m41–m43, m53, m54) und Kanal-Dynamics-Key-In (`apply_dynamics` mit `key_in`, z. B. `MIX_OUT` mit `mix: 4`). Ob Kanal-Dynamics-Key-In die Sidechain-Lösung der Vorlage (DynamicEQ4 im Premium-Rack) ersetzen kann, ist eine Klangfrage und offen.

## Abweichungen zu docs/ (nicht angeglichen)

| Skill | Repo-Doku | Bewertung |
| --- | --- | --- |
| FX-Returns L63/R63, Pan 5 je GUI-Schritt (`effekte-und-startwerte.md`, `editor-gui-automation.md`) | Pan nur −10..10 bestätigt, größere Werte offen (`docs/TESTING.md`, P1) | Wert nicht schreibbar, offen |
| Farbe `cyan` | Zehn Farben plus OFF, kein Cyan (`get_capabilities`, `docs/TESTING.md`) | offen, im Editor nachsehen |
| Dynamics `Comp260`, `Diode Bridge` | `Comp 260`, `Diode Bridge Comp` (`docs/DYNAMICS.md`) | nur Schreibweise, Vorlage nutzt die Tool-Namen |
| Premium Rack „Bänke a/b, c/d, e/f“, 64 DSP | Budget 64 für a–d zusammen, e/f ohne DSP, Tools nur a–d (`docs/TESTING.md`, M6–M11) | Skill ungenau |
| Key-In-Quellen OMNI, DANTE, USB, PY, Insert, MX, MT/ST, kein Direct Out | Kanal-Dynamics: Self, Other Pre DYN1 (nur CH1–24), MIX OUT, EXT1–4 (`docs/DYNAMICS.md`) | zwei verschiedene Key-Ins (Premium-Plugin vs. Kanal-Dynamics), kein echter Widerspruch |
| GUI: Feld anklicken, dann scrollen, 1 Scroll = 1 Schritt; Drag nur bei EQ-Punkten, HPF-Griff, Opt-2A | `README`/Übergabe: Qt-Felder anklicken, dann Pfeiltasten (1 dB), GEQ-Regler nur per Ziehen | beides Beobachtung, für den MCP ohne Belang |
| Vari-Busse „Pre/Post wählbar“ | Send-`pre` bestätigt (m32), Abgriff-Details offen (Übergabe, Offen 4) | Abgriffpunkt offen |
| „HD- und R3-Reverbs belegen 2 Slots“ | Laut `fx_modules.json` auch N2 Hall/Room/Stage, Space Simulator, Dyna. Filter, Vintage Wah | Skill unvollständig, `list_fx_modules` maßgeblich |

Ohne Widerspruch: DYN1-Werksstand Gate, sonst Comp 260; FET Limiter auf DYN1 (m50); Premium-Rack-Kosten der Skill-Tabelle stimmen mit `list_rack_modules` überein; 24 DCAs; FX1–16.

Hinweis aus `docs/TESTING.md`: Ein Szenenabruf kann die geschriebenen Current-Werte überschreiben. Nach dem Bauen ggf. eine Szene speichern: `store_scene` legt neue Szenen in Bank A an; `duplicate_scene`, `renumber_scene` und `set_fade` kopieren, nummerieren und setzen Fade Time. `update_scene` überschreibt eine vorhandene Szene, `rename_scene`, `delete_scene` und `protect_scene` verwalten sie. Was ein Szenenabruf nicht ändern darf, setzt `set_recall_safe` (gilt für die ganze Show); welche Parameter eine einzelne Szene abruft, setzt `set_focus`. Kanaleinstellungen lassen sich als Anwender-Preset der Input-Library ablegen und wieder abrufen: `store_input_preset`, `recall_input_preset`, `list_input_presets`. Einen 8BandPEQ oder ein FX-Modul legt `store_rack_preset` (`library` = `peq` oder `fx`) in der Rack-Library ab; `recall_rack_preset` ruft es in einen anderen Slot ab, `list_rack_presets` zeigt den Bestand.
