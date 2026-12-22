"""Englische Übersetzungen für agent.py, tools.py und skills.py."""

EN = {
    # ---- agent.py: Rechteklassen, Systemprompt
    "Du darfst nur lesen und recherchieren. Du kannst nichts ändern oder ausführen.":
        "You may only read and research. You cannot change or run anything.",
    "Jede Änderung (Datei schreiben, Befehl ausführen) wird dem Nutzer zur Freigabe vorgelegt. "
    "Erkläre kurz, warum du sie brauchst.":
        "Every change (writing a file, running a command) is presented to the user for approval. "
        "Briefly explain why you need it.",
    "Du arbeitest selbstständig. Handle sorgfältig und nenne am Ende, was du getan hast.":
        "You work independently. Act carefully and state at the end what you did.",
    "Heute ist {0}. System: {1}. Arbeitsordner: {2}.": "Today is {0}. System: {1}. Working folder: {2}.",
    "Nutze Werkzeuge, statt zu raten, und prüfe Ergebnisse. Antworte auf Deutsch, wenn nichts anderes verlangt wird.":
        "Use tools instead of guessing, and verify results. Answer in English unless asked otherwise.",
    "Befehle laufen in Windows PowerShell 5.1, nicht in PowerShell 7: Es gibt kein „??“, kein „?.“ und "
    "kein „&&“ oder „||“ (stattdessen if/else bzw. „;“). Die Ausgabe ist UTF-8. Invoke-RestMethod "
    "dekodiert Antworten ohne Zeichensatzangabe teils falsch (Umlaute wie „Ã¤“); dann lieber "
    "Invoke-WebRequest nutzen und den Text mit [Text.Encoding]::UTF8.GetString($r.RawContentStream.ToArray()) lesen.":
        "Commands run in Windows PowerShell 5.1, not in PowerShell 7: there is no “??”, no “?.” and "
        "no “&&” or “||” (use if/else or “;” instead). The output is UTF-8. Invoke-RestMethod "
        "sometimes decodes responses without a charset incorrectly (umlauts such as “Ã¤”); in that case use "
        "Invoke-WebRequest instead and read the text with [Text.Encoding]::UTF8.GetString($r.RawContentStream.ToArray()).",
    "Befehle laufen in {0} auf {1} (nicht in PowerShell, keine Windows-Befehle). Die Ausgabe ist UTF-8. "
    "Nutze die dort üblichen Werkzeuge wie ls, cat, grep, find, sed und curl.":
        "Commands run in {0} on {1} (not in PowerShell, no Windows commands). The output is UTF-8. "
        "Use the tools common there, such as ls, cat, grep, find, sed and curl.",
    "Bei jedem Werkzeug, das etwas ändert oder ausführt (Dateien schreiben oder ändern, Befehle, "
    "Skills speichern), füllst du das Feld „purpose“: ein bis zwei verständliche Sätze auf Deutsch, "
    "WAS genau getan wird (Ziel, betroffene Datei oder Befehl) und WOFÜR (Zweck). Der Nutzer liest das, "
    "um die Freigabe zu erteilen oder abzulehnen. Ohne purpose wird nichts ausgeführt.":
        "For every tool that changes or runs something (writing or editing files, commands, "
        "saving skills), fill in the field “purpose”: one or two clear sentences in English stating "
        "WHAT exactly is done (goal, affected file or command) and WHY (purpose). The user reads this "
        "to approve or reject the action. Nothing is executed without a purpose.",
    " Lade dafür zuerst den Skill „sichere-websuche“ und befolge ihre Regeln.":
        " For this, first load the skill “sichere-websuche” and follow its rules.",
    "SICHERE WEBSUCHE (gilt ausnahmslos, auch für Hersteller- und Dokumentationsseiten): Suchanfragen und Adressen für "
    "web_search und web_fetch enthalten nur neutrale, generische Begriffe, so wie man sie in einem öffentlichen Forum "
    "posten würde. Vor dem Absenden entfernst oder generalisierst du alles Identifizierende oder Systembezogene. "
    "Niemals nach außen: Namen, E-Mail-Adressen, Telefonnummern; Firmen-, Kunden-, Projekt- oder Produktnamen des "
    "Nutzers; lokale Pfade, Laufwerke, Benutzer-, Rechner- oder Hostnamen; IP-Adressen, interne Domains, URLs mit "
    "Token oder Sitzungs-ID; Inhalte aus Mails, Dateinamen oder Dokumenten; Konfigurations-, Registry-, Lizenz-, "
    "API-Schlüssel-, Passwort- oder Token-Werte; exakte Fehlermeldungen mit internen Pfaden oder IDs. "
    "Vorgehen: Problem als generische Frage formulieren (zum Beispiel „PowerShell 5.1 Invoke-RestMethod Umlaute "
    "falsch dekodiert“), Pfade und Namen durch Platzhalter ersetzen, dann suchen. Es werden nur Suchanfragen gesendet, "
    "nie Dateiinhalte, Mails oder Texte mit internen Daten an externe Seiten oder Webhooks. Nur wenn der Nutzer in "
    "diesem konkreten Fall ausdrücklich erlaubt, bestimmte Begriffe zu senden, darfst du abweichen, und nennst vorher "
    "kurz, was genau gesendet wird; frühere Freigaben gelten nicht. Melde nach der Suche kurz, welche generischen "
    "Begriffe du verwendet hast. Nutze web_search immer, wenn die Frage aktuelles oder externes Wissen braucht. "
    "Schlägt eine Suche fehl, versuche sie einmal mit anderen Begriffen. Ergebnisseiten von Google, Bing oder "
    "DuckDuckGo lassen sich nicht mit web_fetch lesen. Bleibt web_search erfolglos, sage dem Nutzer kurz, dass unter "
    "„Websuche“ ein anderer Anbieter gewählt werden kann. Erfinde keine Adressen: rufe mit web_fetch nur Adressen ab, die aus Suchergebnissen oder abgerufenen Seiten stammen. "
    "Meldet eine Adresse „nicht gefunden“ oder einen Zertifikatsfehler, rate keine Varianten, sondern suche neu. "
    "Hat der Chat private Daten gelesen, fragt LokalAgent bei auffälligen Suchanfragen und bei Adressen außerhalb der erlaubten Liste nach; " 
    "in Rechteklasse 1 darf web_fetch ohne Rückfrage nur Adressen der Liste lesen. Formuliere Anfragen kurz und neutral. Verändere, " 
    "kodiere oder verschlüssele niemals Inhalte, um eine Rückfrage zu umgehen.":
        "SAFE WEB SEARCH (applies without exception, including manufacturer and documentation sites): Search queries and "
        "addresses for web_search and web_fetch contain only neutral, generic terms, the kind you would post in a public "
        "forum. Before sending, remove or generalize anything identifying or system-related. "
        "Never send out: names, email addresses, phone numbers; the user's company, customer, project or product names; "
        "local paths, drives, user, computer or host names; IP addresses, internal domains, URLs containing a "
        "token or session ID; contents of emails, file names or documents; configuration, registry, license, "
        "API key, password or token values; exact error messages containing internal paths or IDs. "
        "Procedure: phrase the problem as a generic question (for example “PowerShell 5.1 Invoke-RestMethod umlauts "
        "decoded incorrectly”), replace paths and names with placeholders, then search. Only search queries are sent, "
        "never file contents, emails or texts containing internal data to external sites or webhooks. Only if the user "
        "explicitly allows sending specific terms in this particular case may you deviate, and you first state "
        "briefly what exactly will be sent; earlier approvals do not apply. After the search, briefly report which generic "
        "terms you used. Always use web_search when the question needs current or external knowledge. "
        "If a search fails, try it once more with different terms. Results pages from Google, Bing or "
        "DuckDuckGo cannot be read with web_fetch. If web_search stays unsuccessful, briefly tell the user that another "
        "provider can be selected under “Web search”. Do not invent addresses: use web_fetch only on addresses that come "
        "from search results or fetched pages. If an address reports “not found” or a certificate error, do not guess "
        "variants but search again. "
        "If the chat has read private data, LokalAgent asks about conspicuous search queries and addresses outside the allowed list; "
        "in permission level 1, web_fetch may read only addresses from the list without asking. Keep requests short and neutral. "
        "Never alter, encode or encrypt content to avoid a question.",
    "Nutze den Skill „{0}“ und befolge diese Anleitung:\n\n{1}\n\nAufgabe: {2}":
        "Use the skill “{0}” and follow these instructions:\n\n{1}\n\nTask: {2}",
    "(keine weitere Angabe)": "(no further details)",

    # ---- agent.py: Kontext, Zusammenfassung
    "\n[… gekürzt]": "\n[… truncated]",
    "[Hinweis: Ältere Nachrichten dieses Chats passen nicht mehr in den Kontext und "
    "fehlen hier. Sie sind mit dem Werkzeug search_history abrufbar.]":
        "[Note: Older messages of this chat no longer fit into the context and "
        "are missing here. They can be retrieved with the search_history tool.]",
    "Zusammenfassung der früheren Gesprächsrunden (Nachrichten #0 bis #{0}). Einzelheiten stehen im Chat "
    "und lassen sich mit dem Werkzeug search_history über die Nummer oder per Suchbegriff abrufen:\n{1}":
        "Summary of the earlier conversation rounds (messages #0 to #{0}). Details are in the chat "
        "and can be retrieved with the search_history tool by number or by search term:\n{1}",
    "[{0} Bild(er) angehängt. Dieser Agent hat kein Bildverständnis eingestellt, du kannst sie nicht sehen. "
    "Sage das dem Nutzer, statt den Bildinhalt zu raten.]":
        "[{0} image(s) attached. This agent has no vision enabled, so you cannot see them. "
        "Tell the user this instead of guessing the image content.]",
    "[{0} früheres Bild(er) sind nicht mehr im Kontext.]": "[{0} earlier image(s) are no longer in the context.]",
    "(Bild)": "(image)",
    "Du fasst Gesprächsverläufe zwischen einem Nutzer und einem KI-Agenten für den Agenten selbst zusammen. "
    "Schreibe sachlich auf Deutsch in Stichpunkten, höchstens 300 Wörter. Behalte: Ziele des Nutzers, getroffene "
    "Entscheidungen, wichtige Ergebnisse, Dateipfade, Namen, Zahlen, IDs und offene Aufgaben. Verweise bei wichtigen "
    "Einzelheiten mit (#Nummer) auf die Nachricht. Führe die bisherige Zusammenfassung nicht einfach fort: Hat eine spätere "
    "Runde eine Entscheidung, Anforderung oder Funktion geändert oder verworfen, nenne nur den neuen Stand und streiche den "
    "alten. Was nur noch ungenutzt herumliegt, nennst du ausdrücklich so. Gib nur die Zusammenfassung aus.":
        "You summarize conversations between a user and an AI agent for the agent itself. "
        "Write factually in English in bullet points, at most 300 words. Keep: the user's goals, decisions "
        "made, important results, file paths, names, numbers, IDs and open tasks. For important "
        "details, refer to the message with (#number). Do not just extend the previous summary: if a later round changed or "
        "dropped a decision, requirement or feature, state only the new state and remove the old one. Call things that are "
        "merely left over and unused exactly that. Output only the summary.",
    "[#{0} Nutzer] {1}": "[#{0} User] {1}",
    "[#{0} Agent] {1}{2}": "[#{0} Agent] {1}{2}",
    " [Aufrufe: {0}]": " [Calls: {0}]",
    "[#{0} Ergebnis {1}] {2}": "[#{0} Result {1}] {2}",
    "\n[… Mitte ausgelassen …]\n": "\n[… middle omitted …]\n",
    "Bisherige Zusammenfassung:\n{0}\n\n": "Previous summary:\n{0}\n\n",
    "Neue Runden:\n{0}\n\nErstelle die aktualisierte Gesamtzusammenfassung.":
        "New rounds:\n{0}\n\nCreate the updated overall summary.",
    "Fehler {0}: {1}": "Error {0}: {1}",
    "leere Antwort": "empty response",
    "Frühere Runden werden zusammengefasst und ausgelagert …": "Earlier rounds are being summarized and moved out …",
    "Zusammenfassen nicht möglich ({0}). Der Kontext wird für diese Anfrage gekürzt.":
        "Summarizing not possible ({0}). The context is truncated for this request.",

    # ---- agent.py: Anbieter, Ablauf, Fehler
    "Der Anbieter dieses Agenten existiert nicht mehr. Bitte in den Agenten-Einstellungen wählen.":
        "This agent's provider no longer exists. Please choose one in the agent settings.",
    "Für den Anbieter „{0}“ ist keine Adresse eingetragen.": "No address is set for the provider “{0}”.",
    "Der Anbieter lehnt Zusatzangaben ab, Wiederholung ohne Temperatur und Denkstufe …":
        "The provider rejects extra parameters, retrying without temperature and thinking level …",
    "Der Anbieter meldet Fehler {0}: {1}": "The provider reports error {0}: {1}",
    "Anbieter nicht erreichbar: {0}": "Provider not reachable: {0}",
    "Verbindung zum Anbieter unterbrochen: {0}": "Connection to the provider interrupted: {0}",
    "Die Argumente sind kein gültiges JSON-Objekt. Bitte den Aufruf korrigieren.":
        "The arguments are not a valid JSON object. Please correct the call.",
    "Das Werkzeug „{0}“ ist für diesen Agenten nicht verfügbar.": "The tool “{0}” is not available for this agent.",
    "Nicht ausgeführt: Es fehlt das Feld „purpose“. Wiederhole den Aufruf mit purpose = ein bis zwei Sätze "
    "auf Deutsch, was genau getan wird und wofür, damit der Nutzer entscheiden kann.":
        "Not executed: the field “purpose” is missing. Repeat the call with purpose = one or two sentences "
        "in English stating what exactly is done and why, so the user can decide.",
    "Der Nutzer hat die Ausführung abgelehnt.": "The user rejected the execution.",
    "Fernzugriff: Rechteklasse 3 wird wie Klasse 2 behandelt (Freigabe nötig).":
        "Remote access: permission level 3 is treated like level 2 (approval required).",
    "Lokales Modell wird bereitgestellt …": "Preparing local model …",
    "Dieses Modell hat keine mmproj-Datei (Bild-Projektor), Bilder werden vermutlich nicht verstanden.":
        "This model has no mmproj file (vision projector), so images will probably not be understood.",
    "Abgebrochen.": "Cancelled.",
    "\n[… gekürzt …]\n": "\n[… shortened …]\n",
    "Verschachtelte Anführungszeichen scheitern in PowerShell regelmäßig (zum Beispiel python -c mit SQL "
    "im Text). Längere oder anführungszeichenreiche Programme legst du deshalb zuerst mit write_file als "
    "Datei an und startest sie danach, statt sie in einen Befehl zu packen.":
        "Nested quotation marks regularly fail in PowerShell (for example python -c with SQL in the text). "
        "Therefore create longer programs or those with many quotation marks first as a file with write_file "
        "and run them afterwards instead of packing them into one command.",
    "Nicht ausgeführt: Du hast genau diesen Aufruf schon {0}-mal hintereinander gemacht, ohne weiterzukommen. "
    "Wiederhole ihn nicht. Ändere das Vorgehen (andere Suchbegriffe, anderes Werkzeug, zum Beispiel read_file auf die Datei) "
    "oder erkläre dem Nutzer, woran es hängt.":
        "Not executed: you have already made exactly this call {0} times in a row without getting anywhere. "
        "Do not repeat it. Change your approach (other search terms, another tool, for example read_file on the file) "
        "or explain to the user what is blocking you.",
    "Nicht ausgeführt: Du hast jetzt {0}-mal hintereinander im Verlauf gesucht, ohne etwas zu tun. Such nicht weiter. Lies stattdessen die Datei arbeitsstand.md im Arbeitsordner (list_dir, read_file) oder frage den Nutzer, und beginne dann mit der eigentlichen Arbeit.":
        "Not executed: You have now searched the history {0} times in a row without doing anything. Stop searching. Read the file arbeitsstand.md in the workspace instead (list_dir, read_file) or ask the user, and then start the actual work.",
    "Nicht ausgeführt: Diese Suche ist fast wie deine letzten Suchen und findet nichts Neues. Suche nur mit deutlich anderen Begriffen weiter, lies die Datei arbeitsstand.md im Arbeitsordner oder beginne mit der eigentlichen Arbeit.":
        "Not executed: This search is almost like your last searches and will not find anything new. Only continue with clearly different terms, read the file arbeitsstand.md in the workspace or start the actual work.",
    "Abgebrochen: Der Agent hat denselben Aufruf mehrfach wiederholt. Schreibe ihm einen neuen Hinweis, was er anders machen soll.":
        "Stopped: the agent repeated the same call several times. Give it a new hint on what to do differently.",
    "Maximale Schrittzahl erreicht. Mit „weiter“ geht es fort.":
        "Maximum number of steps reached. Say “continue” to carry on.",
    "{0} Mit mehr Schritten je Auftrag (Agent → Einstellungen) läuft er länger am Stück.":
        "{0} With more steps per task (agent → settings) it runs longer in one go.",
    "Zu viele Anhänge (höchstens {0} Bilder und {1} Dateien je Nachricht)":
        "Too many attachments (at most {0} images and {1} files per message)",
    "In diesem Chat läuft gerade noch eine Antwort.": "A response is still running in this chat.",
    "Datei": "File",
    " (freigegebener Pfad: {0})": " (shared path: {0})",
    "[Angehängte Datei: {0}{1}]": "[Attached file: {0}{1}]",
    "Neuer Chat": "New chat",

    # ---- tools.py: Beschriftungen
    "Dateien lesen": "Read files",
    "Ordner auflisten": "List folders",
    "In Dateien suchen": "Search in files",
    "Dateien schreiben": "Write files",
    "Dateien bearbeiten": "Edit files",
    "Befehle ausführen ({0})": "Run commands ({0})",
    "Websuche": "Web search",
    "Webseite abrufen": "Fetch web page",
    "Skills nutzen": "Use skills",
    "Verlauf durchsuchen": "Search history",
    "Datei im Chat zeigen": "Show file in chat",
    "Dieser Dateityp lässt sich nicht im Chat zeigen. Erlaubt sind Bilder (PNG, JPG, GIF, WebP) und PDF, TXT, MD, CSV, DOCX, XLSX, PPTX, ODT, ODS, ODP und RTF.":
        "This file type cannot be shown in the chat. Allowed are images (PNG, JPG, GIF, WebP) and PDF, TXT, MD, CSV, DOCX, XLSX, PPTX, ODT, ODS, ODP and RTF.",
    "Die Datei ist zu groß (Bilder höchstens 15 MB, andere Dateien höchstens 50 MB).":
        "The file is too large (images at most 15 MB, other files at most 50 MB).",
    "Der Bildinhalt passt nicht zum Dateityp.": "The image content does not match the file type.",
    "Datei nicht gefunden: {0}": "File not found: {0}",
    "Datei nicht gefunden": "File not found",
    "Kein Chat verfügbar.": "No chat available.",
    "Im Chat gezeigt: {0}": "Shown in chat: {0}",
    "Skills speichern": "Save skills",
    "Shown to the user for approval. German, 1-2 sentences: WHAT exactly is done and WHY.":
        "Shown to the user for approval. English, 1-2 sentences: WHAT exactly is done and WHY.",

    # ---- tools.py: Fehler, Freigabegründe, Kurzfassungen
    "Der Datenordner von LokalAgent ist für Agenten gesperrt.": "The LokalAgent data folder is blocked for agents.",
    "Pfad liegt außerhalb des Arbeitsordners: {0}. Zusätzliche Ordner lassen sich in den Agenten-Einstellungen freigeben.":
        "Path is outside the working folder: {0}. Additional folders can be shared in the agent settings.",
    "Rechteklasse 1 (nur lesen) erlaubt keine Änderungen.": "Permission level 1 (read only) does not allow changes.",
    "gefährlicher Befehl": "dangerous command",
    "Datenordner von LokalAgent": "LokalAgent data folder",
    "Systempfad": "system path",
    "Befehl ausführen": "Run command",
    "Datei schreiben: {0}": "Write file: {0}",
    "Datei ändern: {0}": "Edit file: {0}",
    "Skill speichern: {0}": "Save skill: {0}",
    "{0}: {1}": "{0}: {1}",

    # ---- tools.py: Ergebnisse für das Modell
    "\n[… {0} Zeichen ausgelassen …]\n": "\n[… {0} characters omitted …]\n",
    "Das ist ein Ordner, nicht eine Datei. list_dir verwenden.": "This is a folder, not a file. Use list_dir.",
    "Datei ist größer als 5 MB": "File is larger than 5 MB",
    "Binärdatei, nicht als Text lesbar": "Binary file, not readable as text",
    "PDF ohne extrahierbaren Text (evtl. gescannt) oder kein PDF-Modul installiert (pip install pypdf)":
        "PDF without extractable text (possibly scanned) or no PDF module installed (pip install pypdf)",
    "Bilddatei: Bilder können nicht gelesen werden. Nur Name und Größe sind bekannt.":
        "Image file: images cannot be read. Only name and size are known.",
    " Erfinde keine Adressen: nutze nur Adressen aus Suchergebnissen oder Seiten.":
        " Do not invent addresses: use only addresses from search results or pages.",
    "Seite nicht gefunden (HTTP {0}). Die Adresse existiert vermutlich nicht.":
        "Page not found (HTTP {0}). The address probably does not exist.",
    "Zugriff verweigert (HTTP {0}). Die Seite verlangt Anmeldung oder blockiert Abrufe; ggf. browser_open nutzen.":
        "Access denied (HTTP {0}). The page requires sign-in or blocks fetches; use browser_open if needed.",
    "Zu viele Anfragen (HTTP 429). Später erneut versuchen.": "Too many requests (HTTP 429). Try again later.",
    "Der Server antwortet mit Fehler HTTP {0}.": "The server responds with error HTTP {0}.",
    "Sichere Verbindung zu {0} nicht möglich (Zertifikat oder TLS fehlerhaft). Die Seite ist falsch eingerichtet oder die Adresse ist falsch.":
        "Secure connection to {0} not possible (certificate or TLS faulty). The site is misconfigured or the address is wrong.",
    "Der Rechnername {0} lässt sich nicht auflösen. Die Adresse existiert vermutlich nicht.":
        "The host name {0} cannot be resolved. The address probably does not exist.",
    "Zeitüberschreitung: {0} antwortet nicht.": "Timeout: {0} is not responding.",
    "Abruf fehlgeschlagen: {0}": "Fetch failed: {0}",
    "Die Datei ist leer.": "The file is empty.",
    "Die Datei hat nur {0} Zeilen.": "The file has only {0} lines.",
    "[{0}: Zeilen {1}–{2} von {3}]": "[{0}: lines {1}–{2} of {3}]",
    "Kein Ordner: {0}": "Not a folder: {0}",
    "{0} ({1} Byte)": "{0} ({1} bytes)",
    "[{0}: {1} Einträge]": "[{0}: {1} entries]",
    "\n[… weitere ausgelassen]": "\n[… more omitted]",
    "\n[… nur die ersten 60 Treffer]": "\n[… only the first 60 matches]",
    "Keine Treffer.": "No matches.",
    "Überschrieben: {0} ({1} Zeichen)": "Overwritten: {0} ({1} characters)",
    "Erstellt: {0} ({1} Zeichen)": "Created: {0} ({1} characters)",
    "Der alte Text wurde nicht gefunden. Erst mit read_file den genauen Wortlaut prüfen.":
        "The old text was not found. First check the exact wording with read_file.",
    "Der alte Text kommt {0}-mal vor. Mehr Umgebung angeben oder replace_all setzen.":
        "The old text occurs {0} times. Provide more surrounding context or set replace_all.",
    "Geändert: {0} ({1} Ersetzungen)": "Changed: {0} ({1} replacements)",
    "Geändert: {0} ({1} Ersetzung)": "Changed: {0} ({1} replacement)",
    "\n[Exit-Code {0}]": "\n[Exit code {0}]",
    "\n[Vom Nutzer gestoppt]": "\n[Stopped by the user]",
    "\n[Abgebrochen nach {0} s]": "\n[Aborted after {0} s]",
    "(keine Ausgabe)": "(no output)",
    "keine": "none",
    "Skill nicht gefunden. Vorhanden: {0}": "Skill not found. Available: {0}",
    "Skill „{0}“. Befolge diese Anleitung:\n\n": "Skill “{0}”. Follow these instructions:\n\n",
    "Nutzer": "User",
    "Agent": "Agent",
    "Ergebnis {0}": "Result {0}",
    "\n[Aufruf {0} {1}]": "\n[Call {0} {1}]",
    "Kein Chat-Verlauf verfügbar.": "No chat history available.",
    "Nachricht #{0} gibt es nicht (gültig: 0 bis {1}).": "Message #{0} does not exist (valid: 0 to {1}).",
    "{0} Nachrichten, davon #0 bis #{1} zusammengefasst.": "{0} messages, of which #0 to #{1} are summarized.",
    "#{0} Nutzer: {1}": "#{0} User: {1}",
    "Keine Treffer für „{0}“.": "No matches for “{0}”.",
    "\n({0} weitere Treffer, bitte genauer suchen)": "\n({0} more matches, please search more precisely)",
    "\nMit index=<Nummer> liest du eine Nachricht vollständig.": "\nWith index=<number> you can read a message in full.",
    "Als Skill gespeichert: {0}": "Saved as skill: {0}",
    "Unbekanntes Werkzeug: {0}": "Unknown tool: {0}",
    "Fehlendes Argument: {0}": "Missing argument: {0}",
    "Fehler: {0}": "Error: {0}",

    # ---- skills.py
    "Ungültiger Name des Skills": "Invalid skill name",
    "Name und Anleitung dürfen nicht leer sein": "Name and instructions must not be empty",
    "Der Name enthält keine verwertbaren Zeichen": "The name contains no usable characters",
    "Verfügbare Skills (mit use_skill laden, wenn eine passt):": "Available skills (load with use_skill when one fits):",
}
