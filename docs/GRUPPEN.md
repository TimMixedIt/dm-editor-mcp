# DCA- und Mute-Gruppen

Stand 21. Dezember 2026, Branch `dca-mute`. Tools `get_groups` und `apply_groups`, Modul `dm_editor_mcp/groups.py`. Belegt mit DM Editor 2.0.0, DM7, DMXF V2.00. Reihe `m41`–`m43` in `fixtures/local` (nicht im Git). Im Editor: Menü → Ch Job → DCA Group / Mute Group.

## Aufbau (`Mixing`)

| Feld | Bedeutung | Stand |
| --- | --- | --- |
| `DCA[0..23]/Label/Name`, `Mute[0..11]/Label/Name` | Gruppenname, 1 bis 8 ASCII-Zeichen | bestätigt |
| `DCA[n]/Fader/Level` | 0,01 dB, −32768 = −∞, −70 bis +10 dB | bestätigt (m42, Editor-Anzeige) |
| `DCA[n]/DCAMuteTarget` | 0 = Post Only, 1 = Pre & Post | bestätigt (m41) |
| `<Kanal, Bus, Matrix, Stereo>/DCA/Assign` (24 Bits), `/MuteGroup/Assign` (12 Bits) | Bit n gehört zu Gruppe n+1; ein Mitglied kann in mehreren Gruppen sein | bestätigt (m41, m42) |
| `DCA[n]/Fader/On` | nicht belegt, nicht angeboten | offen |

Mitglieder: Eingangskanäle (`InputChannel`, CH1 bis 120), Mix-Busse (MX1 bis 48), Matrizen (MT1 bis 12) und Stereo-Master. Ein Stereo-Master liegt als L- und R-Eintrag vor (`Stereo[0]`/`[1]` = ST A, `[2]`/`[3]` = ST B); der Editor koppelt sie, die Tools schreiben beide.

## Abnahme

- `m41-dca` (im Editor erzeugt): DCA 1 „Drums“ mit CH1, CH2, CH13, MX1, MT1, ST A; DCA 2 „Bass“ mit CH1, CH120 und Pre & Post; Mute 1 mit CH1, CH3, MX2; Mute 2 „Vocals“. Die Tools reproduzieren die 16 Feldänderungen ohne Abweichung (`tests/test_groups.py`).
- `m42-dca-lib` (Bibliothek): DCA-Fader +10, −12,5, −∞, −70; DCA 24 und Mute 12 mit dem Namen `ABCDEFGH`, Pre & Post, Mitglieder CH120, MX48, MT12, ST B. Der Editor zeigte alles korrekt.
- `m43-dca-rt` (Editor-Roundtrip von `m42`): kein Byte im Mixing-Abschnitt geändert.

## Nicht in der Datei oder nicht geprüft

Dimmer-Pegel und Mute-Safe der Mute-Gruppen (im Editor sichtbar, nicht im Mixing-Abschnitt gefunden), ob eine Mute-Gruppe gerade stumm schaltet, DCA-Fader-ON, DCA-Szenenraster, Szenenverhalten.

## Farbe und Icon (m53, m54)

`Label/Color` und `Label/Icon` nehmen dieselben Werte wie bei den Eingangskanälen (Liste in `get_capabilities`, aus `channel.py`; `SkyBlue` und `Pink` zeigt der Editor als Cyan und Magenta). Geprüft an MX1 bis 3 und 48, MT1 und 12, ST A und ST B (beide L/R-Einträge) sowie DCA1, 2 und 24: Der Editor zeigt Farbbalken und Icon korrekt, der Roundtrip `m54-color-rt` ändert kein Byte im Mixing-Abschnitt. Mute-Gruppen haben in der Datei keine Farbe.
