# Architektur

## Prinzip

Ein modularer Desktop-Monolith: CLI und PySide6-UI benutzen dieselben Python-Services.
Kein Server, keine Cloud, kein Pluginframework im ersten Prototyp.

```mermaid
flowchart LR
  UI[PySide6 GUI] --> Domain[Project / Rules / Clip / Keyframe]
  CLI[CLI] --> Analyze[Analyse-Service]
  UI --> Analyze
  Analyze --> CV[OpenCV Decode und lokale HOG-Inferenz]
  Analyze --> Plan[Winkelgruppen / Kamera / Schnittplan]
  Plan --> Domain
  Domain --> JSON[Lokales Projekt-JSON]
  UI --> Export[Export-Service]
  CLI --> Export
  Export --> Projection[OpenCV 360-Perspektive]
  Projection --> FFmpeg[FFmpeg Video / Audio / Concat]
```

## Module und Zuständigkeiten

| Datei | Verantwortung |
|---|---|
| domain.py | Validierte, serialisierbare Regeln/Clips, Winkelinterpolation, Speichern/Laden |
| vision.py | Equirectangular → perspektivische Projektion, lokale HOG-Inferenz, Kreisgruppen |
| pipeline.py | Metadaten prüfen, zeitlich samplen, Zielwahl, glätten, segmentieren |
| export.py | Dynamische Kamera rendern, FFmpeg-Encoding, Audio-Trim, Concat, atomare Zielerstellung |
| gui.py | Vorschau/Timeline/Regelformular, Benutzeraktionen und Hintergrundjobs |
| cli.py | Automatisierbarer Einstieg ohne GUI-Abhängigkeit bei Analyse/Export |
| demo.py | Synthetisches Testmaterial erzeugen |

## Koordinaten und Zeit

Panorama u=0.5 entspricht yaw=0°, rechts ist positiv, Wrap bei ±180°. Vertikal
v=0.5 ist Horizont, unten positiv. Kamera aktuell pitch=roll=0, perspektivisches
FOV horizontal; vertikales Sichtfeld folgt dem Seitenverhältnis. Keyframe-Yaw
darf außerhalb ±180° liegen, um kontinuierliche Bewegungen abzubilden.
Interpolation nutzt den kürzesten Kreisbogen. Export und Vorschau verwenden dieselbe Projektion.
Quellzeiten in Sekunden; Exportfps entspricht nomineller Quellfps. VFR bleibt ein Risiko.

## Analyseablauf

1. Videoformat und positive Metadaten prüfen; kein implizites Stitching.
2. Alle sample_seconds einen Frame lesen; vier überlappende 100°-Perspektiven erzeugen.
3. OpenCV-HOG/SVM erkennt Personenrechtecke; Zentren werden in Yaw umgerechnet.
4. Nahe Winkeltreffer innerhalb 5° werden dedupliziert (kann dicht stehende Menschen verschmelzen).
5. Zirkuläre Zusammenhangskomponenten gruppieren nach Winkelabstand. Größte Gruppe
   gewinnt; bei Gleichstand die räumlich kontinuierlichere. Kettengruppen sind möglich.
6. Kamera glätten: yaw += α * shortest_delta(target, yaw). Bei fehlenden Treffern halten.
7. Begrenzte Zeitfenster erzeugen; keine semantische Gruppenzuordnung oder Szenenwechselerkennung.

Detektor ist injizierbar (Objekt mit detect(frame) → list[Yaw]). Spätere Modelle
sollten Detection-DTOs mit Box/Klasse/Confidence und Modellmanifest liefern; das ist
eine geplante Schnittstellenerweiterung, noch kein vorhandenes Framework.

## Export und Fehler

Jeder aktive Clip wird streamingweise perspektivisch gerendert und an FFmpeg per
rawvideo-Pipe geschickt. FFmpeg trimmt die erste optionale Originaltonspur und codiert
H.264/AAC. Temporäre Clips werden zusammengefügt. Endergebnis wird per Hardlink im
gleichen Dateisystem exklusiv angelegt; vorhandene Ziele werden nicht überschrieben.
Temporärdaten werden bei Erfolg und Fehler entfernt. Ausreichend freier Speicher nötig.
Für jedes Segment erfolgt Audio-Neucodierung; AAC-Padding kann an Segmentgrenzen wirken.
MVP braucht langfristig eine durchgehende Sample-/PTS-basierte Exportpipeline.

Domainvalidierung lehnt unbekannte Versionen, nichtendliche Werte, überlappende Clips
und ungültige Keyframe-Zeiten ab. UI zeigt Fehler an; CLI liefert Exitcode 1 für
erwartete Eingabe-/Dateifehler. Jobfehler gelangen über Qt-Signale zum Hauptthread.
Während Jobs sind mutierende Bedienelemente gesperrt; Abbrechen folgt in M1.

## Erweiterung ohne Neuentwurf

M1: reale Testdaten, Detection-/Track-/Group-DTOs, Modellmanifest und stabile IDs.
M2: ereignisbasierter Regelplaner und winkelgeschwindigkeitsbegrenzte Kamera mit Pitch.
M3: editierbare Timelinekommandos, Undo, Proxycache und Jobs mit Abbruchtoken.
UI kennt dabei weiter nur Fachobjekte und Services. Keine Modelldownloads im UI-Code.
