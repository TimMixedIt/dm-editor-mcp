# Bus Setup, To Stereo und Insert

Stand 21. Dezember 2026, Branch `setup-pack`. Tools `get_bus_setup`/`apply_bus_setup`, `get_to_stereo`/`apply_to_stereo`, `get_insert`/`apply_insert`; Module `bus_setup.py`, `to_stereo.py`, `insert.py`. Code von drei Haiku-Subagenten nach einer Editor-Referenz von Claude, danach von Claude geprüft und im Editor abgenommen. Reihe `m64`–`m66` in `fixtures/local` (nicht im Git).

## Bus Setup (Editor: Setup → Bus Setup)

Paarweise (MX1/2 …, MT1/2 …). In der Datei (`m64-setup` gegen `01-base`):

- **Signal Type Stereo:** `Mix[ungerade]/Signal/Relation` = 128, `Mix[gerade]/Signal/Relation` = 1, `DelayGang` = 1 auf beiden, bei Bussen zusätzlich `ToStereo/PanType` = `BALANCE`. Matrizen: Relation und DelayGang.
- **Bus Type Fixed:** `BusType` = `FIXED` auf beiden Bussen des Paars; dabei setzt der Editor alle 120 Eingangs-Sends auf diese zwei Busse auf 0 dB und aus. Das Tool schreibt das mit (482 Felder).
- **Pan Link (Stereo-Paar):** `Signal/PanLink` = 1 auf beiden. Danach folgt der Send-Pan jedes Eingangs auf das Paar seinem Kanal-Pan (`InputChannel[n]/ToMix[k]/Pan` = `ToStereo/Pan`). `apply_bus_setup` kopiert die vorhandenen Kanal-Pans, `apply_to_stereo` zieht sie bei späteren Pan-Änderungen nach.
- **Zurück auf Mono x2** (`m411`, `m414`): Relation = 0 und `DelayGang` = 0 auf beiden, bei Bussen `PanType` = `PAN`. Die Sends bleiben. Ist Pan Link an, verlangt das Tool `pan_link: false` mit dazu.
- **Zurück auf Vari** (`m412`): `BusType` = `VARI`; der Editor setzt alle 120 Eingangs-Sends des Paars auf −∞ und ein.
- **Pan Link aus** (`m413`): nur `PanLink` = 0, die Send-Pans bleiben.
- Abgelehnt: Mix Minus (im Editor ohne Broadcast Package gesperrt), Pan Link auf Matrix-Paaren (nicht geprüft), Fixed auf einem Stereo-Paar.

## To Stereo

- **Kanal** (`InputChannel[n]/ToStereo`): `ToStereoA`, `ToStereoB`, `PanMode` (`ST/M` oder `LCR`), `ToLCR` (Knopf TO LCR), `CSR` (0 bis 100, 1er-Schritte, beide Enden im Editor gesehen), `Pan` (−63 bis +63 = L63 bis R63, Rohwert = Anzeige).
- **Bus** (`Mix[n]/ToStereo`): `ToStereoA`, `ToStereoB`, `Pan` (bei Stereo-Paaren als Balance angezeigt, beide Einträge), `Point`: 30 Pre Filter, 200 Pre Proc, 210 Mid Proc, 80 Pre Delay, 100 Pre Fader, 110 Post Fader (Werksstand), 120 Post ON – alle sieben im Editor gesehen.
- **Bus LCR (27. Dezember 2026):** `PanMode`, `ToLCR` und `CSR` zeigt der Editor auch am Bus wie geschrieben (`m450`/`m451`, `bestätigt`). Im LCR-Modus blendet er ST A/B gegen TO LCR und CSR aus.
- **Follow (`experimental`):** `FollowOn` (Werksstand 1), `FollowFader` und `FollowDCA` (0) lassen sich mit `follow_on`, `follow_fader`, `follow_dca` setzen. Der Editor behält sie beim Speichern (`m452`/`m453`), zeigt aber keine Schalter dafür: nicht im Reiter To Stereo (Post Fader und Pre Fader), nicht im Reiter Send des Busses, und Bus Setup → Send Point (Output) bietet nur MT1–12 als Ziel. Die Wirkung ist damit unbelegt.
- Nicht geprüft: gekoppelte Eingänge.

