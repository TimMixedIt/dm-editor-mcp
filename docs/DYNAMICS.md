# Dynamics

Stand 21. Dezember 2026, Branch `dynamics-fet` (baut auf `dynamics` auf). Tools `get_dynamics` und `apply_dynamics`, Modul `dm_editor_mcp/dynamics.py`. Belegt mit DM Editor 2.0.0, DM7, DMXF V2.00. Reihe `m44`–`m52` in `fixtures/local` (nicht im Git).

## Aufbau

Eingangskanäle haben zwei Dynamics (`InputChannel[n]/Dynamics[0/1]`, im Editor DYN1 und DYN2), Busse, Matrizen und Stereo-Master je eine (`Mix[n]/Dynamics`, `Matrix[n]/…`, `Stereo[2n]` und `[2n+1]` als L/R-Paar, beide werden geschrieben). Jede Dynamics hat vier Bänke (Editor: A und B) mit `On`, `Type` (Text), `MixBalance` (0 bis 100) und zehn Rohparametern `Parameter[0..9]/Value`. Die Bedeutung der Rohparameter hängt vom Typ ab. `Dynamics/Select` ist die aktive Bank (0 = A, 1 = B). Werksstand: Gate auf DYN1, Comp 260 sonst.

| Editor-Name | Typ-String in der Datei | Rohreihenfolge (Einheit) |
| --- | --- | --- |
| Gate | `GATE` | Threshold (0,01 dB), Attack (ms), Range (0,01 dB, −32768 = −∞), Hold (µs), Decay (µs) |
| Ducking | `DUCKING` | wie Gate |
| Legacy Comp | `PM Comp` | Threshold (0,01 dB), Attack (ms), Release (µs), Ratio (0,1; 255 = ∞), Knee (0 = Hard bis 5), OutGain (0,01 dB) |
| Expander | `EXPANDER` | wie Legacy Comp |
| Comp 260 | `Classic Comp` | Threshold (0,01 dB), Attack (µs), Release (0,1 ms), Ratio (0,01; 65535 = ∞), Knee, OutGain |
| De-Esser | `DE-ESSER` | Threshold (0,01 dB), Frequenz (0,1 Hz), Q (0,001), Filter (0 = BELL, 1 = H.SHELF) |
| FET Limiter | `FET LIMITER` | Input (0,5 dB, ×2), Output (0,5 dB, ×2), Ratio (Index 0 bis 4 = 4, 8, 12, 20, ALL), Attack (Stufen, 0 = 0,80 ms, +1 = −0,01 ms), Release (Stufen, 0 = 1100 ms, +1 = −10 ms), In-to-Out-Link (0/1), danach ein unangezeigter Wert (−540 im Werksstand) |
| Diode Bridge Comp | `DiodeBridgeComp` | Threshold (0,5 dB, ×2), Ratio (Index 0 bis 6 = 1,5, 2, 3, 4, 6, 12, 20), Recovery (Index 0 bis 5 = 100 ms, 400 ms, 800 ms, 1500 ms, auto1, auto2), Gain (0,5 dB, ×2) |

## Grenzen (am Editor mit den Pfeiltasten angefahren, m46)

Gate und Ducking: Threshold −72 bis 0 dB, Attack 0 bis 120 ms, Range −∞ bis 0 dB, Hold 0,02 ms bis 1,87 s, Decay 3,34 ms bis 42,7 s. Legacy Comp und Expander: Threshold −60 bis 0 dB, Attack 0 bis 120 ms, Release 3,34 ms bis 42,7 s, Ratio 1,0 bis 25,4 oder ∞, Knee 0 bis 5, OutGain −20 bis +40 dB. Comp 260: Attack 0,01 bis 80 ms, Release 6,2 bis 999 ms, Ratio 1,0 bis ∞ (100:1 bestätigt, ein höherer endlicher Wert nicht geprüft, daher auf 100 begrenzt), sonst wie Legacy Comp. FET Limiter: Input und Output −54 bis 0 dB (0,5-dB-Stufen), Attack 0,02 bis 0,80 ms (0,01-ms-Stufen), Release 50 bis 1100 ms (10-ms-Stufen). Diode Bridge Comp: Threshold −50 bis 0 dB, Gain 0 bis 20 dB (jeweils 0,5-dB-Stufen). De-Esser: Threshold −60 bis 0 dB, Frequenz 800 Hz bis 16 kHz, Q 0,5 bis 25, Filter BELL oder H.SHELF (bei H.SHELF zeigt der Editor kein Q).

