# Roadmap

Keine belastbaren Termine ohne reale Aufnahme und Referenzhardware. Gates sind wichtiger
als Kalenderdaten; jeder Meilenstein liefert ein demonstrierbares Ergebnis.

| Phase | Ergebnis | Abnahme/Gate | Abhängigkeit |
|---|---|---|---|
| M0 Prototyp | Lokaler Import → Analyse → Timeline → Projekt → Export | Automatisierte Tests, GUI-Smoke, synthetischer End-to-End-Lauf | Python 3.12/FFmpeg |
| M1 Datengrundlage | Annotationsschema, reale Paradeclips, Modellvergleich, verlässlicher Jobabbruch | Rechte/Modelllizenz dokumentiert; Baseline-Metriken und Hardwaremessung | Zugriff auf reale Clips |
| M2 Intelligenter Schnitt | Track-IDs, zeitliche Gruppen, Wechselhysterese, Kameralimit, Vor-/Nachlauf | Manuell bestätigte Qualitätsziele F05–F09 auf separatem Testset | M1 |
| M3 Editor-MVP | Drag/Trim/Split, Undo, Relink, Proxy, Audio-Vorschau | Aufgaben ohne JSON-Edit möglich; lange Quelle bedienbar, A/V-Prüfung | M2; UI kann parallel vorbereitet werden |
| M4 Pilot | Tatsächlicher Faschingsfilm, Profilfeinschliff, Recovery, Installationspaket | Anwender nimmt Film und Workflow ab; bekannte Fehler dokumentiert | M3 |
| M5 Ausbau | Weitere Events, mehrere Quellen, Austauschformate, GPU | Konkreter Bedarf und gemessener Engpass | Pilotfeedback |

Erste nächste Arbeit: T010 – repräsentative Aufnahmen und Annotationen. Ohne diese
Grundlage wäre ein Modellwechsel allein kein Beleg für bessere Gruppenqualität.
