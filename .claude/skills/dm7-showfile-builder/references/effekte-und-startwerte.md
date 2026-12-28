# Effekte, Dynamics und Startwerte

Alles sind Startwerte für offline gebaute Files. Am Soundcheck nachstellen.

## Kanäle

| Quelle | HPF | EQ (grob) | Dyn1 | Dyn2 / Insert |
|---|---|---|---|---|
| Kick In / Out | 33–39 Hz | 60 Hz +3, 355 Hz −4, 3,5 kHz +3 | Gate | Comp260 −14…−17 dB, 5:1 |
| Snare Top | 95 Hz | 190 Hz +2, 460 Hz −3, 5 kHz +3 | Gate | Diode Bridge −12 dB, 4:1, Gain +1,5 |
| Snare Bottom | 180 Hz | 6 kHz +2 | Gate | Comp −10 dB, 5:1 |
| Side Snare | 140 Hz | 5 kHz +2 | Gate | Comp −10 dB, 5:1 |
| HiHat | 230 Hz | – | aus | aus |
| Toms | 65–70 Hz | ~400 Hz −4, 3,5 kHz +2 | **Expander** (statt Gate, klingt natürlicher) | Comp −8…−10 dB, 5:1 |
| Overheads | 145 Hz | 430 Hz −2, Shelf 10 kHz +2 | aus | aus |
| SPD-SX / Zuspieler | 40 Hz | – | Comp260 −6 dB, 16:1 (als Peak-Schutz) | – |
| Bass | 35 Hz | 77 Hz +2, 260 Hz −2, 820 Hz +1,5 | – | Diode Bridge −10 dB, 4:1, Gain +2, plus **U76** Insert |
| E-Gitarre | 100 Hz | 430 Hz −2, 3,5 kHz −2 | Comp −8 dB, ~5:1 | – |
| Keys | 60 Hz | 315 Hz −2 | – | – |
| Backing Vocals | 120 Hz | 315 Hz −3, 2,9 kHz +1,5, 10 kHz +2 | Comp −12 dB, ~5:1 | – |
| Lead Vocal | 100 Hz | 315 Hz −3, 2,9 kHz +2, 10 kHz +2 | Diode Bridge −11 dB, 2:1, Gain +2 | De-Esser; Inserts: **Portico5045** (A), **Opt-2A** (B) |

Toms: Gate **oder** Expander, nicht beides. Expander ist die Empfehlung.

## Busse (Gruppen, Fixed)

| Bus | Processing |
|---|---|
| Drums (Stereo) | **BussComp369 St** als Glue. Diode Bridge auf Dyn1 aus, kein HPF. |
| Bass (Mono) | – (Processing sitzt auf dem Kanal) |
| Gitarre (Stereo) | **DynamicEQ4 St**, Band C 2,5 kHz, Q 1,8, Ratio 1,28:1 (Cut), Thr −30 dB, SLOW, Key = Lead Vocal → macht Platz für die Stimme |
| Keys (Stereo) | wie Gitarre |
| Vocals (Stereo) | **DynamicEQ4 St** (Härten/Zischeln im Summenbus zähmen) |

DynamicEQ4 Ratio: `x:1` = Absenkung (Cut), `1:x` = Anhebung (Boost). Der Knopf zeigt CUT links, BOOST rechts – an der Grafik prüfen, ob eine Senke oder ein Buckel entsteht.

## FX (Sends über Vari-Busse MX45–48, Returns als Input-Kanäle)

| FX | Einsatz | typische Sends |
|---|---|---|
| FX1 HD Plate | Vocals | Lead −14 dB, Backings −18 dB |
| FX3 R3 Room | Drums | Snare Top −14, Toms −18, Kick In −22 dB |
| FX5 Analog Delay Modern | Lead-Vocal-Delay, Tempo 1 Sync, 1/4 | Lead −18 dB |
| FX7 HD Hall | Gitarre, Keys | je −20 dB |

FX-Returns: L/R hart gepannt (L63/R63), auf ST A, Fader −∞ bis zum Soundcheck, eigene DCA "FX".
