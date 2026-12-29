# DM Editor MCP

Offline-Bearbeitung von Yamaha-DM7-Showfiles (`.dmxf`) über eine Python-Bibliothek und einen MCP-Server (stdio). Referenz ist **DM7, DMXF V2.00, DM Editor 2.0.0**. Plan: [ROADMAP.md](ROADMAP.md), Abdeckung: [docs/INVENTORY.md](docs/INVENTORY.md).

## Befehle

```bash
UV_PROJECT_ENVIRONMENT="$HOME/.venvs/dm-editor-mcp" uv sync
"$HOME/.venvs/dm-editor-mcp/bin/python" -B -m unittest discover -s tests
"$HOME/.venvs/dm-editor-mcp/bin/python" -B -m dm_editor_mcp.inventory   # docs/INVENTORY.md neu erzeugen
```

Die venv liegt unter `~/.venvs`. Mit dem System-Python werden die MCP-Tests übersprungen (kein `mcp`). Ein übersprungener Test zählt nicht als bestanden.

## Harte Regeln

- Die Quelldatei wird nie verändert. Gespeichert wird nur als neue `.dmxf` samt `<datei>.audit.json`, `save_as` überschreibt keinen vorhandenen Pfad.
- Nur offline. Keine Verbindung zu echten Pulten, weder in der Entwicklung noch in Tests.
- V2.02 (DM Editor 2.0.2) gilt als getestet. Andere neuere Unterversionen als V2.00 bleiben nutzbar, aber `experimental` (`dm_editor_mcp/compat.py`). Referenz-Layouts neu erzeugen: `python -m dm_editor_mcp.compat --write-reference <V2.00-Dateien>`.
- `confirmed` erst nach Editor-Roundtrip (im Editor laden → zurückspeichern → `compare_shows`). Sonst `experimental`. Bestätigte Feldbereiche stehen in `CONFIRMED_AREAS` (`dm_editor_mcp/fields.py`). Abnahmeablauf für neue Schreibfunktionen: ROADMAP, Abschnitt „Abnahme für jede neue Schreibfunktion“.
- Keine geratenen Feldcodes, Wertebereiche oder Grenzen. Unbelegtes als offen kennzeichnen.
- Nach jeder Statusänderung `docs/INVENTORY.md` neu erzeugen, nicht von Hand editieren.
- Fehler im Server als `ToolError` ausgeben, sonst sieht der Client nur „Error executing tool“.
- Skill-Wissen liegt doppelt: `.claude/skills/dm7-showfile-builder/` und `dm_editor_mcp/knowledge/`. Beide gleich ändern, `tests/test_knowledge.py` prüft das.
- FX-Module Auto Synth und Ens. Detune stürzen den Editor 2.0.0 ab und bleiben aus dem Katalog.

## Arbeitsweise

- Pro Roadmap-Paket ein eigener Branch. Merge und Push nur nach Zustimmung des Maintainers.
- Test-Showfiles liegen in `fixtures/local/` (gitignored). Neue Fixtures nur im DM Editor erzeugen und im Testprotokoll `docs/TESTING.md` belegen.
- Commit-Messages auf Englisch, Doku auf Deutsch.
- Nutzer installieren aus dem Branch `release`. Er wird nur bei einem Release weitergeschoben (Version in `pyproject.toml`, `uv lock`, Tag `vX.Y.Z`, GitHub-Release), nach Zustimmung des Maintainers. Ein Push nach `main` erreicht Nutzer nicht.