Der Editor zeigt Hold, Decay und Release nur in eigenen Stufen (100 ms erscheint als „99m“, 500 ms als „499m“), speichert den Rohwert aber unverändert. Werte außerhalb der Grenzen erscheinen im Editor leer, die Tools lehnen sie ab.

## Verhalten der Tools

Wird ein `type` gesetzt, setzt das Tool die Bank zuerst auf die Werksstände dieses Typs (Rohparameter 0 bis 9) und wendet dann `params` an, damit keine Reste des alten Typs stehen bleiben. Ohne `type` bleibt der vorhandene Typ erhalten und nur die genannten Parameter ändern sich. Parameter eines anderen Typs lehnt das Tool ab (z. B. `hold_ms` bei einem Comp). Beim FET Limiter bleibt der nicht angezeigte siebte Rohwert beim Werksstand.

## Key-In

Jede Bank hat ihr eigenes Key-In (`Dynamics/KeyIn[Bank]`, Editor: „Key In“ mit Quelle und Filter). `SourceSelect` ist ein Text: `SELF POST EQ` (Self), `OTHER PRE EQ` (Other Pre DYN1, mit `Source` = `0x3C18000` + Kanal − 1, nur CH1 bis 24), `MIX OUT` (MX Out, `Source` = `0x3E00000` + Bus − 1, MX1 bis 48) und `EXTERNAL INPUT 1` bis `4`. Die vier EXT-IN-Plätze sind global gepatcht (`Dynamics/KeyIn[0]/ExternalIn[0..3]/Source`, normale Quellcodes wie OMNI 32 = `0x140101F`) und gelten für alle Dynamics. Der Filter ist `NONE`, `HPF`, `BPF` oder `LPF` mit `FilterFrequency` (0,1 Hz, 20 Hz bis 20 kHz) und `FilterQ` (0,001, 0,1 bis 10; nur beim BPF sichtbar). Der Editor schreibt den Text `EXTERNAL INPUT 1` mit allen 16 Byte ohne Endzeichen; die Bibliothek erlaubt deshalb für dieses Feld (`SourceSelect`) Texte bis zur vollen Feldbreite; alle anderen Textfelder verlangen weiter ein Endzeichen.

## Abnahme

- `m44-dyn` (im Editor erzeugt): CH2 bis CH8 mit allen weiteren Typen im Werksstand. Daraus folgen Typ-Strings und Rohreihenfolge.
- `m46-dyn-lim` (im Editor erzeugt): Minima und Maxima je Typ per Pfeiltasten. Die Tools dekodieren sie wie der Editor sie anzeigte.
- `m47-dyn-lib` (Bibliothek): alle sechs Typen mit mittleren Werten an CH1 bis CH6, Ratio 50:1, 100:1 und 25,4:1, dazu Bus, Matrix und beide Stereo-Master. Der Editor zeigte alles korrekt.
- `m48-dyn-rt` (Editor-Roundtrip von `m47`): im Mixing-Abschnitt ändert sich nur die aktive Bank von CH8 DYN1, die im Editor angeklickt wurde.
- `m49-keyin` (im Editor erzeugt): Key-In-Quellen und -Filter an CH1 bis CH7 mit Extremwerten, DYN2-Filter auf CH7.
- `m50-fet-lib` (Bibliothek): 16 Stichproben je FET Limiter (DYN1) und Diode Bridge Comp (DYN2) mit Rohwerten 0 bis 150, Key-In je Bank, MX- und CH-Quellen, EXT-IN-Patch. Die Anzeigen des Editors liefern die Skalen oben.
- `m51-dyn2-lib` (Bibliothek, typisierte Tools): FET, Diode, alle Key-In-Quellen und -Filter an Kanal, Bus und Stereo-Master. Der Editor zeigte alles korrekt.
- `m52-dyn2-rt` (Editor-Roundtrip von `m51`): im Mixing-Abschnitt ändern sich nur aktive Bänke, die im Editor angeklickt wurden.

Der Status `confirmed` gilt pro Pfad (Regex in `CONFIRMED_AREAS`), die Wertebereiche je Typ erzwingt `dynamics.py`. Wer Rohwerte über `apply_field_changes` schreibt, umgeht diese Grenzen.

## Nicht geprüft

Bank C und D, der Bank-Name (`Bank/Label`), Key-In-Auswahl „Self Pre EQ“ (der Editor bot nur Self an), CH25 bis 120 als Other-Pre-Quelle (der Editor bietet nur CH1 bis 24), der siebte FET-Rohwert, ein Comp-260-Ratio über 100:1.

Bei einem Stereo-Eingangspaar bekommt der Partnerkanal dieselben Werte (Editor-Beleg `m102`, `m103`).
