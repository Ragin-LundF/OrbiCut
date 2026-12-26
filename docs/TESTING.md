# Testplan und geprüfter Stand

Stand: 2026-12-26. Lokal geprüft auf macOS ARM64, Python 3.12.0,
OpenCV 4.14.0, NumPy 2.5.5, PySide6 6.12.1, FFmpeg 9.1.
Exakte Python-Abhängigkeiten: requirements-lock.txt.

## Automatisierte Checks

```bash
source .venv312/bin/activate
pytest -q
ruff check .
ruff format --check .
python -m pip check
```

Ergebnis der Initialisierung: **33 Tests bestanden**, keine Lintfehler,
Formatprüfung erfolgreich, keine inkompatiblen Python-Abhängigkeiten gemeldet.

| Bereich | Geprüfte Eigenschaften |
|---|---|
| Domain | Ungültige Regeln, Nahtinterpolation, Rundtrip, unbekannte Version, fehlerhafte Clips/Keyframes, Quellschutz beim Speichern |
| Planung | Vollständige Quellabdeckung ohne Überlappung, Maximumdauer, Fallback bei fehlender Gruppe |
| Geometrie | 0°/±90°-Blickzentren, Bildgröße und Wrap ohne schwarze Panorama-Naht |
| Analyse | Lokales Video und injizierter Detektor, reale HOG-Inferenz auf einem Demo-Frame, fehlende Quelle |
| GUI | Leeres Fenster, Projekt setzen, Vorschau, Seek, Clip deaktivieren, manuelle Kamera, Job-Sperrzustand |
| Thread | Fehlerübertragung aus Worker und weiterlaufender UI-Heartbeat |
| Export | Aktive Clips, dynamische Richtungen, H.264-Abmessungen/Framezahl/Dauer, mit und ohne Audio, vorhandenes Ziel/Quellschutz |
| Fehlercleanup | Vorzeitig endendes Video hinterlässt weder Ausgabe noch Temporärverzeichnis |

Audiointegration benutzt eine synthetische stille Tonspur, keine Musik. Bei 12fps
muss die Differenz von Audio-/Videodauer höchstens ein Frame betragen. Das belegt
Muxing/Trim auf dem kurzen CFR-Testfall, keine langfristige Lippensynchronität.

## Zusätzlich ausgeführter CLI-Ablauf

```bash
mkdir -p runs
faschingcut demo runs/demo.mp4
faschingcut analyze runs/demo.mp4 runs/demo.fc.json --rules config/parade.json
faschingcut export runs/demo.fc.json runs/demo-cut.mp4
ffprobe -v error -show_entries stream=codec_name,width,height,nb_frames \
  -show_entries format=duration -of json runs/demo-cut.mp4
```

Ergebnis: 6 Sekunden, H.264, 1280×720, 72 Frames bei 12fps. Analyse führte die
echte HOG-Baseline aus. `runs/timeline-demo.fc.json` ist ein zusätzliches Projekt
mit drei 2-Sekunden-Clips für die Timeline-Demonstration.

Die GUI wurde per Qt-Offscreen instanziiert, bedient und als Screenshot visuell geprüft.
Keine vollständige manuelle Sitzung auf dem nativen Desktop und keine Bewertung mit
echten Umzugsaufnahmen ausgeführt. Headless-Smoke beweist weder Tastaturergonomie
noch Echtzeitperformance der nativen Anwendung.

## Vor MVP ergänzen

Reale Paradeannotation und separate Test-/Trainingsdaten; sichtbare Zielzeit,
Gruppen-F1, ID-Wechsel, Kamerageschwindigkeit und Schnittqualität messen. Lange
4K/8K-Quellen auf Referenzhardware, VFR/Long-GOP und Audio-PTS prüfen. Nativen
Desktopworkflow inklusive Dialogen, laufenden Jobs, Abbruch, Speicherknappheit,
verschobenen Quellen und unterschiedlichen Codecs/Plattformen manuell abnehmen.
