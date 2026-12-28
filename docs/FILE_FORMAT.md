# Yamaha DM · Dateiformat

## Lokal bestätigt

DM Editor 2.0.0 ordnet als macOS-Dokumenttypen `.dm7f`, `.dm7p`, `.dm7s`, `.dm7u` sowie `.dmxf`, `.dmxp`, `.dmxs`, `.dmxu` zu. Die Zuordnung stammt aus `/Applications/DM Editor.app/Contents/Info.plist`. Der Yamaha Console File Converter nennt `.dm7f` und `.dmxf` als Konsolendateien. [Yamaha-Konverter-Handbuch, S. 5](https://data.yamaha.com/download/files/2081880#page=5)

Die vom DM Editor 2.0.0 erzeugte `.dmxf`-Testshow beginnt mit `#YAMAHA MBDFProjectFile`, trägt Modelltext `DM7` und die Versionsbytes `56 02 00 00`. Das eingebettete `ProjectInfo` meldet `DM7` als Untermodell. Beide Reader fanden 120 Inputs. Der Vergleich erfasste den äußeren Container, acht verschachtelte zlib-Einträge und 21 MMSXLIT-Schemas. [Lokale Testreihe](TESTING.md#editor-roundtrip-am-15-dezember-2026)

## Extern experimentell beschrieben

Die unabhängige Analyse von `show-file-skills` beschreibt `.dm7f` und `.dmxf` als MBDF-Projektcontainer. Sie dokumentiert ein Header-Modellfeld bei `0x24` sowie Versionsbytes bei `0x34`. Ab `0x48` folgen Records. Am Header allein lässt sich die Compact-Ausführung nicht belastbar erkennen. Die Analyse ermittelt die Variante über `ProjectInfo/Info/ProductSubName`, etwa `DM7C`. [MBDF-Header und Projektstruktur](https://github.com/michaelkeithlewis/show-file-skills/blob/597833c7d341fa909c75e3e30563063a4ffc2d63/yamaha/references/FORMAT.md#4-generation-2-container-yamaha-mbdf)

| Ebene | Extern berichteter Aufbau |
| --- | --- |
| Äußerer Container | Projektheader und ausgerichtete `#MMS FIELD`, `#MMS FACADE`, `#FILE` und `#END` Records. |
| Kompression | `#FILE` enthält einen zlib-Stream. Der entpackte Eintrag kann ein weiteres MBDF-Objekt sein. |
| Schema | `MMSXLIT` mit Collection- und Parameterrecords, Offsets und Typinformationen. Parameterwerte umfassen Textfelder, vorzeichenbehaftete und vorzeichenlose Zahlen sowie gepackte Bits. |
| Integrität | Für den berichteten Aufbau wirken die zlib-Prüfung und das MD5 des eingebetteten Schemas. Das Schema-MD5 umfasst nach der Analyse nicht den Werteblock. Die Abwesenheit weiterer Integritätsfelder gilt lokal als unbestätigt. |
| Aktuelle Szene | `CurrentBackupFile.bup` und eine `.old`-Kopie. Der berichtete Kanalname steht im `Mixing`-Schema unter `InputChannel[ch]/Label.Name`. Der Schreiber des Referenzprojekts behandelt die beiden Backups und lässt andere Einträge stehen. |
| Gespeicherte Szenen und Libraries | Eigene verschachtelte Szene- und Preset-Records mit eigenen Payloads, ergänzt um Listen. Eine Änderung des aktuellen Kanalnamens darf gespeicherte Szenen und Libraries im ersten Schreibtest nicht mitändern. |
| Speicher-Metadaten | Der Bericht beschreibt 16 veränderliche Bytes ab `0x38`. Ob und welche weiteren Unterschiede V2.00 beim unmodifizierten Speichern erzeugt, ist lokal offen. |

[Formatbeschreibung und Feldpfade](https://github.com/michaelkeithlewis/show-file-skills/blob/597833c7d341fa909c75e3e30563063a4ffc2d63/yamaha/references/FORMAT.md#44-what-a-dm7-or-dm5-show-holds-bb-g2-walk-bb-dm-model) · [DM7-spezifische offene Fragen](https://github.com/michaelkeithlewis/show-file-skills/blob/597833c7d341fa909c75e3e30563063a4ffc2d63/yamaha/dm7/README.md)

## Implementierung und Prüfgrenze

Die Bibliothek parst das im Eingabefile vorhandene Schema und löst den Kanalnamen über seinen Feldpfad auf. Der Schreibpfad prüft die Eindeutigkeit des Felds, setzt nur seine Textbytes und komprimiert ausschließlich die betroffenen Current-Einträge neu. Alle übrigen äußeren Records und sämtliche entpackten Bytes außerhalb der Namensfelder werden beim Schreiben geprüft. Die Containerprüfung umfasst das Ende jedes MBDF-Objekts, Längen und Grenzen, zlib-Integrität mit Adler-32 und die in MMSXLIT abgelegten Schema-MD5s. Sie bestätigt keine unbekannten fachlichen Wertebereiche oder unentdeckten Integritätsregeln. Unbekannte Werte in bekannten Records werden als Bytes verglichen. Unbekannte äußere Recordtypen führen zum Abbruch.

`compare_shows` gibt Abweichungen für Header, den 16-Byte-Block ab `0x38`, Recordreihenfolge, Kompression, Schema und Werte mit relativen Offsets aus. Auf der DM7-Testreihe ändern normale Save-As-Vorgänge den `save_metadata`-Block in allen neun Containern und die Uhrzeit in `ProjectInfo/Info/TimeStamp`. Das manuelle Editieren ändert zusätzlich das Edit-Flag in beiden Setup-Backups. Der Bibliotheks-Writer lässt diese Metadaten und das Edit-Flag unverändert. Der verifizierte Editor-Roundtrip ergänzt ausschließlich die beobachteten Save-As-Metadaten. [Einzelheiten und Abnahmegrenzen](TESTING.md#editor-roundtrip-am-15-dezember-2026)

Die typisierten Input-Operationen bearbeiten `Mixing` in den Current-Backups. Beim Szenenabruf kopiert der Editor gespeicherte Kanalwerte aus der ausgewählten Szene in Current und setzt `Setup/Scene[0]/Current[0].EditFlag` in beiden Setup-Backups zurück. Der gespeicherte Szenen-Record und die Szenenliste erhalten ihre Werte. `Current/Scene` enthält weitere Werte, deren Bedeutung bislang nur teilweise erschlossen ist. [Szenen-Protokoll](TESTING.md#editflag-und-szenenabruf-reproduzieren)

## Patch-Quellen

Jeder Patch-Punkt (`.../Patch/Source`, 4 Byte) trägt einen Code `Typ << 20 + Index`. Gelesen im DM Editor 2.0.0 (DM7, V2.00): Werksstand, vom Editor selbst geschriebene Codes und von der Bibliothek geschriebene Codes, die der Editor anzeigte (Sonden `m2`–`m5`). Port n hat den Index n − 1, geprüft an Port 1 und am letzten Port. Ports außerhalb des Bereichs zeigt der Editor durchgestrichen oder als „??“.

| Quelle im Editor | Code Port 1 | Ports | Beleg |
| --- | --- | ---: | --- |
| nicht gepatcht (`---`) | `0x0` | – | Editor zeigt `---` |
| MX (Mix-Bus) | `0x3E00000` | 48 | Werksstand der Omni-/Dante-Ausgänge |
| MT (Matrix) | `0x4000000` | 12 | Werksstand der USB-Ausgänge |
| ST A L, A R, B L, B R | `0x4200000`, `…01`, `…10`, `…11` | 4 | Werksstand, Editor zeigt die Namen |
| DirectOut (CH n) | `0x3C08000` | 120 | vom Editor beim Auswählen von „Direct Out 1“ geschrieben (nur Port 1 gesehen) |
| OMNI | `0x1401000` | 32 | Werksstand der Input-Patches, Editor zeigt OMNI 32 |
| AES | `0x1601000` | 4 | vom Editor beim Patchen geschrieben (`m290`, `m291`), siehe Hinweis unten |
| DANTE | `0x1A00000` | 144 | Anzeige durch den Editor |
| USB | `0x1C00000` | 18 | die Quellendialoge bieten nur 1–18 an; 19–32 haben einen Namen, aber keine Kachel |
| PY Slot | `0x2C00000` | 64 | Anzeige durch den Editor |

Codes `0x1600000`–`0x1600003` zeigt der Editor ebenfalls als „AES 1“ bis „AES 4“, markiert im Quellendialog aber keine Kachel. Die Werkzeuge haben diese Codes bis zum 27.12.2026 selbst geschrieben. Sie lesen sie jetzt als `raw`, behalten sie beim Speichern bei und erzeugen sie nicht mehr.

**Input-Quellen, die nur die Kanäle verwenden** (`Mixing`, `InputChannel[n]/InPatch[0]`; `Bank[0]` ist Input A, `Bank[1]` Input B, `Select` wählt 0 = A oder 1 = B; Sonden `m290`–`m293`):

| Quelle | Code Port 1 | Index je Port |
| --- | --- | --- |
| `fx` (FX 1–16, L/R) | `0x6C00000` | + 0x8000 je Rack a–d (4 Slots je Rack), + 16 je Slot, + 0/1 für L/R |
| `premium` (Premium a–d, Slot 1–16, L/R) | `0x6600000` | + 0x8000 je Rack, + 16 je Slot, + 0/1 für L/R |
| `mix`, `matrix`, `stereo`, `cue` | wie oben | wie oben |
| `playback` (PB L/R) | `0x7801000` | 0, 1 |

**Sub In** (`Mixing`; `Mix[n]`, `Matrix[n]`, `Stereo[n]` mit `SubIn/Patch/Source` und `SubIn/Attenuator/Gain`; CUE unter `Cue[c]/SubIn/Line[l]`): Quellen OMNI, AES, DANTE, USB und PY mit den Codes der Tabelle oben. `Gain` ist vorzeichenbehaftet in 0,01 dB; der Editor zeigt 0,1 dB und begrenzt auf −96,0 bis +24,0 (`m501`).

**Insert-Quellen** (Auswahl „Insert …“ im Rack-Dialog, vom Editor selbst geschriebene Codes, Sonde `m22`): Code = Basis + (Insert-Punkt A–D `<< 12`) + Index.

| Quelle | Basis | Index | Beleg |
| --- | --- | --- | --- |
| Insert CH n (A–D) | `0x13C00000` | n − 1 (1–120) | CH 1A `0x13C00000`, 1B `0x13C01000`, 12D `0x13C0300B`, 72D `0x13C03047` |
| Insert MX n (A–D) | `0x13E00000` | n − 1 (1–48) | MX 48D `0x13E0302F` |
| Insert MT n (A–D) | `0x14000000` | n − 1 (1–12) | MT 12D `0x1400300B` |
| Insert ST (A–D) | `0x14200000` | A L 0, A R 1, B L `0x10`, B R `0x11` | ST B R-D `0x14203011` |
| Insert CUE (ohne Punkt) | `0x15000000` | A L 0, A R 1, B L `0x10`, B R `0x11` | Editor |
| Insert MON (ohne Punkt) | `0x15200000` | A L 0, A R 1, A C 2, B L `0x10`, B R `0x11`, B C `0x12` | Editor |
| Insert Phones | `0x15400000` | L 0, R 1 | Editor |

**Monitorquellen** (Ausgangs-Dialog „MONITOR“, „CUE“, „SURROUND …“; Sonden `m270`–`m272`):

| Quelle | Code Port 1 | Index je Port | Beleg |
| --- | --- | --- | --- |
| `cue` | `0x5000000` | A L 0, A R 1, B L `0x10`, B R `0x11` | Editor-Anzeige, Roundtrip |
| `monitor` | `0x5200000` | A L 0, A R 1, A C 2, B L `0x10`, B R `0x11`, B C `0x12` | Editor-Anzeige, Roundtrip |
| `surround_cue` | `0x5E00000` | 0–5: L, R, C, LFE, Ls, Rs | Editor-Anzeige, Roundtrip |
| `surround_monitor` | `0x6000000` | 0–11: L, R, C, LFE, Ls, Rs, A1–A6 | Editor-Anzeige, Roundtrip |
| `talkback` | `0x5600000` | nur 0 (TB) | vom Editor beim Patchen geschrieben (`m500`), Roundtrip `m503` |

Die Insert-Quellen der Tabelle oben zeigt der Editor auch an Ausgangsports an (`m270`). Sein Dialog „Output Port“ bietet sie nicht an; dort entstehen sie über den Insert des Kanals. `0x5A00000`–`…02` zeigt der Editor als PHONESL, PHONESR und PHONES, bietet sie im Ausgangs-Dialog aber nicht an; sie bleiben Rohcodes.

Nur Anzeige (nur als Rohcode nutzbar): `0x54` OSC, `0x5A` PHONES, `0x66` PRa1A/B…, `0x68` EQ1A…, `0x6C` FX1A…, `0x70` (MAIN L/R), `0x78` PB L/R, `0x7A` BT L/R. Zu jedem geraden Typ zeigt auch der ungerade Nachbar (z. B. `0x3D00000` neben `0x3C00000`) denselben Namen. Warum es beide Codes gibt, ist offen. `0x3C00000` zeigt „CH 1“, ist aber nicht der Code, den der Editor für „Direct Out 1“ schreibt. Der Editor zeigt auch Code `0x4200020` als ST A L. Diese Codes werden von der Bibliothek nicht erzeugt.

Dante-Einstellungen und Rack: Die Output-Patches der Ports liegen in `Processing`, Rack-Slot-Eingänge in `Mixing` unter `EffectRack/Slot[s]/InputPort[p]/Patch` und `PremiumRack/Slot…`. Welches Modul in einem Slot sitzt, steht in `FX` (`PluginName`, Parameterbank) und `PremiumRack` (`PlugIn[s]`). Die Dante-Fernsteuerung liegt in `Mixing/DanteRemoteControl`.

