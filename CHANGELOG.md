# Changelog

Format nach [Keep a Changelog](https://keepachangelog.com/de/1.1.0/), Versionen nach [Semantic Versioning](https://semver.org/lang/de/).

## [Unreleased]

### Hinzugefügt
- Schutz vor Datenabfluss (`netguard.py`): In Chats mit privaten Daten (Datei gelesen, Befehl ausgeführt, Anhang, Bild) fragen `web_search` und `web_fetch` nach, wenn die Suchanfrage auffällig ist oder die Adresse nicht in der Liste erlaubter Internetadressen (`net_allow`) steht. Reine Recherche-Chats fragen nie. Rechteklasse 1 fragt bei unbekannten Adressen immer. Jede Rückfrage zeigt die vollständige Anfrage und bietet kein „Immer erlauben“.
- Agenteneinstellungen → Internet: Schalter „Schutz vor Datenabfluss“ (Abschalten nur nach Warnung und Bestätigung, dauerhafter Hinweis, serverseitig mit `net_guard_confirm` abgesichert) und Liste erlaubter Internetadressen.
- `GET /api/chats/<id>` meldet im Feld `private`, ob der Chat private Daten enthält.

## [0.4.0] - 2026-12-21

### Hinzugefügt
- Englisches Handbuch (HTML und PDF) mit englischen Bildern. In der App öffnet „Handbuch öffnen“ die Fassung in der gewählten Sprache.
- Release-Seite: Beschreibung sagt klar, welche Datei man herunterladen muss. README mit Abschnitt „Download“.
- macOS-Tests laufen nur noch von Hand (GitHub vergibt dafür kaum Rechner).

## [0.4.0-rc1] - 2026-12-21 (Vorabversion)

### Hinzugefügt
- Update-Anzeige (Einstellungen → Hilfe → „Nach Updates suchen“): fragt auf Wunsch bei `api.github.com` nach einer neueren Version. Standardmäßig aus, keine Kennung, nichts wird automatisch heruntergeladen oder installiert.
- Auswahl „Modell laden, sobald LokalAgent startet“ (Einstellungen → Autostart): lädt das Modell beim Start und wärmt es auf.
- Hinweis zur Eignung des Geräts mit Mindestausstattung und Tempo-Einordnung.
- Suche in Hugging Face findet auch Namen mit Quantisierungs-Kürzeln (zum Beispiel `q4_k_m`).
- Neues Symbol und Logo, helles und dunkles Design.

### Geändert
- Leerer Chat aufgeräumt: Auswahl der Skills als Dropdown.
- Eingabefeld zeigt „Nachricht eingeben …“.

### Behoben
- Das Protokoll der Optimierung erscheint nur noch bei dem Modell, das gerade optimiert wird.

## [0.3.29]
Letzter Stand vor der ersten öffentlichen Version.
