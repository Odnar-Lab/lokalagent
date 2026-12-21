# Mitarbeiten / Contributing

Danke für dein Interesse! / Thanks for your interest!

## Entwicklung / Development

LokalAgent benötigt nur Python 3.10 oder neuer und keine weiteren Pakete.

```
python -X utf8 -m unittest discover -s tests -v
python tests/check_i18n.py
```

Beide Befehle sollen ohne Fehler durchlaufen, bevor du einen Pull Request öffnest.

## Regeln

- **Deutsch ist der Schlüssel:** Texte stehen im Quelltext auf Deutsch (`tr("…")` in Python, `t('…')` in JavaScript). Die englischen Texte kommen in `lokalagent/lang/*.py` und `lokalagent/web/lang/*.js`. `tests/check_i18n.py` meldet Fehlendes.
- **Keine Abhängigkeiten:** Die Standardbibliothek reicht. Optionale Pakete (zum Beispiel `pypdf`) werden nur geladen, wenn vorhanden.
- **Kein Build-Schritt:** Die Oberfläche ist reines JavaScript in `lokalagent/web`.
- **Sicherheit zuerst:** Änderungen an Rechten, Pfadprüfungen oder Netzwerkzugriff brauchen einen Test.
- **Keine persönlichen Daten:** Keine echten Namen, Pfade, Adressen oder Schlüssel in Code, Tests, Bildern oder Issues.
- **Kleine Pull Requests:** Eine Änderung pro Pull Request, mit kurzer Beschreibung, was und warum.

## Aktueller Schwerpunkt

Bis auf Weiteres gibt es keine neuen großen Funktionen. Der Schwerpunkt liegt auf Sicherheit, Einfachheit, Tests und Dokumentation. Pull Requests, die genau dazu beitragen, sind besonders willkommen. Einen Überblick über den Aufbau gibt [docs/ARCHITEKTUR.md](docs/ARCHITEKTUR.md).

## Fehler melden

Nutze die Vorlage unter Issues. Hänge keine echten Chats, Zugangsdaten oder Protokolle mit persönlichen Daten an. Die Datei `audit.log` kannst du vorher durchsehen und kürzen.
