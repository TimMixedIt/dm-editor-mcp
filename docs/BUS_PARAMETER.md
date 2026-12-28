# Mix-Bus-, Matrix- und Stereo-Master-Parameter

Stand 21. Dezember 2026, Branch `bus-params`. Tools `get_buses`, `apply_buses`, `get_bus_eq`, `apply_bus_eq` mit `target` = `bus` (MX1 bis 48), `matrix` (MT1 bis 12) oder `stereo` (1 = ST A, 2 = ST B); Module `dm_editor_mcp/bus.py` und `channel_eq.py` (mit `scope="bus"`). Belegt mit DM Editor 2.0.0, DM7, DMXF V2.00. Reihe `m35`–`m37` in `fixtures/local` (nicht im Git).

## Aufbau (`Mixing/Mix[n]`)

| Feld | Bedeutung | Stand |
| --- | --- | --- |
| `Label/Name` | Name, 1 bis 8 ASCII-Zeichen | bestätigt (m35, m36) |
| `Fader/Level` | 0,01 dB, −32768 = −∞ | bestätigt |
| `Fader/On` | Bus ein (Reiter „Fader“ im Editor) | bestätigt (MX9 aus) |
| `Delay/On`, `Delay/Time` | Mikrosekunden, 100000 = 100 ms; Editor-Maximum 1000 ms | bestätigt |
| `Proc/EQDynOrder` | 0 = EQ > DYN1, 1 = DYN1 > EQ | bestätigt |
| `PEQ/Select`, `PEQ/Bank[0/1]` | aktive Bank, Bank A und B | bestätigt |
| `PEQ/Bank[i]/Band[0..7]` | acht Bänder: `Frequency` 0,1 Hz, `Gain` 0,01 dB, `Q` 0,001, `Bypass` | bestätigt |
| `LowShelving`, `HighShelving` | Band 1 und Band 8 können Shelving sein, Werksstand aus (anders als beim Kanal) | bestätigt |
| `Bank[i]/Attenuator`, `Type`, `On`, `HPF[i]`, `LPF[i]` | wie beim Kanal-EQ, siehe `KANAL_EQ.md` | bestätigt |

## Grenzen

Gleich wie beim Kanal-EQ (Gain ±18 dB, Q 0,1 bis 16, 20 Hz bis 20 kHz, Shelving-Q 0,1 bis 10, Attenuator −30 bis 0 dB). Fader −70 bis +10 dB oder `"-inf"`. Delay 0 bis 1000 ms. Der Editor zeigt Werte außerhalb begrenzt an, speichert sie aber unverändert (m36 → m37, z. B. 5000 ms Delay). Die Tools erzwingen die Grenzen selbst.

## Abnahme

- `m35-bus` (im Editor erzeugt): MX1 mit Bank-A-EQ über Band 1 bis 8, ATT, HPF, LPF, Bank B (SMOOTH, Band 8), Order DYN1 > EQ, Fader −6 dB, Delay 23,28 ms, MX2 heißt „Wedge 1“. Die Tools reproduzieren die 21 Feldänderungen ohne Abweichung (`tests/test_bus.py`).
- `m36-bus-lib` (Bibliothek): EQ-Extremwerte an MX3 (LEGACY, Shelving an Band 1 und 8, ATT −30), Delay 100/2000/5000 ms, Fader +10, −∞, −12,5 mit ON aus, 8-Zeichen-Name, Bank B/AGGRESSIVE/EQ aus an MX12. Der Editor zeigte alles korrekt (Delay bei 1000 ms begrenzt).
- `m37-bus-rt` (Editor-Roundtrip von `m36`): kein Byte im Mixing-Abschnitt geändert.

Damit gelten die Felder oben als `confirmed` (Regex-Einträge in `CONFIRMED_AREAS`, Name/Fader/Delay/Order nur mit den genannten Feldern).

## Matrizen und Stereo-Master (m38 bis m40)

