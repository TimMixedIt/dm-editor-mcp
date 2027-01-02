---
name: dm7-showfile-builder
description: Baut oder erweitert ein Yamaha DM7 / DM7 Compact Showfile (DM Editor, .dmxf) aus einer Input-Liste – Busse, Kanal-EQ/Dynamics, Premium-Rack, FX, DCAs, Sidechain, Tap Tempo. Nutzen bei "bau mir ein DM7 Showfile", "richte die DM7 für Band X ein" oder wenn ein DM-Editor-MCP ein Setup anlegen soll.
---

# DM7 Showfile Builder

Ziel: Aus einer Input-Liste ein spielfertiges DM7-Showfile bauen, das ein FOH-Engineer nur noch patchen und am Soundcheck feinjustieren muss. Grundlage ist ein real gebautes Setup (anonymisiert, Dez. 2026), Werte und Fallstricke sind im Editor verifiziert.

## Referenzen (bei Bedarf lesen)

- `references/dm7-architektur.md` – Was die DM7 kann und wo die Grenzen liegen (Dyn1/Dyn2-Typen, Premium-Rack-Kosten, FX-Slots, Bus Setup, Key-In-Quellen). **Vor dem Planen lesen.**
- `references/effekte-und-startwerte.md` – Welcher Effekt / welche Dynamik wofür, mit Startwerten pro Instrument.
- `references/build-workflow.md` – Reihenfolge der Arbeitsschritte und Abschluss-Checkliste.
- `references/fragenkatalog.md` – Die Fragerunden an den Engineer (Frage → Optionen → Empfehlung).
- `references/editor-gui-automation.md` – Bedien-Eigenheiten des DM Editors (Schrittweiten, was per Klick/Scroll geht, Dialoge). Hintergrundwissen: der dm-editor-mcp schreibt direkt in die Datei.
- `references/tool-mapping.md` – Welcher YAML-Block an welches Tool des dm-editor-mcp geht, was noch offen ist, Abweichungen zu `docs/`.
- `templates/band-example.yaml` – Vollständiges Beispiel-Setup als Daten (Kanäle, Busse, Rack, FX, Sends, DCAs). Als Vorlage für neue Bands kopieren und anpassen.

## Arbeitsweise

1. **Input-Liste lesen** und Kanäle in Gruppen sortieren (Drums, Bass, Gitarre, Keys, Vocals, Zuspieler …).
2. **Nicht raten, fragen – im Frage-Antwort-Stil:** Der Engineer will gefragt werden, was er haben möchte, und antwortet per Auswahl. Pro Runde max. 4 Fragen, jeweils mit Empfehlung als erste Option. Fragen aus `references/fragenkatalog.md` nehmen, nur die stellen, die das Setup wirklich ändern.
3. **Plan gegen die Hardware prüfen** (Premium-Rack-Budget 64 Units, Reverbs = 2 FX-Slots, Insert-Ausgang nur an ein Ziel). Konflikte vorher lösen, nicht beim Bauen entdecken.
4. **Bauen in der Reihenfolge aus `build-workflow.md`** – erst Bus Setup (Stereo/Mono, Vari/Fixed), dann Namen/Farben, dann Routing, dann Processing. Bus-Pairing nach dem Setzen von Sends verursacht Aufräumarbeit.
5. **Nach jedem Block verifizieren** (Screenshot/Zoom bzw. Parameter zurücklesen), nicht am Ende alles auf einmal.
6. **Speichern** als neue Datei, Original nie überschreiben. Vorher Backup des Editor-Stands.
7. **Zusammenfassung** für den Engineer: was gesetzt ist, was Startwerte sind, was offline nicht prüfbar war, welche Abweichungen vom Plan es gab und warum.

## Farben (Vorschlag)

Gleiche Farbe für Kanäle, Busse und DCAs einer Gruppe. Wünsche des Engineers gehen vor.

| Gruppe | Farbe (Tool-Wert) |
| --- | --- |
| Drums | `Blue` |
| SPD-SX / Sample-Pad | `Orange` |
| Bass | `Purple` |
| Gitarre | `Yellow` |
| Keys | `White` |
| Vocals | `Pink` (im Editor Magenta) |
| Bläser | `Green` |
| Percussion | `LtGreen` |
| Zuspieler | `Orange` |
| Talkback | `Red` |
| Recording-Matrix | `Red` |
| FX (Busse, Returns, DCA) | `SkyBlue` (im Editor Cyan) |

## Harte Regeln

- **Input-Patch nicht anfassen**, wenn der Engineer ihn selbst macht.
- Input-Fader auf −∞ lassen, Busfader auf 0 dB (sofern nicht anders gewünscht).
- Offline gibt es kein Signal: Thresholds sind Startwerte, das immer so kommunizieren.
- Kanäle, die vorher ST A aus hatten, nicht blind toggeln – Zustand erst lesen, dann schalten.
- Handbuch und Firmware können abweichen (Beispiel: FET/Diode Bridge laut Handbuch nur Dyn2, funktioniert aber auf Dyn1). Im Zweifel im Editor nachsehen statt aus dem Handbuch zu behaupten.
- Fehler und Tool-Eigenheiten sofort dokumentieren (in den Notizen des Engineers).
