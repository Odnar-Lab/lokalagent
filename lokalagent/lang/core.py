"""Englische Texte für store, llama, download, recommend, optimize, websearch, docs, shortcuts und __main__."""

EN = {
    # store.py
    "Windows-Verschlüsselung (DPAPI) fehlgeschlagen": "Windows encryption (DPAPI) failed",
    "Neuer Agent": "New agent",
    "Lokal (llama.cpp)": "Local (llama.cpp)",
    "Du bist James, ein zuverlässiger persönlicher Assistent. Antworte auf Deutsch, knapp und klar.":
        "You are James, a reliable personal assistant. Answer in English, briefly and clearly.",
    "ungültige Chat-ID": "invalid chat ID",
    "Neuer Chat": "New chat",
    "Nur PNG, JPEG, GIF und WebP werden als Bild angenommen": "Only PNG, JPEG, GIF and WebP are accepted as images",
    "Das Bild ist beschädigt": "The image is corrupted",
    "Der Bildinhalt passt nicht zum Dateityp": "The image content does not match the file type",
    "Das Bild ist zu groß (höchstens 6 MB)": "The image is too large (6 MB at most)",

    # llama.py
    "Modell nicht gefunden": "Model not found",
    "Das Modell läuft gerade. Bitte zuerst den Modellserver stoppen.": "The model is currently running. Please stop the model server first.",
    "Die Datei liegt nicht in einem Modellordner und wird nicht gelöscht.": "The file is not in a model folder and will not be deleted.",
    "Nur .gguf-Dateien werden gelöscht.": "Only .gguf files are deleted.",
    "llama-server wurde beendet (Code {0}).": "llama-server has exited (code {0}).",
    "Ursache: Die Modelldatei passt nicht zu dem, was llama.cpp für diese Modellart erwartet (es fehlen Gewichte). Das liegt an der Datei, nicht an LokalAgent, meist bei veränderten Community-Modellen oder fehlerhaft umgewandelten Dateien. Versuche eine andere Quantisierung oder ein anderes Repository desselben Modells.":
        "Cause: The model file does not match what llama.cpp expects for this model type (weights are missing). The file is at fault, not LokalAgent, usually with modified community models or badly converted files. Try another quantization or another repository of the same model.",
    "Ursache: Diese Modellart kennt die installierte llama.cpp-Version noch nicht. Unter „Modelle“ llama.cpp aktualisieren.":
        "Cause: The installed llama.cpp version does not know this model type yet. Update llama.cpp under “Models”.",
    "Ursache: Der Speicher reicht nicht. Kleineres Modell, kleinere Kontextgröße oder mehr Experten im Arbeitsspeicher wählen.":
        "Cause: Not enough memory. Choose a smaller model, a smaller context size or keep more experts in RAM.",
    "llama-server wurde nicht gefunden. Unter „Modelle“ kann llama.cpp installiert werden.":
        "llama-server was not found. You can install llama.cpp under “Models”.",
    "Modell nicht gefunden: {0}": "Model not found: {0}",
    "Auf Port {0} läuft bereits ein anderer Server. Beende ihn oder ändere den Port.":
        "Another server is already running on port {0}. Stop it or change the port.",
    "Abgebrochen": "Cancelled",
    "llama-server ist nicht gestartet": "llama-server is not running",
    "Details: Modelle → Lokaler Modellserver → „Protokoll zeigen“.": "Details: Models → Local model server → “Show log”.",
    "Zeitüberschreitung beim Laden des Modells": "Timeout while loading the model",
    "Für diesen Agenten ist kein lokales Modell gewählt.": "No local model is selected for this agent.",

    # download.py
    "Ungültiger Repository-Name (Format: Nutzer/Name)": "Invalid repository name (format: user/name)",
    "Prüfsumme stimmt nicht: Datei wurde verworfen": "Checksum mismatch: the file was discarded",
    "Ungültige Angabe": "Invalid input",
    "Kein Paket „{0}“ im Release (verfügbar: {1})": "No package “{0}” in the release (available: {1})",
    "keines": "none",
    "Unsicherer Pfad im Archiv: {0}": "Unsafe path in archive: {0}",
    "Unsicherer Verweis im Archiv: {0}": "Unsafe link in archive: {0}",
    "Unerlaubter Eintrag im Archiv: {0}": "Disallowed entry in archive: {0}",
    "Kein passendes llama.cpp-Release gefunden": "No suitable llama.cpp release found",
    "{0} fehlt im Paket": "{0} is missing from the package",

    # recommend.py
    "Geschätzt etwa {0} Token pro Sekunde.": "Estimated about {0} tokens per second.",
    "In diesem Chat läuft gerade eine Antwort. Bitte zuerst stoppen.": "A reply is still running in this chat. Please stop it first.",
    "Dieser Port wird schon von der Oberfläche von LokalAgent benutzt.": "This port is already used by the LokalAgent interface.",
    "Keine Verbindung zum Server: {0}": "No connection to the server: {0}",
    "Verbindung abgebrochen: {0} von {1} empfangen.": "Connection lost: received {0} of {1}.",
    "Verbindung abgebrochen: {0}": "Connection lost: {0}",
    "Der bisherige Stand bleibt erhalten: Erneut auf „Herunterladen“ klicken setzt fort.":
        "The progress so far is kept: click “Download” again to resume.",
    "Das Modell ist unvollständig: {0} Teil(e) fehlen noch. Läuft der Download noch? Sonst die fehlenden Teile erneut laden.":
        "The model is incomplete: {0} part(s) are still missing. Is the download still running? Otherwise download the missing parts again.",
    "Das Suchmuster ist zu lang (höchstens 300 Zeichen).": "The search pattern is too long (300 characters at most).",
    "[Suche nach 25 s abgebrochen, bitte Ordner oder Dateifilter eingrenzen]": "[Search stopped after 25 s, please narrow the folder or file filter]",
    "\n[Abgebrochen: Die Ausgabe war größer als 4 MB]": "\n[Aborted: the output was larger than 4 MB]",
    "Sehr klein und schnell, auch auf schwachen Rechnern. Für einfache Aufgaben.":
        "Very small and fast, even on weak computers. For simple tasks.",
    "Klein, versteht Bilder.": "Small, understands images.",
    "Guter Allrounder für Rechner mit 8 GB Grafikspeicher oder 16 GB RAM.":
        "Good all-rounder for computers with 8 GB of VRAM or 16 GB of RAM.",
    "Gute Antworten, versteht Bilder.": "Good answers, understands images.",
    "Deutlich stärker beim Schlussfolgern und bei Werkzeugen.": "Clearly stronger at reasoning and at using tools.",
    "Mixture-of-Experts: nur ein Teil der Parameter ist aktiv, daher schnell. Gut für Werkzeuge.":
        "Mixture-of-Experts: only some of the parameters are active, so it is fast. Good for tools.",
    "Mixture-of-Experts mit sehr guter Qualität.": "Mixture-of-Experts with very good quality.",
    "Hohe Qualität, braucht aber viel Grafikspeicher.": "High quality, but needs a lot of VRAM.",
    "Aktuell beliebt auf Hugging Face ({0} Downloads).": "Currently popular on Hugging Face ({0} downloads).",
    "Passt komplett in den Grafikspeicher. Das ist die schnellste Variante.": "Fits completely in VRAM. This is the fastest option.",
    "Passt in den gemeinsamen Speicher des Macs.": "Fits in the Mac's unified memory.",
    "Läuft mit Teilen im Arbeitsspeicher. Bei Mixture-of-Experts bleibt das erstaunlich schnell.":
        "Runs with parts in RAM. With Mixture-of-Experts this stays surprisingly fast.",
    "Läuft nur mit dem Prozessor und dem Arbeitsspeicher. Das geht, aber deutlich langsamer.":
        "Runs on the processor and RAM only. That works, but is much slower.",
    "Passt nicht ganz in den Grafikspeicher und läuft zum Teil über den Arbeitsspeicher. Spürbar langsamer.":
        "Does not quite fit in VRAM and partly runs from RAM. Noticeably slower.",
    "Läuft im Arbeitsspeicher. Bei Mixture-of-Experts bleibt das brauchbar schnell.":
        "Runs in RAM. With Mixture-of-Experts this stays reasonably fast.",
    "Passt nur zum Teil in den Grafikspeicher, der Rest läuft über den Arbeitsspeicher. Langsam.":
        "Only partly fits in VRAM, the rest runs from RAM. Slow.",
    "Zu groß für diesen Rechner.": "Too large for this computer.",

    # optimize.py
    "Der Hamburger Hafen ist einer der größten Seehäfen Europas und prägt seit Jahrhunderten die Stadt. ":
        "The port of Hamburg is one of the largest seaports in Europe and has shaped the city for centuries. ",
    "Fasse den Text in wenigen Sätzen zusammen.": "Summarize the text in a few sentences.",
    "Die Optimierung läuft bereits.": "The optimization is already running.",
    "Modell nicht gefunden.": "Model not found.",
    "Abgebrochen. Es wurde nichts gespeichert.": "Cancelled. Nothing was saved.",
    "Fehler: {0}": "Error: {0}",
    "Messung fehlgeschlagen: {0}": "Measurement failed: {0}",
    "Test {0}: {1}": "Test {0}: {1}",
    "   ✓ {0} Token/s beim Schreiben, {1} beim Einlesen, VRAM {2} GB": "   ✓ {0} tokens/s writing, {1} reading, VRAM {2} GB",
    "   ✗ {0} Token/s beim Schreiben, {1} beim Einlesen, VRAM {2} GB (zu wenig Reserve)":
        "   ✗ {0} tokens/s writing, {1} reading, VRAM {2} GB (not enough reserve)",
    "Die automatische Optimierung braucht eine NVIDIA-Karte. Bei anderen Karten bitte die Einstellungen von Hand setzen.":
        "The automatic optimization needs an NVIDIA card. For other cards, please set the options by hand.",
    "Zu wenig Speicherplatz: {0} frei in {1}, gebraucht werden etwa {2}. Bitte Platz schaffen oder einen anderen Ordner wählen.":
        "Not enough disk space: {0} free in {1}, about {2} needed. Please free up space or choose another folder.",
    "Festplatte voll: In {0} ist kein Platz mehr. Die halbe Datei wurde gelöscht. Bitte Platz schaffen oder einen anderen Ordner wählen.":
        "Disk full: no space left in {0}. The partial file was deleted. Please free up space or choose another folder.",
    "Dieses Modell ist zu groß für diesen Rechner.": "This model is too large for this computer.",
    "Diese llama.cpp-Variante ({0}) startet auf diesem Rechner nicht: {1} Bitte eine andere Variante wählen, zum Beispiel „Vulkan“ oder „Nur Prozessor“.":
        "This llama.cpp variant ({0}) does not start on this computer: {1} Please choose another variant, for example “Vulkan” or “CPU only”.",
    "Es fehlt die Bibliothek {0}.": "The library {0} is missing.",
    "Code {0}": "Code {0}",
    "Bitte das Netzteil anschließen: Im Akkubetrieb sind die Messungen nicht aussagekräftig.":
        "Please plug in the power supply: measurements on battery power are not meaningful.",
    "Auf dem Port läuft ein fremder llama-Server. Bitte beenden und neu starten.":
        "A foreign llama server is running on the port. Please stop it and start again.",
    "Gerät: {0} mit {1} GB VRAM, Modell {2} GB (Mixture-of-Experts, {3} Schichten).":
        "Device: {0} with {1} GB VRAM, model {2} GB (Mixture-of-Experts, {3} layers).",
    "Gerät: {0} mit {1} GB VRAM, Modell {2} GB ({3} Schichten).": "Device: {0} with {1} GB VRAM, model {2} GB ({3} layers).",
    "Experts von {0} Schichten im RAM": "Experts of {0} layers in RAM",
    "{0} von {1} Schichten auf der GPU": "{0} of {1} layers on the GPU",
    "{0} (Basismessung)": "{0} (baseline measurement)",
    "Das Modell lässt sich nicht laden: {0}": "The model cannot be loaded: {0}",
    "Das Modell passt in dieser Größe nicht auf das Gerät. Ein kleineres Modell oder kleinerer Kontext hilft.":
        "The model does not fit on the device at this size. A smaller model or a smaller context helps.",
    "→ Beste Verteilung: {0}.": "→ Best distribution: {0}.",
    "{0} CPU-Threads (bisher {1})": "{0} CPU threads (previously {1})",
    "MTP mit 1 Entwurfs-Token": "MTP with 1 draft token",
    "Weitere Kontext-Tests übersprungen (Testlimit erreicht).": "Skipped further context tests (test limit reached).",
    "Kontext {0}": "Context {0}",
    "Kontext {0}, dafür {1} Schichten weniger auf der GPU": "Context {0}, with {1} fewer layers on the GPU",
    "→ Größerer Kontext lohnt sich nicht (Speicher oder Tempo). Es bleibt bei {0}.":
        "→ A larger context is not worthwhile (memory or speed). Staying at {0}.",
    "→ Kontext: {0} Token.": "→ Context: {0} tokens.",
    "Fertig: {0} Token/s beim Schreiben (Basis {1}, {2} %), VRAM {3} GB. Profil gespeichert.":
        "Done: {0} tokens/s writing (baseline {1}, {2} %), VRAM {3} GB. Profile saved.",
    "Fertig: {0} Token/s beim Schreiben, VRAM {1} GB. Profil gespeichert.": "Done: {0} tokens/s writing, VRAM {1} GB. Profile saved.",
    "Hinweis: Sehr niedrige Werte deuten auf Drosselung hin. Bitte mit dem Original-Netzteil statt am USB-C-Dock messen.":
        "Note: Very low values suggest throttling. Please measure with the original power supply instead of a USB-C dock.",

    # websearch.py
    "Brave lehnt den API-Schlüssel ab (ungültig, abgelaufen oder falsch eingefügt). Ein Brave-Schlüssel "
    "beginnt mit „BSA“. Unter Einstellungen → Websuche einen neuen Schlüssel eintragen.":
        "Brave rejects the API key (invalid, expired or pasted incorrectly). A Brave key starts with “BSA”. "
        "Enter a new key under Settings → Web search.",
    "Brave: Das Abfragelimit des Schlüssels ist erreicht. Später erneut versuchen.":
        "Brave: the key's query limit has been reached. Try again later.",
    "Brave: HTTP {0}": "Brave: HTTP {0}",
    "Brave Search (API-Schlüssel, kostenpflichtig)": "Brave Search (API key, paid)",
    "Kostenlos ohne Schlüssel (DuckDuckGo, Bing, Wikipedia)": "Free without a key (DuckDuckGo, Bing, Wikipedia)",
    "[Hinweis: {0} ist ausgefallen ({1}), die Treffer kommen aus den kostenlosen Quellen.] ":
        "[Note: {0} failed ({1}), the results come from the free sources.] ",
    "SearXNG (selbst gehostet)": "SearXNG (self-hosted)",
    "Tavily (API-Schlüssel)": "Tavily (API key)",
    "Google (Programmable Search, Schlüssel + Suchmaschinen-ID)": "Google (Programmable Search, API key + search engine ID)",
    "[Hinweis: DuckDuckGo hat die Anfrage blockiert, diese Treffer stammen nur aus Wikipedia. Für die ganze Websuche in den Einstellungen Brave oder SearXNG wählen.] ":
        "[Note: DuckDuckGo blocked the request, these results come from Wikipedia only. For full web search, choose Brave or SearXNG in the settings.] ",
    "DuckDuckGo blockiert automatische Anfragen und der Notnagel Wikipedia ist nicht erreichbar. Bitte unter „Websuche“ Brave (kostenloser Schlüssel) oder SearXNG wählen.":
        "DuckDuckGo blocks automated requests and the Wikipedia fallback is not reachable. Please choose Brave (free API key) or SearXNG under “Web search”.",
    "Keine SearXNG-Adresse eingetragen": "No SearXNG address entered",
    "Kein Brave-API-Schlüssel eingetragen": "No Brave API key entered",
    "Kein Tavily-API-Schlüssel eingetragen": "No Tavily API key entered",
    "Für Google werden API-Schlüssel und Suchmaschinen-ID (cx) gebraucht": "Google needs an API key and a search engine ID (cx)",
    "Google: {0}": "Google: {0}",
    "Keine Treffer.": "No results.",
    "Heutiges Datum: {0}": "Today's date: {0}",
    "Nur http- und https-Adressen sind erlaubt": "Only http and https addresses are allowed",
    "Adresse ist lokal oder privat und wird nicht abgerufen: {0}": "Address is local or private and will not be fetched: {0}",
    "[… gekürzt]": "[… truncated]",

    # docs.py
    "Dokumentteil zu groß": "Document part too large",
    "--- Folie {0} ---": "--- Slide {0} ---",
    "Blatt{0}": "Sheet{0}",
    "--- Blatt: {0} ---": "--- Sheet: {0} ---",
    "--- Seite {0} ---": "--- Page {0} ---",
    "Die Datei ist keine Textdatei.": "The file is not a text file.",
    "PDF-Text wird nur mit dem Paket pypdf gelesen (pip install pypdf). Der Agent kann die Datei per Pfad mit einem Befehl öffnen.":
        "PDF text is only read with the pypdf package (pip install pypdf). The agent can open the file by its path with a command.",
    "Das PDF enthält keinen Text (vermutlich ein Scan).": "The PDF contains no text (probably a scan).",
    "Dieses Format wird nicht direkt gelesen. Der Agent kann die Datei per Pfad mit einem Befehl öffnen.":
        "This format is not read directly. The agent can open the file by its path with a command.",
    "Die Datei ließ sich nicht lesen ({0}).": "The file could not be read ({0}).",
    "[… gekürzt, die ganze Datei liegt unter dem Pfad]": "[… truncated, the whole file is at the path]",

    # shortcuts.py
    "Lokale KI-Agenten": "Local AI agents",
    "Verknüpfung konnte nicht angelegt werden: {0}": "Shortcut could not be created: {0}",

    # __main__.py
    "Lokale und Online-Agenten mit Weboberfläche": "Local and online agents with a web interface",
    "Port der Oberfläche (Standard 8765)": "Port of the interface (default 8765)",
    "Browser nicht automatisch öffnen": "Do not open the browser automatically",
    "Als Programmfenster öffnen (ohne Adressleiste) und beim Schließen beenden": "Open as an app window (no address bar) and exit when it is closed",
    "Verknüpfungen im Startmenü und auf dem Desktop anlegen": "Create shortcuts in the Start menu and on the desktop",
    "Angelegt:": "Created:",
}
