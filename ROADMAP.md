# Roadmap

- [x] **Phase 1 – Machbarkeit.** Installation, registrierte Formate, Scripting, passive Socket-Stichprobe und Accessibility beobachtet. Offline-Dateizugriff priorisiert. Lesenden Header-Prüfer mit synthetischen Tests erstellt.
- [x] **Phase 2 – Quellen und Referenzreader.** Der gepinnte MIT-Reader wurde gegen die sechs eigenen DM7-V2.00-Fixtures geprüft. Die übernommenen Parser-Bestandteile sind mit Lizenz und Quellstand dokumentiert.
- [x] **Phase 3 – Erster Dateivergleich.** Basis, zwei Kontroll-Saves und manueller CH-1-Namenswechsel zeigen die Wirkungen von Save As und die zusätzliche Änderung am Edit-Flag.
- [x] **Phase 4 – DM7-V2.00-PoC.** Die Bibliothek liest alle 120 Namen. Ihre umbenannte Kopie wurde im DM Editor 2.0.0 geöffnet, visuell geprüft und erneut gespeichert. Der strukturelle Vergleich und Regressionstests sind dokumentiert.
- [x] **Phase 4b – P1-Inputparameter.** Farbe, Icon, Fader, ON, Pan und lokaler Input-Patch mit Batch-Vorschau. Editor-Roundtrip bestätigt, Regressionstests in `tests/test_input_edits.py`.
- [x] **Phase 4c – Anwenderszene.** Bibliotheksänderung in einem Projekt mit gespeicherter Szene, Editor-Roundtrip bestätigt (`s1-*`).
- [x] **Phase 5b – Schemaschicht.** Alle Felder lesbar und typgeprüft schreibbar, Output-/Dante-Patches mit Quellen-Codebook im Editor bestätigt, Blockkopie aus Vorlagen.
- [x] **Phase 5c – Premium Rack.** 33 Module als Vorlagen, Tools `list_rack_modules`, `get_racks`, `apply_rack_slots`, Editor-Roundtrip bestätigt.
- [x] **Phase 5d – FX-Rack.** 41 Module, Tools `list_fx_modules`, `get_fx`, `apply_fx_slots`, Editor-Roundtrip bestätigt. Auto Synth und Ens. Detune stürzen den Editor ab.
- [x] **Phase 5e – EQ-Rack.** Vier Typen, Tools `list_eq_modules`, `get_eq`, `apply_eq_slots`, Editor-Roundtrip bestätigt.
- [x] **Phase 5f – Insert-Quellen.** Alle „Insert …“-Quellen des Rack-Dialogs im Codebook (aus dem Editor gelesen).
- [x] **Phase 5g – EQ-Werte.** Typisierte EQ-Einstellungen in dB, Hz und Q mit den im Editor beobachteten Grenzen, Roundtrip belegt.
- [x] **Phase 5h – Dante.** Setup, Geräte-Mount (23 Geräte), Remote-Gain/48V/HPF, im Editor belegt.
- [x] **MCP im Client und Stereo in Python.** Der erste Batch im Client und die begrenzten Stereo-Schreibfälle sind im Offline-Editor geprüft. Die Stereo-Abnahme einschließlich CH 10/11 und Entpaaren bei R5 steht im [Testprotokoll](docs/TESTING.md#weitere-stereo-fälle).

## Schlachtplan für die Offline-Showvorbereitung

Stand 16.12.2026. Ziel ist eine DM7-Testshow, die sich vom Input-Patch bis zur abrufbaren Szene vollständig über einen MCP-Client vorbereiten, als neue Datei speichern und im DM Editor 2.0.0 öffnen lässt. Die erste Zielplattform ist DM7 mit DMXF V2.00. Der Editor dient als unabhängige Referenz. Der Server hat 32 Werkzeuge. Für die Abdeckung zählen die mit ihnen überprüften Bedienvorgänge.

### Arbeitspakete in Reihenfolge

| Paket | Was wir im Editor prüfen | Was danach über MCP möglich sein soll |
| --- | --- | --- |
| 0 · Bestand erfassen | Die 32 Werkzeuge mit den bisherigen Editor-Belegen abgleichen. Editor-Seiten und Unterdialoge inventarisieren. Pro Bedienvorgang Modell, Dateiversion, Current/Szene/Setup, Lesen, Schreiben, getestete Werte, Fixture und offenen Gegenversuch erfassen. Referenzreader und Dateischema liefern Kandidaten. | Der Client kann abfragen, welche Operation im geladenen Modell und Modus bestätigt, experimentell oder unbekannt ist. Bibliotheks- und MCP-Freigabe sind getrennte Angaben. |
| 1 · Inputs und Patch | Stereo-Abnahme im Client nachziehen. Danach restliche Farben und Icons, Pan bis zu den Editorgrenzen, freie und belegte Inputs, Patch-Bank B, Dante-Inputs und weitere angebotene Quellen. Erste und letzte Kanäle sowie beide Seiten eines Paars testen. | Eine Kanalliste in einem Batch umsetzen und Namen, Farben, Icons, L/R-Rollen und tatsächliche Quellen wieder auslesen. |
| 2 · Routing und Monitore | Mit einem Monitor-Send beginnen. Dann Send-On, Pegel, Pre/Post und Abgriff, Mix-Bustypen, Stereo-Zuordnung, DCA, Mute-Gruppen, Matrix und Output-Patch prüfen. Dieselbe Eingabe mit Mono- und Stereo-Bus sowie, wo angeboten, Fixed/Vari wiederholen. | Vom Input über Mix oder Matrix bis zur Ausgangsbuchse einen vollständigen Signalweg konfigurieren und als lesbare Patchliste zurückgeben. |
| 3 · Kanalbearbeitung | Polarität, Digital Gain, Delay mit Einheit, HPF/LPF mit Flanken, Kanal-PEQ mit beiden Bänken, Gate und Kompressor. Je Algorithmus On/Bypass, Parameter, Rundung und Verhalten beim Typwechsel testen. | Einen Kanalzug in den Einheiten des Editors einstellen, vergleichen und gezielt auf weitere Kanäle übertragen. |
| 4 · Inserts, Racks und I/O | An bestehende Rack- und Dante-Abnahmen anknüpfen. Insert-Punkt und Hin-/Rückweg, FX-Parameter, offene EQ-Typen und Filtervarianten testen. Dante-Ausgangsports und Remote-HA je Gerätemodell separat prüfen. Bekannte Absturzfälle im FX-Katalog kennzeichnen. | Einen belegbaren Insert oder Effektweg samt Rückweg vorbereiten. Der Client nennt getestete Gerätemodelle und Slotgrenzen. |
| 5 · Szenen, Presets und Bedienoberfläche | Zwei unterscheidbare Szenen anlegen, speichern, ändern und wechselseitig abrufen. Recall Safe und Focus Recall einzeln und kombiniert prüfen, dazu Current gegenüber gespeichertem Inhalt und EditFlag. Danach Anwender-Presets, Custom Fader Banks und User Defined Keys einschließlich ihrer Zielzuweisungen prüfen. | Eine Show mit Soundcheck- und Konzertszene vorbereiten und vor dem Speichern angeben, welche Änderungen einen Recall überstehen. |
| 6 · Vollständigkeit und weitere Formate | Inventar aus Paket 0 erneut Seite für Seite durchgehen. Jede Lücke bekommt einen Testfall oder einen konkreten Grund, warum die Wirkung offline offen bleibt. DM7 Compact, andere Versionen und weitere Dateiformate erhalten jeweils eigene Basis-, Kontroll- und Roundtrip-Dateien. | Der Client weist den genauen Geltungsbereich aus. Die Wirkung am physischen Gerät bleibt eine eigene, hier offene Frage. |

### Abnahme für jede neue Schreibfunktion

1. **Referenz erzeugen.** Editor-Arbeitsstand sichern, isolierte Testshow offline laden, Basis und zwei unveränderte Save-As-Kopien anlegen. Im Zielkanal und in einem benachbarten Kontrollkanal unterschiedliche erkennbare Werte setzen. Eine gespeicherte Szene als weitere Kontrolle vorhalten.
2. **Eine Bedienhandlung pro Datei.** Ausgangszustand erneut laden, genau einen Editorwert ändern und separat speichern. Pro Feld Normalwert, Grenzwerte und Rückweg testen. Bei Schaltern auch das Ausschalten testen. Abhängigkeiten wie Stereo, Busmodus oder Bank in einer eigenen Reihe variieren.
3. **Änderung vollständig erklären.** Entpackte Abschnitte und jede vorhandene Current-Kopie vergleichen. Feldpfad, Kanalindex, Einheit, Rundung und beabsichtigte Folgeänderungen protokollieren. Gespeicherte Szenen, Presets, Nachbarkanäle und unbekannte Daten auf Erhalt prüfen. Container, Längen und bekannte Integritätsprüfungen validieren. Ungeklärte Abweichungen halten genau diese Variante offen.
4. **Unabhängig nachbauen.** Dieselbe Änderung aus derselben Basis per Bibliothek erzeugen. Die fachlichen Nutzdaten müssen der manuellen Editor-Referenz entsprechen. Bibliotheksdatei im Editor mit Systemeinstellungen öffnen, Werte und Zuordnungen kontrollieren, erneut separat speichern und vergleichen. Ausnahmen für Metadaten gelten nur an den durch Kontroll-Saves erklärten Stellen.
5. **Über den echten MCP-Transport wiederholen.** Lesen → Vorschau → anwenden → unter neuem Namen speichern → neue Sitzung → wieder einlesen. Vorschau und Ergebnis müssen dieselben Änderungen zeigen. Rollback und einen ungültigen Eintrag im Batch testen. Der fehlgeschlagene Batch muss den gesamten Ausgangszustand erhalten.
6. **Beleg veröffentlichen.** Für jede Freigabe Modell, Version, Testdateien, erwarteten Diff, Grenzen und Regressionstest verknüpfen. Im Abnahmelauf müssen die zugehörigen lokalen Fixture-Tests ausgeführt worden sein. Ein übersprungener Test zählt als ausstehend. Die generische Feldschnittstelle allein begründet keine fachliche Schreibfreigabe. Editor-Arbeitsstand wiederherstellen.

### Erster ausführbarer Durchlauf

- **Stereo im MCP.** Die vorhandenen Fixtures für CH 9/10 mit Balance R5 und für CH 10/11 wiederverwenden. Im Client Quellkanal, Partner und erwartete Übernahmen in der Vorschau prüfen. Das Auflösen einer vorhandenen 11/12-Verknüpfung als eigenen Schritt zeigen. Einen unzulässigen Paarungsversuch gegen ein belegtes Paar testen. Die über MCP gespeicherten Dateien mit den Editor-Referenzen vergleichen und im Offline-Editor erneut speichern.
- **Erster neuer Routing-Test nach der Kanalverwaltung.** Auf einer isolierten Testshow CH 1 und CH 2 mit unterschiedlichen Send-Einstellungen vorbereiten. Für CH 1 → Mix 1 je eine Variante für On, Pegel und Pre/Post speichern. CH 2 → Mix 1, CH 1 → Mix 2 und die gespeicherte Szene als Kontrollen vergleichen. Die Reihe auf einer zweiten Buskonfiguration wiederholen und nur die belegten Kombinationen freigeben.
- **Praxisabnahme in zwei Stufen.** Zuerst eine kleine Bandshow ausschließlich im MCP-Client bauen: Kanalbelegung, Stereo-Keyboard, zwei Monitorwege, DCA und Ausgangspatch. Ein zweiter Durchgang ergänzt Kanalbearbeitung, Hallweg sowie zwei abrufbare Szenen. Im Editor anhand einer vorab festgelegten Kanal-, Routing- und Recall-Liste prüfen. Ein notwendiger manueller Eingriff beim Erstellen wird als konkrete MCP-Lücke erfasst.

Das [Testprotokoll](docs/TESTING.md) enthält die bisherigen Nachweise. Die Pakete oben sind geplante Arbeit. Fortschritt wird als Anzahl bestätigter Bedienvorgänge je Gruppe mit den verbleibenden offenen Varianten ausgewiesen.
