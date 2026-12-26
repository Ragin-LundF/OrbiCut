# Aufgabenverwaltung

Statuswerte: TODO, DOING, BLOCKED, DONE. Owner ist genau ein Mensch/Agent oder „offen“.
Vor Änderungen Aufgabe übernehmen, nach Abschluss Evidenz und Handover ergänzen.
Neue IDs fortlaufend vergeben; Änderungen an Abnahme begründen. „DONE“ erfordert
implementiertes Ergebnis, passende Checks und aktualisierte Dokumentation.

| ID | Phase | Status | Owner | Aufgabe / Definition of Done | Abhängigkeit |
|---|---|---|---|---|---|
| T001 | M0 | DONE | Codex | Python-3.12-Paket, lokale Git-Basis, gemeinsame Instruktionen; installierbar | – |
| T002 | M0 | DONE | Codex | Anforderungen, Architektur, ADR, Roadmap, Aufgaben und Übergabe vorhanden | – |
| T003 | M0 | DONE | Codex | 2:1-Import, perspektivische Vorschau; Geometrie-/Fehlertests | T001 |
| T004 | M0 | DONE | Codex | Lokale HOG-Inferenz, Winkelcluster und Kamera; Nahttest, echte Inferenz ausführbar | T003 |
| T005 | M0 | DONE | Codex | Regeln und versionierter JSON-Roundtrip mit Validierung | T003 |
| T006 | M0 | DONE | Codex | GUI-Timeline, Seek, Aktivierung, manuelle Richtung, Hintergrundjobs; Offscreen-Smoke | T004,T005 |
| T007 | M0 | DONE | Codex | Dynamischer MP4-/Audioexport, Quellschutz; Integrationstests | T005 |
| T008 | M0 | DONE | Codex | Demo, CLI, Prüfbericht und reproduzierbarer Abhängigkeitsstand | T006,T007 |
| T010 | M1 | TODO | offen | Reale Beispiele beschaffen/annotieren: Verdeckung, Zuschauer, Wagen, Naht; separates Testset; Metrikziele bestätigen | Nutzer stellt Material bereit |
| T011 | M1 | TODO | offen | Referenzhardware und 4K/8K-Laufzeit/RAM messen; Profilbericht | T010 |
| T012 | M1 | TODO | offen | HOG vs lokaler ONNX-Detektor vergleichen; Modellmanifest, Lizenz, Prüfsumme; kein Auto-Download | T010 |
| T013 | M1 | TODO | offen | Jobabbruch/Exportfortschritt; Abbruchtest während Decode und FFmpeg; keine halbe Ausgabe | T007 |
| T020 | M2 | TODO | offen | Detection-/Track-/Group-Modelle und stabile IDs mit Verdeckungstoleranz | T010,T012 |
| T021 | M2 | TODO | offen | Gruppenwechsel-/Prioritätsregeln, Hysterese, Vor-/Nachlauf; deterministische Tests | T020 |
| T022 | M2 | TODO | offen | Yaw/Pitch/FOV-Tracks, Geschwindigkeits-/Beschleunigungslimit; Naht und Zielverlust testen | T020 |
| T030 | M3 | TODO | offen | Trim/Split/Drag und Undo/Redo; Tastatur- und Fehlerzustände testen | T021 |
| T031 | M3 | TODO | offen | Proxycache/PTS-genaues Decoding, VFR- und Long-GOP-Tests | T011 |
| T032 | M3 | TODO | offen | Audio-Vorschau und durchgängiger A/V-Export ohne Segmentpadding; Sync auf Langclip messen | T031 |
| T033 | M3 | TODO | offen | Relink, portable Pfade, Projektmigration und Recovery; beschädigte Datei testen | T005 |
| T040 | M4 | TODO | offen | Manueller Desktoptest auf macOS, Windows/Linux smoke, Packaging/Lizenzen | M3 |
| T041 | M4 | TODO | offen | Pilotfilm prüfen, Qualität und Bedienbarkeit abnehmen | T040 |

## Arbeitsprotokoll

2026-12-26 · Codex: M0 implementiert. Exakte Tests/Umgebung stehen in TESTING.md,
bekannte Grenzen und nächster Einstieg in HANDOVER.md. T010 benötigt echte Aufnahmen;
andere technische Folgeaufgaben können unabhängig gestartet werden.
