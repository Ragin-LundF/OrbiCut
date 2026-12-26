# Entwicklung und Zusammenarbeit

## Lokales Setup

Siehe README. Bestehende `.idea` und `.venv` bleiben lokal und unverändert. Interpreter
für dieses Projekt: `.venv312/bin/python`. Systemabhängigkeiten: ffmpeg und ffprobe.
Kein Remote konfiguriert; keine Zugangsdaten notwendig. Das initiale Repository liegt
direkt im FaschingCut-Ordner, getrennt vom Codex-Chat-Arbeitsbereich.

## Arbeitsablauf für Codex/Claude

1. `git status --short`, AGENTS.md, HANDOVER.md und TASKS.md lesen.
2. Einen Task als DOING übernehmen; bei paralleler menschlicher Arbeit Dateien abstimmen.
3. Kleine, fachlich begrenzte Änderungen; neue Entscheidungen als ADR.
4. `.venv312/bin/pytest` und `.venv312/bin/ruff check .` ausführen.
5. Bei GUI-/Medienänderungen zusätzlich relevante Integration und manuelle Sichtprüfung.
6. Task und Übergabe mit Ergebnis, Limitierungen und nächstem Schritt aktualisieren.

Branchvorschlag: `feat/T020-tracking`, `fix/export-audio-sync`. Keine automatischen
Commits oder Pushes bei Folgeaufgaben ohne Auftrag. Gemeinsame Dokumentation bleibt
im Repo; Chatverlauf ist kein erforderlicher Wissensspeicher.

## Profile und Daten

`config/parade.json` ist ein versioniertes Defaultprofil; CLI `--rules` akzeptiert
dieselben Felder wie Rules. Eingaben in `media/`, lokale Modelle in `models/`, Ergebnisse
in `runs/` ablegen; alles gitignoriert. Modellwahl noch offen: vor Aufnahme in den
Workflow Quelle/Lizenz/Hash und Testbericht dokumentieren. Trainingsdaten nicht einchecken.
Repository enthält keine offenen Modellgewichte außer der Abhängigkeit OpenCV mit HOG.

## Fehlerdiagnose

- Import fehlschlägt: 2:1, Codec und Metadaten mit `ffprobe datei.mp4` prüfen.
- Falsche Python-Version: `.venv312/bin/python --version`; nicht `.venv` verwenden.
- Kein FFmpeg: PATH und `ffmpeg -version` kontrollieren.
- Keine Personen: HOG-Baseline begrenzt; manuell Blickrichtung setzen und T010 bearbeiten.
- Projekt nach Verschieben nicht lesbar: source-Pfad im JSON anpassen (Relink folgt).
- Exportziel existiert: neuen Namen wählen; absichtlicher Überschreibschutz.
- Analyse/Export läuft: derzeit Abschluss abwarten; T013 ergänzt sicheren Abbruch.
