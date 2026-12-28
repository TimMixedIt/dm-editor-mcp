# Kanal-Sends (Input-Kanäle zu Mix-Bussen und Matrizen)

Stand 21. Dezember 2026, Branch `bus-sends`. Tools `get_channel_sends` und `apply_channel_sends`, Modul `dm_editor_mcp/channel_sends.py`. Belegt mit DM Editor 2.0.0, DM7, DMXF V2.00. Reihe `m32`–`m34` in `fixtures/local` (nicht im Git).

## Aufbau (`Mixing/InputChannel[n]`)

`ToMix[0..47]` sind die Mix-Busse MX1 bis MX48, `ToMatrix[0..11]` die Matrizen MT1 bis MT12. Je Send: `Level`, `Pre`, `On`, `Pan`, `PrePoint`, `PostPoint` und fünf `Follow…`-Bits. Der Editor zeigt Sends im Kanalbereich unter „Send“.

| Feld | Bedeutung | Stand |
| --- | --- | --- |
| `Level` | 0,01 dB, −32768 = −∞ | bestätigt (m32, m33) |
| `Pre` | Send vor dem Fader (Schalter „Pre“) | bestätigt |
| `On` | Send ein (Werksstand 1) | bestätigt |
| `Pan`, `PrePoint` (100), `PostPoint` (120), `Follow…` | nicht belegt | nicht exponiert |

## Grenzen

Pegel −138 bis +10 dB oder `"-inf"`. +10 ist das Maximum im Editor, dazwischen ist 0,01-dB-genau (z. B. −1,25 und −12,5 geprüft). Am 27. Dezember 2026 zeigte der Editor auch −70,01, −96 und −138 dB an und speicherte sie unverändert.

## Abnahme

- `m32-sends` (im Editor erzeugt): CH 1 mit MX1 0 dB, MX2 −6, MX3 Pre, MX4 aus, MX5 −6 und Pre, MX6 +3, MX48 0, MT1 −6, MT3 Pre, MT12 aus, CH 2 MX1 −6. Die Tools reproduzieren die 12 Feldänderungen ohne Abweichung (`tests/test_channel_sends.py`).
- `m33-sends-lib` (Bibliothek): Extremwerte an CH 3 (+10, −70, −12,5 mit Pre und aus, −1,25, MX25, MT12 +10 mit Pre) und CH 120 MX48. Der Editor zeigte alles korrekt an.
- `m34-sends-rt` (Editor-Roundtrip von `m33`): kein Byte im Mixing-Abschnitt geändert.

Damit gelten Level, Pre und On der Kanal-Sends als `confirmed` (Regex-Eintrag in `CONFIRMED_AREAS`, nur diese drei Felder).

## Nicht geprüft

Pan der Sends, Pre-/Post-Punkte, Follow-Schalter, Sends von Stereo-Paaren (gekoppelte Kanäle), Szenenverhalten.

## Bus- und Stereo-Master-Sends zu Matrizen (m55, m56)

`Mix[0..47]/ToMatrix[0..11]` und `Stereo[0..3]/ToMatrix[0..11]` haben dieselben Felder und Einheiten wie die Kanal-Sends. Die Tools `get_channel_sends` und `apply_channel_sends` nehmen dafür `source` = `bus` (MX1 bis 48) oder `stereo` (1 = ST A, 2 = ST B, schreibt immer L und R); Ziel ist nur `MT`. Werksstand überall −∞, Post, ON. Der Code dafür stammt von einem Haiku-Subagenten, geprüft und freigegeben nach Editor-Abnahme: `m55-bussend-lib` (MX1 → MT1 0 dB, MT2 −6 dB Pre, MT12 +10 dB; MX2 → MT1 −70 dB aus; MX48 → MT12 −12,5 dB Pre; ST A → MT1 −3 dB, MT3 −1,25 dB Pre; ST B → MT12 +3 dB aus) zeigte der Editor im Reiter „Send“ korrekt, der Roundtrip `m56-buss` ändert kein Byte im Mixing-Abschnitt.

## Testreihe für Stereo-Mix-Sends (m58–m59)

Der Editor stellte MX1/2 auf Stereo VARI mit ausgeschaltetem Pan Link. Für CH 43→MX1/2 ergaben Pre Filter den Rohwert 30, Post Fader 110 und die Follow-Werte ON=0, Fader=1, DCA=1. Für CH 44, 45 und 46 ergaben Pre Dyna1, Pre Proc und Mid Proc die Werte 60, 200 und 210. Pre Fader 100 und Post ON 120 stammen aus dem Ausgangswert. Die Werte wurden jeweils in beiden Send-Einträgen gespeichert. CH 49 und CH 50 zeigen L63 beziehungsweise R63, die beide Send-Einträge auf −63 beziehungsweise +63 setzen. Die Kanalindizes in der Datei beginnen bei 0.

Die Bibliotheksdatei `m59-send-lib.dmxf` reproduziert diese Werte und ergänzt für CH 51 den Zwischenwert −10. Der Editor zeigte −63 als L63, +63 als R63 und −10 als L10. Er zeigte die gesetzten Abgriffpunkte und Follow-Schalter. Der Save-As-Roundtrip `m60-send-rt.dmxf` ändert in Mixing kein Byte. Zusätzlich zu Save-Metadaten und Zeitstempel änderten sich in beiden ConsoleSetup-Kopien genau vier Bytes für die beobachtete Kanal- und Bankauswahl (Offsets 123546, 124134, 124141, 124161). Das typisierte Werkzeug unterstützt diese Parameter für Mono-Inputs zu Stereo-VARI-MX1/2 mit Pan Link aus. Es spiegelt die neuen Werte auf beide Sends. Pan ist als ganzzahliger Wert von −63 bis +63 begrenzt, die Editoranzeige und die Schritte −63, −10 und +63 wurden geprüft. Pre-/Post-Abgriffe sind auf die oben genannten Codes begrenzt. Die bestehende Behandlung von Level, Pre und On bleibt unverändert. Unmittelbare Einzel-Schreibzugriffe über `apply_field_changes` sind für diese Felder experimentell. Szenenverhalten, alternative Quell- und Zieltypen, Pan Link an, gekoppelte Eingänge sowie weitere Werte sind offen.

## Stereo (m102–m104)

Bei einem Stereo-Eingangspaar schreibt `apply_channel_sends` beide Kanäle. Bei einem Stereo-Mix-Buspaar schreibt es Level, Pre und On auf beide Busse, so wie der Editor (beobachtet für Level und Pre; On nach dem gleichen Muster). Hat der andere Bus oder Kanal im selben Aufruf eigene Werte, gelten diese.

## Weitere Stereo-Paare (m418, m421, m424, m425)

`apply_channel_sends` nimmt Send-Pan, Abgriffe und Follow für alle Stereo-VARI-Mix-Paare und Stereo-Matrix-Paare an (Mono-Input, Pan Link aus) und schreibt beide Busse des Paars. Geprüft an MX11/12, MX47/48, MT3/4 und MT7/8.

Level, Pre und On eines Sends auf ein Stereo-Matrix-Paar koppelt der Editor auf beide Matrizen, bei Sends von Kanälen, Mix-Bussen und Stereo-Mastern (`m422`, `m423`). Die Bibliothek schrieb bis dahin nur die angesprochene Seite und schreibt jetzt beide, außer die andere Seite hat im selben Aufruf eigene Werte.
