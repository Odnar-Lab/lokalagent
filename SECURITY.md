# Sicherheit / Security

## Sicherheitslücke melden / Reporting a vulnerability

Bitte melde Sicherheitslücken **nicht** als öffentliches Issue. Nutze auf GitHub den Reiter **Security → Report a vulnerability** (privates Melden). Beschreibe, was passiert, wie man es nachstellt und welche Version betroffen ist. Schicke keine echten Zugangsdaten und keine persönlichen Daten mit.

Please do **not** report security issues as public issues. Use the **Security → Report a vulnerability** tab on GitHub (private reporting). Describe what happens, how to reproduce it and the affected version. Do not include real credentials or personal data.

## Was als Sicherheitslücke zählt / Scope

- Ausbrechen aus dem Arbeitsordner, Umgehen der Rechteklassen oder der Rückfragen bei gefährlichen Befehlen und Systempfaden.
- Zugriff auf die Oberfläche von außerhalb von `127.0.0.1` oder der Tailscale-Adresse, Umgehen der Anmeldung des Fernzugriffs.
- Weiterleitung von Zugangsdaten oder Daten an fremde Server.
- Ausführen von heruntergeladenem Code ohne Bestätigung.

Nicht dazu zählen: Fehlverhalten eines Sprachmodells (zum Beispiel falsche Antworten oder Prompt-Injection durch Webseiten), solange die Schutzmechanismen von LokalAgent (Rechteklassen, Rückfragen) wie beschrieben wirken. Solche Fälle sind als normale Issues willkommen.

## Unterstützte Versionen / Supported versions

Es wird nur die jeweils neueste Version gepflegt. / Only the latest release is maintained.

## Hinweis / Note

Ein Agent mit Rechteklasse 3 kann Befehle auf deinem Computer ausführen. Gib sie nur Modellen, denen du vertraust. Siehe Handbuch, Kapitel „Sicherheit im Überblick“.
