# Build-Workflow

## 0. Vorbereitung
- Aktuellen Editor-Stand als Backup sichern (z. B. "Backup Editor-Stand JJJJ-MM-TT.dmxf").
- Ausgangsfile laden, sofort unter neuem Namen speichern ("<Band> - Band Setup.dmxf"). Original bleibt unangetastet.
- Beim Laden "with System Setting" wählen, wenn Bus Setup/User Keys mitkommen sollen.

## 1. Planung (vor dem ersten Klick)
- Kanalliste mit Gruppen, Farben, Namen (max. Zeichenlänge beachten, kurze Namen wie "SnareTop", "Voc SR").
- Busplan: Gruppen-Busse ab MX1 (Stereo-Paare), FX-Sends auf den letzten MX (MX45–48). Ein freies MX als Reserve/Key-Bus einplanen.
- Rack-Budget durchrechnen (64 Units) und Slots zuordnen.
- Key-In-Konflikte prüfen (Insert-Ausgang nur ein Ziel).

## 2. Bus Setup
- Signal Type (Stereo/Mono x2) und Bus Type (Fixed für Gruppen, Vari für FX-Sends) setzen.
- Busse benennen, färben, Gruppen-Busse auf ST A, FX-Send-Busse nicht auf ST.

## 3. Kanäle
- Namen und Farben (File › Channel List).
- Stereo-Paare koppeln (Keys L/R, SPD-SX L/R, OH).
- ST A der Eingänge aus (Signal läuft über die Gruppen), Zustand vorher lesen.
- Routing auf die Gruppen-Busse einschalten.

## 4. Processing
- HPF/EQ pro Kanal, dann Dyn1/Dyn2.
- Premium-Rack mounten, Inserts patchen, **Insert ON** auf jedem betroffenen Kanal/Bus.
- Bus-Processing (BussComp, DynEQ).

## 5. FX
- FX mounten (Reverbs auf ungerade Slots), Eingänge von MX45–48, Ausgänge auf freie Input-Kanäle.
- Returns benennen, pannen, auf ST A, Fader −∞.
- Sends setzen.
- Delay: Tempo 1 + Sync, User Key mit Tap Tempo.

## 6. Sidechain
- Key-Bus (freier MX, Fixed, nicht auf ST) anlegen, Key-Quelle drauf.
- DynEQ auf den Zielbussen, Key-In = Key-Bus, Band auf EXT.

## 7. DCAs
- Pro Gruppe eine DCA inkl. FX-Returns, benennen und färben wie die Gruppe.

## 8. Abschluss-Checkliste
- [ ] Alle Inserts ON, wo ein Plugin hängt
- [ ] Keine Rest-Sends nach Bus-Pairing (Send-Seite jedes Kanals kontrollieren)
- [ ] Keine Rest-HPF/Dynamics auf Bussen
- [ ] Input-Fader −∞, Busfader 0 dB
- [ ] FX-Send-Busse nicht auf ST
- [ ] Datei gespeichert, Änderungsdatum geprüft
- [ ] Zusammenfassung inkl. Abweichungen und offline nicht prüfbarer Werte
