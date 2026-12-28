# Python-Bibliothek

Die Python-Bibliothek liest alle Input-Kanalnamen und prüft MBDF-Records und Integritätsfelder. Für **DM7, `.dmxf` V2.00 und DM Editor 2.0.0** wurde das gezielte Umbenennen eines Inputs im Editor-Roundtrip bestätigt. [Prüfstatus und Grenzen](TESTING.md#editor-roundtrip-am-15-dezember-2026)


```python
from dm_editor_mcp import ShowFile
from dm_editor_mcp.compare import compare_shows

show = ShowFile.open("fixtures/local/01-base.dmxf")
print(show.model, show.header.version, show.validation)
for number, name in enumerate(show.input_channel_names, 1):
    print(number, name)

renamed = show.rename_input_channel(1, "MCPCH01")
renamed.save_as("fixtures/local/example-renamed.dmxf")
for difference in compare_shows(show, renamed):
    print(difference)
```

`rename_input_channel` liefert einen neuen Dateistand. Kanalnummern beginnen bei 1. Die Bibliothek akzeptiert ein bis acht druckbare ASCII-Zeichen. `save_as` veröffentlicht die Datei atomar am neuen Pfad und meldet einen Fehler, falls der Pfad bereits belegt ist. Die Editor-Abnahme umfasst den Namen `MCPCH01` in einer initialisierten Offline-Testshow. Der angepasste MBDF-Code trägt die MIT-Lizenz von `show-file-skills`. [Lizenzdatei](../LICENSES/show-file-skills-MIT.txt)

## Weitere Input-Parameter (P1)

Neben dem Namen lassen sich pro Input Farbe (zehn Farben und `OFF`), Icon (57 Werte einschließlich `Blank`), Fader (0,01 dB, −13800 bis 1000, oder `FADER_OFF`), ON, Pan (−10 bis 10, nur mono PAN-Kanäle) und Input-Patch setzen: Input A (`input_patch`), Input B (`input_patch_b`) und die A/B-Umschaltung (`input_bank`). Quellen sind OMNI (1–32), Dante (1–144), AES (1–4), USB (1–18), PY (1–64), MIX (1–48), Matrix (1–12), Stereo, CUE, Playback, FX-Returns, Premium-Rack-Ausgänge und unbelegt (über MCP als `{"kind": "dante", "port": 5}`, eine bloße Zahl bedeutet OMNI). Gesamte Listen werden vorab geprüft und erst dann angewandt.

```python
from dm_editor_mcp import InputEdit, InputParameter as P, InputSource

edits = [InputEdit(2, P.COLOR, "Green"), InputEdit(4, P.FADER, 390), InputEdit(7, P.PATCH, InputSource.omni(13))]
for change in show.preview_input_edits(edits):
    print(change)
show.edit_inputs(edits).save_as("fixtures/local/example-edited.dmxf")
```

`show.input_value(9, P.STEREO_PAIR)` liefert den Partner als Kanalnummer ab 1 und den Rohwert der Relation. In Python stehen auch **Make Pair** und **Break Pair** für die bestätigten DM7-V2.00-Fälle zur Verfügung:

```python
paired, changes = show.edit_stereo_pair(source=9, target=10)
for change in changes:
    print(change.path, change.field, change.before, change.after)
paired.save_as("fixtures/local/example-paired.dmxf")

split, changes = paired.edit_stereo_pair(9, 10, paired=False)
split.save_as("fixtures/local/example-split.dmxf")
```

Der erste Parameter ist die Kopierquelle. Break Pair erhält die beim Paaren übernommenen Werte. Die Operation liefert einen neuen Dateistand und eine vollständige Vorschau. Erst `save_as` schreibt eine Datei. Grenzen und geprüfte Einstellungen stehen im [Stereo-Testprotokoll](TESTING.md#stereo-paaren-und-entpaaren-mit-unterschiedlichen-werten). `show.capabilities()` meldet die Freigabe für `edit_inputs`. Stereo-Schreibvorgänge verwenden die eigene Operation.

Ein Szenenabruf kann die von der Bibliothek geänderten Current-Kanalwerte mit den gespeicherten Werten überschreiben. Das wurde mit beiden Zuständen des `EditFlag` im Offline-Editor geprüft. [Prüfstatus P1](TESTING.md#p1-mehrparameter-roundtrip-am-15-dezember-2026) · [Szenenabruf](TESTING.md#editflag-und-szenenabruf-reproduzieren)

## Lokaler Prüfer

Python 3.11 oder neuer genügt.

```bash
python3 -B -m dm_editor_mcp.probe show.dmxf
python3 -B -m dm_editor_mcp.compat show.dmxf
```

`probe` gibt Projekttyp, Modelltext, Versionsbytes, Dateigröße und SHA-256 als JSON aus. `compat` vergleicht die Abschnittslayouts mit der V2.00-Referenz.
