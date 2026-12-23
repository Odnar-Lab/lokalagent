# Sicherheit / Security

## Sicherheitslücke melden / Reporting a vulnerability

Bitte melde Sicherheitslücken **nicht** als öffentliches Issue. Nutze auf GitHub den Reiter **Security → Report a vulnerability** (privates Melden). Beschreibe, was passiert, wie man es nachstellt und welche Version betroffen ist. Schicke keine echten Zugangsdaten und keine persönlichen Daten mit.

Please do **not** report security issues as public issues. Use the **Security → Report a vulnerability** tab on GitHub (private reporting). Describe what happens, how to reproduce it and the affected version. Do not include real credentials or personal data.

## Was als Sicherheitslücke zählt / Scope

- Ausbrechen aus dem Arbeitsordner, Umgehen der Rechteklassen oder der Rückfragen bei gefährlichen Befehlen und Systempfaden.
- Zugriff auf die Oberfläche von außerhalb von `127.0.0.1` oder der Tailscale-Adresse, Umgehen der Anmeldung des Fernzugriffs.
- Weiterleitung von Zugangsdaten oder Daten an fremde Server.
- Datenabfluss über die Internet-Werkzeuge (`web_search`, `web_fetch`, `browser_open`) in einem Chat mit privaten Daten, ohne Rückfrage und bei eingeschaltetem „Schutz vor Datenabfluss“.
- Ausführen von heruntergeladenem Code ohne Bestätigung.
- Das Aktualisierungsskript (`lokalagent/updater.py`): Entpacken außerhalb des Programmordners, Überspringen der Prüfsummenprüfung, Download von einer anderen Adresse als `github.com` des Projekts, Start ohne Klick des Benutzers. Bekannte Grenze: Die Prüfsumme liegt am selben Ort wie das Archiv und schützt deshalb nicht vor einem manipulierten Release.

Nicht dazu zählen: Datenabfluss durch Befehle in Rechteklasse 3 (dort kann ein Agent alles tun, was der Benutzer tun kann) und durch Agenten, bei denen der Schutz ausgeschaltet ist. Ebenso nicht: Fehlverhalten eines Sprachmodells (zum Beispiel falsche Antworten oder Prompt-Injection durch Webseiten), solange die Schutzmechanismen von LokalAgent (Rechteklassen, Rückfragen) wie beschrieben wirken. Solche Fälle sind als normale Issues willkommen.

## Unterstützte Versionen / Supported versions

Es wird nur die jeweils neueste Version gepflegt. / Only the latest release is maintained.

## Hinweis / Note

Ein Agent mit Rechteklasse 3 kann Befehle auf deinem Computer ausführen, auch solche, die Daten verschicken. Die Liste gefährlicher Befehle fängt nur bekannte Muster und ist eine zusätzliche Hürde, kein Schutz. Der Ordner `.ssh` ist für die Dateiwerkzeuge gesperrt, und Befehle, die ihn nennen, fragen nach. Ein Skript, das den Pfad selbst zusammensetzt, kommt trotzdem an die Schlüssel. Das Aufheben des Schutzes über das Schloss ist eine bewusste Entscheidung des Benutzers und keine Lücke. Dass ein Agent ihn selbst aufhebt, ist eine. Texte aus Webseiten, Mails und Dateien können ein Modell zu Handlungen verleiten (Prompt-Injection), und ein Modell erkennt das nicht zuverlässig. Der Schutz vor Datenabfluss erfasst nur die Internet-Werkzeuge. Bei Online-Modellen gehen alle Inhalte, die der Agent liest, an den Anbieter des Modells. Empfehlung: Klasse 3 nur mit eigenem Arbeitsordner und ohne Internet-Werkzeuge. Siehe Handbuch, Kapitel „Sicherheit im Überblick“.