Matrizen (`Matrix[0..11]`) haben dieselben Felder und dieselbe Skala wie die Busse. Stereo-Master liegen als je ein L- und ein R-Eintrag vor (`Stereo[0]`/`[1]` = ST A, `[2]`/`[3]` = ST B); der Editor hält beide gleich (EQ, Name, Fader, Delay, Balance), die Tools schreiben deshalb immer beide. Zusätzlich gilt:

- `Out/Balance` gibt es nur beim Stereo-Master (Matrizen zeigen im Editor keine). Rohwert −15 zeigt L15, 100 wird bei R63 begrenzt; die Tools erlauben −63 bis 63 (L63 selbst nicht gesehen).
- `m38-mtx` (im Editor erzeugt): MT1 mit Name „Mtx A“, EQ, HPF, Order, Delay (an), MT2 aus, ST A Band 2, ST B Band 3, Fader −30, Delay 11,64 ms, Balance R15. Die Tools reproduzieren die 19 Feldänderungen ohne Abweichung. Der Editor-Versuch, den Matrix-Fader per Pfeiltaste zu setzen, schlug fehl; die Fader-Skala der Matrizen ist über `m39` bestätigt.
- `m39-mtx-lib` (Bibliothek): Matrix-Fader +10/−12,5/−∞ und aus, 8-Zeichen-Name, Delay, EQ-Extremwerte (LEGACY, Shelving, Q 16, ATT −30, LPF), Bank B; ST A „Main“ mit Fader +10, Delay 500 ms, EQ-Extremwerte, ST B Fader −70, SMOOTH, Bank B. Der Editor zeigte alles korrekt.
- `m40-mtx-rt` (Editor-Roundtrip von `m39`): kein Byte im Mixing-Abschnitt geändert.

## Nicht geprüft

`BusType` (VARI/FIXED), Bus-Paarung und Panorama, `ToMatrix` und `ToStereo` der Busse, Dynamics, Insert, MixMinus, Sub-In, Delay-Skala (der Editor zeigte „meter“, die Datei ist unabhängig davon), Bank C und D, Szenenverhalten, Bus→Matrix-Sends (`Mix/ToMatrix`, `Stereo/ToMatrix`), Dynamics, Insert.

## Farbe und Icon (m53, m54)

`Label/Color` und `Label/Icon` nehmen dieselben Werte wie bei den Eingangskanälen (Liste in `get_capabilities`, aus `channel.py`; `SkyBlue` und `Pink` zeigt der Editor als Cyan und Magenta). Geprüft an MX1 bis 3 und 48, MT1 und 12, ST A und ST B (beide L/R-Einträge) sowie DCA1, 2 und 24: Der Editor zeigt Farbbalken und Icon korrekt, der Roundtrip `m54-color-rt` ändert kein Byte im Mixing-Abschnitt. Mute-Gruppen haben in der Datei keine Farbe.

## Mono von ST B (m61 bis m63)

Laut DM7-Referenzhandbuch („ST Mode and LCR Mode“) lässt sich nur STEREO B auf MONO stellen; dann liegt auf L und R von ST B dasselbe Signal (für den LCR-Modus nötig). Im Editor: ST B auswählen, unten links in der Kanalansicht das Feld STEREO/MONO. ST A hat kein solches Feld. In der Datei setzt MONO `Stereo[2]/Mono` und `Stereo[3]/Mono` auf 1 (sonst nichts im Mixing-Abschnitt, `m61-mono` gegen `01-base`). `apply_buses` mit `target="stereo"` nimmt `mono` nur für Nummer 2 und schreibt beide Einträge. Die Bibliotheksdatei `m62-mono-lib` gleicht `m61` im Mixing-Abschnitt, der Editor zeigt MONO, der Roundtrip `m63-mono-rt` ändert kein Byte im Mixing-Abschnitt. Nicht geprüft: das Zusammenspiel mit dem LCR-Modus der Eingänge.
