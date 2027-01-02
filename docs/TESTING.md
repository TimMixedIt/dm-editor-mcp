# Lokale Tests und Testshows

## Prüfstand der Bibliothek

```bash
python3 -B -m unittest discover -s tests -v
```

Die Tests erzeugen temporäre Headerfragmente und synthetische MBDF-Projekte mit 120 Eingängen, Current-Backups, einer gespeicherten Szene und zusätzlichen unbekannten Payload-Werten. Sie prüfen Versionsbytes, Prüfsummen, alle Namen, das letzte Kanalziel, überlappende Felder, einen Byte-identischen No-op, die Unverändertheit anderer Payloads sowie konkurrierendes Speichern unter einem neuen Namen. Der originale Referenzreader wurde auf die synthetische Basis und die durch die Bibliothek geschriebene Variante angewandt. `check` bestätigte jeweils fünf äußere Records, drei komprimierte Einträge und sieben Schema-Prüfsummen. `show` lieferte 120 Namen und zeigte für CH 1 in der Variante `MCPCH01`.

Für die sechs lokalen Editor-Fixtures läuft zusätzlich `test_editor_fixtures.py`. Fehlt die Basisdatei in `fixtures/local`, meldet die Suite diese Fälle als übersprungen. Für den externen Vergleich `YAMAHA_UPSTREAM_READER` auf das gepinnte Original setzen. Der Test prüft den Git-Blob `4558d120dc1b79a480ab99eb1bad5ada98d83802` vor dem Aufruf. [Originalskript `yamaha_tool.py` am Commit `597833c`](https://github.com/michaelkeithlewis/show-file-skills/blob/597833c7d341fa909c75e3e30563063a4ffc2d63/yamaha/scripts/yamaha_tool.py)

```bash
YAMAHA_UPSTREAM_READER=/absoluter/pfad/yamaha_tool.py python3 -B -m unittest discover -s tests -v
```

Die MCP-Tests (`tests/test_server.py`) brauchen das `mcp`-Paket und werden mit dem Python der Server-Umgebung ausgeführt, sonst überspringt sie die Suite. Sie prüfen Sitzungslogik, Schema, Rollback, Speichern samt Audit-Datei und einen echten stdio-Lauf mit dem MCP-Client.

```bash
"$HOME/.venvs/dm-editor-mcp/bin/python" -B -m unittest discover -s tests -v
```

## Editor-Roundtrip am 15. Dezember 2026

Getestet wurde eine im Offline-Modus initialisierte Yamaha DM7 mit DM Editor 2.0.0 auf macOS. Alle Dateien liegen lokal im Git-ignorierten `fixtures/local`. Bei den Ladetests wurde **Load with System Setting** gewählt.

| Datei | Bytes | Befund |
| --- | ---: | --- |
| `01-base.dmxf` | 69 032 | Werkzustand mit `ch 1` und `ch 2`. Header `56 02 00 00`, Projektmodell `DM7`, 120 Inputs. |
| `02-resave.dmxf` | 69 044 | Basis geladen und unverändert gespeichert. Nur neue Headerwerte und Projektzeitstempel. |
| `03-resave.dmxf` | 69 048 | Zweite unabhängige Neuspeicherung der Basis. Gleiche Art von Abweichung. |
| `04-name-ch01.dmxf` | 69 052 | Manuelle Umbenennung. Der Editor änderte CH 1 in beiden Current-Einträgen und setzte das `EditFlag` der aktuellen Szene in beiden Setup-Einträgen. |
| `05-library-rename.dmxf` | 74 488 | Die Bibliothek patchte nur die beiden Namensfelder. Alle übrigen äußeren Records und sämtliche entpackten Bytes außerhalb der Namensfelder waren unverändert. |
| `06-editor-roundtrip.dmxf` | 69 048 | Der Editor öffnete `05-library-rename`, zeigte `MCPCH01` und `ch 2` in der Kanalliste und speicherte mit `Save As`. Gegenüber `05` änderten sich nur Headerwerte und der Projektzeitstempel. |

Die Kontroll-Saves änderten den 16-Byte-Block bei `0x38–0x47` des äußeren Containers und aller acht verschachtelten Container. Alle 45 beobachteten Werte aus den fünf Editor-Saves entsprechen dem Layout von UUIDv4. Der Projekt-Zeitstempel sitzt in `ProjectInfo/Info/TimeStamp`. In dieser Testreihe variierten nur Minute und Sekunde bei den Payload-Offsets 264 und 265. Der beim manuellen Umbenennen gesetzte Zustand `Setup/Scene/Current.EditFlag` ist Bit 0 am Setup-Payload-Offset 505 337. Die Bibliothek behielt das Flag bei `0`. Der Editor öffnete und speicherte diese Datei weiterhin mit `0`.

Für den Namenswechsel `ch 1` → `MCPCH01` änderten sich genau sieben entpackte Bytes an den Offsets 10 bis 16 jedes `Mixing`-Werteblocks in `CurrentBackupFile.bup` und `CurrentBackupFile.bup.old`. Schema und Offsets stammen aus dem eingebetteten `InputChannel[0]/Label.Name`. Geänderte zlib-Darstellung und Größenfelder erklären die Unterschiede auf Dateiebene. Die Byteprüfung erfasste sämtliche anderen Werteblöcke einschließlich unbekannter Werte.

Der gepinnte MIT-Reader und die Bibliothek lieferten auf allen sechs Dateien dieselben 120 Kanalnamen. `check` bestätigte je 10 äußere Records, acht entpackte Einträge und 21 Schema-Prüfsummen. Der strukturierte Referenzvergleich fand außer dem Dateinamen nur CH 1 `name` als Unterschied. Die übrigen gelesenen Werte für Farbe, Icon, Input-Patch, Vorverstärkung, HPF, Fader, ON, DCA, Busse und Szenenlisten entsprachen dem Ausgangsstand. Die ursprüngliche Basis behielt SHA-256 `edd02f04a16e548d2d64fe547856e90a0d148ecc89c206002cd942d6812032b8`.

**Abnahmegrenzen.** Die echte Testshow enthielt keine gespeicherten Anwenderszenen oder Anwender-Presets. Deren Byte-Erhalt wurde mit synthetischen Testdaten geprüft. Für Output-Patch, Sends, EQ, Dynamik und Rack belegt der Vergleich den Erhalt der vorhandenen Bytes. Ihre einzelnen Feldwerte und Bedieneffekte wurden dabei nicht separat abgeglichen. Der Editor-Test umfasst den ASCII-Namen `MCPCH01`. DM7 Compact, `.dm7f`, weitere Firmware-/Editorversionen und reale Pulte haben in dieser Reihe keine Schreibabnahme erhalten.

## P1-Mehrparameter-Roundtrip am 15. Dezember 2026

Der gepinnte MIT-Reader beschreibt bereits Label (Name, Farbe, Icon), Fader mit ON und Input-Patch mit Bankauswahl. Auch HPF, DCA-Zuweisung und Bus-Labels sind im Reader beschrieben. Pan, Stereo-Relation und `EditFlag` fehlen in seiner Feldtabelle. Die P1-Feldfreigabe stützt sich auf die folgenden Tests mit DM7, `.dmxf` V2.00 und DM Editor 2.0.0 im Offline-Modus mit **Load with System Setting**. Die Dateien liegen in `fixtures/local`. [Referenzreader und Feldtabelle](https://github.com/michaelkeithlewis/show-file-skills/blob/597833c7d341fa909c75e3e30563063a4ffc2d63/yamaha/scripts/yamaha_tool.py#L1282)

| Datei | Befund |
| --- | --- |
| `p1-editor-labels` | Manuell im Editor: CH 2 Farbe Blau → Grün, CH 3 Icon Blank → Kick. |
| `p1-editor-mix` | Manuell im Editor: CH 4 Fader −∞ → 3,90 dB, CH 5 ON → aus, CH 6 Pan → +10, CH 7 Input-Patch OMNI 7 → 13, CH 8 Pan → −10. |
| `p1-library` | Dieselben acht Änderungen per `edit_inputs` aus `01-base`. Die Bibliothek erzeugt exakt die gespeicherte Datei (Byte-Gleichheit, Test `test_library_batch_reproduces_the_stored_file_byte_for_byte`). |
| `p1-roundtrip` | Editor lädt `p1-library` und speichert per Save As. Gegenüber `p1-library` ändern sich nur die 16-Byte-Save-Metadaten der Container und Minute/Sekunde des Projektzeitstempels. |
| `p1-editor-pair` | Aus `p1-roundtrip` im Editor CH 9 und CH 10 mit **Make Pair** als Stereo-Paar verbunden. Die acht bisherigen Eingabewerte bleiben erhalten. |
| `p1-pair-probe` / `p1-pair-rt` | Die Python-Schreibsonde reproduziert aus `p1-roundtrip` beide `Mixing`-Blöcke der manuellen Paarung. Der Editor zeigt **Stereo CH 9 / CH 10** und **Balance C**. Nach Save As ändern sich nur Save-Metadaten und der Projektzeitstempel. |

`p1-library` und `p1-roundtrip` erhalten alle Inputs 9–120. Gegenüber `01-base` ändert die Bibliothek genau 23 Bytes je `Mixing`-Werteblock. Die 16 zusätzlichen Bytes je `Mixing` der Stereo-Schreibsonde betreffen ausschließlich die acht Felder der Paarung. Beim manuellen Anlegen der Paarung ändern sich außerdem das `EditFlag` und vier Bytes in `CnsSetup` je Setup-Backup. Die Tests vergleichen alle entpackten Abschnitte und prüfen die Integritätsfelder.

### Kanalfarben und Icons am 21. Dezember 2026

DM7, DMXF V2.00, DM Editor 2.0.0, Offline-Betrieb. Aus `01-base` erzeugte ein isolierter stdio-MCP-Testprozess `catalog-final.dmxf`. Die vorläufige Werteliste galt nur in diesem Prozess. CH 1–57 enthielten je ein Icon von Kick bis Blank. CH 61–71 enthielten in dieser Reihenfolge `Blue`, `Green`, `Yellow`, `Orange`, `White`, `Red`, `Purple`, `LtGreen`, `SkyBlue`, `Pink` und `OFF`. Blank und Blue entsprachen dem Ausgangswert. Die 66 wirksamen Änderungen betrafen genau 400 Bytes pro Current-Mixing-Kopie. Ein unabhängiger Vergleich setzte ausschließlich die erwarteten Label-Felder in den entpackten Basisdaten und ergab in beiden Kopien Bytegleichheit mit der MCP-Ausgabe.

Der Editor lud die Datei und speicherte `catalog-final-rt.dmxf` als separate Kopie. Die Kanalliste zeigte für CH 1–57 die vorgesehenen Icon-Namen und Piktogramme und für CH 61–71 die zugehörigen ausgewählten Farbfelder. Die zehn Farben und OFF belegen alle Spalten der Input-Farbpalette. Im Strukturvergleich mit der MCP-Datei änderten sich ausschließlich die Save-Metadaten und der Projektzeitstempel (Offsets 262–265). Die Schemafelder, Mischdaten, weiteren Einstellungen und unbekannten Nutzdaten stimmten überein. Das bloße Erhalten eines unbekannten Farbstrings beim Speichern gilt nicht als Freigabe. Für die türkisfarbene und pinke Spalte lauten die bestätigten Farbwerte in der Datei `SkyBlue` und `Pink`.

Die Eingaben stehen im lokalen Audit `catalog-final.dmxf.audit.json`. Der reguläre stdio-Regressionstest prüft die Schreibweisen in den Capabilities, die Vorschau, die vollständige Ablehnung ungültiger Batches, die byteidentische Neuerzeugung und den Editor-Roundtrip. Die Freigabe gilt für die Input-Kanäle im Current der getesteten DM7-Version. [Regressionstest](../tests/test_catalog_roundtrip.py)

### Stereo-Paarung reproduzieren

1. `p1-roundtrip.dmxf` offline mit **Load with System Setting** öffnen. CH 9 wählen und in der Selected-Channel-Ansicht im Stereo-Feld den Partner CH 10 wählen. Mit **Make Pair** bestätigen und als `p1-editor-pair` speichern.
2. Für die Bibliothekssonde pro Kanal vier Felder in `Mixing/InputChannel[8]` bzw. `InputChannel[9]` setzen. `Signal[0].Relation` erhält links `0x80` und rechts `0x01`. `ToStereo[0].PanType` wechselt auf `BALANCE`, `GainGang` und `DelayGang` wechseln auf `1`. Das Rezept mit schemagetriebenen `FieldEdit`-Operationen steht im Test `test_editor_roundtrip_of_stereo_probe_preserves_all_values`.
3. Die Sonde als `p1-pair-probe` speichern und offline laden. **Stereo CH 9 / CH 10** und **Balance C** in der Selected-Channel-Ansicht prüfen. Für einen reinen Save-As-Vergleich ohne neue UI-Auswahl als `p1-pair-rt` zurückspeichern.

Die Bibliothek meldet einen Partner nur bei einer wechselseitigen Relation. Kanalnummern im Ergebnis beginnen bei 1. In der Testreihe steht `Relation = 0` für Mono. Weitere Codes und einseitige Relationen werden als Rohwert ohne Partner gemeldet.

### Stereo paaren und entpaaren mit unterschiedlichen Werten

Im Offline-DM-Editor 2.0.0 übernimmt bei **Make Pair** der Zielkanal Werte vom ausgewählten Quellkanal. Geprüft wurden CH 9 → 10 und CH 12 → 11. Die niedrigere Kanalnummer bleibt links. **Break Pair** löst die Verknüpfung und stellt den Mono-Pan-Modus wieder her. Die zuvor übernommenen Einstellungen und das mittige Pan bleiben auf beiden Kanälen erhalten.

| Beim Paaren vom Ursprung übernommen | Pro Kanal erhalten | Neu gesetzt |
| --- | --- | --- |
| Fader, ON, HPF/LPF (getestete Filterwerte), EQ-Gain Band 1 (Bank A und B), Gate/Kompressor-On, Delay-On, Direct Out On und Pegel, Mix 1 Pre/Post und Pegel, Matrix 1 Pegel, Stereo-A/B-Zuweisung, DCA- und Mute-Gruppen-Zuweisung | Name, Farbe, Icon, aktiver OMNI-Patch, Digital Gain, Polarität, Delay-Zeit | beide Pan-Werte auf Mitte, Pan-Modus auf Balance, Stereo-Relation und Gain-/Delay-Gang |

1. In einer Kopie von `p1-roundtrip` die Kanalpaare 9/10 und 11/12 unterschiedlich belegen. Die ungeraden Kanäle verwenden +3,90 dB, ON, L10, Grün/Kick, die geraden −5,00 dB, OFF, R10, Blau/Blank. Die Patch-Ports 19–22 und Namen bleiben jeweils individuell. Weitere Prüffelder sind die in der Tabelle aufgeführten Gruppen.
2. Im Editor laden und ohne Fachänderung als `sp-mono` speichern. CH 9 auswählen und im Stereo-Feld **Link to CH10 → Make Pair** wählen. Dann CH 12 auswählen und **Link to CH11 → Make Pair** wählen. Als `sp-pair` speichern. Je Current-Mixing-Block ändern sich 96 Bytes. Die manuellen Editor-Aktionen ändern außerdem `EditFlag` und Teile von `CnsSetup` (Kanalauswahl).
3. Beide Paare jeweils mit **Break Pair** auflösen und als `sp-split` speichern. Gegenüber `sp-pair` ändern sich 32 Bytes je Current-Mixing-Block. Sie betreffen die Relationen, Gain-/Delay-Gang und den Pan-Modus. `CnsSetup` enthält zusätzlich die geänderte Auswahl.
4. Im Versuch standen die EQ-Quellwerte auf +4,25 und −2,25 dB. Der Editor schrieb am jeweiligen Ziel +4,20 bzw. −2,30 dB. Für den Bibliotheksvergleich wurden die vier Band-1-Werte in Bank A vorab auf +4,20 bzw. −2,30 dB gesetzt (`sp-grid`). `edit_stereo_pair(9, 10)` und `edit_stereo_pair(12, 11)` erzeugen `sp-lib-pair`. Mit `paired=False` für beide Paare entsteht `sp-lib-split`. Die Tests prüfen die Byte-Gleichheit beider Mixing-Kopien mit den Editor-Referenzen nach explizitem Ausgleich der zwei unveränderten Quell-EQ-Rohwerte.
5. Beide Python-Dateien im Editor jeweils mit **Load with System Setting** laden und als `sp-pair-rt` und `sp-split-rt` speichern. In beiden Roundtrips ändern sich nur die Speichermetadaten und der Projektzeitstempel. Andere Abschnitte und die Testwerte bleiben erhalten. [Yamaha-Referenz zur Stereo-Schaltfläche](https://manual.yamaha.com/pa/mixers/dm7/rm/en-US/10002691595.html)

Schreibfreigabe in Python für ungerade/gerade Nachbarkanäle im bestätigten Mixing-Schema und den getesteten Modi. Make Pair verlangt lokale OMNI-Quellen auf der aktiven Patch-Bank A, EQ-Bank A und Quell-EQ-Gains im 0,1-dB-Raster. Unterschiedliche Werte außerhalb der geprüften Felder führen zum Abbruch. Break Pair verlangt das normale Stereo-Paar mit Balance in der Mitte oder R5. Alternative Stereo-Pfade, weitere gerade/ungerade Paarpositionen, andere Routing-Konfigurationen, weitere Balancewerte beim Auflösen und allgemeine Rundungsregeln sind offen. Der Regressionstest liegt in `tests/test_stereo.py`.

### Weitere Stereo-Fälle

Im Offline-Editor wurde die Balance des Paars CH 9/10 auf R5 gesetzt und als `sp2-r5` gespeichert. Nach **Break Pair** (`sp2-break`) standen beide Mono-Panoramen auf C. Neben den Relationen, Pan-Typen und Gang-Bits änderten sich nur die beiden Pan-Werte. Die Python-Datei `sp2-lib-break` hat dieselben entpackten Nutzdaten wie die Editor-Referenz und bestand den Save-As-Roundtrip `sp2-break-rt`. Freigegeben sind mittige Balance und R5. Andere Balancewerte bleiben offen.

Anschließend wurde CH 10 mit CH 11 gepaart (`sp2-cross`). Der Editor löste dabei die bestehende Paarung CH 11/12 auf und übernahm die geprüften Mischwerte von CH 10 nach CH 11. Die Bibliothek verlangt für eine neue Paarung zwei freie Kanäle. Für den Vergleich wurde das bestehende Paar zunächst explizit mit `edit_stereo_pair(11, 12, paired=False)` gelöst und anschließend CH 10/11 gepaart. Die resultierende Datei `sp2-lib-cross` entspricht der Editor-Referenz in allen Mixing-Werten. `CnsSetup` unterscheidet sich bei der Kanalauswahl. Der Offline-Roundtrip `sp2-cross-rt` änderte nur Save-Metadaten und den Projektzeitstempel. Die neue Freigabe über die gerade/ungerade Grenze gilt für CH 10/11 und die bisher dokumentierten Bedingungen.

### Stereo über MCP am 16. Dezember 2026

Geprüft mit DM7, DMXF V2.00 und DM Editor 2.0.0 offline. Ausgangsdatei war `sp2-r5.dmxf`. Die Schritte liefen über einen separaten stdio-Client. Alle Namen in der Tabelle bezeichnen lokale Testdateien in `fixtures/local` mit der Endung `.dmxf`.

| MCP-Operation | Beobachtung in der Vorschau und nach dem Anwenden | MCP-Datei → frisches Save As im Editor |
| --- | --- | --- |
| CH 9/10 bei R5 entpaaren | 10 Feldänderungen. Auf beiden Kanälen Balance R5 → Mono-Pan C, Verknüpfung und Gain-/Delay-Gang gelöst. | `sp2-mcp-break` → `sp2-break-fresh` |
| CH 10 mit CH 11 paaren | Belegtes CH 11 wird abgewiesen. Zuerst 11/12 lösen (8 Änderungen), dann CH 10 → CH 11 (31 Änderungen). CH 11 übernimmt unter anderem den Fader von −5,00 auf +3,90 dB. | `sp2-mcp-cross` → `sp2-cross-fresh` |

Beide MCP-Dateien entsprechen bytegenau den Bibliotheksreferenzen `sp2-lib-break` und `sp2-lib-cross`. Der Editor lud beide mit Systemeinstellungen und speicherte separate Kopien. Beim Strukturvergleich jeder frischen Kopie mit ihrem MCP-Kandidaten unterscheiden sich ausschließlich Save-Metadaten und die Projektzeit bei Offset 263–265. Das schließt beide Current-Backups und die unbekannten Nutzdaten in den Testshows ein. Die bestehende Freigabe der Stereo-Bibliothek mit ihren oben beschriebenen Einschränkungen gilt auch im dedizierten MCP-Werkzeug.

`test_server.StdioTests.test_stereo_over_stdio` prüft die standardmäßige Vorschau, die Ergebnisgleichheit beim Anwenden, die Ablehnung eines belegten Kanals, Rollback, Speichern und Wiederöffnen. `test_stereo.StereoClientRoundtripTests` vergleicht die beiden frischen Editor-Dateien mit den MCP-Kandidaten.

### `EditFlag` und Szenenabruf reproduzieren

`p1-scene-stored` enthält die Anwenderszene **1.00 P1FLAG**. Beim Anlegen mit **Store** und abschließender Bestätigung zeigte der Editor einen belegten Slot (1/500). Die Datei `p1-scene-edited` enthält denselben fachlichen Stand und dient als weiterer Kontroll-Save. Aus `p1-scene-stored` erzeugt `edit_inputs` die Variante `s1-library-scene` mit CH 9 `SCN09` und CH 10 −5,00 dB. Nur die beiden Current-Backups ändern sich. Der Editor lädt diese Werte und speichert sie als `s1-editor-roundtrip`. Szene, Szenenliste und `EditFlag = 0` bleiben erhalten.

| Ausgangsdatei und Aktion | Ergebnis in beiden Backups |
| --- | --- |
| `s1-editor-roundtrip` laden, Szene 1.00 mit **Recall** abrufen und **Save As** als `p1-recall0`. | CH 9 wieder `ch 9`, CH 10 wieder −∞. `EditFlag` bleibt `0`. |
| Ab `p1-recall0` CH 5 am Editor auf OFF schalten und als `p1-flag1` speichern. | Nur `Fader.On` für CH 5 wechselt in beiden `Mixing`-Blöcken. `Setup/Scene[0]/Current[0].EditFlag` wechselt in beiden Setup-Backups auf `1` und bleibt beim Speichern gesetzt. |
| Szene 1.00 erneut abrufen und als `p1-recall1` speichern. | CH 5 wieder ON, `EditFlag` wieder `0`. Der komplette fachliche Dateibefund entspricht `p1-recall0`. |

`EditFlag = 0` belegt keine Gleichheit mit der gespeicherten Szene. Beide Abrufe stellten die gespeicherten Kanalwerte wieder her. Der Bibliotheks-Writer erhält das Flag bei `0` und `1`. Beide Abruf-Fixtures erhalten `Scn/UserA` und die Szenenliste bis auf Save-Metadaten. Gegenüber der nach **Store** gespeicherten Show ändern die Abrufe außerdem 138 Bytes je `Current/Scene`-Werteblock. Diese Bytes sind noch nicht vollständig fachlich zugeordnet. Recall Safe, Focus Recall, andere Szenen und Anwender-Presets bleiben offen. [Yamaha-Referenz zur Szenenliste und zum Abruf](https://manual.yamaha.com/pa/mixers/dm7/rm/en-US/8477436555.html)

**MCP-Datei im Editor.** `m1-mcp-batch` entstand über den registrierten MCP-Server (`open_show`, `preview_changes`, `apply_changes`, `save_show_as`) aus `01-base`: CH 1 Name `Kick`, Icon Kick, Grün, Fader −5,00 dB, CH 2 Name `Snare`, Pan −5, CH 3 ON aus, CH 4 OMNI 20. Offline gab es genau diese acht Unterschiede zur Basis. Der Editor zeigte alle Werte (Pan als L5) und speicherte als `m1-editor-roundtrip`. Alle Eingangswerte blieben gleich. Außer Save-Metadaten und Zeitstempel änderten sich 4 Bytes (0 → 3) in `ConsoleSetup` je Setup-Backup. Wahrscheinlich ist das der Auswahlzustand der Kanalbedienung (zuletzt war CH 4, Index 3, ausgewählt). Das ist nicht gezielt belegt. Es betrifft keinen Eingangswert.

**Patch-Sonden (M2–M5).** Die Bibliothek schrieb Output-Patches in `01-base` (`m2-patch-probe`), und der Editor zeigte sie im Patch-Bildschirm richtig an: OMNI OUT 1 `---`, OMNI OUT 2 `OMNI 5`, DANTE 1 `OMNI 9`, DANTE 2 `---`. `m3`/`m4` belegten die Quellfamilien (Tabelle in [FILE_FORMAT.md](FILE_FORMAT.md#patch-quellen)). `m5-editor-select` entstand, indem im Editor DANTE 10 auf „Direct Out 1“ gesetzt und gespeichert wurde. Gegenüber `m2` änderten sich nur Save-Metadaten, Zeitstempel, das EditFlag und genau die 3 Bytes dieses Ports. Die vier Bibliotheks-Patches blieben erhalten. Damit sind Omni- und Dante-Output-Patches (unpatched, OMNI-Quellen und die oben gelisteten Familien) als `confirmed` geführt. Alle anderen Bereiche der generischen Schicht bleiben `experimental`.

**Premium Rack (M6–M11).** `m6-rack` entstand im Editor (Max100 in a1 mit Eingang MT 1, Dual Phaser in a2). Beim Bestücken änderten sich nur der Block `PremiumRack2[rack]/PlugIn[slot]` (Modulname, `SlotSize`, `ItemNum`, `LibraryName`, 64 Standardparameter je Seite) und der Eingangs-Patch in `Mixing`. Folge-Slots großer Module bleiben leer, `SlotSize` entspricht den belegten Slot-Einheiten und dem DSP-Verbrauch, das Budget von 64 gilt für alle Racks zusammen (a–d, e/f ohne DSP). `m8-rack-1` und `m9-rack-2` enthalten alle 33 Premium-Module des Editors, daraus entstehen die Vorlagen in `dm_editor_mcp/rack_modules.json`. Die Bibliothek baute `m6` aus den Vorlagen bis auf Metadaten nach. `m10-rack-lib` (fünf Module in a–d mit Eingängen) lud der Editor korrekt, zeigte 22/64 DSP und alle Module und Eingänge. Der Roundtrip `m11-rack-roundtrip` änderte gegenüber `m10` nur den Projektzeitstempel. Damit gilt Premium Rack a–d als `confirmed`. Nicht geprüft: FX- und EQ-Rack, die Quellen „Insert CH/MX/MT/ST“ im Rack-Dialog (nur als Rohcode), e/f.

**FX-Rack (M12–M18).** Beim Bestücken ändert sich nur der Abschnitt `FX`: pro Slot `Bypass`, `MixBalance`, `PluginName`, `SlotSize`, `LibraryName`, `TempoAssign` und 64 Standardwerte der Parameterbank, dazu optional der Eingangs-Patch in `Mixing/EffectRack`. Stereo-Module (`SlotSize` 2) belegen zwei der 16 Slot-Einheiten, die Folge-Slots bleiben leer. Der Editor legt sie auf Paaren 1–2, 3–4, … an. `m12`, `m13`, `m14` und `m15` entstanden im Editor und liefern 41 Vorlagen (`dm_editor_mcp/fx_modules.json`). Die Bibliothek baute `m12` und `m15` aus den Vorlagen bis auf Metadaten nach. `m17-fx-lib` (elf Module mit Eingängen) lud der Editor korrekt, `m18-fx-roundtrip` änderte nur den Projektzeitstempel. Damit gilt das FX-Rack als `confirmed`. **Editor-Fehler:** Das Anlegen von *Ens. Detune* (reproduzierbar) und *Auto Synth* (beim ersten Versuch) bringt DM Editor 2.0.0 zum Absturz (`PerseusHost::createPluginByID`, `EXC_BAD_ACCESS`). Diese zwei Module fehlen im Katalog und werden als nicht verfügbar gemeldet.

**EQ-Rack (M19–M21).** Das EQ-Rack hat 32 Slots (`Mixing/GEQRack2`, je Seiten A und B), werksseitig alle 8BandPEQ. Der Editor kennt vier Typen: leer, 31BandGEQ, Flex15GEQ und 8BandPEQ. Der Typ steckt im ganzen 439-Byte-Block des Slots (`Type`, `SlotSize`, `ItemNum` und Werkswerte). Die Blöcke aus `m19-eq` (EQ 1 31BandGEQ, EQ 2 Flex15GEQ, EQ 3 leer, EQ 4 Standard) sind die Vorlagen in `dm_editor_mcp/eq_modules.json`. Die Bibliothek baute `m19` bis auf Metadaten nach. `m20-eq-lib` (EQ 5, 6, 7, 20, 32 mit Eingängen) zeigte der Editor korrekt, `m21-eq-roundtrip` änderte nur den Zeitstempel. Damit gilt das EQ-Rack als `confirmed`. Nicht geprüft: Bandwerte, HPF/LPF, Notch und Limit der EQ-Slots (über `apply_field_changes` erreichbar, `experimental`).

**EQ-Werte (M23–M25).** In `m23-eq-values` setzte ich im Editor an EQ 4A (8BandPEQ) Band 1 auf +6,0 dB, Q 7,0, 106 Hz, Band 2 auf −4,0 dB, HPF 100 Hz an, LPF 12,5 kHz an, Attenuator −3,0 dB und am 31BandGEQ (EQ 1) die Bänder 31,5 Hz auf −3,50 dB und 1 kHz auf +5,50 dB. Rohwerte: Gain 0,01 dB, Frequenz 0,1 Hz, Q 0,001, Attenuator wie Gain, GEQ-Band 0-basiert von 20 Hz bis 20 kHz in Terzschritten. Mit Extremwerten (`m24-eq-lib`) zeigt der Editor PEQ-Gain auf ±18 dB, Q auf 0,1–16,0, Frequenzen auf 20 Hz–20 kHz und GEQ-Gain auf ±15 dB begrenzt an. `m25-eq-roundtrip` behielt alle Rohwerte, auch außerhalb der Grenzen, und änderte nur ein GEQ-Band von −20 dB auf −15 dB. Deshalb begrenzen die Tools (`apply_eq_settings`) selbst auf die beobachteten Bereiche. Alle Werte im zulässigen Bereich blieben im Roundtrip unverändert. Die typisierten Einstellungen reproduzieren `m23` aus `m19` bis auf Metadaten. Nicht geprüft: Slope-Auswahl für HPF/LPF (nur −12 dB/Okt gesehen, bleibt unverändert), Shelving-Q-Bereich, Attenuator unterhalb −15 dB, Flex15GEQ und die Notch-Filter.

**Dante (M26–M28).** `m26-dante` entstand im Editor (Dante Patch by Dante Controller, 32 Bit, Latenz 2,0 ms, Preferred Leader aus, Rio1608-D3 als Y003 auf Slot 4). Es änderten sich nur `Setup/DanteNetwork[0]` (`PatchFromThisConsole` 1 → 0, `Config.BitDepth` 24 → 32, `ReceiveLatency` 100 → 200 in 0,01 ms, `PreferredMaster` 1 → 0) und sechs Felder von `Setup/DanteRemoteControl/IOUnit[3]` (`DeviceMount`, `ModelName`, `DeviceLabel`, `InPortNum`, `OutPortNum`, `MeterType`). `m27-dante` enthält 23 gemountete Geräte in den 24 Slots (Katalog `dm_editor_mcp/dante_devices.json`). Dateiperspektive: `InPortNum` ist die im Editor als OUT angezeigte Zahl, `OutPortNum` die als IN angezeigte. QL1 und QL5 haben zusätzlich einen Port-Offset (16 und 32). Unit-IDs sind hexadezimal. Der Editor verweigerte bei QL1 eine doppelte ID, bei anderen Modellen akzeptierte er Duplikate. Die Tools verlangen eindeutige IDs. Der Editor fragt bei jeder Setup-Änderung nach („wirkt auf das gesamte Dante-Netzwerk“), im Offline-Projekt betrifft das nur die Datei. „Sync to External“ lässt sich bei der gewählten Wordclock-Quelle nicht einschalten und fehlt deshalb in den Tools. In `m28-ha` setzte ich im Remote-Fenster von Y001 (Rio3224-D3) Eingang 1 auf +4 dB mit +48V und Eingang 2 auf den Anschlag +66 dB mit HPF. Rohwerte: Gain 0,01 dB (+4 dB = 400, +66 dB = 6600, Werksstand −600), +48V und HPF sind Schalter. Die Bibliothek reproduziert `m26`, die Felder von `m27` und `m28` bis auf Metadaten. Damit gelten Setup, Mount-Felder und Remote-Gain/48V/HPF-Schalter als `confirmed`. Nicht geprüft: Gain-Bereiche anderer Geräte, HPF-Frequenz, Compensation, Ausgangsport-Gain/Delay/Phase der Geräte, Wireless-Mics, Secondary Port und Control-ID, Geräte anderer Hersteller.

### Stand der Abnahme

| Gruppe | Bestätigt | Experimentell | Unbekannt oder ohne eigene Testreihe |
| --- | --- | --- | --- |
| P1 Kanalverwaltung | Im Current lesen und schreiben: Name (1–8 ASCII-Zeichen), Farbe (zehn Farben und OFF), Icon (57 Werte einschließlich Blank), Fader (0,01 dB oder −∞), ON, Mono-Pan L10 bis R10 und Input-Patch zwischen OMNI und Dante auf aktiver Bank A. Stereo-Paarung lesen und im geprüften Bereich mit Python bearbeiten. | EQ-Rundung bei Make Pair für zwei Werte unterhalb der Editor-Schrittweite beobachtet. | Größere Pan-Werte, weitere Input-Patch-Quellen (außer OMNI und Dante) und Bank B schreiben. Stereo-Varianten außerhalb der dokumentierten Schreibfreigabe. |
| P2 Routing | OMNI-/Dante-Output-Patches im dokumentierten Umfang. | Weitere Output-Zielfelder mit schemagetriebenem Zugriff. DCA-Zuweisung und Mix-/Matrix-Labels aus Referenzreader. | Mix-/Matrix-Konfiguration, Mute-Gruppen, Mix-Sends samt Pre/Post und Stereo-Bus-Zuweisungen. |
| P3 Signalbearbeitung | Rack-EQ und Remote-HA in den dokumentierten Grenzen. | Kanal-HPF aus Referenzreader. | Schreibverhalten von Kanal-HPF/LPF, Kanal-EQ, Gate, Kompressor, Delay, Digital Gain und Polarität. |
| P4 Effekte und Bedienung | Die dokumentierten Rack-Reihen und der Szenen-Roundtrip mit Recall. | Insert-Quellencodes. | Insert-Patching am Kanal, Custom Fader Banks, User Defined Keys, allgemeine Szenenverwaltung, Recall Safe, Focus Recall und Anwender-Presets. |

Die P1-Reihe prüft repräsentative Faderwerte (−∞, +3,90 dB, −5,00 dB) und OMNI-Ports (13 und 20) im Editor. Die Bibliothek begrenzt Fader auf −138,00 bis +10,00 dB plus −∞ und OMNI-Patch auf Port 1–32. Die Grenzwerte werden in Python geprüft. Der Editor-Test umfasst jeweils eine DM7 mit 120 Inputs und der Bus-Konfiguration der Basisdatei.

Der bestehende lokale MCP-Prototyp ist für die bestätigten Schreibbereiche auf Testshows erprobt. Das generische `apply_field_changes` erreicht weitere Schemafelder mit experimentellem Status. Die bisherigen Ergebnisse gelten für die getestete DM7-Konfiguration. Andere Bus-Konfigurationen, DM7 Compact, `.dm7f`, abweichende Versionen und Hardware sind offen.

## Erste Reihe im DM Editor 2.0.0

Im Projektordner einen lokalen Ordner `fixtures/local` verwenden. Der Editor soll die Dateiendung selbst setzen. Die folgenden Namen sind die Namen **ohne** Endung. Die Reihe in einer eigens gestarteten Testsession bei getrenntem Mischpult anlegen. Falls noch eine Produktionsshow geöffnet ist, die bisherige Arbeit zuerst regulär sichern oder den Test auf später verschieben. Im laufenden Produktivprojekt nichts initialisieren.

1. DM Editor neu starten. Beim Start `DM7` wählen, `Start` klicken und im Offline-Modus bleiben. Für diese Reihe ausschließlich frischen Testzustand verwenden. Falls beim Start ein vorhandenes Projekt erscheint, nur in einer bereits entbehrlichen Testsession `File → Initialize Memory → All Memory` nutzen. Diese Funktion setzt Szenen, Presets, Mixing und Setup zurück. [Yamaha-Referenzhandbuch, File Menu und Start](https://data.yamaha.com/download/files/2221460#page=422)
2. `File → Save As` als `01-base` speichern. Diese Datei ist die unveränderte Referenz. Sie wird bei der Analyse nur gelesen.
3. `File → Load` und `01-base` öffnen. Ohne weitere Einstellungen als `02-resave` speichern. Dann denselben Schritt von `01-base` zu `03-resave` wiederholen. Jede Kontrolle startet von der Basisdatei.
4. Vom Zustand des zuletzt unverändert geladenen `01-base` ausgehen. Unter `File → Channel List` für Input `CH 1` nur den Namen auf `MCPCH01` setzen und die Eingabe übernehmen. Als `04-name-ch01` speichern. Keine Szene speichern oder abrufen.
5. Über die Bibliothek aus `01-base` eine neue Kopie `05-library-rename` mit dem Namen `MCPCH01` auf Input CH 1 erzeugen.
6. Im Editor zuerst `01-base`, dann `05-library-rename` jeweils mit `Load with System Setting` laden. CH 1 und CH 2 in der Kanalliste prüfen und die geladene Bibliotheksdatei mit `Save As` als `06-editor-roundtrip` speichern.
7. Für eine separate DM7-Compact-Abnahme diese Reihe nach entsprechender Modellwahl mit dem Dateipräfix `compact-` anlegen.

DM Editor benennt den Schalter für die Online-Verbindung auf dem Utility-Bildschirm. Die Testdateien entstehen durch normales Offline-Laden und Speichern, ohne Synchronisation. [Yamaha-Referenzhandbuch, Offline-Bearbeitung](https://data.yamaha.com/download/files/2221460#page=429)

## Erweiterte Reihe nach erster Auswertung

Für jede Variante die Basis neu laden. Einen einzigen Wert ändern, dann `Save As` ausführen und Modell, Editorversion, Feld und angezeigten Ausgangs- und Zielwert protokollieren. Ein Vorgang mit Nebenwirkungen durch den Editor gilt als **eine Bedienhandlung**. Alle daraus entstehenden Feldänderungen müssen im strukturellen Diff sichtbar werden. Wenn der Ausgangswert bereits dem vorgeschlagenen Ziel entspricht, einen anderen gültigen Einzelwert wählen und dokumentieren.

| Dateistamm | Änderung |
| --- | --- |
| `05-color-ch01` | CH 1 Farbe auf Grün |
| `06-icon-ch01` | CH 1 Icon auf das Mikrofon-Symbol |
| `07-fader-ch01` | CH 1 Fader auf `-10.0 dB` |
| `08-on-ch01` | CH 1 ON einmal umschalten |
| `09-pan-ch01` | CH 1 Panorama um 20 Einheiten nach links |
| `10-input-patch-ch01` | CH 1 auf einen vom Basiswert abweichenden lokalen Eingang, z. B. OMNI IN 2 |
| `11-output-patch` | Genau einen OMNI OUT von der Basisquelle auf MIX 1 ändern, z. B. OMNI OUT 2 |
| `12-dca-ch01` | CH 1 einmal DCA 1 zuweisen, bei bestehender Zuordnung nur diese entfernen |
| `13-mix-send-ch01` | CH 1 → MIX 1 Send-Pegel auf `-12.0 dB`, ON-Zustand unverändert |
| `14-eq-freq-ch01` | CH 1 PEQ-Band 2 Frequenz auf `1.25 kHz`, vorhandenen EQ-Status behalten |
| `15-eq-gain-ch01` | CH 1 PEQ-Band 2 Gain auf `+3.0 dB`, vorhandenen EQ-Status behalten |
| `16-comp-threshold-ch01` | CH 1 Kompressorschwelle auf `-20 dB`, vorhandenen Dynamikstatus behalten |
| `17-insert-patch-ch01` | CH 1 Insert 1 Out auf einen freien Patchpunkt, sofern der Editor ihn einzeln setzen lässt |
| `18-rack` | Genau einen leeren Rack-Slot mit einem verfügbaren Modul bestücken, ohne zusätzlichen Kanal-Patch |

Falls das Basisprojekt keinen Kompressor oder keinen passenden Rack-/Insert-Zielpunkt anbietet, einmal eine separate **Teilbasis** mit der nötigen Ausgangskonfiguration anlegen. Varianten davon jeweils erst nach erneutem Laden dieser Teilbasis erzeugen. So bleibt der eigentliche Parametervergleich isoliert.

## Kriterien für lokales Lesen und Schreiben

- Ein Reader meldet Header, bestätigtes Untermodell und mindestens die Kanalnamen von CH 1 und CH 2 erwartungsgemäß für Basis, Kontrollen und Variante. Unbekannte Versionen oder Strukturen ergeben eine klare Meldung.
- Die Kontroll-Saves zeigen Unterschiede allein durch den Editor-Speichervorgang. Vergleiche auf Header-, Record- und entpackter Payload-Ebene. SHA-256 sichert die getesteten Eingaben, ersetzt aber keinen semantischen Vergleich.
- Ein Writer besteht zuerst einen No-op-Bytevergleich und danach einen Rename auf einer neuen Kopie. Originalhash, unbekannte Records, Szenen und Libraries bleiben erhalten. Unterschiede in den betroffenen Current-Einträgen werden einzeln erklärt.
- Die Kopie muss im passenden DM Editor geöffnet werden. Kanalname und Kontrollwerte werden sichtbar abgeglichen. Der Editor speichert eine weitere Kopie, die erneut semantisch verglichen wird. Ein erfolgreiches Öffnen allein reicht für die Abnahme nicht aus.
- Für jede Kombination aus Modell, Datei- und Editorversion den Status einzeln ausweisen. Reale Pulte sind von der Entwicklung und den Tests ausgeschlossen.

## Szenen speichern und abrufen am 24. Dezember 2026

DM7, DMXF V2.00, DM Editor 2.0.0, offline. Tools `get_scenes` und `recall_scene`, Modul `dm_editor_mcp/scenes.py`, Test `tests/test_scenes.py`.

- **`m67-scn-store`** (Editor, aus `01-base`): Szene 1.00 `SOUNDCHK` (Kommentar `base state`) im Grundzustand gespeichert, danach CH 1 EQ-Band 1 auf +3,0 dB und als 2.00 `SHOW` (`ch1 eq +3`) gespeichert. Jede Szene ist ein neuer Eintrag `Scn/UserA/<UUID>.dm7s` mit SceneInfo und Kopien von Mixing, Processing, FX und PremiumRack. Diese Kopien sind bytegleich mit Current zum Speicherzeitpunkt. Außerdem ändern sich `SceneList` (82 Bytes), `Setup/Scene/Bank[0]/Last.SceneNumber` und `ConsoleSetup/Scene/Bank[0].SelectedScene` (je `2.00`) und die SceneInfo in Current (150 Bytes, danach mit `SOUNDCHK` belegt; Store von 2.00 änderte sie nicht). Der Zeitstempel der Szene ist in UTC gespeichert, der Editor zeigt Ortszeit.
- **`m68-scn-recall`** (Editor): 1.00 abgerufen. Current übernimmt die Szenen-Payloads, `Last` und `SelectedScene` werden `1.00`, `EditFlag` bleibt 0. `p1-recall0` belegt zusätzlich, dass Recall die SceneInfo der Szene nach Current kopiert.
- **Bibliothek:** `scenes.recall` aus `m67` bzw. `p1-scene-stored` entspricht `m68` bzw. `p1-recall0` bis auf den Projekt-Zeitstempel. **`m69-scn-lib`** (Bibliothek: 2.00 aus `m68` abgerufen) zeigte im Editor 2.00 `SHOW` ohne Änderungsmarke und CH 1 Band 1 +3,0 dB. Der Roundtrip **`m70-scn-rt`** ändert nur den Projekt-Zeitstempel.

Grenzen: nur Bank A; Fade und Bank B sind offen. Focus und Recall Safe folgen seit dem 26. Dezember den [eigenen Editor-Belegen](#abruf-mit-focus-und-recall-safe-26-dezember-2026).

### Store in der Bibliothek (`store_scene`, 25. Dezember 2026)

Status `confirmed` (Editor-Roundtrip `m71` → `m72`, siehe unten). Vergleich mit den früheren Editor-Dateien:

- **Nachbau von `m67`:** `scenes.store` aus `01-base` (1.00, dann der Mixing-Stand von `m67`, dann 2.00) ergibt denselben Inhalt und dieselbe Reihenfolge der Einträge wie `m67-scn-store`. Ausgenommen sind die 16 Byte Speicher-ID je Container, die zufälligen Dateinamen der Szenen und der Projekt-Eintrag mit dem Speicherzeitpunkt. Ein Recall von 1.00 darauf entspricht `m68-scn-recall`.
- **DCA-Angaben in der SceneInfo:** Store kopiert Name, Farbe, Icon und Mitglieder der DCAs aus Mixing in die SceneInfo. Eine Editor-Szene mit benannten und belegten DCAs (`editor-work-20261224`) lässt sich so bytegleich nachbauen. Belegt sind dort Mitglieder aus CH 1–32. CH 33, CH 120, MX48, MT12 und ST B zeigte der Editor beim Laden von `m71` im DCA-Fenster korrekt.
- **SceneInfo in Current:** Beim zweiten Store enthielt Current in `m67` die SceneInfo der zuvor gewählten Szene, beim ersten Store (`p1-scene-stored`) blieb sie leer. Die Bibliothek bildet genau das nach. Die Regel ist aus diesen Dateien abgeleitet.

Der Test ist `SceneStoreTests` in `tests/test_scenes.py`, der Ablauf über den MCP-Transport steht in `tests/test_server.py`.

Grenzen: nur neue Szenen in Bank A, ganze Nummern hinter der letzten vorhandenen, Titel 1–16 und Kommentar 0–32 ASCII-Zeichen (dort schneidet der Editor die Eingabe ab). Weicht die SceneInfo in Current bei Focus, Fade oder anderen Feldern vom Werksstand ab, lehnt `store_scene` ab. Überschreiben, Löschen und Schutz sind seit dem 26. Dezember [eigene Tools](#szenen-ändern-löschen-und-schützen-26-dezember-2026), Bank B ist offen. Nummern und Focus/Fade sind seit dem 27. Dezember [erweitert](#duplizieren-nummer-fade-time-und-store-nach-abruf-27-dezember-2026).

**Editor-Abnahme** am 25. Dezember 2026, per Computer Use im DM Editor 2.0.0 (offline). `m71-scn-lib` (Bibliothek: DCA 1 „Drums“ mit CH 1, 33, 120, MX48, MT12, ST B; Szene 1.00 `SOUNDCHK`; CH 1 „Kick“, Fader −5 dB; Szene 2.00 `SHOW`) wurde mit System-Einstellungen geladen:

- Die Szenenliste zeigte 1.00 und 2.00 mit Titel, Kommentar und Zeitstempel.
- Recall 1.00 zeigte CH 1 als `ch 1` mit −∞, Recall 2.00 als `Kick` mit −5,00 dB. Die DCA-Zuordnung stimmte.
- Im Editor wurde 3.00 mit überlangem Titel und Kommentar gespeichert. Der Editor behielt 16 bzw. 32 Zeichen.
- **`m72-scn-rt`** (Save As): `compare_shows` gegen `m71` zeigt keine Änderung in Mixing. Die Szenen 1.00 und 2.00 sind bis auf die Speicher-ID unverändert. `store_scene` auf demselben Stand mit denselben Texten und Zeitstempel ergibt inhaltlich `m72`, ausgenommen Dateinamen, Reihenfolge der Szenen-Einträge, ConsoleSetup (Bildschirmauswahl), Projekt-Eintrag und Speicher-IDs.

### Szenen ändern, löschen und schützen (26. Dezember 2026)

DM7, DMXF V2.00, DM Editor 2.0.0, offline, Bedienung per Computer Use. Tools `update_scene`, `rename_scene`, `delete_scene`, `protect_scene`. Alle Referenzen stammen aus einer Editor-Sitzung ab `m72-scn-rt`:

| Datei | Bedienung im Editor |
|---|---|
| `m191-scn-update` | DCA 1 aus, dann Update der aktuellen Szene 3.00 |
| `m192-scn-rename` | 2.00: Titel `KONZERT`, Kommentar `set two` |
| `m193-scn-protect` | 2.00 geschützt |
| `m194-scn-delete` | 3.00 geschützt und wieder freigegeben, dann 1.00 gelöscht |
| `m195-scn-delete-current` | die aktuelle Szene 3.00 gelöscht |
| `m196-scn-unprotect` | Schutz von 2.00 aufgehoben |
| `m197-scn-delete-all` | die letzte Szene 2.00 gelöscht |
| `m199-scn-protect-current` | ab `m194`: neue Szene 4.00 gespeichert, dann geschützt |
| `m200-scn-rename-current` | Schutz aufgehoben, 4.00 in `ZUGABE` umbenannt |

Befunde:

- **Update** gibt es im Editor nur für die zuletzt abgerufene oder gespeicherte Szene. Sie bekommt einen neuen Eintrag mit neuem Dateinamen und Zeitstempel, Titel und Kommentar bleiben. Current erhält wie beim Store die SceneInfo der bisher aktuellen Szene. `update_scene` erlaubt jede vorhandene Szene; der Aufbau entspricht einem Update dieser Szene mit dem jetzigen Stand.
- **Titel, Kommentar, Schutz** ändern nur die SceneInfo der Szene, bei der aktuellen Szene zusätzlich die SceneInfo in Current. Der Zeitstempel bleibt.
- **Delete** entfernt den Eintrag und leert seinen Listenplatz, ohne nachzurücken. `Last` behält die Nummer. Ein späterer Store schließt die Lücke.
- **Schutz:** Der Editor sperrt Update und Delete und meldet beim Titel `SCENE #2.00 is Read Only!`.

`SceneChangeTests` baut diese Dateien aus der Vorgängerdatei nach. Alle Einträge stimmen überein, ausgenommen Speicher-IDs, zufällige Szenen-Dateinamen, Reihenfolge der Szenen-Einträge und Projekt-Zeitstempel.

**Editor-Abnahme:** `m201-scn-edit-lib` (MCP-Server über stdio ab `m72`: CH 1 in `Gitarre` umbenannt, 1.00 überschrieben, 2.00 in `FINALE`/`encore` umbenannt und geschützt, 3.00 gelöscht, 4.00 gespeichert und gelöscht, 5.00 gespeichert) zeigte nach „Load with System Setting“ die Szenen 1.00, 2.00 (mit Schloss) und 5.00. Recall 1.00 zeigte CH 1 als `Gitarre` mit −5,00 dB. **`m202-scn-edit-rt`** (File > Save): Szenenliste und Szeneneinträge sind unverändert, der Rest entspricht `recall_scene` 1.00 auf `m201` bis auf Projekt-Zeitstempel, Bildschirmauswahl und Reihenfolge.

Grenzen: nur Bank A. Szenennummern ändern, Duplicate, Undo, Bank B, Focus, Fade und Recall Safe sind offen.

## Dante-Input-Patch am 25. Dezember 2026

DM7, DMXF V2.00, DM Editor 2.0.0, offline, Bedienung per Computer Use. `apply_changes` mit `input_patch`, Test `DantePatchFixtureTests` in `tests/test_input_edits.py`. Im Werksstand (`01-base`) liegen CH 33–120 bereits auf DANTE 1–88.

- **`m73-dante-patch`** (Editor, aus `01-base`): CH 1 OMNI 1 → DANTE 100, CH 77 DANTE 45 → OMNI 4, CH 120 DANTE 88 → DANTE 144, je auf Input A mit „HA Info: Take from Port“. In Mixing ändern sich nur die drei `InPatch/Bank[0]/Source`-Codes. Außerdem setzt der Editor das Szenen-EditFlag und merkt sich die Patch-Ansicht (`ConsoleSetup/GUI/Patch.GridView`).
- **Bibliothek:** dieselben drei Änderungen ergeben in Mixing denselben Inhalt wie `m73`.
- **`m74-dante-lib`** (MCP-Server über stdio: Vorschau, anwenden, Rollback, `save_show_as`, neu öffnen): zusätzlich CH 2 → DANTE 49 und CH 3 → DANTE 97. Der ungültige Eintrag DANTE 145 verwarf den ganzen Batch. Der Editor zeigte nach „Load with System Setting“ DANTE100, DANTE49, DANTE97, OMNI 4 (CH 77) und DANTE144.
- **`m75-dante-rt`** (Save As): alle 120 Input-Patches und Mixing unverändert.

Grenzen: nur Input A (Bank A), nur OMNI und Dante als alte und neue Quelle. Das Patchen unbelegter Eingänge, andere Quellen, Bank B und die Option „Take from Channel“ sind offen. `edit_stereo_pair` verlangt weiterhin OMNI-Quellen.

## Polarität, Digital Gain und Kanal-Delay am 25. Dezember 2026

DM7, DMXF V2.00, DM Editor 2.0.0, offline, Bedienung per Computer Use. `get_channel_input` / `apply_channel_input`, Tests in `tests/test_channel_input.py`.

- **`m76-chproc-base`** (Bibliothek): `01-base` mit Stereo-Paar CH 9/10.
- **`m77-chproc-ref`** (Editor): CH 1 Φ, D.Gain +24,0, Delay On 1000,0 ms; CH 2 D.Gain −96,0, Delay 136,67 ms (aus); CH 3 D.Gain −5,2; CH 9 Φ, D.Gain 5,2, Delay On 73,33 ms. CH 10 übernahm Gain und Delay (Gang), nicht die Polarität. Rohwerte: `Input/Phase` 0/1, `Input/Gain` in 0,01 dB, `Delay/On` 0/1, `Delay/Time` in µs. Die Bibliothek erzeugt aus `m76` denselben Current-Mixing-Inhalt.
- **`m78-chproc-lib`** (MCP-Server über stdio: Vorschau, anwenden, Rollback, erneut anwenden, ungültiger Batch, `save_show_as`, neu öffnen): CH 4 Φ, −12,3 dB, 12,34 ms; CH 5 +0,1 dB, 0,01 ms; CH 9/10 −3,0 dB, 5,00 ms, Φ nur CH 10; CH 120 −96,0 dB, 1000,0 ms. Der Editor zeigte nach „Load with System Setting“ genau diese Werte.
- **`m79-chproc-rt`** (Kopie von `m78`, im Editor geladen und mit File → Save gespeichert): Mixing unverändert.

Grenzen: Delay Point und Delay-Scale folgten am 27. Dezember (nächster Abschnitt). Hält ein Stereo-Paar unterschiedliche Werte unter Gang, bildet die Bibliothek den Versatz des Editors nicht nach, sondern verlangt beide Kanäle. Das Ausschalten von Φ und Delay ist nicht im Editor gegengeprüft.

## Premium-Rack-Parameter am 25. Dezember 2026

DM7, DMXF V2.00, DM Editor 2.0.0, offline, Bedienung per Computer Use. `list_rack_parameters` / `get_rack_parameters` / `apply_rack_parameters`, Tabellen in `dm_editor_mcp/rack_params.py`, Tests in `tests/test_rack_params.py`. Pro Modul und Seite liegen 64 ganze Zahlen in `PremiumRack2[rack]/PlugIn[slot]/LR[seite]/Parameter[i]/Value`.

- **Ablesen (`m81-prm-probe`, `m83-prm-probe2`, `m86-prm-buss`).** Die Bibliothek schrieb verschiedene Rohwerte in viele Modulinstanzen, die Anzeigen wurden im Editor abgelesen. So sind Index, Skala und Stützpunkte je Regler belegt.
- **Grenzen (`m82-probe-saved`, gespeicherte Kopie von `m81`).** Regler im Editor auf Anschlag gedreht und gespeichert: Opt-2A 0–476 / 0–200 / 0–401, U76 Input 0–560, Output 0–400, Attack und Release 0–250, Portico5045 Threshold −420…−120 und Depth 0–200, DynamicEQ4 Q 0–74. Jenseits dieser Grenzen zeigt der Editor unsinnige Werte, er begrenzt nicht zuverlässig.
- **BussComp369.** Die Schwellen sind die Drehknöpfe in dBm (Compressor −20…+15, Limiter +4…+15). Die Fußzeile des Editors zeigt dBFS = Knopf − 20 − Input Adjust. Das Stereo-Bedienfeld hat zusätzlich `link` und ein Meter mit drei Stellungen, das Dual-Bedienfeld nicht.
- **Abnahme (`m84`→`m85`, `m87`→`m88`).** Die Bibliothek schrieb Einstellungen, der Editor zeigte sie richtig an und speicherte sie. Gegenüber der Bibliotheksdatei änderte sich nur der Projektzeitstempel.

Grenzen: Die übrigen 28 Premium-Module sind nicht typisiert. Nichtlineare Regler (Opt-2A, U76 unterhalb −35 dB Input bzw. −13 dB Output, Attack/Release) nehmen nur beobachtete Anzeigewerte oder `{"raw": n}`. Frequenzen rundet der Editor auf Vorzugswerte (bis 0,6 % Abweichung). DynamicEQ4 CUE setzt der Editor beim Öffnen zurück und wird nicht angeboten. Plugin-Key-In-Quelle und Bypass sind offen.

## Premium-Rack-Parameter, zweite Etappe (25. Dezember 2026)

Comp276, Comp276S, EQ-1A, Equalizer601, Portico5033 und Portico5043. DM7, DMXF V2.00, DM Editor 2.0.0, offline, Bedienung per Computer Use.

- **Ablesen (`m110-prm2-look`, `m111-prm2-probe`, `m113-prm2-tables`).** Werksstand und gezielt verschiedene Rohwerte, Anzeigen im Editor abgelesen.
- **Grenzen (`m112-prm2-limits`, mit File → Save gespeicherte Kopie von `m111`).** Regler auf Anschlag gedreht. Comp276 0–200 (Ratio 0–4); EQ-1A Regler 0–1000; Equalizer601 Frequenz 0–124, Q 0–60, Gain −180–180; Portico5033 Gain ±120, Frequenzen 0–160/144/140/152/160, Q 0–137; Portico5043 Threshold −500–0, Attack 20–75, Release 0–55, Ratio 0–102, Gain −60–200.
- **Formeln.** Comp276 Input/Output: 60·log10(Roh/200) dB (Rohwert 0 = −180). Release: 10,887 + Roh²/75 ms. Attack: 0,022 + 50,378·(Roh/200)^2,5 ms (höchstens 0,002 ms Abweichung). Equalizer601: Q = 0,5·2^(Roh/12), Frequenz = R40-Vorzugszahlen von 16 Hz bis 20 kHz. Portico5033: Frequenz und Q in 1/160-Dekaden, der Editor rundet (beobachtet bis 1,5 % Abweichung), deshalb als `approximate` gemeldet.
- **Abnahme (`m114-prm2-lib` → `m115-prm2-rt`).** Die Bibliothek schrieb Einstellungen in Dual- und Stereo-Module, der Editor zeigte sie und speicherte. Gegenüber der Bibliotheksdatei änderten sich nur Speichermetadaten und Projektzeitstempel.

Grenzen: Portico5043 Release und Ratio nehmen nur beobachtete Werte oder `{"raw": n}`. Equalizer601 FLAT (Taste) wird nicht angeboten. Werte außerhalb des Bereichs setzt der Editor beim Laden teils auf Werksstand zurück. DaNSe ist noch nicht typisiert.

## Custom Fader Banks am 25. Dezember 2026

DM7, DMXF V2.00, DM Editor 2.0.0, offline, Bedienung per Computer Use (Setup → User Setup → Custom Fader). `get_custom_fader_banks` / `apply_custom_fader_banks`, Tests in `tests/test_custom_faders.py`.

- **`m89-cfb-probe`** (Editor, aus dem geladenen `m87`, Save As): Bay L, L1, Reihe A: DCA 1, CH 13, MX 4, MT 12, ST A L, MX 18, ST A R, ST B L, DCA 24; Reihe B: MON A. Bay C, C1, Reihe B: CUE A. Daraus stammen die Codes (Art im oberen Byte, Index im nächsten) und die Zuordnung Bay C = `Course[0]`, Bay L = `Course[1]`.
- **`m90-cfb-lib`** (Bibliothek, aus `01-base`): alle Kanalarten einschließlich CH 120, MX 48, ST B R, MON B, CUE B, dazu Banknamen in Bay L und Bay C (L1, C1, C4).
- **`m91-cfb-rt`** (Kopie von `m90`, im Editor geladen und mit File → Save gespeichert): Der Editor zeigte L1 A/B, C1 A und C4 E mit genau diesen Belegungen. Beim Vergleich mit `m90` änderten sich nur die Speichermetadaten und vier Bytes in `ProjectInfo`. Banknamen zeigt der Editor mit höchstens 8 Zeichen an, die Bibliothek begrenzt deshalb darauf.

Grenzen: L2/L3 und C2/C3 wurden nicht einzeln angesehen (gleiche Struktur). Selected CH, Send Main, Surround Monitor und Immersive sind ohne Code. Main A–D und der Plus-One-Fader werden nur gelesen. DM7 Control (E/F) ist nicht abgedeckt.

## Nachhängende `.old`-Sicherung (25. Dezember 2026)

Beim Speichern von `m77` lag `CurrentBackupFile.bup.old` eine Delay-Änderung hinter Current. Schreibfunktionen lehnten dann genau dieses Feld ab. Jetzt entscheidet Current über Ausgangswert und Bedingungen, beide Sicherungen erhalten den neuen Wert. Getestet in `tests/test_lagging_backup.py` mit künstlich zurückgesetzter `.old` aus `01-base`, ohne neuen Editor-Roundtrip.

## User Defined Keys am 25. Dezember 2026

DM7, DMXF V2.00, DM Editor 2.0.0, offline, Bedienung per Computer Use (Setup → User Setup → User Defined Keys). `get_user_defined_keys` / `list_user_defined_key_functions` / `apply_user_defined_keys`, Tests in `tests/test_user_keys.py`.

- **Ablage:** Sektion `ConsoleSetup`, `UserDefined`. Target Surface (Bänke A–D, 6 Tasten) = `Bank`, Utility Screen (Bänke 1–4, 12 Tasten) = `GUIBank`. Eine Taste speichert die Funktion als Text in `Setting`, dazu vier Beschriftungszeilen zu je 10 Zeichen und eine Farbe.
- **`m92-udk-start`** (Save As aus `m91`, dann im Editor belegt und mit File → Save gespeichert; im Test als `m92-udk-editor` abgelegt): Surface Bank D Tasten 1–6 mit Tap Tempo 2, Talkback ON Latch, Ch ON CH 3, Sends on Fader MX 3 With CUE Bay L, CUE Clear CUE A und Scene Inc Recall. Der Text in der Datei weicht vom Editor ab: „Bay L“ steht als `BAY B`.
- **`m93-udk-lib`** (Bibliothek, aus `m92`): Surface Bank C und D, Utility Screen Bank 4, darunter eigene Beschriftung und Farbe und ein geleerter Key.
- **`m94-udk-rt`** (`m93` mit „Load with System Setting“ geladen, File → Save, kopiert): Der Editor zeigte Surface C und D sowie Utility Screen 4 mit genau diesen Funktionen und Farben. Beim Vergleich mit `m93` änderten sich nur Speichermetadaten und ein Byte in `Project`.

Grenzen: Die Beschriftungszeilen zeigt der Editor offline nicht an (Edit Label ausgegraut); belegt ist nur, dass er sie unverändert behält. Schreibbar sind nur die Funktionen aus `user_keys.json` und aus der geöffneten Show. Glass-Keys (`GlassKeyBank`) haben keine Editor-Seite und werden nur gelesen. Knöpfe, Encoder und DM7 Control sind nicht abgedeckt.

## FX-Parameter am 25. Dezember 2026

DM7, DMXF V2.00, DM Editor 2.0.0, offline, Bedienung per Computer Use. `list_fx_parameters` / `get_fx_parameters` / `apply_fx_parameters`, Tabellen in `dm_editor_mcp/fx_params.py`, Tests in `tests/test_fx_params.py`. Ein FX-Modul speichert 64 ganze Zahlen in `FX[slot]/Param/Bank/Value[i]`.

- **Belegung (`m95-fx-probe`).** Die Bibliothek schrieb Standard- und Testwerte in zehn Instanzen, die Anzeigen wurden im Editor abgelesen.
- **Grenzen (`m96-fx-limits`).** Regler in `m95` auf Anschlag gedreht und gespeichert. Reverb: Zeit 0–69, Room Size 0–4, Plate Type 0–2, Predelay 0–127, High Damp 10–60, High Ratio 1–10, Low Ratio 1–24, HPF 0–104, LPF 16–117, Mix 0–100. Delay: Zeit bis 27000 (Mono) bzw. 13500 (Stereo) in 0,1 ms, FB −99–99, Tempo 25–300.
- **Stützpunkte (`m97-fx-tables`).** Hallzeit: 0,3–5,0 s in 0,1er, bis 10 s in 0,5er, bis 20 s in 1er Schritten, dann 25 und 30 s. Predelay linear von 0,1 bis 200 ms. Filter: Vorzugszahlen R40 ab 20 Hz. High Damp: zwei R40-Schritte je Rohwert, unter Rohwert 34 zeigt der Regler 1,00 kHz (die Encoderleiste darunter zeigt den rechnerischen Wert). Notenwerte 0–13: Zeit statt Note, 1/32T, 1/16T, 1/16, 1/8T, 1/16D, 1/8, 1/4T, 1/8D, 1/4, 1/4D, 1/2, 1/2D, 1/1.
- **Roundtrip (`m98-fxp-lib` → `m99-fxp-rt`).** Sechs Module mit typisierten Werten von der Bibliothek geschrieben. Der Editor zeigte alle Werte wie gesetzt. `compare_shows` meldet nur Speicher-Metadaten und Projektzeitstempel. Room Size und Plate Type gingen danach am Regler bis 0 (nicht gespeichert).

Grenzen: Die übrigen 34 FX-Module sind nicht typisiert. Delayzeit unten: 0,1 ms angezeigt (Rohwert 1), Rohwert 0 wird nicht angeboten. Notenwerte über 1/1 wurden nicht beobachtet. TempoAssign (Kopplung an Tap Tempo) und Bypass sind offen.

## FX-Parameter, erste Etappe: Reverbs (26. Dezember 2026)

Rev. R3 Hall/Plate/Room, Rev. N2 Hall/Room/Stage, Early Ref., Gate Reverb, Reverse Gate und Space Simulator. DM7, DMXF V2.00, DM Editor 2.0.0, offline, Bedienung per Computer Use.

- **Zuordnung und Grenzen (`m142-fx-look`, `m143-fx-probe`, `m144-fx-tables`).** Unterscheidbare Rohwerte je Feld gesetzt, an den Panels abgelesen, Grenzen an den Reglern auf Anschlag.
- **N2 Low Ratio.** Rohwert 1–19 in 0,05er Schritten (0,10–1,00), 20–33 in 0,1er Schritten (1,1–2,4). R3 läuft durchgehend in 0,1er Schritten (1–24).
- **E/R Balance.** Rohwert 0–126: `E63>R` … `E=R` (63) … `E<R63`.
- **Space Simulator, Raummaße (`m144`, `m145a`–`d`).** Width, Height und Depth teilen sich eine nichtlineare Tabelle (Rohwert 0–104, 0,5–30,2 m). Alle 105 Werte wurden an den Panels abgelesen.
- **Abnahme (`m146-rev-lib` → `m147-rev-rt`, `m146b-gate-size` → `m147b-gate-rt`).** 25 Module mit von der Bibliothek gesetzten Werten, alle Anzeigen wie gesetzt, darunter Room Size an 16 Stellen nahe den Rundungsgrenzen und bei 20,0 m. `compare_shows` meldet nur Speicher-Metadaten und Projektzeitstempel.

Grenzen: Room Size ist als gleichmäßige Teilung 0,1–20,0 m in 127 Stufen hinterlegt und an Stichproben belegt, nicht an allen 128 Werten. Die übrigen 24 FX-Module, TempoAssign und Bypass sind offen.

## FX-Parameter, zweite Etappe: Delays (26. Dezember 2026)

Delay LCR, Ping Pong Delay, Cross Delay und Echo. DM7, DMXF V2.00, DM Editor 2.0.0, offline, Bedienung per Computer Use.

- **Zuordnung (`m150-delay-look`, `m151-delay-probe`).** Unterscheidbare Rohwerte je Feld, mit und ohne Sync, an den Panels abgelesen.
- **Grenzen (`m152-delay-limits`, `m153-delay-mins`, gespeicherte Kopien von `m151` nach Anschlag der Regler).** Delayzeiten 0,1–1350,0 ms (Ping Pong bis 1638,3 ms). FB Gain −99…+99 %, bei Delay LCR und Cross Delay nur bis +94 % (Rohwerte darüber zeigt der Editor als 94 %).
- **Cross Delay Type.** 0 R first, 1 L first, 2 L cross R, 3 R first 2, 4 L first 2.
- **Abnahme (`m154-delay-lib` → `m155-delay-rt`).** Acht Module mit von der Bibliothek gesetzten Werten, darunter die Grenzwerte, alle Anzeigen wie gesetzt. `compare_shows` meldet nur Speicher-Metadaten und Projektzeitstempel.

Grenzen: Die Notenwerte 0–13 sind wie bei Mono und Stereo Delay übernommen und an Stichproben belegt. Die Analog Delays (Modern, Retro) haben eine nichtlineare Zeitskala und sind noch offen.

## FX-Parameter, dritte Etappe: Modulation und Pitch (26. Dezember 2026)

Chorus, G Chorus, Symphonic, Flanger, Classic Flanger, Vintage Flanger, Phaser, Dyna. Phaser, Dual Pitch, Tremolo, Auto Pan und Rotary Speaker. DM7, DMXF V2.00, DM Editor 2.0.0, offline, Bedienung per Computer Use.

- **Zuordnung (`m160-mod-look`).** Unterscheidbare Rohwerte je Feld, an den Panels abgelesen.
- **LFO-Frequenz (`m161a`/`b`, `m162a`/`b`).** Alle 128 Rohwerte abgelesen, 0,00–39,70 Hz (entspricht der LFO-Tabelle #1 aus Yamaha XG).
- **Grenzen (`m163-mod-max`, `m164-mod-min`, im Editor nach Anschlag der Regler gespeichert).**
- **Kurven (`m165a`–`c`).** Mod Delay (0,0–50,0 ms) an den Rohwerten 101–127 vollständig und unterhalb an Stichproben, darunter beide Enden, abgelesen. EQ Q (10,0–0,10) an allen 41 Rohwerten, EQ-Gain und Frequenzen an Stichproben.
- **Abnahme (`m166-mod-lib` → `m167-mod-rt`).** Zwölf Module mit von der Bibliothek gesetzten Werten, alle Anzeigen wie gesetzt. Nach File → Save sind alle 768 Plugin-Felder unverändert, `compare_shows` meldet nur Speicher-Metadaten und Projektzeitstempel.

Offen, weil die Kurve nicht belegt ist: Mod Delay des Classic Flanger, Speed des Vintage Flanger sowie Attack und Release des Dyna. Phaser. Diese Felder bleiben beim Schreiben unverändert.

## FX-Parameter, vierte Etappe: die letzten zehn Module (26. Dezember 2026)

An. Delay Modern, An. Delay Retro, MBC3, Isolator, Amp Simulator, Comp Distortion, Dyna. Filter, Ring Mod., Dyna. Ring Mod. und Vintage Wah. DM7, DMXF V2.00, DM Editor 2.0.0, offline, Bedienung per Computer Use.

- **Zuordnung (`m170-rest-look`, `m171-rest-map`).** Werksstände und unterscheidbare Rohwerte je Feld an den Panels abgelesen.
- **Grenzen (`m172-rest-max`, `m173-rest-min`, im Editor nach Anschlag der Regler gespeichert).**
- **Listen (`m174`–`m177`).** Auswahllisten an den Aufklappmenüs abgelesen. Attack (30 Stufen) und Release (24 Stufen) von MBC3 vollständig, Comp Distortion nutzt davon die ersten 20 und 16; Ratio 1,0–20,0 in 8 Stufen.
- **MBC3-Gains (`m178-mbc-gain`, `m179-mbc-lowgain`).** Bandgain: Rohwert 0 = −∞, 1–13 in 3-dB-Schritten von −60 bis −24 dB, darüber 1 dB je Stufe bis +18 dB. Main Gain −6 bis +12 dB (Rohwerte 31–49, 50 zeigt ebenfalls 12 dB).
- **Abnahme (`m180-rest-lib` → `m181-rest-rt`).** Zehn Module mit von der Bibliothek gesetzten Werten, alle Anzeigen wie gesetzt. Nach File → Save sind alle Plugin-Felder unverändert, `compare_shows` meldet nur Speicher-Metadaten und Projektzeitstempel.

Nichtlineare Regler, deren Kurve nicht vollständig abgelesen ist, nehmen nur beobachtete Anzeigewerte oder `{"raw": n}`: Delay-Zeit beider Analog Delays, OSC Coarse des Ring Mod., Attack und Release von Dyna. Filter und Dyna. Ring Mod., Speed des Vintage Wah (dort nur Rohwerte 100–254). Nicht angeboten: MBC3 Link ATK.

## Probeshow (m100/m101)

`m100-probeshow` (MCP über stdio aus `01-base`) im DM Editor 2.0.0 offline mit **Load with System Setting** geladen und als `m101-probeshow-rt` zurückgespeichert. `compare_shows`: nur Speicher-Metadaten, Projektzeitstempel und Kompression der Szenendatei.

## Stereo-Paare (m102–m106)

`m102-pair-ref`, `m103-pair-ref2` und `m104-pair-send-ref` sind Editor-Referenzen: an `m100`/`m101` wurde nur CH15 (gepaart mit CH16) bedient und mit File > Save gespeichert. Der Editor schrieb gleiche Werte auf beide Kanäle, bei Sends auf Stereo-Buspaare auf beide Busse. Die korrigierte Probeshow `m105-probeshow-fix` (MCP) wurde mit **Load with System Setting** geladen und als `m106-probeshow-fix-rt` gespeichert; `compare_shows` meldet nur Speicher-Metadaten, Projektzeitstempel und Kompression der Szenendatei.

## Premium-Rack-Parameter, dritte Etappe (26. Dezember 2026)

DynamicEQ und DaNSe (je St und Dual). DM7, DMXF V2.00, DM Editor 2.0.0, offline, Bedienung per Computer Use.

- **Zuordnung (`m117-prm3-probe`, `m118-prm3-tight`).** Unterscheidbare Rohwerte je Feld gesetzt und an den Panels abgelesen.
- **Grenzen (`m117-prm3-limits`, mit File → Save gespeicherte Kopie von `m117`).** Regler auf Anschlag gedreht. DynamicEQ: Frequenz 0–480, Q 0–74, Threshold −800–100 (−80 bis +10 dB), Ratio 0–100. DaNSe: Frequenz unten 0–96 (20 Hz bis 5 kHz), oben 24–120 (80 Hz bis 20 kHz), Threshold 0–800 (−80 bis 0 dB), Gains 0–240 (−24 bis 0 dB). Die obere Frequenz bleibt mindestens 24 Stufen (gut zwei Oktaven) über der unteren.
- **DaNSe Tightness.** Rohwert 0–10: 2000, 1500, 1250, 1000, 800, 650, 500, 350, 250, 100, 50 ms.
- **Gekoppelte Felder.** DaNSe hat einen Threshold-Fader, gespeichert in Feld 11. Der Editor führt die Felder 12–17 und 25–30 mit, die Gains 5–10 außerdem in 19–24. `apply_rack_parameters` schreibt alle mit.
- **Abnahme (`m119-prm3-lib` → `m120-prm3-rt`).** Von der Bibliothek gesetzte Werte an den Panels wiedergefunden, nach File → Save ändert sich nur der Projektzeitstempel.

Nicht angeboten: CUE und Listen der Dynamic EQs (der Editor speichert sie nicht) sowie DaNSe Link, Learn und Revert. Offen sind 10 der 33 Premium-Module.

## Premium-Rack-Parameter, vierte Etappe (26. Dezember 2026)

MBC4 (St und Dual) und Max100. DM7, DMXF V2.00, DM Editor 2.0.0, offline, Bedienung per Computer Use.

- **Zuordnung (`m122-prm4-mbc4`, `m123-prm4-max100`, `m126-prm4-mbc4-probe`, `m128-prm4-max100-a`, `m129-prm4-max100-speed`).** Unterscheidbare Rohwerte je Feld gesetzt und an den Panels abgelesen, Grenzen an den Reglern auf Anschlag.
- **MBC4.** Crossover auf einer gemeinsamen Skala mit 160 Stufen je Dekade (Low 0–224 = 20–500 Hz, Mid 0–336 = 80 Hz–10 kHz, High 0–188 = 1–15 kHz), Reihenfolge Low ≤ Mid ≤ High. Der Editor rundet die Anzeige, deshalb gilt die Frequenzkurve als genähert. Je Band Gain −18 bis +12 dB, Threshold −80 bis 0 dB, Ratio 1–20, Attack 0,1–120 ms, Release 5–1000 ms, IN/OUT. Dazu Main Gain, Knee, Flavour und Harmo.
- **Max100.** Mode 1–4, Speed 0,1 · 10^(raw/125) Hz (raw 0–250, 0,100–10,00 Hz, an 16 Stellen exakt), Fußschalter.
- **Abnahme (`m130-prm4-lib` → `m131-prm4-rt`).** Von der Bibliothek gesetzte Werte an allen fünf Panels wiedergefunden, nach File → Save ändert sich nur der Projektzeitstempel.

Nicht angeboten: CUE und Link des MBC4, die Tap-Tempo-Zuordnung des Max100.

**REV-X.** Das Öffnen des REV-X-Panels beendet den DM Editor 2.0.0 (`m121`, `m124`), auch wenn der Editor das Modul selbst eingehängt hat. Dateien mit REV-X laden normal, Einhängen über die Bibliothek bleibt möglich. Parameter sind deshalb nicht abgelesen. Offen sind 7 der 33 Premium-Module.

## Premium-Rack-Parameter, fünfte Etappe (26. Dezember 2026)

Analog Delay (St und Dual), HQ.Pitch, Dual Phaser und Vintage Phaser. DM7, DMXF V2.00, DM Editor 2.0.0, offline, Bedienung per Computer Use.

- **Zuordnung (`m132`–`m139`).** Unterscheidbare Rohwerte je Feld gesetzt und an den Panels abgelesen, Grenzen an den Reglern auf Anschlag.
- **Analog Delay.** Die Zeit steht in drei Feldern: Bereich (0 = 1–200 ms, 1 = 201–600, 2 = 601–1000), Reglerstellung (2 · ms, ms − 200, ms − 600) und Zeit in ms. `delay_ms` schreibt alle drei. Modulationsfrequenz 0–124: bis 40 in 0,05-Hz-Schritten (2,00 Hz), bis 100 in 0,1-Hz-Schritten (8,00 Hz), darüber 0,5 Hz (20,0 Hz), an 17 Stellen exakt. Input, Feedback, Depth, Mix 0–10, Bass und Treble −15 bis +15, BBD-Typ A–E.
- **HQ.Pitch.** Pitch −12 bis 12, Fine −50 bis 50, Delay 1,0–1000,0 ms (der Regler endet bei 1,0 ms), Feedback −99 bis 99 %, Mode 1–10, Mix 0–100 %.
- **Dual Phaser.** Die LFO-Raten folgen keinem einfachen Gesetz. Zwischen den abgelesenen Stützstellen wird linear interpoliert (genähert). Depth 1,00–10,00, Feedback 0–10, Schalter, Sweep LFO1/LFO2, NORM/REV, Mode I–IV als "1"–"4".
- **Vintage Phaser.** Speed 0,1 · 10^(raw/125) Hz; der Editor hält Feld 10 gleich Feld 0 (`m139`), die Bibliothek schreibt beide. Color ist in Mode I im Panel ausgegraut.
- **Abnahme (`m140-prm5-lib` → `m141-prm5-rt`).** Von der Bibliothek gesetzte Werte an den neun Modulinstanzen wiedergefunden, nach File → Save ändert sich nur der Projektzeitstempel. `m140` setzt in b5 ein Delay von 0,0 ms (Rohwert 0); der Editor behält es, der Regler selbst endet aber bei 1,0 ms, deshalb nimmt die Bibliothek diesen Wert nicht mehr an.

Nicht angeboten: Tempo-Sync mit Notenwert und BPM. Bei eingeschaltetem Sync lehnt die Bibliothek Delay-Zeit und LFO-Rate ab.

**OpenDeck.** Das Öffnen des OpenDeck-Panels hat den DM Editor 2.0.0 beendet (SIGSEGV in `CreatePluginEditor` der OpenDeck-Bibliothek, `m132`). Ob das auch bei einem vom Editor selbst eingehängten Modul passiert, ist offen. Parameter sind nicht abgelesen. Damit sind 31 der 33 Premium-Module typisiert, offen bleiben OpenDeck und REV-X.

## Recall Safe und Focus Recall (2026-12-26)

DM7, DMXF V2.00, DM Editor 2.0.0, offline, Bedienung per Computer Use. Tools `get_recall_safe`, `set_recall_safe`, `get_focus`, `set_focus`.

| Fixture | Inhalt |
|---|---|
| `m210-base` | Ausgangsstand: drei Szenen, Recall Safe im Werkszustand, Focus aus |
| `m210-recallsafe` | im Editor gesetzt: je Kanal eine andere Spalte abgewählt, Ausgänge, DCA, Racks, übrige Objekte |
| `m211-focus`, `m212-focus-all`, `m213-focus-dca` | im Editor gesetzter Focus (einzelne Spalten, „All On“, DCA-Name) |
| `m214-recall-focus-lib` | von der Bibliothek aus `m210-base` geschrieben |
| `m215-recall-focus-rt` | `m214` im Editor geladen und zurückgespeichert |

- Speicherort: Recall Safe nur in Setup (`<Objekt>/RecallSafe[0]/On` und Matrix `RecallSafe[0]`), Focus in der SceneInfo der Szene (`Focus[0]`), gespiegelt nach Current bei der zuletzt abgerufenen Szene.
- Werkszustand: Recall Safe ist für „Premium/FX/EQ Rack Allocation“ und die Faderbank-Auswahl eingeschaltet.
- Anzeige in der Szenenliste (`Focus/DM7/Target`): je Feld zwei Bit (nichts, teilweise, alles). Name zählt zu „Others“, beim DCA zu „DCA“. Die Bibliothek schreibt bei neuen Auswahlen „teilweise“, auch wenn alles gewählt ist.
- Roundtrip: Anzeige im Editor wie geschrieben, alle MMS-Sektionen von `m215` sind inhaltlich identisch mit `m214`.
- Beobachtung: Beim Laden über eine Datei mit gesetztem Recall Safe zeigte der Recall-Safe-Reiter noch die Werte der vorherigen Datei, obwohl die neuen Werte gespeichert wurden. Nach dem Umweg über eine Werksdatei stimmte die Anzeige.
- `recall_scene` lehnt jetzt auch Shows ab, in denen ein Objekt-Schalter vom Werkszustand abweicht.
- Offen: Recall und Update von Szenen mit Focus, Recall mit Recall Safe, Focus für Racks und übrige Objekte.

## Input-Patch AES/USB/PY und Ausgangs-Patch (2026-12-26)

DM7, DMXF V2.00, DM Editor 2.0.0, offline, Bedienung per Computer Use. Tools `apply_changes`, `apply_output_patches`.

| Fixture | Inhalt |
|---|---|
| `m220-patch-base` | Kopie von `m210-base` |
| `m221-patch-lib` | von der Bibliothek geschrieben (Belegung in `tests/test_patch_outputs.py`) |
| `m222-patch-rt` | `m221` im Editor geladen und gespeichert |

- Im Editor abgelesen (PATCH, Listenansicht): CH 1–6 zeigen AES 1, AES 4, USB 1, USB32, PY 1, PY64 und CH 7 ist unbelegt. Die belegten Ausgangsports bei OMNI/AES, Dante, USB und PY zeigen die geschriebenen Quellen (PY64 nur angeschnitten sichtbar). CH 33 (OMNI 5) nicht abgelesen.
- Roundtrip: Mixing und Processing sind inhaltlich unverändert. Abweichungen gibt es nur in Zeitstempeln und einzelnen Bytes der Project- und Setup-Sektion. Beim Ablesen wurde der Insert von CH 4 einmal versehentlich ein- und wieder ausgeschaltet.
- Recorder-Ausgänge: Bytes bleiben erhalten, die Anzeige wurde nicht geprüft. Status bleibt `experimental`.

## Monitor- und Insert-Quellen an Ausgängen, Recorder (2026-12-26)

DM7, DMXF V2.00, DM Editor 2.0.0, offline, Bedienung per Computer Use. Tool `apply_output_patches`.

| Fixture | Inhalt |
|---|---|
| `m270-src-probe` | Sonde mit Monitor-, Phones- und Insert-Codes auf DANTE 1–36 und Recorder 1/2, im Editor geladen und gespeichert |
| `m271-monitor-lib` | von der Bibliothek auf `m220-patch-base` geschrieben (Belegung in `tests/test_patch_outputs.py`) |
| `m272-monitor-rt` | Kopie von `m271`, im Editor geladen und gespeichert |

- Im Editor abgelesen (PATCH, Output Port): DANTE 1–28 zeigen CUE A L bis B R, MON A L bis B C, S.CUE L bis Rs und S.MON L bis A6 wie geschrieben, OMNI 1 zeigt MON A L und OMNI 2 CUE B R. Aus der Sonde zeigen DANTE 19–36 die Insert-Sends mit Punkt A–D (die Ports 33–34 nicht einzeln abgelesen).
- Der Dialog „Output Port“ bietet MX, MT/ST, MONITOR, CUE, SURROUND MONITOR, SURROUND CUE, TALKBACK, DirectOut, OMNI, DANTE, USB und PY Slot an, weder Insert noch Phones.
- Roundtrip: Mixing und Processing inhaltlich unverändert.
- Recorder-Ausgänge: „Rec&Play → RECORDER“ meldet „This feature is not available in editor software“. Der Tab „Recording“ unter PATCH gehört zum Virtual Soundcheck der Eingangskanäle. Die Bytes bleiben beim Speichern erhalten, die Belegung lässt sich offline nicht prüfen. Status bleibt `experimental`.

## Bypass und Tap Tempo (2026-12-26)

DM7, DMXF V2.00, DM Editor 2.0.0, offline, Bedienung per Computer Use. Tools `get_plugin_switches`, `apply_plugin_switches`, `get_tap_tempo`, `apply_tap_tempo`.

| Fixture | Inhalt |
|---|---|
| `m230-tap-probe` … `m233-tap-change` | Ableseproben: Rohwerte für Bypass, TempoAssign und Tempo, im Editor geladen und gespeichert |
| `m235-switch-lib` | von der Bibliothek auf `m220-patch-base` geschrieben (Belegung in `tests/test_switches.py`) |
| `m238-switch-rt` | `m235` nach dem Laden von `m220` im Editor geladen und gespeichert |

- **Felder.** FX-Bypass liegt am Slot (`FX/Bypass`), Premium-Bypass je Seite (`LR/Bypass`; ein Stereo-Modul nutzt nur Seite A, im Editor geklickt und zurückgelesen). `TempoAssign`: 0 Off, 1–4 Tempo 1–4, 5 MIDI CLK. `Mixing/Tempo[0..3]/Bpm` ist das getappte Tempo; 10 und 400 zeigt der Editor als 25 und 300.
- **Welche Module.** Den Tempo-Wähler haben nur Module mit Sync; U76 und Rev. HD Hall zeigen keinen.
- **Kopplung.** Ändert sich ein Tempo oder wird es zugeordnet, schreibt der Editor die BPM in das Modul: FX in das Feld `tempo_bpm`, Analog Delay in Feld 12 (bei Sync auch 1), HQ.Pitch 7, Dual Phaser 13, Vintage Phaser 8. Bei aktivem Sync rechnet er manchmal auch die angezeigte Zeit nach, manchmal nicht. Die Bibliothek schreibt nur die BPM.
- **Roundtrip.** `m238`: Schalter, Zuordnungen, Tempos und alle Plugin-Parameter wie in `m235`; Abweichungen nur in Speicher-Metadaten.
- **Editor-Eigenheit.** Lädt man `m235` direkt über eine Show mit anderen Modulen in denselben Slots und anderen Tempos, stehen danach in FX1–3 und FX7 Werte der vorherigen Module (einmal beobachtet). Über `m220` geladen tritt das nicht auf.
- **Offen:** Anzeige von Tempo 5 (`Tempo[4]`), MIDI-CLK-Verhalten, abgeleitete Zeiten bei Sync, Tempo-Sync und Note der Premium-Module.

## Plugin-Key-In (2026-12-26)

Im DM Editor 2.0.0 haben von den 31 Premium-Modulen, deren Panel sich öffnen lässt, nur DynamicEQ4 St und DynamicEQ4 Dual die Auswahl „Key In“ (geprüft mit `m240-keyin-probe` und `m241-keyin-dual`; Comp276, Comp276S, U76, Opt-2A, BussComp369, DynamicEQ, DaNSe, MBC4 und die übrigen haben keine). OpenDeck und REV-X wurden nicht geöffnet. Stereo hat zwei Quellen (L, R), Dual je eine pro Seite (A = `KeyInInput[0]`, B = `KeyInInput[1]`), gespeichert in `Mixing/PremiumRack[r]/Slot[s]/KeyInInput[n]/Patch/Source`. Das Patch-Fenster bietet MX 1–48, MT 1–12, ST A/B L/R, OMNI 1–32, AES 1–4, Dante 1–144, USB 1–18, PY 1–64, Insert CH 1–120 (nur Punkt A) und Clear Patch.

Roundtrip: `m242-keyin-lib` (Bibliothek, sieben DynamicEQ4, jede Quellenart mit dem höchsten angebotenen Port) als Kopie `m243-keyin-rt` geladen, alle Quellen an allen Modulen richtig angezeigt, mit File > Save gespeichert. `compare_shows` findet nur Speicher-Metadaten und drei Byte in `Project` (`mms_values`). Test: `tests/test_key_in.py`.

## DynamicEQ Q und Ratio vollständig (2026-12-26)

Alle 75 Q-Werte (Rohwert 0–74) und die Ratio-Labels für Rohwert 0–49 wurden im DM Editor 2.0.0 einzeln abgelesen: `m244-dyneq-table` belegt 15 DynamicEQ4 St mit den bisher nicht abgelesenen Rohwerten. Ab Rohwert 50 bleibt die lineare Formel 1:x (Stichproben 51, 57, 63, 69, 77, 85, 92, 99 stimmen). `apply_rack_parameters` nimmt damit jeden angezeigten Wert an. Roundtrip: `m245-dyneq-lib` (DynamicEQ4 St und DynamicEQ St) als Kopie `m246-dyneq-rt` geladen, Anzeigen wie gesetzt, gespeichert; `compare_shows` findet nur Speicher-Metadaten und `Project`/`mms_values`. Test: `tests/test_dyneq_tables.py`.

## Abruf mit Focus und Recall Safe (26. Dezember 2026)

DM7, DMXF V2.00, DM Editor 2.0.0, offline, Bedienung per Computer Use. `recall_scene` und `update_scene`, Modul `dm_editor_mcp/scene_recall.py`, Test `tests/test_scene_recall.py`.

| Fixture | Inhalt |
|---|---|
| `m250`, `m254`, `m260` | von der Bibliothek geschrieben: Szene gespeichert, danach Current überall geändert |
| `m251-focus-before` → `m252-focus-recalled` | je Kanal eine Focus-Spalte, Szene abgerufen |
| `m253-focus-updated` | dieselbe Szene mit **Update** überschrieben |
| `m256-plain-recalled` | danach die Szene ohne Focus abgerufen, anderes FX- und Premium-Modul in Current |
| `m255-safe-before` → `m257-safe-recalled` | dieselben Spalten als Recall Safe |
| `m261-full-before` → `m262-full-focus-recalled` → `m263-full-plain-recalled` | fast alle Parameter geändert, Focus „alles“ mit Recall Safe kombiniert, andere Racks und EQ-Typen |

Befunde:

- Mit Focus übernimmt der Editor nur die gewählten Spalten. Recall Safe ist das Gegenstück dazu.
- „Patch“ bei Mix, Matrix und Stereo sind alle Ausgangsports, die den Bus jetzt oder in der Szene führen. „Direct Out“ umfasst auch die Ports mit diesem Direct Out. „HA“ sind die OMNI-Ports der Patch-Bänke des Kanals nach dem Abruf.
- Bei jedem Abruf bleiben an den Eingängen HPF/LPF 3 und 4, EQ-Bänke 3 und 4, Dynamik-Bänke 3 und 4 samt Key-In stehen, außerdem die Insert-Quellenpatches, die Rack-Eingangspatches und (Werkszustand „Rack Allocation“ safe) jeder Slot mit anderem Modul oder EQ-Typ. Die frühere Bibliotheksfassung kopierte diese Bereiche mit.
- **Update** einer Focus-Szene behält deren Focus und schreibt sonst den jetzigen Stand.
- `Current` der Bibliotheksfassung ist nach allen fünf Abrufen bytegleich mit dem Editor. In Setup weicht nur die Beschriftung zweier Tap-Tempo-Tasten ab, die der Editor beim Laden aus dem Tempo neu bildet.

Abgelehnt, weil kein Editor-Abruf es gezeigt hat: Focus oder Recall Safe auf Racks und übrigen Objekten, abgewähltes „Rack Allocation“, teilweise gewählte Matrixfelder, ungleiche Auswahl auf gekoppelten Kanälen, abweichende Recorder-Ausgänge, abweichende Remote- oder AES-Vorverstärker bei „HA“ und ein abweichender Virtual-Soundcheck-Patch bei Teilauswahl. `store_scene` lehnt nach dem Abruf einer Focus-Szene weiterhin ab.

## HPF/LPF-Flanken, Notch, Shelving-Q und Flex15GEQ (26./27. Dezember 2026)

DM7, DMXF V2.00, DM Editor 2.0.0, offline, Bedienung per Computer Use. Test: `tests/test_eq_rest.py`.

| Fixture | Inhalt |
|---|---|
| `m280-slope-probe` | im Editor: CH 1 HPF −24, LPF −6, gespeichert |
| `m281-eqrack-probe` | 8BandPEQ, Flex15GEQ, 31BandGEQ; im Editor die GEQ-Limits umgestellt und gespeichert |
| `m282-eqrack-limits` | von der Bibliothek geschriebene Werte jenseits der Grenzen, im Editor abgelesen |
| `m283-eq-rest-lib` → `m284-eq-rest-rt` | alle neuen Einstellungen von den Tools geschrieben, als Kopie geladen und gespeichert |

Befunde:

- Flanken: HPF 6/12/18/24, LPF 6/12 dB/Okt, gleiche Listen bei Kanal, Mix und 8BandPEQ. `Slope` hält die Zahl selbst. Matrix und Stereo wurden nicht einzeln aufgeklappt, sie nutzen dieselben Felder.
- Notch A–D: `NotchFilter[0..3]/On`, `Frequency` (0,1 Hz), `Q` (0,001). Angezeigt 20 Hz bis 20 kHz und Q 0,1 bis 63.
- Shelving-Q im Rack 0,1 bis 10 (vorher erlaubte das Tool fälschlich 16).
- GEQ-Limit als Text: `+15dB_-15dB`, `+12dB_-12dB`, `+6dB_-6dB`, `0dB_-24dB`. Werte außerhalb zeigt der Editor begrenzt an.
- Flex15GEQ: höchstens 15 Bänder ungleich 0 je Seite; bei mehr zeigt der Editor die hinteren als 0.
- `m284` gegen `m283`: nur Speicher-Metadaten, `Project` und `CnsSetup`.

## Input-Patch Bank B und alle Quellen (27. Dezember 2026)

Alle Dateien entstanden auf Kopien, keine vorhandene Fixture wurde überschrieben. DM Editor 2.0.0, DM7, V2.00.

| Datei | Inhalt |
| --- | --- |
| `m290-inpatch-work` | `m220-patch-base`, im Editor auf CH 21 ff. mit Quellen jeder Kategorie auf A und B gepatcht und gespeichert |
| `m291-aesusb-look` | `m222-patch-rt` mit einem im Editor gesetzten Patch DANTE Out 10 = AES 3 (Code `0x1601002`) |
| `m292-insrc-lib` | Bibliotheksbau (`tests/test_input_sources.py`, `build`) |
| `m293-insrc-rt` | `m292` im Editor geladen und gespeichert |

Ergebnisse:

- Die Bibliothek erzeugt aus den in `m290` gesetzten Patches bis auf den Speicher-Zeitstempel dieselben `Mixing`-Bytes wie der Editor. Patchen ändert nur `Source`, die Umschaltung nur `Select`.
- `m292` zeigt in der Patch-Liste CH 21–32 die gewünschten Quellen auf A und B. DANTE Out 6 zeigt AES 4 markiert.
- `m293` behält alle Bank- und Patch-Werte.
- Kanäle bieten als Quelle: OMNI 1–32, AES 1–4, DANTE 1–144, USB 1–18, PY 1–64, Premium a–d 1–16 L/R, FX 1–16 L/R, MIX 1–48, Matrix 1–12, Stereo A/B L/R, CUE A/B L/R, PB L/R.
- AES steht bei `0x1601000`, nicht wie bisher angenommen bei `0x1600000`. USB endet bei 18. Ältere Dateien und Tests, die noch die alten Codes enthalten (`m221`, `m222`, `m242`, `m243`), werden unverändert gelesen (`raw`).
- Nicht geprüft: A/B-Umschaltung an Stereo-Paaren. Die Werkzeuge lehnen sie dort ab.

## Duplizieren, Nummer, Fade Time und Store nach Abruf (27. Dezember 2026)

DM7, DMXF V2.00, DM Editor 2.0.0, offline, Bedienung per Computer Use. Tools `duplicate_scene`, `renumber_scene`, `get_fade`, `set_fade`; `store_scene` erweitert. Tests in `tests/test_scene_extra.py`. Referenzen ab `m190-scn-base`:

| Datei | Bedienung im Editor |
|---|---|
| `m301-scnx-duplicate` | 1.00 ausgewählt, **Duplicate** (vorgeschlagen 4.00) |
| `m302` bis `m304` | Nummern geändert: 4.00 → 1.50, 3.00 (aktuell) → 5.25, 1.50 → 8.50 |
| `m305-scnx-fade` | Fade Time von 8.50: CH 1, CH 3, MX 1, DCA 2, 11,0 s, Fade ein |
| `m310` → `m312-scnx-recall-fade` | Bibliotheksdatei mit Focus und Fade auf 8.50, im Editor abgerufen |
| `m313-scnx-store-after-recall` | danach **Store** als 10.00 |
| `m314`, `m315` | Fade der aktuellen Szene aus, dann **Update** |
| `m316-scnx-delete-dup-protected` | 5.25 gelöscht, 1.00 geschützt und dupliziert (vorgeschlagen 2.00) |

Befunde:

- **Duplicate** legt eine inhaltsgleiche Szene (samt Zeitstempel und Schutz) mit neuem Dateinamen an. Sie belegt den ersten freien Listenplatz und bekommt die erste freie ganze Nummer nach der Quelle. Current bleibt.
- **Nummer ändern** ändert nur die Nummer im Listenplatz (die Reihenfolge der Plätze bleibt), den Listen-Cursor und bei der aktuellen Szene `Last`. Das Ziffernfeld nimmt 1.00 bis 499.99, `500.00`, eine führende 0 und vergebene Nummern lehnt es ab.
- **Store** nach dem Abruf einer Szene mit Focus und Fade übernimmt beides in die neue Szene. Die Reihenfolge der Listenplätze bleibt, die neue Szene kommt dahinter. `store_scene` sortierte bisher nach Nummer.
- **Fade Time** liegt in der SceneInfo unter `Fading` (Zeit in 0,1 s, Schalter je Kanal) und wird bei der aktuellen Szene nach Current gespiegelt. Ein Abruf endet mit denselben Werten wie ohne Fade.
- **Bank B** ließ sich nicht prüfen: die Szenenliste des Editors hat keine Bank-Auswahl. **Undo** ist ein Sitzungszustand des Editors, keine Dateifunktion.

**Editor-Abnahme:** `m320-scnx-lib` (Bibliothek: Fade 12,3 und 60,0 s, Duplizieren mit und ohne eigene Nummer, Nummern 7.25, 499.99 und 1.01, Store nach Focus-Abruf) zeigte nach „Load with System Setting“ die Liste wie geschrieben. Nach Recall von 3.00 und File > Save ist `m321-scnx-rt` inhaltsgleich mit `recall_scene("3.00")` auf `m320`, ausgenommen Speicher-IDs, Projekt-Zeitstempel und die `.old`-Sicherungen.

## Individual Fade (2. Januar 2027)

DM7, DM Editor 2.0.2, Datei V2.00 als Ausgangsstand, offline, Bedienung per Computer Use. `get_fade` / `set_fade` mit `individual_on` und `individual`.

- Im Editor: Scene List → Fade Time → **Individual**, dann **Set**. Je Kanal Fade Time und Start Offset (0,0–60,0 s) und der Schalter Fader, an Eingängen zusätzlich Pan. Änderungen werden erst mit **Apply** beim Schließen der Ansicht übernommen.
- Datei: SceneInfo `IndividualFading` (`On`, je Kanal `FadeTime` und `StartOffset` in 0,1 s, `Fader/On`, `Pan/On`). ST L und R sind gekoppelt.
- `m701-indfade-editor` (im Editor auf 8.50 gesetzt: CH 1, MX 1, ST A): gegenüber dem Nachbau mit `set_fade` weicht nur die Bildschirmauswahl in `ConsoleSetup` ab.
- `m702-indfade-lib` → `m702-indfade-rt` (Bibliotheksdatei geladen, 8.50 abgerufen, als 9.00 gespeichert): inhaltsgleich mit `recall_scene` + `store_scene`, ausgenommen das Versionsbyte V2.02, das der Editor 2.0.2 schreibt.

## Focus und Recall Safe auf Racks und übrigen Objekten (27. Dezember 2026)

DM7, DMXF V2.00, DM Editor 2.0.0, offline, Bedienung per Computer Use.

| Dateien | Inhalt |
|---|---|
| `m330-base` … `m335` | von der Bibliothek geschrieben (aus `m260`): Current auch in GEQ, Channel Link, Automixer, Custom Fader Bank, Faderbank, External Input, Vorverstärkern und Ausgangsports geändert; Schalter auf zwei sich ergänzenden Sätzen von Objekten |
| `m356`, `m351` | Abruf von Szene 2.00 und 1.00 ohne neue Schalter |
| `m342`, `m343` | Abruf mit Focus auf Satz A und B |
| `m354`, `m355` | Abruf mit Recall Safe auf Satz A und B |
| `m346` | wie `m355`, „Rack Allocation“ nicht safe |

- Die Schalter überstanden Laden, Abruf und Speichern unverändert.
- Mit Focus übernimmt der Abruf von den Racks und übrigen Objekten nur die eingeschalteten, mit Recall Safe alle außer den eingeschalteten. Belegt für GEQ-, FX- und Premium-Rack (je beide Seiten zusammen), Channel Link, Automixer, External Input und Sub In.
- Ein Slot mit anderem Modul (GEQ: anderem Typ) als in der Szene bleibt, auch wenn er im Focus liegt.
- Die gewählten Faderbänke bleiben beim Abruf („Fader Bank“ ist im Werkszustand safe). `recall_scene` hatte sie bisher übernommen.
- Ohne „Rack Allocation“ safe wurden auch safe geschaltete Slots mit anderem Modul überschrieben. Weil gleiche Module dabei nicht geprüft sind, blieb dieser Fall damals gesperrt (seit 2. Januar 2027 offen, siehe unten).
- Damals ohne beobachtbare Wirkung und daher beim Abruf gesperrt (seit 2. Januar 2027 geprüft, siehe unten): Custom Fader Bank, Port Patch, Port HA. Ebenfalls gesperrt: nur eine Seite eines GEQ- oder Premium-Racks, Mix-Bus-Typ, Tap Tempo, Faderbank im Focus.
- **Mix 1/2 (geklärt):** In den ersten Läufen (`m340`, `m341`, `m344`, `m345`, `m347`) blieb Mix 1 wie das safe geschaltete Mix 2 stehen, obwohl die Datei nur Mix 2 schützt. Nach einem Neustart des Editors wurde Mix 1 wieder abgerufen (`m349` entspricht `m262`), und die vier Läufe wurden als `m356`, `m351`, `m354`, `m355` wiederholt. Es war ein Sitzungszustand des Editors. `tests/test_recall_racks.py` vergleicht alle Abschnitte vollständig.
- Die Anzeige der Szenenliste (`Focus/DM7/Target`) für diese Objekte ist nicht geprüft.

## Inserts an Matrix und Stereo (27. Dezember 2026)

DM7, DMXF V2.00, DM Editor 2.0.0, offline, Bedienung per Computer Use. Tools `get_insert` und `apply_insert`, Tests in `tests/test_insert.py`. Basis ist `m220-patch-base`.

| Datei | Inhalt |
| --- | --- |
| `m360-ins-ms-lib` | Bibliotheksbau: MT 1, 2, 12 und ST A/B L/R mit Premium, FX, EQ und Outboard |
| `m362-ins-ms-rt` | `m360` im Editor geladen und gespeichert |
| `m363-ins-ms-ref` | Im Editor gesetzt: ST A L auf Pre Delay, ST A mit R ausgewählt eingeschaltet, MT 4 auf Post Fader, MIX 2 auf Pre Delay |
| `m364-ins-st-off` | Im Editor den Insert von ST A ausgeschaltet |
| `m365-ins-points-lib` | Bibliotheksbau mit Pre Delay und Post Fader an MIX, Matrix und Stereo |
| `m366-ins-points-rt` | `m365` im Editor geladen und gespeichert |

Ergebnisse:

- Der Editor zeigt an allen sieben Einträgen aus `m360` On, Point und Slots wie geschrieben, bei MT 12 auch OMNI Out 7 und OMNI In 7. Nach dem Speichern sind die Inserts und Rack-Eingänge unverändert.
- Matrix und Stereo bieten die Punkte Pre Filter (30), Pre Proc (200), Pre Delay (80), Post Fader (110) und Post ON (120), MIX dieselben.
- On und Point eines Stereo-Masters ändert der Editor für L und R gemeinsam. Die Slots bleiben je Seite; eine Datei mit unterschiedlichen Werten in L und R lädt und speichert er unverändert.
- `m366` unterscheidet sich von `m365` nur im Projektzeitstempel und in den Speicher-Metadaten.
- Offen: ob eine Slot-Änderung im Editor die andere Stereo-Seite mitzieht. Ob sich Rack-Ausgänge von der Rack-Seite aus auf Output-Ports patchen lassen, wurde nicht geprüft (die Rack-Ansicht ließ sich im Hintergrund nicht öffnen).

## To Stereo am Bus: LCR, CSR, Follow (27. Dezember 2026)

DM7, DMXF V2.00, DM Editor 2.0.0, offline, Bedienung per Computer Use. Tools `get_to_stereo` und `apply_to_stereo`, Tests in `tests/test_to_stereo.py`. Basis ist `m366-ins-points-rt`.

| Datei | Inhalt |
| --- | --- |
| `m450-tostereo-lib` | Bibliotheksbau: MIX 1–3 und das Paar 9/10 in LCR mit CSR 0, 100, 35, 70; Follow-Bits an MIX 4–7 und 9/10 |
| `m451-tostereo-rt` | `m450` im Editor geladen und gespeichert |
| `m452-tostereo-pre` | wie `m450`, dazu Pre Fader an MIX 4–9 |
| `m453-tostereo-pre-rt` | `m452` im Editor geladen und gespeichert |

- Der Editor zeigt LCR, TO LCR (MIX 3 aus, sonst an) und CSR wie geschrieben.
- `m451` gegen `m450` und `m453` gegen `m452`: To Stereo aller 48 Busse unverändert, `Mixing` ohne Unterschied.
- Follow-Schalter zeigt der Editor nirgends an (To Stereo, Send, Bus Setup → Send Point (Output)); sie bleiben `experimental`.

## Delay Point und Delay-Scale am 27. Dezember 2026

DM7, DMXF V2.00, DM Editor 2.0.0, offline, Bedienung per Computer Use. `get_channel_input` / `apply_channel_input` (`delay_point`) und `get_delay_scale` / `apply_delay_scale`, Tests in `tests/test_channel_input.py`.

- **`m430-delaypt-probe`** (Editor, aus `m76-chproc-base`): Delay Point CH 1 Pre Filter, CH 2 Pre DYN1, CH 3 Post Fader, CH 9 Post Fader (CH 10 folgte). Rohwerte in `InputChannel[n]/Delay/Insert/Point`: 30, 60, 100 (Pre Fader, Werksstand), 110. Delay Point ist nur für Eingangskanäle wählbar, die Delay-Ansicht der Mix-Busse hat keine Auswahl.
- **`m431`–`m439`** (Editor, je einmal File → Save): `ConsoleSetup/Delay/Scale` meter 0, feet 1, sample 2, msec 3, frame 4; `Frame` 30 → 0, 29.97 → 2, 25 → 4, 24 → 5, 60 → 6, 59.94 → 7, 50 → 8. 1 und 3 hat der Editor nie geschrieben.
- **`m440-delaypt-lib`** (MCP-Server über stdio: Vorschau, anwenden, Rollback, erneut anwenden, `frame_rate` ohne `frame` abgelehnt, `save_show_as`, neu öffnen): CH 4 Pre Filter, 12,34 ms; CH 5 Pre DYN1; CH 7 Post Fader, 100 ms; CH 9/10 Pre DYN1; CH 12 Pre Filter; Scale frame 29.97. Der Editor zeigte nach „Load with System Setting“ genau diese Werte.
- **`m442-delaypt-rt-saved`** (Kopie von `m440`, im Editor geladen und gespeichert): außer `Project` und Speicher-Metadaten unverändert.
- **`m443-delaypt-gangoff`** (Editor): Gang an CH 9 aus, Delay Point CH 9 auf Post Fader. CH 10 folgte trotzdem. Die Bibliothek schreibt `delay_point` deshalb immer auf beide Kanäle eines Stereo-Paares.

Grenzen: Die Delay-Scale ist eine Anzeigeeinheit; die Tools rechnen immer in ms. Geprüft ist nur das Laden mit „Load with System Setting“.

## Anwender-Presets der Input-Kanäle (27. Dezember 2026)

DM7, DMXF V2.00, DM Editor 2.0.0, offline, Bedienung per Computer Use. Tools `list_input_presets`, `store_input_preset`, `recall_input_preset`, `rename_input_preset`, `delete_input_preset`; Tests in `tests/test_presets.py`.

**Format.** Jedes Preset liegt als eigener Eintrag `Lib/InCh/<UUID>.dm7p` im Showfile: `PresetInfo` (Titel, Kategorie, Quellkanal, Focus), `Mixing` (ein kompletter `InputChannel`-Block) und `Processing` (Head Amp des gepatchten OMNI-Eingangs). `PresetList/User/CHInput[0]/Info[n]` verweist für Nummer n+1 auf die Datei.

| Datei | Inhalt |
| --- | --- |
| `m460-preset-probe` | Editor, aus `m452`: Preset 1 aus CH 1 (All), Preset 2 aus CH 2 (EQ) |
| `m461-preset-src` | Bibliotheksbau: CH 5 deutlich verändert |
| `m462-preset-recalled` | Editor: CH 5 als Preset 3 „Snare Test“ (Kick) gespeichert, All auf CH 6 abgerufen |
| `m463-preset-recalled-focus` | Editor: Abruf EQ auf CH 7, DYN1 auf CH 8, DYN2 auf CH 9 |
| `m464-preset-lib` | Bibliotheksbau: Presets 4–7 gespeichert, 1 umbenannt, 2 gelöscht |
| `m465-preset-rt` | `m464` im Editor geladen, 4–7 auf CH 10, 11, 12, 9 abgerufen, gespeichert |
| `m466-preset-lib2` | Bibliotheksbau: weitere Abweichungen an CH 5, Presets 8–11 |
| `m467-preset-ref` | `m466` im Editor, 8–11 auf CH 3, 4, 8, 2 abgerufen, gespeichert |
| `m468-preset-recall-lib` | die vier Abrufe und ein Store durch die Bibliothek, aus `m466` |
| `m469-preset-recall-rt` | `m468` im Editor geladen und gespeichert |

- Store: Die Bibliothek erzeugt aus demselben Kanal denselben Preset-Inhalt wie der Editor (bis auf Speicher-ID und Titel).
- Recall: Acht Abrufe (All, EQ, DYN1, DYN2) ergeben byte-gleiche `InputChannel`-Blöcke und Head Amps wie im Editor.
- Der Editor zeigt die von der Bibliothek geschriebenen, umbenannten und gelöschten Presets richtig an und behält sie beim Speichern.
- Ein Abruf mit All lässt Label, Input-Patch und Automixer des Zielkanals stehen.
- Der Focus gehört zum Preset und lässt sich im Editor später in der Library ändern.

Grenzen (Stand dieser Reihe; Stereo-Paare siehe unten): Eingangskanäle ohne Channel-Link, Patch A auf OMNI (Store, Abruf mit All), Bank A. Kombinierter Focus beim Abruf bleibt `experimental`. Der Abruf wird abgelehnt, wenn sich das Preset in einem Wert vom Kanal unterscheidet, dessen Verhalten nicht belegt ist. Die Titellänge ist vorsorglich auf 16 Zeichen begrenzt. Presets anderer Libraries sind offen.

## Sends und Bus Setup: Rückwege und Stereo-Paare (27. Dezember 2026)

DM7, DMXF V2.00, DM Editor 2.0.0, offline, Bedienung per Computer Use.

| Dateien | Inhalt |
|---|---|
| `m400`, `m410` | Ausgang von der Bibliothek (MX3/4 stereo, MX5/6 Fixed, MX7/8 stereo mit Pan Link, MT3/4 stereo) und Kontrolle nach Speichern: kein Feld anders |
| `m411` … `m414` | im Editor je ein Rückweg: MX3/4 Mono x2, MX5/6 Vari, MX7/8 Pan Link aus, MT3/4 Mono x2 |
| `m417` | Send-Pegel −70,00, −70,01, −96 und −138 dB angezeigt und unverändert gespeichert |
| `m421` | Send-Pan und Abgriffe auf MX11, MX47 und MT3 (Bibliothek), angezeigt und gespeichert |
| `m422`, `m423` | auf MT3 im Editor Pre, On und Pegel geändert: der Editor schreibt MT3 und MT4, auch bei Sends von MX13 und ST A |
| `m424`, `m425` | Bibliotheksdatei mit allen Rückwegen und gekoppelten Matrix-Sends; nach Laden und Speichern kein Feld anders |

Nicht geprüft: Mix Minus (im Editor ohne Broadcast Package gesperrt), Pan Link auf Matrix-Paaren.

## Anwender-Presets für Stereo-Paare (27. Dezember 2026)

DM7, DMXF V2.00, DM Editor 2.0.0, offline, Bedienung per Computer Use. Dieselben Tools, Tests in `tests/test_presets_stereo.py`.

**Format.** Ein Stereo-Preset hat `PresetType` STEREO, `IncludedChNum` 2, beide Quellkanäle in `Ch` und wiederholt die Abschnitte `Mixing` und `Processing` für den rechten Kanal. `PresetOption` ist `[+48V]`, sobald an einem gespeicherten Head Amp Phantomspeisung an ist, auch bei Mono.

| Datei | Inhalt |
| --- | --- |
| `m470-stpreset-src` | Bibliotheksbau: Paar 9/10 mit abweichenden Werten, 48V links |
| `m471-stpreset-stored` | Editor: Paar 9/10 als Preset 11 gespeichert |
| `m472-stpreset-targets` | Bibliotheksbau: Ziel-Paare 3/4, 7/8, 11/12, Paar 13/14 (48V nur rechts), CH 5 mono mit 48V |
| `m473-stpreset-recalled` | Editor: All auf 11/12, DYN1 und DYN2 auf 7/8, Preset 9 (13/14) und 10 (CH 5) gespeichert |
| `m474-stpreset-eq` | Editor: wie `m473`, Focus von Preset 11 auf EQ |
| `m475-stpreset-eq-saved` | Editor: EQ-Abruf auf 3/4 |
| `m476-stpreset-lib` | Bibliotheksbau: Abrufe, Store von 7/8, CH 5 und 13/14, Umbenennen, Löschen |
| `m477-stpreset-lib-rt` | `m476` im Editor geladen und gespeichert |

- Store: Für Paar und Mono erzeugt die Bibliothek denselben Preset-Inhalt wie der Editor.
- Recall: All, EQ, DYN1 und DYN2 auf ein Paar ergeben byte-gleiche Kanalblöcke wie im Editor.
- Der Editor zeigt die von der Bibliothek geschriebenen Presets richtig an; Speichern ändert weder Presets noch Kanäle.
- Behoben: Das Store der Bibliothek hatte bei 48V die Kennzeichnung `[+48V]` nicht gesetzt.

Grenzen: Der Editor erlaubt auch Stereo-Preset auf Mono-Kanal und Mono-Preset auf ein Paar. Beides ist nicht nachgebildet und wird abgelehnt. Dabei änderte der Editor beim Mono-Preset auf 13/14 unter anderem Gain- und Delay-Gang des Paars.

## Anwender-Presets für PEQ und FX (27. Dezember 2026)

DM7, DMXF V2.00, DM Editor 2.0.0, offline, Bedienung per Computer Use. Tools `list_rack_presets`, `store_rack_preset`, `recall_rack_preset`, `rename_rack_preset`, `delete_rack_preset`, Tests in `tests/test_rack_presets.py`.

**Format.** `PresetList/User/PEQ` und `.../FX` führen die Dateinamen je Nummer, jedes Preset ist ein Eintrag `Lib/PEQ/<UUID>.dm7p` oder `Lib/FX/<UUID>.dm7p`. `PresetType` ist der Modulname (`8BandPEQ`, `Echo`, `Rev. HD Hall`), `Category1` ist `FX`. Ein PEQ-Preset enthält die Blöcke HPF, LPF, PEQ und NotchFilter einer Seite, ein FX-Preset den Block `FX[i]` des Slots. Anders als bei Input-Presets merkt sich der Editor keine zuletzt benutzte Nummer.

| Datei | Inhalt |
| --- | --- |
| `m478-peqfx-src` | Bibliotheksbau: 8BandPEQ mit Werten, FX 1–4 (Echo, Mono Delay, Echo, Symphonic) |
| `m479-peqfx-stored` | Editor: EQ 1A und FX 1 als Preset 1 gespeichert, PEQ-Preset auf EQ 4A abgerufen |
| `m480-peqfx-recalled` | Editor: Echo-Preset auf FX 3 (Echo) und FX 4 (Symphonic) abgerufen |
| `m481-peqfx-lib` | Bibliotheksbau: weitere Presets, Abrufe, HD Hall in FX 5, Bypass und Mix-Balance an FX 1 |
| `m482-peqfx-one` | Bibliotheksbau: Löschen und neu Speichern auf Nummer 1 |
| `m483-peqfx-rt` | Editor: `m482` geladen, FX-Preset 1 auf FX 3 und PEQ-Preset 1 auf EQ 5A abgerufen, gespeichert |

- Store: Der Editor zeigt die von der Bibliothek geschriebenen Presets mit Titel und Typ richtig an; sein Speichern ändert die Preset-Inhalte nicht.
- Store im Editor ändert zusätzlich nur `EditFlag`, bei FX außerdem den Library-Namen des Slots. So macht es auch die Bibliothek.
- Recall PEQ: Seite A nach dem Abruf in Editor und Bibliothek byte-gleich. On/Off der Seite bleibt.
- Recall FX: Modul, Werte, Library-Name und Mix-Balance kommen aus dem Preset, Bypass des Slots bleibt. Ein Abruf tauscht auch ein anderes Modul gleicher Breite (Symphonic gegen Echo).

Grenzen: GEQ-Presets sind nicht gebaut. Abrufe mit abweichender Tempo-Zuordnung, auf leere Slots oder auf Module anderer Breite sind ungeprüft und werden abgelehnt. Die Kanalnummer im Preset (`Ch`) ist bei Quellen außer Slot 1 nicht am Editor geprüft.

## Sub In und Talkback als Ausgangsquelle (27. Dezember 2026)

DM7, DMXF V2.00, DM Editor 2.0.0, offline, Bedienung per Computer Use. Tools `get_sub_in`, `apply_sub_in`, `apply_output_patches`. Test: `tests/test_sub_in.py`.

| Fixture | Inhalt |
|---|---|
| `m500-patchrest-work` | Kopie von `m220-patch-base`; im Editor Sub In von MX 1 auf OMNI 5 und OMNI Out 1 auf TB gepatcht, gespeichert |
| `m501-patchrest-probe` | Sonde mit Sub-In-Quellen, Dämpfungen an und jenseits der Grenzen und TB-Codes |
| `m502-patchrest-lib` | von der Bibliothek auf `m220-patch-base` geschrieben |
| `m503-patchrest-rt` | Kopie von `m502`, im Editor geladen und gespeichert |

- PATCH hat den Reiter **Sub In** mit den Zeilen MX 1–48, MT 1–12, ST A/B L/R und CUE A/B L/R. Der Quellendialog bietet OMNI (mit AES), DANTE, USB und PY Slot.
- Dämpfung: Rohwert in 0,01 dB. `m501` mit −32768 und 32767 zeigt der Editor als −96,0 und +24,0.
- Talkback: der Ausgangs-Dialog bietet genau eine Quelle „TB“, der Editor schreibt `0x5600000`. Auch `0x5600001` zeigt er als „TB“; dieser Code wird nicht erzeugt.
- In `m503` abgelesen: MX 48, MT 1, MT 12, ST A/B L/R und CUE A/B L/R wie geschrieben. `compare_shows` gegen `m502` findet nur Speicher-Metadaten und `Project`/`mms_values`.
- Oszillator und Phones bietet der Ausgangs-Dialog nicht an. Eine eigene Kaskaden-Seite hat das Patch-Fenster nicht.

## Bedienoberfläche am 27. und 28. Dezember 2026

DM7, DMXF V2.00, DM Editor 2.0.0, offline, Bedienung per Computer Use (Setup → User Setup). Tests in `tests/test_user_keys.py` und `tests/test_custom_faders.py`.

- **`m510-surface-lib`** (Bibliothek): Knobs Bank 4 A–D, Encoder Mode 1 auf „No Assign“, DM7-Control-Tasten D1, D12, E1, F2 und Knob 1, Main A–D und Plus-One. Mit „Load with System Setting“ geladen zeigte der Editor Knobs, Encoder, Tasten, Knob und Main A–D wie geschrieben. Die Bänke 1–3 der Knobs und die Encoderliste waren unverändert. Plus-One und die eigene Knob-Beschriftung zeigt der Editor offline nicht.
- **`m511-surface-editor`** (`m510` im Editor, danach Send Main, Selected CH, S.MON, I.MAIN und I.REV auf Bay L, L1, Reihe C gelegt und mit File → Save gespeichert): daraus stammen die fünf Codes. Knobs, Encoder, Tasten, Main und Plus-One sind gegenüber `m510` unverändert.
- **`m512-surface-kinds-lib`** (Bibliothek, aus `m511`): die fünf neuen Arten in umgekehrter Reihenfolge auf Reihe D. Der Editor zeigte sie so an. **`m513-surface-kinds-rt`** ist die gespeicherte Datei nach File → Save.

## DM Editor 2.0.2 am 28. Dezember 2026

DM7, DM Editor 2.0.2 auf macOS, offline, Bedienung per Computer Use, jeweils **Load with System Setting** und File → Save. 2.0.2 schreibt den Header `56 02 02 00` (V2.02). Alle Abschnittslayouts stimmen mit der V2.00-Referenz überein (`compat`).

Sechs von der Bibliothek erzeugte V2.00-Shows wurden geladen und zurückgespeichert: `m105-probeshow-fix`, `m180-rest-lib`, `m320-scnx-lib`, `m365-ins-points-lib`, `m481-peqfx-lib`, `m512-surface-kinds-lib`. Der Editor zeigte keine Fehlermeldung. Alle inneren Einträge stimmen bis auf Versionsbyte und Save-ID mit der Bibliotheksausgabe überein. Außen unterscheiden sich nur diese Metadaten, der Projektzeitstempel und bei Library-Dateien Reihenfolge und Kompression der Einträge.

Gegenprobe mit einer V2.02-Datei: Der MCP-Server öffnete die sechs gespeicherten Dateien und las sie mit 26 Lese-Tools ohne Fehler. In der V2.02-Fassung von `m105` änderte er Name, Fader, Pan, Gain, Polarität, Kanal-EQ, Dynamics, Send, Bus-Name, DCA-Zuweisung und FX-Slot und speicherte eine neue Szene (`v202-server-edit`). Der Editor 2.0.2 lud die Datei, zeigte die Szene und den neuen Kanalnamen und speicherte sie mit unverändertem Inhalt zurück.

**Abnahmegrenzen.** Stichprobe, nicht jede Schreibfunktion wurde einzeln wiederholt. Plugin-Panels wurden unter 2.0.2 nicht geöffnet; ob REV-X, OpenDeck, Auto Synth und Ens. Detune den Editor 2.0.2 noch beenden, ist offen.

## DM7 Compact am 28. Dezember 2026

DM Editor 2.0.2 auf dem Mac, Mixer-Typ im Startfenster gewählt. Eine DM7-Testshow, als DM7 Compact geladen und gespeichert, unterscheidet sich in den verglichenen Schema-Feldern nur in `ProductSubName` (`DM7C`) der gespeicherten Szenen; die Sektionen behalten die DM7-Größen. DM5 und DM5 Compact (`ProductName` `DM5`) nutzen dieselben Layouts (siehe eigenen Abschnitt).

Roundtrip: `m600-compact-lib` (vom Server erzeugt: Kanal 71/72 mit Name, Farbe, Fader, Patch, Polarität, Gain, Delay, EQ, Send, To Stereo, DCA und Gate, Bus 48, Premium Rack, FX, Custom Fader Bay C, OMNI- und AES-Ausgang, Recall Safe, Szene, Anwender-Preset) im Editor als DM7 Compact geladen und gespeichert (`m601-compact-rt`). Sichtprüfung von CH72 passte. Der Vergleich aller Schema-Felder zeigt nur drei Abweichungen in `ConsoleSetup` (ausgewählter Kanal und Fader-Bank im Editor).

Grenzen: Die Port-Grenzen (16 OMNI-Eingänge, kein AES-Eingang, AES-Ausgang 1–2, keine Bay L) stammen aus dem Handbuch DM7 / DM7 Compact. Am Pult ist nichts geprüft. Stand nach der Abdeckungsreihe: siehe „Abdeckungsreihe für die drei Modelle“.

## DM5 und DM5 Compact am 28. Dezember 2026

Grenzen im DM Editor 2.0.2 abgelesen, Mixer-Typ DM5 und DM5 Compact: 60 bzw. 48 Input-Kanäle, 24 Mix, 12 Matrix, 12 DCA, OMNI-Eingänge 32 bzw. 16, OMNI-Ausgänge 16, Dante 64, kein AES, Custom Fader mit Bay L und C (DM5) bzw. nur Bay C (DM5 Compact), 24 EQ-Racks. Das Premium Rack meldet „PY-DSP card required“.

Roundtrips: `m610-dm5c-lib` und `m611-dm5-lib` (vom Server aus einer als DM5 Compact bzw. DM5 gespeicherten Testshow erzeugt: letzter und vorletzter Kanal mit Name, Farbe, Fader, Patch, Polarität, Gain, Delay, EQ, Send, To Stereo, DCA und Gate, Bus 24, FX, Custom Fader, OMNI- und Dante-Ausgang, Recall Safe, Szene mit Fade, Anwender-Preset) im Editor geladen, der letzte Kanal per Sichtprüfung kontrolliert und mit File > Save zurückgespeichert. Der Vergleich aller Schema-Felder zeigt nur Abweichungen in `ConsoleSetup` in `Setup` (ausgewählter Kanal, Fader-Bank, Meter-Anzeige im Editor). Current, Szenen, Preset und Listen sind gleich.

Am Pult ist nichts geprüft. Stand nach der Abdeckungsreihe: siehe unten.

## Abdeckungsreihe für die drei Modelle am 28. Dezember 2026

Ziel: DM7 Compact, DM5 und DM5 Compact nach derselben Regel wie den DM7 als `confirmed` führen. Jedes Schreibwerkzeug lief je Modell mindestens einmal, mit den Grenzwerten des Modells (letzter Kanal, letzter Mix, Matrix 12, letzter DCA, höchste Ports). Alle FX-Module außer REV-X wurden eingesetzt und ihre Parameter gesetzt. Beim DM7 Compact zusätzlich alle Premium-Module außer REV-X und OpenDeck samt Parametern, Bypass und Key In.

17 Dateien: `m700`–`m704`, `m710`, `m711` (DM7 Compact), `m800`–`m804` (DM5), `m850`–`m854` (DM5 Compact). Jede im DM Editor 2.0.2 im passenden Mixer-Typ mit „Load with System Setting“ geladen und mit File > Save zurückgespeichert, kein Absturz. Im Vergleich aller Schema-Felder fehlt kein Eintrag. Abweichungen gibt es nur in der vierten Zeile der Tap-Tempo-Tastenbeschriftung: Der Editor führt den abgeleiteten Text („120 BPM“) auf das gesetzte Tempo nach.

Im Editor als DM7 Compact nachgesehen: Eingangspatch mit OMNI 1–16 ohne AES, Ausgangsports OMNI 1–16 und AES 1–2, Fenstertitel „BAY C“.

Gefunden und behoben: `apply_bus_setup` brach bei DM7 Compact und DM5 ab, weil es auch die Sends der Kanäle schreiben wollte, die das Modell nicht hat.

Grenzen: Die Aussage gilt für DM Editor 2.0.2. Nichts ist am Pult geprüft. Was beim DM7 `experimental` ist, bleibt es auch hier. Das Premium Rack eines DM5 wird weiterhin nicht geschrieben.

## DM7 vollständig mit DM Editor 2.0.2 am 29. Dezember 2026

Dieselbe Abdeckungsreihe wie für die drei anderen Modelle, jetzt für den DM7: 7 Dateien `m900` (alle Schreibwerkzeuge mit Grenzwerten), `m901`–`m904` (alle FX-Module außer REV-X mit Parametern), `m910`, `m911` (alle Premium-Module außer REV-X und OpenDeck mit Parametern, Bypass und Key In). Jede im DM Editor 2.0.2 mit „Load with System Setting“ geladen und mit File > Save zurückgespeichert, kein Absturz. Im Vergleich aller Schema-Felder fehlt kein Eintrag, Abweichungen gibt es nur in der nachgeführten Tap-Tempo-Tastenbeschriftung. Damit entfällt die Einschränkung „Stichprobe“ aus dem Abschnitt zu 2.0.2. Plugin-Panels wurden dabei nicht geöffnet.

## Echtes Pult

Laut Maintainer wurde eine mit dem Server gebaute Show auf ein DM7 geladen und ohne Probleme benutzt. Das ist eine Show aus der Praxis, keine Prüfung einzelner Funktionen; an den Status `confirmed`/`experimental` ändert sie nichts.


## Dugan Automixer am 1. Januar 2027

DM Editor 2.0.2, DM7, offline, Bedienung per Computer Use. Tools `get_automixer` und `apply_automixer`, Tests in `tests/test_automixer.py`. Die Automixer-Seite öffnet sich über das Automixer-Symbol in der Selected Channel View.

| Datei | Inhalt |
| --- | --- |
| `m600-am-base` | Ausgangsdatei (Kopie von `m220-patch-base`) |
| `m601-am-probe` | im Editor: CH 1, 5 und 11 auf Slot 1–3, Gruppe, Override, Modus, Gewichte −100 und +15 dB, Preset, Mute der Gruppe a, Override der Gruppe b, Anzeige „input“ |
| `m602-am-preset` | im Editor: Slot 5 auf Gruppe e, Slot 6 auf −9 dB, Master-Preset der Gruppe a |
| `m603-am-lib` | von der Bibliothek geschrieben (aus `m600`, CH 7/8 gepaart): Slots 1–5, 13 und 64, Master c, d und e, Anzeige „output“ |
| `m604-am-rt` | `m603` im Editor geladen, CH 8 auf Slot 6, CH 6 auf den belegten Slot 5, gespeichert |
| `m605-am-rt2` | im Editor: Master-Preset der Gruppe c, Slot 5 geleert, gespeichert |

Befunde: `InputChannel[n]/Automixer/Assign` trägt die Slotnummer (0 = keine). Ein Kanal sitzt in höchstens einem Slot, der Editor fragt vor dem Umsetzen nach. Gruppe 0–4 = a–e, Modus 0 = manual, 1 = auto, 2 = mute, Gewicht in Schritten von 0,5 dB. Master-Override und -Mute stehen in `Setup` und ändern die Modi der Slots nicht. Das Master-Preset schreibt das Preset jedes Slots der Gruppe in dessen Modus und schaltet Override und Mute der Gruppe aus. Die Kanäle eines Stereo-Paares werden einzeln zugewiesen.

Die von der Bibliothek geschriebene Datei wurde vom Editor vollständig angezeigt. Nach dem Zurückspeichern unterschieden sich nur die dort geänderten Zuweisungen und das EditFlag der Szene. Offen an diesem Tag: die anderen Modelle (siehe unten), die Reset-Taste und die Wirkung am Pult.

Nachtrag DM7 Compact, DM5 und DM5 Compact, gleicher Editor, offline. Je Modell Ausgangsdatei, Probe im Editor, von `apply_automixer` geschriebene Datei und zurückgespeicherte Datei (`base`, `probe`, `lib`, `rt`): `m620`–`m623` (DM7 Compact), `m630`–`m633` (DM5), `m640`–`m643` (DM5 Compact).

| Modell | Slots im Editor | Gruppen | höchster Eingang |
| --- | --- | --- | --- |
| DM7 Compact | 64 (angesehen: 1–3, 13, 64) | a–e | CH 72 |
| DM5 | 12 | a–e | CH 60 |
| DM5 Compact | 12 | a–e | CH 48 |

Nach dem Zurückspeichern war der Automixer bei allen drei Modellen identisch; der Dateivergleich zeigte außer Speicher-Metadaten nur den Projekt-Zeitstempel. Auf DM5 und DM5 Compact behält der Editor auch beschriebene Slots 13 und 64, zeigt sie aber nicht an. Deshalb schreibt der Server dort nur Slot 1–12; ein Kanal in einem höheren Slot wird als `hidden` gemeldet und lässt sich herausnehmen.

## Gesperrte Szenenabrufe (2. Januar 2027)

DM7, DM Editor 2.0.2, offline, Bedienung per Computer Use. Tests in `tests/test_recall_rest.py`. Die Bibliothek hat die Testdateien aus `m260` erzeugt: Stand A als Szene 3.00 „REST“, Stand B in Current (OMNI-Ausgänge 5/6, Vorverstärker OMNI 20–22, Tempo 1–4, HPF in GEQ 2 und 3, Faderbänke, Custom-Fader-Bank L1, Bus-Typ MX5/6). Jede wurde im Editor geladen, die Szene abgerufen und gespeichert (`-rt`).

| Datei | Schalter | Abgerufene Szene |
| --- | --- | --- |
| `m710-rest-plain` | keine | 3.00 |
| `m711-rest-focus1`, `m713-rest-safe1` | Focus bzw. Recall Safe: Port to Port Patch, Custom Fader Bank, GEQ 2 Seite A, MX5/6, Tap Tempo 1 und 2 | 3.00 |
| `m712-rest-focus2`, `m714-rest-safe2` | Focus bzw. Recall Safe: Port to Port HA, GEQ 3 Seite B, Tap Tempo 3 | 3.00 |
| `m715-rest-alloc` | „Rack Allocation“ nicht safe | 1.00 |
| `m720-rest-bank-off` | „Fader Bank“ nicht safe | 3.00 |
| `m721-rest-bank-focus-off` | wie `m720`, Focus mit „Fader Bank Select L“ (im Editor gesetzt) | 3.00 |

`recall_scene` liefert für alle acht Fälle in Mixing, Processing, FX und Premium Rack dieselben Bytes wie der Editor. Auch `m346` („Rack Allocation“ nicht safe mit geschützten Racks) stimmt in FX und Premium Rack, in den übrigen Abschnitten bis auf den oben beschriebenen Sitzungszustand an Mix 1.

- Custom Fader Bank, Port to Port Patch, Port to Port HA, Tap Tempo 1–4, Mix-Bus-Typ und eine einzelne GEQ-Seite verhalten sich wie die übrigen Objekte: Focus übernimmt nur das Eingeschaltete, Recall Safe behält es.
- Port to Port Patch betrifft die Ausgangsports, deren Quelle in Current ein Eingangsport ist.
- Ohne „Rack Allocation“ safe werden Rack-Typen und Insert-Quellenpatches mit abgerufen.
- Die gewählten Faderbänke übernimmt der Editor offline in keinem Fall, auch nicht ohne „Fader Bank“ safe oder mit „Fader Bank Select“ im Focus. Wie sich ein Pult verhält, ist nicht geprüft.
- „Fader Bank Select L/C“ in der Focus-Ansicht schreibt `Focus/Console/Course/FaderBank/SelectedBank`, nicht den Schalter, den `set_focus` mit `fader_bank` setzt.

Weiter gesperrt, weil kein Editor-Abruf es gezeigt hat: nur eine Seite eines Premium-Racks, der fünfte Tap-Tempo-Eintrag, Focus ohne „Rack Allocation“ safe, ein geschütztes FX- oder Premium-Rack mit gleichem Modul und anderem Inhalt ohne „Rack Allocation“, ein anderer Signaltyp beim Bus-Typ, ein Port-to-Port-Patch nur in der Szene, abweichende Vorverstärker an AES- oder Remote-Ports bei Port HA und abweichende DM7-Control-Fader bei Custom Fader Bank.
