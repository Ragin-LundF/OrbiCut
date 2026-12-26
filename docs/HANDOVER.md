# Übergabe an Claude Code oder Codex

Stand: 2026-12-26 · Version 0.1.0 · M0-Prototyp implementiert und lokal geprüft.
Arbeitsort: `/Users/ragin/PycharmProjects/FaschingCut`.
AGENTS.md ist die gemeinsame Arbeitsanweisung, CLAUDE.md der Einstieg für Claude Code.
Es wird kein früherer Chatverlauf benötigt.

## Sofort starten

```bash
cd /Users/ragin/PycharmProjects/FaschingCut
source .venv312/bin/activate
git status --short
git log -1 --oneline
faschingcut gui
```

In der GUI „Projekt laden“ → `runs/timeline-demo.fc.json` oder eigenes gestitchtes
2:1-Video öffnen. Unter PyCharm `.venv312/bin/python` auswählen. Die vorhandene
`.venv` verwendet Python 3.15 und gehört nicht zu diesem Setup; sie wurde erhalten.

## Was tatsächlich implementiert ist

Python-3.12-Paket; CLI; PySide6-Vorschau mit grafischer Timeline, Clipauswahl und
manueller fester Blickrichtung; lokale HOG/SVM-Personenerkennung; Winkelgruppen;
geglättete horizontale Kamera; konfigurierbare Zeitfenster; JSON-Projektversion 1;
OpenCV-Perspektivrendering und FFmpeg-MP4-Export mit optionalem Originalton.
Analyse/Export laufen im Workerthread. Medien und Umgebungen sind gitignoriert.
Lokales Repository mit main; kein Remote und kein Push eingerichtet.

## Verifikation

`pytest -q`: 33 Tests bestanden. `ruff check .`, `ruff format --check .` und
`python -m pip check`: erfolgreich. CLI-Demo mit echter HOG-Inferenz komplett
durchgeführt; Export per ffprobe bestätigt (6s, 1280×720, 72 H.264-Frames).
GUI-Offscreen-Smoke und Screenshot geprüft. Details/Evidenz: TESTING.md.

## Wichtige Grenzen

- Räumliche Winkelgruppen sind keine semantischen Faschingsgruppen und haben keine stabilen IDs.
- Automatische Schnitte sind Zeitfenster, keine erkannten Gruppenwechsel.
- Kamera nur horizontal; keine Geschwindigkeits-/Beschleunigungslimits oder Pitch-/Zoom-Tracks.
- Kein Trim/Split/Drag, Undo, Proxycache, Audio-Vorschau oder Jobabbruch.
- VFR, lange GOPs, AAC-Segmentpadding, 4K/8K-Performance noch nicht ausreichend geprüft.
- Absolute Quellpfade, ein Quellvideo, erste optionale Tonspur, SDR-/8-Bit-Verarbeitung.
- Keine echte Paradeaufnahme oder Modellqualitätsabnahme vorhanden; keine Behauptung dazu ableiten.

## Nächster konkreter Schritt

T010 übernehmen: repräsentatives lokales Parade-Material und Zielhardware klären.
Annotierte Szenen für Gruppe/Wagen/Zuschauer, Verdeckung und 360°-Naht anlegen,
Trainings-/Validierungs-/Testtrennung definieren und Qualitätsziele aus REQUIREMENTS.md
mit dem Nutzer bestätigen. Keine Videos hochladen oder Modelle automatisch herunterladen.
Parallel unabhängig möglich: T013 (Jobabbruch + Exportfortschritt) nach Nutzerauftrag.

## Einstieg in den Code

`domain.py` definiert Datenvertrag und Regeln; `vision.py` Projektion und Detektor;
`pipeline.py` Sampling/Kamera/Planung; `export.py` Medienausgabe; `gui.py` UI/Worker.
Erst Architektur und ADRs lesen, dann fokussiert ändern. TASKS.md ist die zentrale
Aufgabenliste. Bei Abschluss diese Übergabe, Taskstatus und relevante Tests aktualisieren.
