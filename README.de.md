<p align="center"><img src="docs/bilder/logo.png" alt="LokalAgent" width="420"></p>

# LokalAgent

> **LokalAgent heißt jetzt [Lacuna Agent](https://github.com/Odnar-Lab/lacuna-agent).** Version 0.5.2 ist die letzte unter dem alten Namen. Verbesserungen für die Sicherheit gibt es nur noch dort, steige deshalb bald um. Deine Agenten, Chats und Schlüssel bleiben erhalten: LokalAgent beenden, [Lacuna Agent](https://github.com/Odnar-Lab/lacuna-agent/releases/latest) entpacken und starten.

[English](README.md) · **Deutsch**

## Für wen ist LokalAgent?

- **Für Einsteiger:** lokale KI-Modelle und Agenten ohne Terminal, ohne Konto und ohne Vorwissen. LokalAgent erkennt deine Hardware, empfiehlt passende Modelle und richtet sie auf Klick ein.
- **Sicherheit zuerst:** drei Rechteklassen, bei jeder Freigabe steht eine Begründung. Neue Agenten haben kein Internet. Ein Schutz vor Datenabfluss prüft Internetzugriffe in Chats mit privaten Daten. Der Datenordner von LokalAgent ist für Agenten gesperrt. Es werden keine Fremdpakete benötigt.
- **Deutsch von Grund auf:** Oberfläche, Handbuch und die Anweisungen an das Modell gibt es auf Deutsch (und auf Englisch).
- **Lokal zuerst:** Online-Modelle gibt es nur auf Wunsch. Der Agent zeigt dann den Hinweis, dass gelesene Inhalte an den Anbieter des Modells gehen.

Lokale und Online-KI-Agenten für Windows, macOS und Linux, einfach einzurichten und übersichtlich. Ohne Electron, ohne Konto, ohne Cloud-Zwang. Die Oberfläche gibt es auf Deutsch und Englisch.

Ein Agent hat einen Namen, ein Modell und eine von drei Rechteklassen. Er kann Dateien lesen und ändern, Befehle ausführen, im Internet suchen und gespeicherte Arbeitsabläufe nutzen.

**Handbuch mit Bildern:** [Deutsch](docs/LokalAgent-Handbuch.html) ([PDF](docs/LokalAgent-Handbuch.pdf)) · [English](docs/LokalAgent-Manual.html) ([PDF](docs/LokalAgent-Manual.pdf)). Es erklärt Installation, alle Funktionen und alle Sicherheitsfunktionen für komplette Einsteiger. In der App folgt es der gewählten Sprache.

## Download

1. Öffne das **[neueste Release](https://github.com/Odnar-Lab/lokalagent/releases/latest)**.
2. Lade unter **Assets** die Datei **`LokalAgent-<Version>.zip`** herunter. Das ist das ganze Programm. Die übrigen Dateien sind freiwillig (Handbuch als PDF, Prüfsumme). „Source code (zip / tar.gz)“ kannst du ignorieren: GitHub fügt diese Dateien automatisch an.
3. Entpacke die Zip-Datei und starte sie wie unten beschrieben. Unter Windows ohne Vorkenntnisse hilft die [Schritt-für-Schritt-Anleitung](docs/LokalAgent-Handbuch.html#k2) im Handbuch (Kapitel 2).

## Schnellstart

Voraussetzung: **Python 3.10 oder neuer** (python.org oder Paketverwaltung). Weitere Pakete werden nicht benötigt.

**Windows ohne Vorkenntnisse:** Zip per Rechtsklick → *Alle extrahieren*, dann Doppelklick auf `start.cmd`. Fehlt Python, erscheint ein Fenster mit Link zu python.org. Dort nicht den gelben Knopf, sondern den Link „Python 3.x.x“ darunter wählen (Standalone-Installer), die Datei starten und im ersten Fenster unten **„Add python.exe to PATH“** ankreuzen, dann *Install Now*. Danach `start.cmd` erneut starten. Meldet Windows „Der Computer wurde durch Windows geschützt“: *Weitere Informationen* → *Trotzdem ausführen*. Die ausführliche Anleitung mit Bildern steht im Handbuch (Kapitel 2).

![Installationsfenster von Python mit gesetztem Haken bei „Add python.exe to PATH“](docs/bilder/win-04-add-to-path.png)

| System | Starten | Verknüpfung anlegen und starten |
|---|---|---|
| Windows | Doppelklick auf `start.cmd` | Doppelklick auf `Installieren.cmd` |
| macOS | im Terminal `sh start.sh` | Doppelklick auf `Installieren.command` (wenn nötig Rechtsklick → Öffnen) oder `sh installieren.sh` |
| Linux | im Terminal `sh start.sh` | `sh installieren.sh` |

Die Oberfläche öffnet sich als eigenes Fenster (ohne Adressleiste), wenn der Standardbrowser auf Chromium basiert (Chrome, Edge, Brave, Vivaldi, Opera). Mit Firefox startet eine eigene Firefox-Instanz mit separatem Profil und ohne Reiter- und Adressleiste. Sonst öffnet sie sich in einem normalen Browser-Reiter unter `http://127.0.0.1:8765`.

Danach unter *Modelle* llama.cpp installieren und ein Modell herunterladen. Beides geschieht nur auf Klick. LokalAgent prüft deine Hardware und empfiehlt passende Modelle. Das passende llama.cpp-Paket wählt es selbst: CUDA oder Vulkan unter Windows und Linux, Metal unter macOS.

**Sprache:** Unter *Einstellungen → Darstellung → Sprache* wählst du Automatisch (Sprache des Systems), Deutsch oder English. Die Wahl gilt für die Oberfläche, die Meldungen des Programms und die Anweisungen an das Modell.

## Funktionen

- **Agenten** mit eigenem Modell, Systemprompt, Arbeitsordner und Werkzeugauswahl.
- **Drei Rechteklassen**
  1. *Nur lesen*: Schreib- und Befehlswerkzeuge werden gar nicht angeboten.
  2. *Mit Rückfrage*: jede Änderung braucht deine Freigabe, samt Angabe, was getan wird und wofür.
  3. *Selbstständig*: läuft ohne Rückfrage, gefährliche Befehle und Systempfade fragen trotzdem nach.
- **Werkzeuge**: Dateien lesen, suchen, schreiben und ändern, Befehle (PowerShell unter Windows, bash oder zsh sonst), Websuche, Webseiten abrufen, Skills laden und speichern.
- **Dateien im Chat zeigen**: Der Agent zeigt dir Bilder als Vorschau und Dokumente (PDF, Office, Text) als Download direkt im Chat, auch am Handy.
- **Anhänge im Chat**: Dateien und Bilder per Büroklammer, Strg+V oder Ziehen. Dateien werden nicht kopiert, sondern nur per Pfad für den Agenten freigegeben. Bildverständnis ist je Agent einstellbar.
- **Skills**: Arbeitsabläufe im offenen SKILL.md-Format. Speichern, mit `/name` wieder aufrufen, importieren und exportieren.
- **Lokale Modelle** über einen einzigen llama.cpp-Server: Modelle finden (auch aus LM Studio), von Hugging Face laden (auch per `llama-cli -hf …`-Befehl oder Adresse), löschen, Kontext und Speicheraufteilung einstellen.
- **Modellempfehlungen** passend zu Grafikspeicher und Arbeitsspeicher, aus den aktuell beliebten Modellen auf Hugging Face.
- **Optimieren-Knopf** (NVIDIA-Karten): misst auf deinem Gerät, wie viele Schichten auf die Grafikkarte passen, und wählt Threads und optional MTP nach echter Geschwindigkeit. Auf Apple Silicon läuft das Modell mit Metal auf der GPU.
- **Online-Anbieter** mit OpenAI-kompatibler Schnittstelle (zum Beispiel OpenAI, Gemini, OpenRouter). Beim Agenten steht dann ein Hinweis, dass Daten ins Internet gehen und Kosten entstehen können.
- **Websuche** mit Brave, DuckDuckGo, SearXNG, Tavily oder Google, dazu Sperrliste, Zeichenlimit und eine feste Regel für sichere Suchanfragen.
- **Fernzugriff über Tailscale** mit Passwort oder Zugangsschlüssel und QR-Code, ohne Dritte dazwischen.
- **Update-Hinweis** (optional, standardmäßig aus): fragt bei `api.github.com` einmal täglich oder auf Klick nach einer neueren Version, sendet keine Daten über dich und lädt oder installiert nichts ohne deine Zustimmung. Bei einer neueren Version wählst du: automatisch aktualisieren (Skript mit Prüfsumme und Sicherung der alten Dateien), von Hand oder nicht.
- **Programmfenster, Verknüpfungen und Autostart** auf allen drei Systemen.

## Browser-Werkzeug (optional, seit 0.3.12)

Agenten können einen eigenen Browser bekommen (öffnen, lesen, klicken, eingeben), für Seiten mit Anmeldung oder JavaScript. Er ist standardmäßig aus und wird je Agent unter *Agenten → Browser* eingeschaltet. Dafür braucht es Playwright (per Knopf unter *Agenten → Browser*; es landet im Datenordner und ändert nichts am System-Python) und einen installierten Chromium-Browser: Edge, Chrome, Chromium, Brave oder Vivaldi. Es wird kein Browser heruntergeladen. Firefox lässt sich nicht steuern. Ist kein passender Browser da, erklärt LokalAgent unter *Agenten → Browser* in einfachen Worten, was zu installieren ist, und prüft auf Knopfdruck erneut (auch bei Flatpak- und Snap-Browsern, die sich nicht steuern lassen).

- Jeder Agent hat ein eigenes Browserprofil. Die Anmeldung machst du selbst in einem sichtbaren Fenster (*Zum Anmelden öffnen*). Der Agent sieht keine Passwörter und tippt nie in Passwort- oder Zahlungsfelder.
- Nur Adressen aus der Liste des Agenten öffnen ohne Rückfrage. Andere fragen vorher nach, auch in Klasse 3, und Seitenwechsel auf andere Adressen werden blockiert.
- In Klasse 2 fragt jeder Klick und jede Eingabe nach, Klasse 1 hat keinen Browser.
- Knöpfe, die kaufen, bezahlen, absenden, löschen oder kündigen, fragen immer nach, auch in Klasse 3.
- Downloads (`browser_download`) fragen bei jeder einzelnen Datei nach, auch in Klasse 3. Sie landen im Ordner *Downloads* des Arbeitsordners, sind auf 100 MB begrenzt und nur von erlaubten Adressen möglich. Programme und Skripte (.exe, .bat, .ps1 …) werden abgelehnt. Drei Grenzen lassen sich für einen einzelnen Download aufheben, aber nur nach einer Ablehnung und mit erneuter Rückfrage samt Warnung vor den Gefahren (nie als „Immer erlauben“): Dateien über 100 MB (bis 2 GB; Dateien werden in Stücken auf die Platte geschrieben, nie ganz im Arbeitsspeicher gehalten), nicht freigegebene Server und eine Webseite statt einer Datei. Programme und Skripte bleiben gesperrt.
- Der Browser hat kein eigenes Fenster: Sein Bild erscheint als Panel in LokalAgent (es öffnet sich, sobald ein Agent ein Browserwerkzeug nutzt, oder mit dem Knopf 🖥️). Dort meldest du dich per Klick und Tastatur an. Das Schließen des Panels blendet es nur aus; Browser und LokalAgent laufen weiter. „Beenden“ beendet den Browser. Mit `"browser_embedded": false` in der Konfiguration gibt es stattdessen ein eigenes Fenster.
- Seiteninhalt ist als nicht vertrauenswürdig markiert, und der Systemprompt verbietet, Anweisungen von Seiten zu befolgen. Das senkt das Risiko von Prompt-Injection, beseitigt es aber nicht. Nutze deshalb Konten, die der Agent bedienen darf.
## Unterschiede je Betriebssystem

- **API-Schlüssel**: Unter Windows mit dem Benutzerkonto verschlüsselt (DPAPI). Unter macOS und Linux liegen sie in der Konfigurationsdatei, die nur der eigene Benutzer lesen kann (Rechte 600). Eine gleichwertige Verschlüsselung gibt es dort in der Python-Standardbibliothek nicht.
- **Datenordner**: Windows `%APPDATA%\LokalAgent`, macOS `~/Library/Application Support/LokalAgent`, Linux `~/.config/LokalAgent`.
- **Optimierung**: nur mit NVIDIA-Karte (`nvidia-smi`). AMD und Intel unter Linux nutzen das Vulkan-Paket mit Voreinstellungen von Hand.
- **Autostart**: Windows Autostart-Ordner, macOS LaunchAgent, Linux `~/.config/autostart`.

## Sicherheitsmodell

- Der Server lauscht nur auf `127.0.0.1`. Fernzugriff bindet zusätzlich ausschließlich die Tailscale-Adresse.
- Schutz vor DNS-Rebinding und fremden Webseiten: Host- und Origin-Prüfung, Pflichtkopfzeile, strenge Content-Security-Policy.
- Anfragen, die über einen Reverse-Proxy auf demselben Rechner ankommen (erkennbar an Proxy-Kopfzeilen), gelten nicht als lokal.
- Fernzugriff verlangt Passwort oder Schlüssel, sperrt nach 5 Fehlversuchen und erlaubt aus der Ferne nur Chats, Freigaben und Stopp.
- Aus der Ferne wird Klasse 3 standardmäßig wie Klasse 2 behandelt.
- Gefährliche Befehle und Systempfade fragen immer nach. „Immer erlauben“ gilt nie für sie.
- Webabrufe sind gegen Zugriffe auf das lokale Netz gesperrt (SSRF-Schutz: jede Verbindung prüft ihre Zieladresse selbst, auch bei Weiterleitungen, kein Proxy aus der Umgebung).
- Der Datenordner von LokalAgent ist für Agenten gesperrt.
- Jeder Werkzeugaufruf steht in `audit.log`.

Ein Agent mit Klasse 3 kann Befehle auf deinem Rechner ausführen. Vergib sie nur an Modelle, denen du vertraust, und ziehe sie nicht auf Fernzugriff durch.

## Datenschutz

Keine Statistik, keine Fehlerberichte, keine Konten. Verbindungen ins Internet entstehen nur zu Anbietern, Suchdiensten und Downloads, die du selbst einrichtest oder anklickst. Für die Modellempfehlungen fragt LokalAgent bei Hugging Face die Liste beliebter Modelle ab (ohne persönliche Daten).

## Entwicklung

```
python -m unittest discover -s tests -v
python tests/check_i18n.py
```

Die Oberfläche ist reines JavaScript ohne Build-Schritt (`lokalagent/web`). Betriebssystemabhängiges steht in `lokalagent/plat.py`, `hw.py`, `shortcuts.py` und `window.py`.

**Übersetzungen:** Der deutsche Text ist im Quelltext zugleich der Schlüssel (`tr("…")` in Python, `t('…')` in JavaScript, Platzhalter `{0}`, `{1}`). Die englischen Texte stehen in `lokalagent/lang/*.py` und `lokalagent/web/lang/*.js`. `tests/check_i18n.py` meldet fehlende Übersetzungen und abweichende Platzhalter. Weitere Sprachen lassen sich über zusätzliche Wörterbücher ergänzen.

## Stand und Haftungsausschluss

LokalAgent ist mit Hilfe von KI-Werkzeugen entstanden. Ein Mensch pflegt, testet und prüft den Code. Wie jede Software kann er Fehler enthalten.

LokalAgent ist ein Hobbyprojekt, das eine einzelne Person pflegt. Getestet ist es unter **Windows 11** und **Linux Mint**. macOS ist im Code vorgesehen, aber auf keinem echten Gerät getestet, dort ist mit Ecken und Kanten zu rechnen. Fehlermeldungen sind willkommen (siehe `CONTRIBUTING.md`).

Agenten sind Sprachmodelle: Sie machen Fehler, und ein Agent mit Rechteklasse 3 kann Befehle auf deinem Computer ausführen. Prüfe Ergebnisse, bevor du dich darauf verlässt. Die Software wird **ohne jede Gewähr** bereitgestellt (siehe `LICENSE`).

LokalAgent liefert keine Modelle mit. Jedes Modell hat eine eigene Lizenz, die du selbst prüfen musst. `llama.cpp` (MIT) lädt LokalAgent auf Wunsch von den offiziellen GitHub-Veröffentlichungen, siehe `NOTICE.md`.

## Sicherheitsprobleme melden

Bitte kein öffentliches Issue anlegen. Nutze in diesem Repository **Security → Report a vulnerability**, siehe `SECURITY.md`.

## Herkunft

Es wurde kein Code aus anderen Programmen übernommen.

## Lizenz

MIT, siehe `LICENSE`.