## Insert

- `InputChannel[n]/Insert` und `Mix[n]/Insert`: `On`, `Point`. Kanal: 30 Pre Filter, 60 Pre DYN1 (Werksstand), 100 Pre Fader, 120 Post ON. Bus: 30 Pre Filter, 200 Pre Proc (Werksstand), 120 Post ON; 60 und 100 zeigt der Editor beim Bus leer. Pre Delay und Post Fader bietet der Editor beim Bus an, ihre Codes sind hier nicht geprüft.
- Plätze A bis D: `Insert/Module[k]/Patch/Source` hält den Rückweg. Rack-Code = Basis + (Platz − 1) × 16 + Seite (L/A = 0, R/B = 1). Basis Premium-Rack a = `0x6600000` (b, c, d je `+0x8000`), EQ-Rack = `0x6800000`, FX-Rack = `0x6C00000`.
- **Hinweg:** Beim Patchen setzt der Editor auch den Eingang des Rack-Platzes (`PremiumRack[r]/Slot/InputPort`, `EffectRack/Slot/InputPort`, `GEQRack2/AB/Patch`) auf „Insert CH/MX n, Punkt A–D“ (Punkt = Insert-Platz). `apply_insert` macht das ebenso.
- **Outboard:** `Module/Patch/Source` hält den Eingangsport (OMNI, AES, DANTE, USB, PY), ein Ausgangsport in `Processing` bekommt den Insert-Punkt.
- Belegtes wird nur mit `replace: true` übernommen (der Editor fragt „Steal this patch?“).

## FX-Returns

`InputChannel[n]/InPatch/Bank[0|1]/Source` = `0x6C00000` + (FX − 1) × 16 + Seite. Editor: Rack → FX → Ausgang → CH. Ein FX-Ausgang kann mehrere Kanäle speisen (m108, der Editor zeigt „ch61 +“). Tools: `get_fx_returns`, `apply_fx_returns`.

## Abnahme Inserts der anderen Racks und FX-Returns (25. Dezember 2026)

- `m107-ins-ref` (im Editor gepatcht): Premium b1/b16, c1, d1/d16, EQ1, EQ17, Outboard (OMNI), FX1/2/16 auf Kanäle. Die Bibliothek erzeugt dieselben Werte (`tests/test_insert.py`).
- `m108-ins-lib` (über MCP gebaut): Kanal- und Bus-Inserts in Premium b/c/d, EQ, FX, Outboard (OMNI, AES, DANTE, USB, PY) und FX-Returns. Der Editor zeigte die Belegung wie erwartet (Stichproben am Bildschirm).
- `m109-ins-rt` (von `m108` mit dem Editor gespeichert): nur Speicher-Metadaten, Projektzeitstempel und `CnsSetup` unterscheiden sich, `Mixing`, `Processing`, `FX` und `PremiumRack` sind unverändert.

## Abnahme

- `m64-setup` (im Editor erzeugt): Referenz für alle drei Bereiche.
- `m65-setup-lib` (Bibliothek): Stichproben und Extremwerte (Insert-Codes und -Punkte an CH5, CH6, MX9 bis MX13; CSR 0 und 100; Pan ±63; alle Bus-Punkte; Paare MX19/20, MX21/22 Fixed, MX23/24 mit Pan Link, MT5/6). Der Editor zeigte alles wie erwartet.
- `m66-setup-rt` (Roundtrip von `m65`): kein Byte im Mixing-Abschnitt geändert. Test: `tests/test_setup_roundtrip.py`.

Status: In `CONFIRMED_AREAS` stehen die Felder oben; die Send-Pans der Eingänge gelten nur im Kontext `pan-link` (aus `apply_bus_setup`/`apply_to_stereo`) als bestätigt.
