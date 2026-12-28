# Kanal-EQ (Input-Kanäle)

Stand 21. Dezember 2026, Branch `kanal-eq`. Tools `get_channel_eq` und `apply_channel_eq`, Modul `dm_editor_mcp/channel_eq.py`. Belegt mit DM Editor 2.0.0, DM7, DMXF V2.00. Reihe `m29`–`m31` in `fixtures/local` (nicht im Git).

## Aufbau in der Datei (`Mixing/InputChannel[n]`)

| Feld | Bedeutung |
| --- | --- |
| `PEQ/Select` | aktive Bank: 0 = A, 1 = B (Klick auf Bank B im Editor setzt 1) |
| `PEQ/Bank[0]`, `Bank[1]` | Bank A und B. `Bank[2]`, `Bank[3]` existieren, der Editor erreicht sie nicht. |
| `Bank[i]/On` | EQ-Schalter der Bank (der „EQ“-Knopf, 0 = aus) |
| `Bank[i]/Type` | `PRECISE`, `AGGRESSIVE`, `SMOOTH`, `LEGACY` |
| `Bank[i]/Attenuator/Gain` | Attenuator, 0,01 dB |
| `Bank[i]/Band[0..3]` | `Bypass`, `Frequency` (0,1 Hz), `Gain` (0,01 dB), `Q` (0,001) |
| `Bank[i]/LowShelving`, `HighShelving` | Band 1 und Band 4 sind werksseitig Shelving (`On` = 1). Das im Editor gezeigte Q steht dann hier, nicht im Bandfeld. |
| `HPF[i]`, `LPF[i]` | je Bank `On`, `Frequency` (0,1 Hz), `Slope` (dB/Okt als Zahl: HPF 6, 12, 18, 24; LPF 6, 12) |

## Grenzen, vom Editor angezeigt

Gain ±18 dB, Q 0,1 bis 16, Frequenz 20 Hz bis 20 kHz (auch HPF/LPF), Shelving-Q 0,1 bis 10, Attenuator bis −30 dB (tiefere Werte nicht versucht, positive nicht erlaubt). Der Editor **speichert** Werte außerhalb unverändert (`m30` → `m31`), zeigt sie aber begrenzt an. Deshalb erzwingen die Tools die Grenzen.

## Abnahme

- `m29-ch-eq` (im Editor erzeugt): CH 1 Bank A mit Band 1 bis 4, Attenuator, HPF, LPF, Bank B mit Typ AGGRESSIVE und aktiver Bank, CH 2 als Kontrolle. Die Tools reproduzieren die 15 Änderungen (`tests/test_channel_eq.py`).
- `m30-ch-eq-lib` (Bibliothek): Grenzwerte an CH 3, Typen SMOOTH und LEGACY an CH 4, EQ aus an CH 5, Werte jenseits der Grenzen an CH 6. Der Editor lud sie und zeigte die oben genannten Werte.
- `m31-ch-eq-rt` (Editor-Roundtrip von `m30`): alle Werte unverändert, einziger Unterschied außer den Speicher-Metadaten ist die aktive Bank von CH 4 (im Editor angeklickt).

Damit gilt der Kanal-EQ der Input-Kanäle als `confirmed` (Regex-Eintrag in `CONFIRMED_AREAS`).

## Nicht geprüft

Bank C und D, `Global Setting` beim Typ, Attenuator unterhalb −30 dB, Mix-, Matrix- und Stereo-Kanäle (eigene Abschnitte unter `Mixing`), Szenenabruf-Verhalten der Bänke.

Bei einem Stereo-Eingangspaar bekommt der Partnerkanal dieselben Werte (Editor-Beleg `m102`, `m103`).
