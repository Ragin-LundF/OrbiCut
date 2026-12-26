# FaschingCut

Lokaler Python-3.12-Prototyp für KI-gestützte 360°-Videobearbeitung, zuerst für einen
Faschingsumzug. Codex und Claude Code arbeiten mit denselben versionierten Vorgaben.

## Start auf diesem Rechner

```bash
cd /Users/ragin/PycharmProjects/FaschingCut
source .venv312/bin/activate
faschingcut gui
```

Die zuvor vorhandene `.venv` mit Python 3.15 wurde erhalten. In PyCharm bitte
`.venv312/bin/python` als Projektinterpreter auswählen. FFmpeg und ffprobe müssen im PATH liegen.

## Neuinstallation

Python 3.12 und FFmpeg vorab installieren; die Anwendung lädt zur Laufzeit nichts herunter.

```bash
python3.12 -m venv .venv312
source .venv312/bin/activate
python -m pip install -r requirements-lock.txt
python -m pip install --no-deps -e .
pytest
ruff check .
```

`requirements-lock.txt` hält den getesteten Stand fest (macOS ARM64, Python 3.12).
Andere Plattformen benötigen verfügbare kompatible Wheels und eigene Validierung.
Für bewusstes Aktualisieren: `python -m pip install -e '.[dev]'`, prüfen und Lockfile erneuern.

## Prototyp ausprobieren

```bash
mkdir -p runs
faschingcut demo runs/demo.mp4
faschingcut analyze runs/demo.mp4 runs/demo.fc.json --rules config/parade.json
faschingcut export runs/demo.fc.json runs/demo-cut.mp4
```

Die Demo enthält gezeichnete Figuren und keinen Ton. Sie prüft den Arbeitsablauf,
keine reale Erkennungsqualität. HOG muss diese Figuren nicht erkennen: dann bleiben
Clips mit dem Hinweis „Manuell prüfen“ und Blickrichtung 0° erhalten.

In der GUI: gestitchtes 2:1-Video öffnen, Regeln einstellen, analysieren, Timeline
anklicken, Export-Häkchen setzen, optional pro Clip eine feste Blickrichtung anwenden,
Projekt speichern und MP4 exportieren. Regeländerungen an Schnittlängen und Erkennung
benötigen eine neue Analyse. FOV wirkt unmittelbar im nächsten Vorschau-/Exportaufruf.
Die Vorschau zeigt die Quell-Timeline einschließlich deaktivierter Clips, ohne Ton.

## Bereits vorhanden

- Lokale HOG/SVM-Personenerkennung in vier überlappenden Perspektiven.
- Winkelbasierte Gruppenvorschläge über die 360°-Naht hinweg; keine semantische Gruppenidentität.
- Geglättete horizontale virtuelle Kamera und interpolierte Keyframes.
- Konfigurierbare Analysefrequenz, räumliche Gruppendistanz, Clipdauer, FOV und Glättung.
- Grafische Timeline, Vorschauwiedergabe, Clip-Aktivierung und manuelle Blickrichtung.
- Versioniertes JSON-Projekt, CLI und MP4-Export (1280×720, H.264, optionaler Originalton/AAC).
- Verarbeitung und Export im Hintergrundthread; Quellen bleiben unverändert.

## Grenzen und nächster Schritt

Noch keine semantische Umzugsgruppenerkennung, stabilen Personen-IDs, Pitch-/Zoom-Tracks,
Schnittpunktverschiebung per Drag-and-drop, Undo/Redo, Proxy- oder GPU-Pipeline.
Die automatische Segmentierung verwendet Zeitfenster und keine erkannten Gruppenwechsel.
HOG ist eine CPU-Baseline mit begrenzter Genauigkeit bei Kostümen und Verdeckungen.
Minimumdauer ist ein weiches Ziel, Maximumdauer eine harte Grenze; sehr kurze Quellen
oder unmögliche Min/Max-Kombinationen können kürzere Clips ergeben.
OpenCV-Seeking ist bei VFR und Long-GOP-Material nicht framegenau garantiert.
Kein Raw-Dual-Fisheye-Stitching, HDR/10-Bit-Workflow oder 360°-Metadatenexport.
Die Ausgabe ist ein flaches 16:9-Video. Erstes MVP-Gate: echte Paradeclips annotieren
und Erkennung/Tracking messen, bevor automatische Schnitte als verlässlich gelten.

## Gemeinsamer Einstieg für Agenten

1. [AGENTS.md](AGENTS.md) und [Status/Handover](docs/HANDOVER.md) lesen.
2. [Anforderungen](docs/REQUIREMENTS.md), [Architektur](docs/ARCHITECTURE.md) und
   [Aufgaben](docs/TASKS.md) prüfen.
3. Aufgabe mit Owner übernehmen, fokussiert implementieren und prüfen.
4. Status, Entscheidungen, Tests und nächsten Schritt vor Übergabe aktualisieren.

Weitere Dokumente: [Roadmap](docs/ROADMAP.md), [Entscheidungen](docs/DECISIONS.md),
[Entwicklung](docs/DEVELOPMENT.md), [Testplan](docs/TESTING.md), [Changelog](CHANGELOG.md).
