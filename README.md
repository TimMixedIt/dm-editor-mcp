# DM Editor MCP

**Inoffizieller MCP-Server für Showfiles der Yamaha DM7, DM7 Compact, DM5 und DM5 Compact (offline).**

Showfiles für die **Yamaha DM7, DM7 Compact, DM5 und DM5 Compact** offline mit einem KI-Assistenten vorbereiten. Du gibst zum Beispiel deine Input-Liste in Claude, Codex oder einen anderen MCP-fähigen Client, und der Assistent legt Namen, Farben, Patch, Busse, EQ, Dynamics, Effekte, DCAs und Szenen in einer `.dmxf`-Datei an. Die Datei öffnest du danach im DM Editor.

> **Inoffizielles Projekt.** Es stammt nicht von Yamaha und wird von Yamaha weder unterstützt noch geprüft. Yamaha, DM7 und DM Editor sind Marken ihrer Inhaber. Nutzung auf eigene Gefahr. Prüfe jede erzeugte Datei im DM Editor, bevor du sie am Pult lädst.

**Du arbeitest mit einem DM3?** Dafür gibt es ein eigenes Projekt: [DM3 Editor MCP](https://github.com/TimMixedIt/dm3-editor-mcp).

## Für wen

- FOH- und Monitor-Engineers, die Shows am Rechner vorbereiten
- Verleih und Technikfirmen, die aus Input-Listen wiederkehrende Grund-Setups bauen
- Alle, die Änderungen an vielen Kanälen auf einmal machen wollen

## Was er kann

| Bereich | Beispiele |
| --- | --- |
| Inputs und Patch | Namen, Farben, Icons, Fader, Pan, Input-Patch A/B, Stereo-Paare, Ausgangs-Patch |
| Kanalbearbeitung | Gain, Polarität, Delay, Kanal-EQ, Dynamics |
| Routing | Bus Setup, Busse, Matrix, Sends, To Stereo, DCA- und Mute-Gruppen, Dugan Automixer, Inserts |
| Racks | Premium Rack, FX und EQ-Rack samt Parametern, Tap Tempo |
| Szenen und Bedienung | Szenen speichern und abrufen, Recall Safe, Focus, Presets, Custom Fader Banks, User Defined Keys |
| Dante | Geräte einbinden, Setup, Remote-Headamp |

Was davon im DM Editor bestätigt ist, steht in [docs/INVENTORY.md](docs/INVENTORY.md). Alle Werkzeuge im Detail: [docs/TOOLS.md](docs/TOOLS.md).

## Einrichten lassen (Prompt für deine KI)

Kopiere den Block in Claude Code, Codex oder einen anderen Assistenten, der auf deinem Rechner Befehle ausführen darf:

```text
Richte mir den MCP-Server "dm-editor" ein (https://github.com/TimMixedIt/dm-editor-mcp).
1. Prüfe, ob "uv" installiert ist. Wenn nicht, installiere es nach der offiziellen Anleitung
   (https://docs.astral.sh/uv/getting-started/installation/) und frage mich vorher.
2. Der Startbefehl des Servers (stdio) ist:
   uvx --from git+https://github.com/TimMixedIt/dm-editor-mcp@release dm-editor-mcp
3. Trage ihn unter dem Namen "dm-editor" in der MCP-Konfiguration des Clients ein, den ich nutze.
   Nimm bei Desktop-Apps den vollen Pfad zu uvx. Ändere keine anderen Einträge.
4. Prüfe, ob der Server startet und seine Werkzeuge anzeigt, und sag mir, ob ich den Client neu starten muss.
```

## Von Hand einrichten

Voraussetzung: [uv](https://docs.astral.sh/uv/getting-started/installation/) und Git. Python 3.11 oder neuer holt uv bei Bedarf selbst.

**Claude Code**

```bash
claude mcp add dm-editor -- uvx --from git+https://github.com/TimMixedIt/dm-editor-mcp@release dm-editor-mcp
```

**Codex**

```bash
codex mcp add dm-editor -- uvx --from git+https://github.com/TimMixedIt/dm-editor-mcp@release dm-editor-mcp
```

**Claude Desktop und andere Clients** (`claude_desktop_config.json` oder die MCP-Einstellungen des Clients)

```json
{
  "mcpServers": {
    "dm-editor": {
      "command": "uvx",
      "args": ["--from", "git+https://github.com/TimMixedIt/dm-editor-mcp@release", "dm-editor-mcp"]
    }
  }
}
```

Findet die App `uvx` nicht, trage bei `command` den vollen Pfad ein (`which uvx`).

## Updates

`@release` im Befehl steht für den letzten veröffentlichten Stand ([Releases](https://github.com/TimMixedIt/dm-editor-mcp/releases)). Mit den Befehlen oben holt `uvx` ihn bei jedem Start, du musst nichts tun. Dafür braucht der Start eine Internetverbindung. Entwicklungsstände aus `main` bekommst du so nicht.

Wenn du bei einer bestimmten Version bleiben willst, ersetze `@release` durch das Tag, zum Beispiel `@v1.1.0`.

Wer den Server ohne `@release` eingerichtet hat, sollte den Eintrag anpassen.

## Ohne Internet

Installiere den Server einmal fest, solange du Internet hast:

```bash
uv tool install git+https://github.com/TimMixedIt/dm-editor-mcp@release
```

Trage dann im Client statt des `uvx`-Befehls `dm-editor-mcp` ohne Argumente ein, bei Desktop-Apps mit vollem Pfad (der Ordner steht in `uv tool dir --bin`). Der Server startet so ohne Netz. Updates holst du selbst mit `uv tool upgrade dm-editor-mcp`, wenn du wieder online bist.

## Benutzen

Speichere im DM Editor eine leere oder vorhandene Show als `.dmxf` und nenne dem Assistenten den Pfad. Beispiele:

- „Öffne `~/Shows/leer.dmxf`. Hier ist meine Input-Liste: 1 Kick, 2 Snare, 3 HiHat, 4 Bass, 5 Voc. Benenne die Kanäle, gib ihnen Farben und speichere als `~/Shows/band.dmxf`.“
- „Lege für die Drums einen Stereo-Gruppenbus an und einen Hall auf Mix 45. Zeig mir zuerst die Vorschau.“
- „Bau mir ein Showfile für diese Band.“ Der Server bringt dafür einen Ablauf mit Rückfragen und ein Beispiel-Setup mit.

## Sicherheit deiner Dateien

- Die Quelldatei wird nie verändert. Gespeichert wird nur als neue `.dmxf`, vorhandene Dateien werden nicht überschrieben.
- Neben jeder neuen Datei liegt `<datei>.audit.json` mit den Änderungen.
- Der Server arbeitet nur mit Dateien. Er verbindet sich mit keinem Pult.

## Unterstützte Versionen

| | Stand |
| --- | --- |
| DM7, `.dmxf` V2.00, DM Editor 2.0.0 | bestätigt |
| DM7, `.dmxf` V2.02, DM Editor 2.0.2 | bestätigt |
| Andere neuere Unterversionen (V2.01 …) | nutzbar, aber jede Änderung gilt als `experimental` |
| DM7 Compact, DM5, DM5 Compact, `.dmxf` V2.02, DM Editor 2.0.2 | bestätigt, Status je Funktion wie beim DM7 (Ausnahme: Dugan Automixer) |
| Ältere oder andere Hauptversionen, `.dm7f` | nicht unterstützt |

Der Dugan Automixer ist bisher nur auf der DM7 im DM Editor bestätigt. Auf DM7 Compact, DM5 und DM5 Compact gilt er als `experimental`.

Bei den kleineren Modellen lehnt der Server Änderungen ab, die es dort nicht gibt:

| | DM7 Compact | DM5 | DM5 Compact |
| --- | --- | --- | --- |
| Input-Kanäle | 72 | 60 | 48 |
| Mix-Busse / DCAs | 48 / 24 | 24 / 12 | 24 / 12 |
| OMNI-Eingänge | 16 | 32 | 16 |
| AES/EBU | nur Ausgang 1–2 | keins | keins |
| Fader-Bays | ohne Bay L | Bay L und C | nur Bay C |
| Premium Rack | wie DM7 | wird nicht geschrieben | wird nicht geschrieben |

Das Premium Rack eines DM5 braucht eine PY-DSP-Karte, die sich aus der Showfile nicht belegen lässt.

Beim Öffnen vergleicht der Server den Aufbau der Datei mit dem getesteten Stand und meldet abweichende Abschnitte (`compatibility`). Der Vergleich erkennt geänderte Strukturen, aber keine geänderte Bedeutung eines Werts.

## Bekannte Grenzen

- `confirmed` heißt: im DM Editor geladen, zurückgespeichert und verglichen. Die Wirkung am echten Pult ist damit nicht geprüft.
- Am echten Pult wurde bisher eine mit dem Server gebaute Show auf einem DM7 geladen und ohne Probleme benutzt. Das belegt diese eine Show, nicht jede Funktion. DM7 Compact, DM5 und DM5 Compact sind an keinem Pult geprüft.
- **Windows ist ungetestet.** Entwickelt und geprüft wird unter macOS, die automatischen Tests laufen auch unter Linux.
- Alles Übrige heißt `experimental`. Dazu gehören freie Feldänderungen (`apply_field_changes`), Block-Kopien und der Recorder-Ausgangspatch.
- Im DM Editor 2.0.0 beendet das Öffnen der Panels von **OpenDeck** und **REV-X** den Editor. Unter 2.0.2 wurde das nicht erneut probiert.
- Die FX-Module Auto Synth und Ens. Detune bringen den Editor 2.0.0 zum Absturz und fehlen im Katalog.
- Ein Szenenabruf kann geänderte aktuelle Werte mit den gespeicherten überschreiben.

## Entwicklung

```bash
git clone https://github.com/TimMixedIt/dm-editor-mcp && cd dm-editor-mcp
uv sync
uv run python -B -m unittest discover -s tests
```

Viele Tests brauchen eigene, im DM Editor erzeugte Testshows in `fixtures/local/`. Ohne sie werden diese Tests übersprungen.

Weitere Doku: [Werkzeuge](docs/TOOLS.md) · [Python-Bibliothek](docs/LIBRARY.md) · [Dateiformat](docs/FILE_FORMAT.md) · [Testprotokoll](docs/TESTING.md) · [Roadmap](ROADMAP.md)

## Lizenz

[MIT](LICENSE). Der Code zum Lesen des MBDF-Containers ist von Michael Lewis' `show-file-skills` abgeleitet, ebenfalls [MIT](LICENSES/show-file-skills-MIT.txt).
