# Anforderungsdokumentation

Stand: 2026-12-26. Dieses Dokument trennt Zielanforderungen von nachgewiesenem
Prototypumfang. „Muss“ bezeichnet das Ziel-MVP, nicht automatisch bereits implementierte Funktionen.

## Produkt und erster Anwendungsfall

Eine lokale Desktopanwendung wandelt lange, gestitchte 360°-Aufnahmen eines
Faschingsumzugs in kontrollierbare flache Filme um. Eine einzelne Person importiert
Material, lässt Gruppen-/Kameravorschläge erzeugen, korrigiert die Timeline und exportiert.
Kostümgruppen, Wagen, Musikgruppen, Zuschauer, Überlappungen und Verdeckungen sind
relevante Situationen. Die Software liefert Vorschläge; der Mensch bestätigt den Schnitt.

## Abgrenzung

MVP: ein Quellvideo pro Projekt, bereits gestitchtes Equirectangular-Material, lokale
Modelle, nichtdestruktive Timeline, flacher SDR-MP4-Export mit Originalton.
Später: mehrere Quellen, EDL/OTIO, weitere Veranstaltungen und Ausgabeprofile.
Außerhalb: Cloudverarbeitung, Gesichtserkennung/Personenidentifikation, Liveübertragung,
automatisches Kamerastitching, Musikgenerierung und vollständiger professioneller NLE-Ersatz.

## Funktionale Anforderungen und Abnahme

| ID | Priorität | Anforderung | Messbare Abnahme | Stand |
|---|---|---|---|---|
| F01 | Muss | Lokales Video importieren und Metadaten prüfen | Gültiges 2:1-Video öffnet; falsches Format/defekte Datei erklärt | Prototyp |
| F02 | Muss | Quellen unverändert lassen | Dateihash vor/nach Bearbeitung gleich; Export auf Quelle wird verweigert | Prototyp |
| F03 | Muss | Perspektivische Vorschau aus 360° | 0°, ±90°, Naht und Seitenverhältnis durch Geometrietests belegt | Prototyp |
| F04 | Muss | Lokale Personen-/Objektdetektion | Offline-Inferenz; Metadaten zu Modell, Lizenz und Version dokumentiert | HOG-Baseline |
| F05 | Muss | Räumlich/zeitlich zusammengehörige Umzugsgruppen erkennen | Annotiertes Parade-Testset, Gruppenmetriken und Fehleranalyse | Nur Winkelheuristik |
| F06 | Muss | Stabile Track-/Gruppen-IDs bei Verdeckung | Keine unnötigen ID-Wechsel in annotierten Sequenzen; Metrik vor MVP festgelegt | Offen |
| F07 | Muss | Virtuelle Kamera folgt gewählter Gruppe | Glatte Bewegung über ±180°, Ziel bleibt sichtbar, begrenzte Winkelgeschwindigkeit | Horizontale Baseline; Limit offen |
| F08 | Muss | Konfigurierbare Schnittregeln | Validierte Profile; gleiche Inputs/Regeln erzeugen gleiche Entscheidungen | Zeitfenster-Baseline |
| F09 | Muss | Gruppenabhängige Schnittvorschläge | Neue Gruppe startet Segment nach konfigurierter Hysterese; kein Flattern | Offen |
| F10 | Muss | Grafische Timeline und Seek | Clips, Start/Ende, Aktivierung und aktueller Quellzeitpunkt sichtbar | Prototyp |
| F11 | Muss | Manuelle Korrektur von Clips/Kamera | Start/Ende verschieben, teilen, löschen, Blickrichtung überschreiben | Aktivierung + fester Yaw |
| F12 | Muss | Projekt speichern/wieder öffnen | Roundtrip erhält Regeln, Clips, Aktivierung und Kamerakeyframes | Prototyp |
| F13 | Muss | Reproduzierbarer MP4-Export | Decodierbares 16:9-H.264/AAC, nur aktivierte Clips; Zielschutz | Prototyp |
| F14 | Muss | Originalton passend schneiden | A/V-Abweichung maximal ein Frame auf CFR-Testmaterial | Integrationstest + Feldprüfung |
| F15 | Muss | Jobs anzeigen und abbrechen | UI bleibt bedienbar, Fortschritt, sicherer Abbruch ohne halbe Zieldatei | Thread; Abbruch offen |
| F16 | Soll | Proxy und Cache | Lange 4K/8K-Datei bearbeiten ohne Originalkopie/RAM-Vollbeladung | Offen |
| F17 | Soll | Undo/Redo | Letzte 50 Timelineoperationen reversibel | Offen |
| F18 | Soll | Neue lokale Modelle ergänzen | Austausch ohne UI-/Fachmodelländerung; explizite Modellwahl | Detector-Injektion als Anfang |

## Schnittregeln

