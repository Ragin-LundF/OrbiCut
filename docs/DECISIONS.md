# Architecture Decision Records

Alle folgenden Entscheidungen: angenommen am 2026-12-26 für den Prototyp.

## ADR-001 Python 3.12 und lokale Desktopanwendung

Vorgabe: Python 3.12, OpenCV, lokale KI, FFmpeg. Umsetzung als src-Paket und PySide6-UI.
Alternative Browseroberfläche verworfen, um lokalen Dateizugriff und Timeline ohne Server
bereitzustellen. Folge: Qt-Wheels und Plattformtests nötig. Vorhandene .venv (3.15)
bleibt erhalten; dedizierte .venv312 ist der Projektinterpreter.

## ADR-002 HOG/SVM als sofort nutzbare lokale Baseline

OpenCV liefert ein trainiertes Personenmodell ohne separaten Download. Inferenz auf
vier Perspektiven reduziert Panoramaverzerrung. Das ist klassische lokale ML, kein
modernes tiefes Gruppenmodell. Alternative ONNX-Objektdetektoren folgen nach Auswahl,
Lizenzprüfung und Testdaten. Folge: niedrige erwartete Qualität bei Kostümen, Wagen,
Verdeckung; kein semantisches Qualitätsversprechen und keine Personenidentifikation.

## ADR-003 Gruppen sind vorläufig Winkelcluster

Räumliche Nähe liefert sofort nachvollziehbare Vorschläge. Stabile IDs und tatsächliche
Zugehörigkeit sind bewusst noch nicht ableitbar. Größte Gruppe + Kontinuität wählt die
Kamera. Folge: Zuschauer können dominieren; MVP benötigt zeitliche, räumliche und
gegebenenfalls gelernte Merkmale mit Annotationen. Zeitfenster sind zunächst Schnittbasis.

## ADR-004 Gemeinsame OpenCV-Projektion, FFmpeg für Encoding/Ton

Preview und Export benutzen dieselbe mathematische Projektion und dynamische Yaw-Tracks.
FFmpeg v360 wäre für statische Projektionen geeignet, wird hier zugunsten gemeinsamer
Geometrie nicht im Export benutzt. FFmpeg übernimmt Codec, Ton und Zusammenführung.
Folge: CPU-Projektion langsam; Remap-Caching/GPU später messen, nicht vorzeitig optimieren.

## ADR-005 Versioniertes JSON und Markdown-Aufgaben

Ein Nutzer, ein Quellvideo, lokale Dateien: JSON-Projekte und versionierte Markdown-Dokumente
reichen zunächst aus. Keine Datenbank und kein externer Issue-Tracker nötig. Absoluter
Quellpfad ist einfach, aber nicht portabel; Relink und Migrationen sind Folgeaufgaben.
AGENTS.md ist kanonisch, CLAUDE.md verweist darauf. Kein agentenspezifischer Wissenssilo.

## ADR-006 Originalschutz und kein automatisches Überschreiben

Exports schreiben temporär im Zielverzeichnis und veröffentlichen erst nach Erfolg,
ohne bestehende Datei zu ersetzen. Medien bleiben aus Git. Einzelne Projekt-JSON-Dateien
können beim bewussten Speichern atomar ersetzt werden. Kein Remote/Push angelegt.

## Quellen für technische Entscheidungen

- [OpenCV HOG/SVM API](https://docs.opencv.org/4.5.5/d5/d33/structcv_1_1HOGDescriptor.html)
- [Qt for Python Installation](https://doc.qt.io/qtforpython-6/gettingstarted.html)
- [FFmpeg Filterdokumentation einschließlich v360/Audiofiltern](https://www.ffmpeg.org/ffmpeg-filters.html)

Abhängigkeiten und lokale Ausführbarkeit werden zusätzlich im Testlauf überprüft;
API-Dokumentation ersetzt keine Qualitätsmessung am Umzug.
