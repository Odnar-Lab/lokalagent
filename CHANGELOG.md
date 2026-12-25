# Changelog

Format nach [Keep a Changelog](https://keepachangelog.com/de/1.1.0/), Versionen nach [Semantic Versioning](https://semver.org/lang/de/).

## [0.5.2] - 2026-12-25

**LokalAgent heißt jetzt Lacuna Agent.** Dies ist die letzte Version unter dem alten Namen. Neue Adresse: https://github.com/Odnar-Lab/lacuna-agent

### Geändert
- Hinweis auf den neuen Namen in der Oberfläche und in den READMEs. Sonst ändert sich nichts.
- Verbesserungen für die Sicherheit gibt es nur noch in Lacuna Agent. Ein baldiger Umstieg wird empfohlen. Agenten, Chats und Schlüssel bleiben dabei erhalten: LokalAgent beenden, Lacuna Agent entpacken und starten.

## [0.5.1] - 2026-12-23

### Sicherheit
- Ein Projektchat blieb nicht privat, wenn ein privater Archivchat herausgenommen oder gelöscht oder das Projekt aufgelöst wurde. Internetsuchen liefen danach ohne Rückfrage. Betroffen: 0.5.0. Chats, die vor dem Update entfernt wurden, erhalten die Markierung nicht nachträglich.
- Agenten in Rechteklasse 3 konnten Schlüssel im Ordner `.ssh` ohne Rückfrage lesen. Die Dateiwerkzeuge sind dort jetzt gesperrt, und Befehle, die `.ssh` nennen, fragen nach. Ein eigenes Skript kann die Sperre weiterhin umgehen.
- `git clean -f`, `find -delete` und Befehle an die Steuerung von LokalAgent fragen jetzt nach.

### Hinzugefügt
- Klick oder Rechtsklick auf das Schloss zeigt, was einen Chat privat macht. Der Schutz lässt sich dort für diesen Chat aufheben und wieder einschalten, nur am Rechner selbst.
- Arbeitet ein Projekt mit einem Online-Anbieter, fragt LokalAgent, bevor bisher lokale Chats dorthin gehen.

### Behoben
- Ein Chat, der während des Zusammenfassens gelöscht oder aus dem Projekt genommen wurde, kam zurück.

## [0.5.0] - 2026-12-23

### Hinzugefügt
- Projekte: ein fortlaufender Projektchat mit eigenem Arbeitsordner. Er kennt die früheren Chats des Projekts in Kurzfassung und kann sie durchsuchen. Die früheren Chats liegen in einem Archiv, das rechts aufklappt und nur gelesen wird.
- Ordner für Chats.
- Mehrere Chats auswählen (Strg oder Umschalt und Klick, am Handy langes Drücken), dann per Rechtsklick gemeinsam löschen oder verschieben.
- Fehlt einem Modell die Bild-Datei (mmproj), sagt LokalAgent das beim Agenten und bietet den Download oder den Link an.
- Ab einer Minute zeigt die Arbeitszeile Dauer, Schritt, Websuchen und gelesene Dateien.
- Sieht ein Agent dieselbe Seite, Suche oder Dateistelle zum achten Mal an, erscheint ein Hinweis mit „Jetzt antworten lassen“. Der Lauf wird dafür nicht angehalten.

## [0.4.8] - 2026-12-22

### Hinzugefügt
- Werkzeug „Ergebnis ansehen“: Ein Agent mit Bildverständnis sieht HTML-Seiten, deren Druckbild, PDF-Seiten und Bilder selbst an. Die Seite läuft dabei ohne Netz. In HTML-Seiten klickt das Werkzeug vorher genannte Knöpfe an und meldet deren Wirkung und Skriptfehler. Bei vorhandenen Agenten erst unter Werkzeuge einschalten.
- Findet `edit_file` den alten Text nicht, nennt LokalAgent die ähnlichste Stelle mit Zeilennummern.
- Liest ein Agent eine große Datei erneut, weist LokalAgent ihn auf die gezielte Suche hin.
- Browser: Bleibt eine Seite nach geändertem Filter, geänderter Sortierung oder Seitenwahl fast gleich, sagt LokalAgent dem Agenten, dass die Änderung vermutlich nicht gewirkt hat.

### Geändert
- Beim Zusammenfassen langer Chats streicht LokalAgent überholte Entscheidungen, statt alten und neuen Stand nebeneinander zu behalten.
- Unter Windows schickt LokalAgent die Benachrichtigung selbst: mit eigenem Namen und Zeichen, rund 25 Sekunden sichtbar, ein Klick holt das Fenster nach vorn. Dafür entstehen zwei Einträge in der Benutzer-Registrierung, die beim Ausschalten entfernt werden.
- Unter Linux und macOS bleibt die Meldung rund 25 Sekunden sichtbar und zeigt das LokalAgent-Zeichen.

### Behoben
- Die Suche im Verlauf findet jetzt auch mehrere Stichwörter, die nicht direkt hintereinander stehen.

## [0.4.7] - 2026-12-22

### Behoben
- Die Einstellungen sind wieder in aufklappbare Gruppen sortiert. Seit 0.4.5 war die Gruppierung durch die neue Karte „Benachrichtigungen“ ausgefallen.

## [0.4.6] - 2026-12-22

### Behoben
- Das Nachschlagen im eigenen Verlauf (`search_history`) macht einen Chat nicht mehr „privat“. Vorher lösten dadurch auch Begriffe aus früheren Websuchen Rückfragen aus.
- Antwortet das Modell gar nicht, versucht LokalAgent es einmal neu und meldet es danach, statt den Auftrag wortlos zu beenden.
- Befehlsausgaben von Python-Skripten unter Windows zeigen Umlaute jetzt richtig (vorher `�`).
- `search_files` durchsucht jetzt auch eine einzelne Datei (vorher immer „Keine Treffer“). Ein fehlender Pfad oder eine Datei über 1 MB wird gemeldet.

### Geändert
- Die Rückfrage zum Datenschutz nennt jetzt, was den Chat privat macht (zum Beispiel Bilder oder Dateizugriffe).
- Die Hinweise unten rechts lassen sich mit einem Klick schließen, damit sie Senden und Stopp nicht blockieren. Die Download-Karte sitzt jetzt über dem Eingabefeld und wandert mit, wenn es wächst.
- Fehlt Agenten mit Befehlswerkzeug ein Programm, versuchen sie es zuerst mit dem Vorhandenen. Erst nach drei daran gescheiterten Versuchen schlagen sie die Installation vor, mit Befehl zum Deinstallieren; nach der Aufgabe schlagen sie das Entfernen vor.
- Der Knopf „Rückgängig“ ist kleiner und steht rechts in der Werkzeugkarte.

## [0.4.5] - 2026-12-22

### Neu
- „Rückgängig“ an der Werkzeugkarte: Vor dem Ändern einer vorhandenen Datei wird der Stand vor dem Auftrag gesichert (höchstens 10 MB je Datei, 200 MB insgesamt, 7 Tage, mit dem Chat gelöscht).
- Systembenachrichtigung „Fertig“ oder „Freigabe nötig“, wenn LokalAgent nicht im Vordergrund ist (Einstellungen → Benachrichtigungen, Standard aus).

### Sicherheit
- Modelle von Hugging Face werden nach dem Download gegen die SHA-256-Prüfsumme geprüft.
- Befehle mit Netzzugriff fragen in Chats mit privaten Daten in allen Rechteklassen nach (nur bekannte Muster).

### Dokumentation
- README (DE/EN): Die Vergleiche mit anderen Programmen in der Einleitung und im Abschnitt „Herkunft“ sind gestrichen. Die Aussage „kein Code übernommen“ bleibt.
- Handbuch (DE/EN): neuer Abschnitt „Welche Adressliste wofür?“ in Kapitel 14. Er erklärt den Unterschied zwischen den *Erlaubten Internetadressen* (Webseite abrufen, vor allem in Chats mit privaten Daten) und den *Erlaubten Adressen* des Browsers, mit Tabelle und Beispielen. Querverweise in den Kapiteln 10 und 14.

## [0.4.4] - 2026-12-21

### Neu
- **Aktualisierungsskript** `lokalagent/updater.py` (Windows: `Aktualisieren.cmd`, sonst `aktualisieren.sh`) und Knopf „Automatisch aktualisieren“ in der Update-Karte. Der Nutzer prüft zuerst und wählt dann: automatisch aktualisieren, von Hand aktualisieren (Schritte und Link) oder nicht aktualisieren (Version ignorieren). Das Skript lädt Archiv und `SHA256SUMS.txt` nur von `github.com` des Projekts, prüft die Prüfsumme, entpackt sicher (keine absoluten Pfade, kein „..“, keine Verweise, begrenzte Größe), prüft, dass die Version im Archiv zur angekündigten passt, sichert die alten Programmdateien im Datenordner (`update-backup`) und spielt sie bei einem Fehler zurück. Chats, Agenten und Einstellungen bleiben unberührt, eigene Dateien im Programmordner ebenso. Git-Installationen werden nicht überschrieben („git pull“). Aus der Ferne ist der Knopf gesperrt, ein Lauf wird im Protokoll festgehalten.
- Der Knopf warnt, wenn Downloads, eine Optimierung oder Agentenaufträge laufen, und startet das Skript erst nach Bestätigung.

### Geändert
- Die Update-Anzeige lädt weiterhin nie etwas selbst herunter. Der Satz dazu lautet jetzt „Ohne deine Zustimmung wird nichts heruntergeladen oder installiert.“

### Tests
- 14 neue Tests für das Aktualisierungsskript: Prüfsumme (auch falsche und fehlende), erlaubte Adressen und Weiterleitungen, unsichere Archive, Versionsprüfung, Austausch mit Sicherung und Zurückrollen, Wahl des Nutzers, Git-Ordner, Status und Start über den Knopf (nur lokal, nicht doppelt, nicht bei laufenden Aufgaben).
- 13 neue Tests für bisher kaum abgedeckte Sicherheitsprüfungen: Weiterleitungen und DNS-Rebinding beim Seitenabruf, Browser-Werkzeug (privater Chat, Adressfreigabe, Download-Pfad), Prüfsumme und Archivpfade bei Downloads.
- 10 neue Tests für den Fernzugriff: Pfad-Liste für Schreib- und Lesezugriffe, Zugangsschlüssel per Kopfzeile und Link, Sperre nach fünf Fehlversuchen, Prüfung von Ursprung und Host (auch IPv6), Erkennung von Proxy-Anfragen, Einstellungen mit Passwortregeln.

### Dokumentation
- README (DE/EN): Abschnitt „Für wen ist LokalAgent?“ unter dem Logo, Link zur Windows-Anleitung beim Download.
- Neu: `docs/ARCHITEKTUR.md` (Dateien, Weg einer Nachricht, Orte der Sicherheitsprüfungen). `CONTRIBUTING.md`: Abschnitt „Aktueller Schwerpunkt“.

## [0.4.3] - 2026-12-21

### Geändert
- Browser-Werkzeug ohne Terminal: Fehlt ein steuerbarer Browser, erklärt die Oberfläche in einfachen Worten, was zu installieren ist (ohne `apt`-Befehl), erkennt Flatpak- und Snap-Browser und prüft auf Knopfdruck („Erneut prüfen“) erneut.
- Windows: `start.cmd` und `Installieren.cmd` suchen Python 3.10 oder neuer (`py -3`, dann `python`). Der Platzhalter aus dem Microsoft Store zählt nicht. Fehlt Python, erscheint ein Fenster (Deutsch oder Englisch) mit Schritten und Link zu python.org.
- Handbuch (DE/EN) und README: Schritt-für-Schritt-Anleitung für Windows ohne Vorkenntnisse (Python installieren, SmartScreen-Hinweis).

## [0.4.2] - 2026-12-21

### Sicherheit
- Browser: `browser_type` mit „submit“ (Enter) fragt in Rechteklasse 2 mit Grund „Formular mit Enter absenden“ nach, denn Enter umging die Prüfung heikler Schaltflächen. Ausnahme: Suchfelder (`type="search"`). In Klasse 3 wie bisher ohne Rückfrage.
- Weitere Muster für Rückfragen bei Befehlen.
- Handbuch und `SECURITY.md` beschreiben ehrlich, was die Rechteklassen nicht leisten (Befehle in Klasse 3, Prompt-Injection, Online-Modelle). Der Schutz vor Datenabfluss gilt als Lücke nur bei eingeschaltetem Schutz und nur für die Internet-Werkzeuge.

### Hinzugefügt
- Agenten-Einstellungen: Warnhinweis, wenn Klasse 3 mit Befehlen und zugleich Internet oder Browser gewählt ist. Er erscheint nur in den Einstellungen.

## [0.4.1] - 2026-12-21

### Hinzugefügt
- Schutz vor Datenabfluss (`netguard.py`): Hat ein Chat private Daten gelesen, fragen Internetzugriffe nach: `web_search` bei auffälligen Anfragen (lang, Mail-Adresse, lange Zahl, Pfad, Adresse, Begriffe aus den gelesenen Dateien), `web_fetch` und `browser_open` bei Adressen außerhalb der Listen `net_allow` beziehungsweise `browser_allow` und bei nicht schlichten Adressen (Abfrageparameter, Fragment, über 150 Zeichen, kodiert wirkender Abschnitt). Reine Recherche-Chats fragen nie. Rechteklasse 1 fragt bei `web_fetch` auf Adressen außerhalb von `net_allow` immer. Jede Rückfrage hat einen Grund, zeigt die vollständige Anfrage und bietet kein „Immer erlauben“.
- Ein Chat gilt als „enthält private Daten“, wenn `read_file`, `list_dir`, `search_files`, `show_file`, `run_command` oder `search_history` erfolgreich waren, Dateien oder Bilder angehängt wurden oder eine Browser-Seite mit Cookies im Profil gelesen wurde. Was der Nutzer selbst tippt, zählt nicht als privat. Ein Schloss in der Kopfzeile zeigt den Zustand an.
- Agenteneinstellungen → Internet: Schalter „Schutz vor Datenabfluss“ (Abschalten nur mit ausdrücklicher Bestätigung, auch serverseitig über `net_guard_confirm` verlangt, dauerhafter Hinweis in der Zusammenfassung) und Liste erlaubter Internetadressen.
- `GET /api/chats/<id>` meldet im Feld `private`, ob der Chat private Daten enthält.
- Handbuch (Deutsch und Englisch, mit neu erzeugten PDF-Dateien): Abschnitt „Schutz vor Datenabfluss“ im Kapitel „Sicherheit im Überblick“.

### Geändert
- Der Zustand „enthält private Daten“ wird bei jedem Aufruf aus dem Chatverlauf bestimmt und nicht im Chat gespeichert. Dadurch gilt der Schutz sofort auch für Chats aus älteren Versionen, die schon Dateien gelesen haben.
- Neue Agenten und bestehende Agenten bekommen `net_guard = true` und `net_allow = []`.

### Behoben
- Einstellungen: Der Bereich „Fernzugriff“ erschien kurz vor den zugeklappten Gruppen.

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