Prototyp: Analyseintervall 0.1–10s, Gruppendistanz 1–180°, Glättung α in (0,1],
FOV 20–140°, positive Clip-Min-/Maxdauer mit min ≤ max. α bedeutet Anteil der neuen
Zielposition: kleiner ist ruhiger. Größte räumliche Personengruppe hat Vorrang,
bei Gleichstand zählt Nähe zur bisherigen Kamera. Ohne Treffer: Kamera halten,
Clip als „Manuell prüfen“ erhalten. Maximumdauer ist hart, Minimum ein weiches Ziel;
kurze/unpassend teilbare Quellen dürfen kürzere Segmente erzeugen.

Ziel-MVP zusätzlich: Mindestpersonenzahl, Verweildauer, Ein-/Austritt, Priorität
von Gruppen/Wagen, Vor-/Nachlauf, Verdeckungstoleranz, Schwenkgeschwindigkeit und
Beschleunigung, Mindestabstand zwischen Schnitten, feste/automatische Kamera,
manueller Override mit Vorrang. Prioritätsfolge: manuelle Entscheidung → Schutzregeln
für Kamera → Gruppenrelevanz → Schnittlängen → Fallback. Konflikte müssen sichtbar sein.

## Nichtfunktionale Anforderungen

| ID | Ziel | Abnahme |
|---|---|---|
| N01 | Lokal und offline nach Installation | Kein Netzwerkzugriff beim Import, Analyse, Vorschau oder Export |
| N02 | Ressourcen begrenzen | Streaming statt Vollvideo im RAM; spätere Benchmarkgrenze pro Zielhardware festlegen |
| N03 | Reaktionsfähigkeit | UI antwortet während Jobs; Proxyziel ≥24 Vorschau-fps auf definierter Referenzhardware |
| N04 | Reproduzierbarkeit | Versionsstand, Modell, Profil und Tests dokumentieren; keine versteckten Downloads |
| N05 | Sicherheit und Datenintegrität | Keine Shellinterpolation, Quellen nicht überschreiben, Projektversion validieren |
| N06 | Portabilität | macOS zuerst; Windows/Linux vor Freigabe mit Installation/FFmpeg/GUI testen |
| N07 | Wartbarkeit | Fachmodell ohne Qt; Services unabhängig testbar; gemeinsame Agentenanweisungen |
| N08 | Datenschutz | Keine Telemetrie oder biometrische Identifikation; Medien außerhalb Git; lokale Löschung möglich |
| N09 | Nachvollziehbarkeit | Entscheidungen mit Quelle, Regeln, später Modellversion/Confidence und Gründen verknüpfen |
| N10 | Bedienbarkeit | Deutsche UI, Tastaturbedienung und verständliche Fehlermeldungen; Kontrastprüfung vor MVP |

## Daten und Formate

Quellen: lokal verfügbare MP4/MOV/MKV/AVI, soweit OpenCV/FFmpeg decodieren; Prototyp
2:1-Material und konstante Bildrate empfohlen. Raw-Fisheye wird nicht unterstützt.
Projekt: JSON schema_version=1 mit absolutem source-Pfad, duration, fps, rules,
clips[start,end,label,enabled,keyframes[time,yaw]]. Zeiten sind Quellsekunden,
Intervalle links geschlossen/rechts offen. Keyframes bleiben bei deaktivierten Clips erhalten.
Quelle verschieben: derzeit JSON-Pfad manuell korrigieren, Relink-Dialog folgt.
Projekt-JSON ist eigene Serialisierung, kein Austauschstandard.

## Risiken und offene Produktentscheidungen

- Verkleidungen, dichte Mengen und Kamerabewegung machen HOG unzuverlässig.
- Nähe allein bedeutet keine gemeinsame Umzugsgruppe; Training/Annotation notwendig.
- Bildnaht, extreme Breite, Rolling Shutter, VFR und Audio-Zeitstempel brauchen reale Tests.
- Kameramodell, Auflösung, typische Dateidauer, Bildrate und stationäre/bewegte Aufnahme unbekannt.
- Zielhardware, gewünschte Ausgabeprofile und Gruppenkategorien noch festzulegen.
- Qualitätszielvorschlag für Pilot: ≥0.80 Gruppen-F1, ≥90% sichtbare Zielzeit,
  höchstens 1 unbeabsichtigter Zielwechsel/Minute. Diese Werte sind unbestätigt;
  nach ersten annotierten Clips und Hardwarebaseline gemeinsam entscheiden.
- Rechte an Aufnahmen und Modellen werden vor Nutzung/Freigabe vom Projektverantwortlichen geklärt.

## Abnahme des ersten Prototyps

Installation mit Python 3.12, GUI-Start, Demo → Analyse → Projekt-Roundtrip →
MP4-Export laufen lokal. Tests belegen Panorama-Geometrie, Nahtinterpolation,
Regelvalidierung, Auswahl und Audioexport. Keine behauptete semantische Gruppenqualität.
Reale Paradeabnahme und produktionsreife Bearbeitung sind separate Roadmap-Gates.
