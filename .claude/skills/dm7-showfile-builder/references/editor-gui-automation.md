# DM Editor (macOS) – Bedienung per GUI-Automation

> **Hintergrundwissen.** Beschreibt die Klick-Bedienung im DM Editor. Der dm-editor-mcp schreibt direkt in die `.dmxf` und braucht diese Schritte nicht. Nützlich, um Editor-Ergebnisse nachzuprüfen oder Lücken der Tools von Hand zu schließen.

Erfahrungen aus Computer Use (Screenshots + Klicks). Nützlich für Agenten, die den Editor über die Oberfläche bedienen, und für die MCP-Entwicklung, um zu wissen, welche Aktionen es überhaupt braucht.

## Grundsätzliches
- Hintergrund-Klicks (ohne Vollbildkontrolle) funktionieren in der Channel List und beim Tippen von Namen nicht zuverlässig → Vollbildkontrolle nutzen.
- Zwischen Klicks kurz warten (0,3–1 s), sonst gehen Klicks verloren oder treffen den falschen Zustand.
- Nach jedem Block per Zoom verifizieren.

## Werte ändern
- **Feld/Knopf erst anklicken, dann scrollen. Jeder Scroll-Aufruf = 1 Schritt**, unabhängig von scroll_amount. Mehrere Schritte = mehrere einzelne Scroll-Aufrufe.
- Drag auf Wertfeldern funktioniert nicht. Ausnahmen: EQ-Punkte und HPF-Griff im Graphen, Opt-2A-Peak-Reduction-Knopf.
- Bekannte Schrittweiten:
  - Comp260 Threshold: ~1–1,25 dB
  - Diode Bridge Threshold: 0,5 dB
  - Pan: 5 pro Schritt (13 Schritte = L63/R63)
  - Send-Level ab −∞: 16 ≈ −20/−22 dB, 18 ≈ −18 dB, 20 ≈ −14 dB
  - DynamicEQ4 Frequenz: 1/12 Oktave (12 Schritte = 1 Oktave)
  - DynamicEQ4 Q: Scroll **runter = Q höher**, hoch = Q kleiner
  - DynamicEQ4 Ratio: Scroll runter Richtung `x:1` (Cut), hoch Richtung `1:x` (Boost)

## Namen, Farben, DCAs
- File › Channel List: Name-Zelle doppelklicken, Cmd+A, tippen, Return. Farbe = Klick auf den Punkt in der Farbspalte.
- Tabs: Input / Output / DCA. DCA-Zuweisung in den DCA-Spalten des Input-Tabs.
- Gepaarte Kanäle: nur einen anklicken, der Partner folgt (zweiter Klick schaltet wieder aus).

## Routing
- "To Stereo"-Übersicht: Pan-Feld zweimal anklicken → ST-A-Buttons und Pan aller Kanäle.
- Send-Seite eines Kanals: in der Übersicht (Escape aus HOME) "Send" klicken, dann auf eine Bus-Zeile im Send-Meter klicken → Send-Seite mit ON-Schaltern (Fixed) bzw. Levels (Vari).
- Sends on Fader: schaltet die Fader auf Send-Level um – nach Gebrauch wieder ausschalten.

## Rack
- Leerer Slot "+" → Kategorie (Reverb/Delay, EQ, Dynamics) → Plugin.
- Patch-Dialoge schließen: neben den Dialog klicken (z. B. auf freie Rack-Fläche).
- Steal-Dialog ("Patch already in use") immer mit Cancel beantworten, wenn das bestehende Ziel gebraucht wird.
- Plugin-Fenster: Copy/Paste rechts übernimmt Parameter, **nicht** die Key-In-Zuweisung. "+"/"−" oben springt zum nächsten belegten Slot.

## Dateien
- File › Save auf eine bereits benannte Datei speichert ohne Dialog → danach Änderungsdatum prüfen.
- Save-As / Open / "Don't Save"-Dialoge brauchen teils eine Bestätigung durch den Nutzer (Auto-Mode blockiert sie).
- Beim Öffnen "with System Setting" wählen, wenn Bus Setup und User Keys mitkommen sollen.

## Fallen
- ST A toggeln, ohne den Zustand zu kennen, invertiert Kanäle, die vorher aus waren.
- Bus-Pairing hinterlässt Rest-Sends (z. B. CH14 → MX3) – nachher kontrollieren.
- Escape in HOME wechselt in die Kanalübersicht statt nur ein Popup zu schließen.
- Klicks auf den Kanal-Header-ON-Button öffnen ein CUE/ON-Popup.
