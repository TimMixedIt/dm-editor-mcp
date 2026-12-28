# DM7 – Architektur und Grenzen (im Editor verifiziert)

## Kanal-Dynamics (Dyn1 / Dyn2)

Typen: Legacy Comp, Comp260, Gate, De-Esser, Expander, Ducking, FET Limiter, Diode Bridge.

- Handbuch sagt: FET Limiter und Diode Bridge nur auf Dyn2 bei Inputs. **In der getesteten Firmware gehen beide auch auf Dyn1.** Nicht aus dem Handbuch korrigieren, im Editor prüfen.
- Typische Aufteilung: Dyn1 = Gate/Expander oder Hauptkompressor, Dyn2 = Kompressor oder De-Esser.
- MX-Busse haben Dyn1 mit Comp260 als Default, Threshold 0 dB = wirkungslos.

## Premium Rack

64 DSP-Units, Slots a1–a16, b1–b16 usw. (Bänke a/b, c/d, e/f). Kosten pro Plugin:

| Plugin | Dual | St | Mono |
|---|---|---|---|
| Portico5043 (Comp) | 2 | 2 | |
| Portico5045 (Primary Source Enhancer) | 2 | 2 | |
| U76 | 3 | 3 | |
| Opt-2A | 4 | 4 | |
| Comp276 | | 2 (276S) | 2 |
| BussComp369 | 3 | 3 | |
| MBC4 | 3 | 3 | |
| DaNSe | 8 | 8 | |
| Portico5033 (EQ) | 2 | 2 | |
| EQ-1A | 3 | 3 | |
| Equalizer601 | | 2 | |
| DynamicEQ | 2 | 2 | |
| DynamicEQ4 | 3 | 3 | |

Achtung: OpenDeck und REV-X im Premium Rack lassen sich einhängen, aber das Öffnen ihres Panels beendet den DM Editor 2.0.0.

- Ein Plugin belegt so viele aufeinanderfolgende Units, wie es kostet. Deshalb passt z. B. ein Opt-2A Dual (4) nicht in a3, wenn danach schon belegt ist. Lösung: in eine freie Bank (b1) ausweichen.
- "Dual" = zwei unabhängige Mono-Instanzen (A/B), "St" = verlinktes Stereo (L/R).
- Nach dem Patchen muss auf dem Kanal/Bus der **Insert-Schalter ON** sein, sonst läuft das Plugin nicht im Signalweg.

## FX Rack

FX1–FX16. HD- und R3-Reverbs belegen **2 Slots**, deshalb liegen FX auf FX1/3/5/7. Eingänge kommen von MX-Bussen (FX-Sends), Ausgänge auf Input-Kanäle (FX-Returns, jeweils L/R).

## Bus Setup (Setup › Bus Setup)

- Pro MX-Paar: **Signal Type** Stereo oder Mono x2.
- **Bus Type** Vari (Send-Level, Pre/Post wählbar) oder Fixed (nur On/Off pro Kanal, post Fader, wie eine Gruppe). Gruppen-Busse = Fixed, FX-Sends = Vari.
- Pairing nachträglich setzt einige Sends zurück und lässt andere stehen. **Bus Setup vor dem Routing festlegen**, danach Sends kontrollieren.

## Key-In / Sidechain

Key-In-Quellen eines Premium-Plugins: OMNI, DANTE, USB, PY Slot, Insert CH (Insert-Ausgang eines Kanals), MX, MT/ST. **Es gibt keinen Direct Out als Quelle.**

- Ein Insert-Ausgang (z. B. "Ins CH18-A") kann nur **ein** Ziel speisen. Wenn dort schon ein Plugin hängt, fragt der Editor "Patch already in use. Steal this patch?" – Stehlen klemmt das bestehende Plugin ab.
- Lösung: einen freien MX als Key-Bus nehmen (Fixed, nicht auf ST), nur die Key-Quelle drauf schalten und als Key-In das MX wählen. Nebeneffekt: post Fader, das Ducking greift nur, wenn der Kanal offen ist.

## DCAs

24 DCAs. Zuweisung und Namen am schnellsten über File › Channel List (Tab Input: DCA-Spalten, Tab DCA: Namen/Farben). Gepaarte Kanäle werden zusammen zugewiesen – nur einen Partner anklicken.

## Tap Tempo / Delay Sync

- User Defined Keys: Setup › User Setup › User Defined Keys. Eine Taste kann "Tap Tempo – Tempo 1" sein.
- Im Delay-Plugin links "Tempo" auf Tempo 1 stellen und SYNC aktivieren, dann Notenwert (z. B. 1/4, 1/8 punktiert) wählen.
