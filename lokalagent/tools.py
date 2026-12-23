"""Werkzeuge der Agenten und die drei Rechteklassen.

Klasse 1 „Nur lesen“:      Lesen, Suchen im Web, Fähigkeiten laden. Schreiben und Befehle fehlen komplett.
                           Seiten abrufen (web_fetch) ohne Rückfrage nur auf Adressen aus net_allow.
Klasse 2 „Mit Rückfrage“:  Alles, aber jede Änderung (Schreiben, Befehle) braucht deine Freigabe.
Klasse 3 „Selbstständig“:  Alles ohne Rückfrage. Gefährliche Befehle und Systempfade fragen trotzdem nach.

In Klasse 1 und 2 sind Dateizugriffe auf den Arbeitsordner (plus freigegebene Ordner) begrenzt.

Schutz vor Datenabfluss (netguard.py, je Agent abschaltbar): Hat ein Chat private Daten gelesen, fragen Internetzugriffe
(web_search, web_fetch, browser_open) bei auffälligen Anfragen und Adressen außerhalb der erlaubten Listen nach, in allen Klassen.
"""

import difflib
import json
import fnmatch
import os
import re
import subprocess
import threading
import time

from . import backups, groups, netguard, plat, render, skills, store, websearch
from .i18n import tr

MAX_OUT = 12000

# name: (Art, Bezeichnung, Beschreibung für das Modell, Parameter, Pflichtfelder)
SPECS = {
    "read_file": ("read", "Dateien lesen",      # i18n
                  "Read a text file. Optional offset (first line, 1-based) and limit (number of lines).",
                  {"path": {"type": "string"}, "offset": {"type": "integer"}, "limit": {"type": "integer"}}, ["path"]),
    "list_dir": ("read", "Ordner auflisten", "List files and folders in a directory.",      # i18n
                 {"path": {"type": "string"}}, []),
    "search_files": ("read", "In Dateien suchen",      # i18n
                     "Search text files for a regular expression. Returns path:line: text.",
                     {"pattern": {"type": "string"}, "path": {"type": "string"},
                      "glob": {"type": "string", "description": "file name filter, e.g. *.py"}}, ["pattern"]),
    "write_file": ("write", "Dateien schreiben", "Create or overwrite a text file with the given content.",      # i18n
                   {"path": {"type": "string"}, "content": {"type": "string"}}, ["path", "content"]),
    "edit_file": ("write", "Dateien bearbeiten",      # i18n
                  "Replace exact text in a file. 'old' must match exactly once unless replace_all is true.",
                  {"path": {"type": "string"}, "old": {"type": "string"}, "new": {"type": "string"},
                   "replace_all": {"type": "boolean"}}, ["path", "old", "new"]),
    "run_command": ("exec", "Befehle ausführen (%s)" % plat.shell_label(),      # Beschriftung: siehe _label()
                    ("Run a Windows PowerShell 5.1 command" if plat.IS_WIN else
                     "Run a %s shell command on %s" % (plat.shell_label(), plat.LABEL)) +
                    " in the workspace folder. Returns the output. Default timeout 60 s.",
                    {"command": {"type": "string"}, "timeout": {"type": "integer"}}, ["command"]),
    "show_file": ("read", "Datei im Chat zeigen",      # i18n
                  "Show a file to the user inside the chat: images (PNG, JPG, GIF, WebP) as a preview, other documents "
                  "(PDF, TXT, MD, CSV, DOCX, XLSX, PPTX, ODT, ODS, ODP, RTF) as a download. Use this to present results "
                  "such as slide previews, charts or reports. Never start your own web server for this. Optional caption.",
                  {"path": {"type": "string"}, "caption": {"type": "string"}}, ["path"]),
    "view_file": ("read", "Ergebnis ansehen",      # i18n
                  "Look at a file as a picture to check your own result: HTML or SVG page (screenshot, or print=true for "
                  "the printed pages), PDF (one page, see 'page') or an image. Use it after changing anything visual, and "
                  "check for overlapping or cut-off text, empty areas and missing parts. The page runs without network. For HTML "
                  "give 'click' (button texts or CSS selectors, clicked in order before the picture, e.g. load example, then "
                  "calculate, then export) to test buttons: the result tells what each click did and lists script errors.",
                  {"path": {"type": "string"}, "page": {"type": "integer"}, "print": {"type": "boolean"},
                   "click": {"type": "array", "items": {"type": "string"}}}, ["path"]),
    "web_search": ("net", "Websuche", "Search the web. Returns titles, URLs and snippets.",      # i18n
                   {"query": {"type": "string"}}, ["query"]),
    "web_fetch": ("net", "Webseite abrufen", "Download a web page and return its text.",      # i18n
                  {"url": {"type": "string"}}, ["url"]),
    "use_skill": ("read", "Skills nutzen",      # i18n
                  "Load the full instructions of a saved skill by its name and follow them.",
                  {"name": {"type": "string"}}, ["name"]),
    "search_history": ("read", "Verlauf durchsuchen",      # i18n
                       "Search this chat's full history, including rounds that were summarized and are no longer in "
                       "context. Give 'query' (a phrase or several keywords) to find text, or 'index' (message number like #12) to read one message "
                       "in full. Without arguments you get an overview of the user's messages.",
                       {"query": {"type": "string"}, "index": {"type": "integer"}, "chat": {"type": "string"}}, []),
    "save_skill": ("write", "Skills speichern",      # i18n
                   "Save a reusable workflow as a skill: short name, one-line description (when to use it) "
                   "and step-by-step instructions in Markdown.",
                   {"name": {"type": "string"}, "description": {"type": "string"},
                    "instructions": {"type": "string"}}, ["name", "description", "instructions"]),
    # ---- Browser (eigenes Profil je Agent, siehe browser.py). Standardmäßig aus, wird je Agent eingeschaltet.
    "browser_open": ("browser", "Browser: Seite öffnen",      # i18n
                     "Open a web page in the agent's own browser (keeps logins) and return its text plus numbered "
                     "controls. Only addresses on the agent's allowed list open without asking the user.",
                     {"url": {"type": "string"}}, ["url"]),
    "browser_read": ("browser", "Browser: Seite lesen",      # i18n
                     "Read the current page again (text and numbered controls). Use offset to continue long text. "
                     "Use find to list only the controls whose name or address contains that word (for example 'pdf').",
                     {"offset": {"type": "integer"}, "find": {"type": "string"}}, []),
    "browser_click": ("browser", "Browser: Klicken",      # i18n
                      "Click the control with the given number from the last page view. Returns the new page view.",
                      {"id": {"type": "integer"}}, ["id"]),
    "browser_type": ("browser", "Browser: Eingeben",      # i18n
                     "Fill the control with the given number: text for fields, option label for lists, true/false for "
                     "checkboxes. Set submit to press Enter afterwards. Never works for password fields.",
                     {"id": {"type": "integer"}, "text": {"type": "string"}, "submit": {"type": "boolean"}}, ["id", "text"]),
    "browser_download": ("browser", "Browser: Datei herunterladen",      # i18n
                         "Download the file behind the control with the given number (for example a PDF link) into the "
                         "workspace folder 'Downloads'. The user must approve every download. Programs and scripts are refused.",
                         {"id": {"type": "integer"}, "filename": {"type": "string"},
                          "override": {"type": "string", "enum": ["size", "host", "html"], "description":
                                       "Only after a download was refused for that reason AND only if the user wants it anyway: "
                                       "size = file over 100 MB, host = server not on the allowed list, html = a web page instead "
                                       "of a file. The user is asked again with a warning."}},
                         ["id"]),
    "browser_back": ("browser", "Browser: Zurück", "Go back one page and return the page view.",      # i18n
                     {}, []),
    "browser_close": ("browser", "Browser: Schließen", "Close the agent's browser window.",      # i18n
                      {}, []),
}

KIND_LABEL = {"read": "Lesen", "write": "Schreiben", "exec": "Befehle", "net": "Internet", "browser": "Browser"}
BROWSER_TOOLS = [n for n, s in SPECS.items() if s[0] == "browser"]


def _label(name: str) -> str:
    """Beschriftung des Werkzeugs in der aktuellen Sprache."""
    if name == "run_command":
        return tr("Befehle ausführen ({0})", plat.shell_label())
    return tr(SPECS[name][1])


def catalog() -> list:
    return [{"name": n, "kind": s[0], "label": _label(n)} for n, s in SPECS.items()]


def schemas(names, perm: int) -> list:
    out = []
    for n in names:
        if n not in SPECS:
            continue
        kind, _label, desc, props, req = SPECS[n]
        if perm == 1 and kind in ("write", "exec", "browser"):
            continue
        if kind == "browser":
            props = dict(props, purpose={"type": "string", "description":
                         tr("Shown to the user for approval. German, 1-2 sentences: WHAT exactly is done and WHY.")})
            if n in ("browser_click", "browser_type", "browser_download"):
                req = list(req) + ["purpose"]
        elif kind in ("write", "exec"):
            props = dict(props, purpose={"type": "string", "description":
                         tr("Shown to the user for approval. German, 1-2 sentences: WHAT exactly is done and WHY.")})
            req = list(req) + ["purpose"]
        out.append({"type": "function", "function": {
            "name": n, "description": desc,
            "parameters": {"type": "object", "properties": props, "required": req}}})
    return out


# ---------------------------------------------------------------- Kontext und Pfade

def _inside(path: str, root: str) -> bool:
    try:
        a, b = os.path.normcase(os.path.abspath(path)), os.path.normcase(os.path.abspath(root))
        return os.path.commonpath([a, b]) == b
    except ValueError:
        return False


class Ctx:
    def __init__(self, agent: dict, perm: int):
        ws = agent.get("workspace") or os.path.join(plat.user_dir(), "Arbeitsordner")
        os.makedirs(ws, exist_ok=True)
        self.roots = [os.path.realpath(ws)] + [os.path.realpath(d) for d in agent.get("extra_dirs", []) if d]
        self.perm = perm
        self.agent = agent        # für das Browser-Werkzeug (Profil, erlaubte Adressen)
        self.media = []           # vom Werkzeug show_file im Chat gezeigte Dateien (wird von der Agenten-Schleife abgeholt)
        self.chat = None          # wird von der Agenten-Schleife gesetzt (für search_history)
        self.turn = ""            # Kennung des laufenden Auftrags: je Auftrag und Datei eine Sicherung (siehe backups.py)
        self.undo = ""            # Sicherung des letzten Schreibens (wird von der Agenten-Schleife mit take_undo abgeholt)
        self.announced = set()    # Sicherungen, die schon einen Knopf „Rückgängig“ bekommen haben
        self.look = []             # Bilder, die das Modell zum Werkzeugergebnis sehen soll (view_file)
        self.private_read = False  # das Werkzeug hat Inhalte einer angemeldeten Seite gelesen (siehe netguard.py)

    def take_undo(self, ok: bool) -> str:
        """Kennung für den Knopf: nur nach Erfolg und je Sicherung einmal. Ein gescheiterter Versuch verbraucht sie nicht."""
        bid, self.undo = self.undo, ""
        if not ok or bid in self.announced:
            return ""
        self.announced.add(bid)
        return bid

    def resolve(self, p) -> str:
        p = os.path.expandvars(os.path.expanduser(str(p or ".")))
        if not os.path.isabs(p):
            p = os.path.join(self.roots[0], p)
        p = os.path.realpath(p)
        if _inside(p, os.path.realpath(store.APPDIR)):
            # Konfiguration (Zugangsschlüssel, verschlüsselte Schlüssel), Chats und Protokoll sind für Agenten tabu, auch in Klasse 3.
            raise PermissionError(tr("Der Datenordner von LokalAgent ist für Agenten gesperrt."))
        if _inside(p, SSH_DIR()):
            raise PermissionError(tr("Der Ordner .ssh mit deinen Schlüsseln ist für Agenten gesperrt."))
        if self.perm < 3 and not any(_inside(p, r) for r in self.roots):
            raise PermissionError(tr("Pfad liegt außerhalb des Arbeitsordners: {0}. "
                                     "Zusätzliche Ordner lassen sich in den Agenten-Einstellungen freigeben.", p))
        return p


def SSH_DIR() -> str:
    """Als Funktion, damit Tests den Benutzerordner umbiegen können."""
    return os.path.realpath(os.path.expanduser("~/.ssh"))


DANGEROUS = [re.compile(p, re.I) for p in (
    r"\bgit(\.exe)?\b[^|;&]*\bclean\b[^|;&]*\s(-\w*f|--force)", r"\bfind\b[^|;&]*\s-delete\b",
    r"\bformat\b\s+[a-z]:", r"\b(Remove-Item|ri)\b.*(-Recurse|\s-r\b)", r"\b(rm|del|erase)\b.*\s[-/]?(r|recurse|s)\b",
    r"\b(rd|rmdir)\b.*(\s/s|-Recurse|\s-r\b)", r"\b(Stop|Restart)-Computer\b|\bshutdown\b", r"\breg(\.exe)?\s+(add|delete|import)\b",
    r"\bSet-ExecutionPolicy\b", r"\b(Invoke-Expression|iex)\b", r"\bnet\s+(user|localgroup)\b",
    r"\bschtasks\b.*\/create", r"\bdiskpart\b|\bbcdedit\b|\bcipher\b\s+/w", r"-Verb\s+RunAs",
    r"\b(Add|Set)-MpPreference\b", r"\bNew-ItemProperty\b.*\\Run\b", r"\bnetsh\b.*\bfirewall\b",
    r"\bInvoke-(WebRequest|RestMethod)\b.*\|", r"\bcurl(\.exe)?\b.*\|\s*(sudo\s+)?(sh|bash|zsh|iex|powershell)",
    r"\bwget\b.*\|\s*(sudo\s+)?(sh|bash|zsh)",
    # macOS und Linux
    r"Start Menu[\\/]+Programs[\\/]+Startup|shell:startup|\$PROFILE\b|[\\/]profile\.ps1\b|_profile\.ps1\b",
    r"\bsudo\b|\bsu\s+-|\bdoas\b", r"\brm\b\s+(-\w*\s+)*-\w*[rRf]", r"\b(mkfs\w*|fdisk|parted|diskutil|dd)\b",
    r"\b(shutdown|reboot|halt|poweroff)\b", r"\b(systemctl|launchctl|crontab|visudo|passwd|usermod|useradd)\b",
    r"\bch(mod|own)\b\s+(-\w*\s+)*-\w*R", r"\b(kill|pkill|killall)\b", r">\s*/dev/(sd|nvme|disk)",
    r":\(\)\s*\{", r"\b(iptables|ufw|pfctl|spctl|csrutil)\b", r"\bsecurity\s+(delete|add)-",
    # Befehle, die Daten hochladen oder verschicken können. Das ist eine zusätzliche Hürde und kein Schutz: Es fängt nur bekannte Muster.
    r"\bcurl(\.exe)?\b.*((?-i:\s-[a-zA-Z]*[dFT]\b)|\s--(data\S*|form\S*|upload-file)\b|\s-X\s*(POST|PUT|PATCH)\b)",
    r"\bwget\b.*--(post-data|post-file|body-data|body-file|method)\b",
    r"\b(Invoke-WebRequest|Invoke-RestMethod|iwr|irm)\b.*(-Body\b|-InFile\b|-Method\s+(Post|Put|Patch)\b)",
    r"\b(scp|rsync|sftp|ftp)\b.*(\S+@\S+:|://|\s[\w.-]{2,}:[/~\w])", r"\b(nc|ncat|netcat|socat|telnet)\b",
    r"\b(python3?|py|node|perl|ruby)(\.exe)?\b.*\s-[ce]\b.*(http|socket|urllib|requests|fetch|Net\.WebClient)",
    r"\bSend-MailMessage\b|\bNew-Object\s+(System\.)?Net\.WebClient\b|\bStart-BitsTransfer\b",
)]
if plat.IS_WIN:
    PROTECTED = [os.path.normcase(os.path.expandvars(p)) for p in (
        r"%SystemRoot%", r"%ProgramFiles%", r"%ProgramFiles(x86)%", r"%ProgramData%",
        r"%APPDATA%\Microsoft\Windows\Start Menu",          # enthält den Autostart-Ordner des Benutzers
        os.path.expanduser(r"~\.ssh"))]
else:
    PROTECTED = [os.path.normcase(p) for p in (
        "/etc", "/usr", "/bin", "/sbin", "/lib", "/lib64", "/boot", "/dev", "/proc", "/sys", "/var", "/opt", "/root",
        "/System", "/Library", "/Applications", "/private", "/Volumes",
        os.path.expanduser("~/.ssh"), os.path.expanduser("~/.gnupg"), os.path.expanduser("~/Library/Keychains"),
        # Was beim Anmelden oder Öffnen eines Terminals automatisch startet
        os.path.expanduser("~/.config/autostart"), os.path.expanduser("~/.config/systemd"),
        os.path.expanduser("~/.config/environment.d"), os.path.expanduser("~/.local/bin"),
        os.path.expanduser("~/.local/share/applications"), os.path.expanduser("~/Library/LaunchAgents"))]
# Startdateien der Shell im Benutzerordner (Schreiben fragt immer nach)
AUTOSTART_FILES = {".bashrc", ".bash_profile", ".bash_login", ".profile", ".zshrc", ".zprofile", ".zshenv", ".zlogin",
                   ".xprofile", ".xsessionrc", ".xinitrc", ".pam_environment"} if not plat.IS_WIN else \
    {"profile.ps1", "microsoft.powershell_profile.ps1", "microsoft.vscode_profile.ps1"}      # PowerShell-Profile laufen bei jedem Start


# Befehle, die ins Netz gehen. In Chats mit privaten Daten fragen sie in allen Rechteklassen nach (nur bekannte Muster).
NETWORK = re.compile(
    r"https?://|ftp://"
    # Programmnamen, aber nicht als Teil eines Datei- oder Ordnernamens (ping.py, gh-pages) oder als Schalter (/nc)
    r"|(?<![\w.-])(?<!\s/)(curl|wget|ssh|scp|sftp|ftp|rsync|nc|ncat|netcat|telnet|ping|nslookup|gh|certutil|bitsadmin)(\.exe)?(?![\w-]|\.\w)"
    r"|\b(Invoke-WebRequest|Invoke-RestMethod|iwr|irm|Test-NetConnection|Resolve-DnsName|Send-MailMessage|Start-BitsTransfer)\b"
    r"""|\bgit(\.exe)?\s+((-C|-c)\s+("[^"]*"|'[^']*'|\S+)\s+|--?[\w.=-]+\s+)*(push|pull|fetch|clone|ls-remote|remote\s+update|submodule\s+update)\b"""
    r"|\b(pip3?|npm|pnpm|yarn|winget|choco)(\.cmd|\.exe)?\s+(install|i|ci|add|download|publish|upgrade)\b"
    r"|\bdocker\s+(pull|push|login)\b|\bnet\s+use\b"
    r"|(?<![\w\\])\\\\(?![?.]\\)[\w.-]+\\[\w$]"               # Netzwerkfreigabe \\rechner\ordner
    r"|Net\.(WebClient|Http|Sockets)|\b(urllib|http\.client|smtplib|ftplib)\b|\brequests\.(get|post|put)\b|\bfetch\(", re.I)


def classify(name: str, args: dict, ctx: Ctx):
    """('deny'|'ask'|'auto', Grund)."""
    kind = SPECS[name][0]
    if kind in ("write", "exec", "browser") and ctx.perm == 1:
        return "deny", tr("Rechteklasse 1 (nur lesen) erlaubt keine Änderungen.")
    if kind == "read":
        return "auto", ""
    if kind == "net":
        return netguard.classify(name, args, ctx.agent, ctx.chat, ctx.perm)
    if kind == "browser":
        return _classify_browser(name, args, ctx)
    # Gefahrenprüfung zuerst und für alle Klassen: „Immer erlauben“ gilt nur ohne Grund (siehe agent.py), nie für Gefährliches.
    why = ""
    if name == "run_command":
        cmd = str(args.get("command", ""))
        if any(d.search(cmd) for d in DANGEROUS):
            why = tr("gefährlicher Befehl")
        if re.search(r"LokalAgent[\\/]+(config|audit|chats)|AppData[\\/]+Roaming[\\/]+LokalAgent|%APPDATA%[\\/]+LokalAgent|\$env:APPDATA[\\/]+LokalAgent"
                     r"|Application Support[\\/]+LokalAgent|\.config[\\/]+LokalAgent|XDG_CONFIG_HOME\}?[\\/]+LokalAgent",
                     cmd, re.I) or any(os.path.normcase(d) in os.path.normcase(cmd)
                                      for d in (store.APPDIR, os.path.realpath(store.APPDIR))):
            why = why or tr("Datenordner von LokalAgent")
        if re.search(r"""(?<![\w.])\.ssh(?![\w.-])""", cmd, re.I):
            why = why or tr("Ordner .ssh mit Schlüsseln")
        if re.search(r"X-LokalAgent|/api/(chats|agents|config|groups|remote)\b", cmd, re.I):
            why = why or tr("Befehl an die Steuerung von LokalAgent")
        if not why and NETWORK.search(cmd) and ctx.chat and netguard.guard_on(ctx.agent) and netguard.is_tainted(ctx.chat):
            why = tr("Befehl mit Netzzugriff in einem Chat mit privaten Daten")
    if name in ("write_file", "edit_file"):
        raw = os.path.expandvars(os.path.expanduser(str(args.get("path", "")) or "."))
        if not os.path.isabs(raw):
            raw = os.path.join(ctx.roots[0], raw)
        p = os.path.normcase(os.path.realpath(raw))          # wie beim Schreiben selbst: ~ erweitert, Verknüpfungen aufgelöst
        if any(_inside(p, r) for r in PROTECTED) or os.path.basename(p) in AUTOSTART_FILES:
            why = tr("Systempfad")
    if why:
        return "ask", why
    return ("ask", "") if ctx.perm == 2 else ("auto", "")


def _classify_browser(name: str, args: dict, ctx: Ctx):
    """Lesen im Browser ist frei. Eine Adresse außerhalb der Liste des Agenten fragt immer nach (auch in Klasse 3), und das nie
    als „Immer erlauben“. Klicken und Eingeben fragen in Klasse 2 und laufen in Klasse 3 selbstständig."""
    from . import browser
    if name == "browser_open":
        why = netguard.browser_reason(args.get("url", ""), ctx.agent, ctx.chat)
        if why:              # Chat mit privaten Daten: nur schlichte Adressen der Liste laufen ohne Rückfrage, in allen Klassen
            return "ask", why
        try:
            host = browser.url_host(args.get("url", ""))
        except ValueError:
            return "auto", ""            # die Ausführung meldet den Fehler dem Modell
        s = browser.SESSIONS.get((ctx.agent or {}).get("id", ""))
        if browser.host_allowed(host, browser.hosts_of(ctx.agent or {})) or (s and host in s.approved):
            return "auto", ""
        return "ask", tr("Adresse nicht in der Liste erlaubter Adressen: {0}", host) + "\n" + tr(
            "WARNUNG: Die Seite ist dem Agenten nicht als vertrauenswürdig bekannt. Gefahr: Schadsoftware, Phishing oder Texte, die den "
            "Agenten zu unerwünschten Handlungen verleiten sollen. Die Freigabe gilt nur für diese Browsersitzung.")
    if name == "browser_click":
        lab = browser.risky_label((ctx.agent or {}).get("id", ""), args.get("id"))
        if lab:              # kaufen, bezahlen, senden, löschen …: fragt immer, auch in Klasse 3
            return "ask", tr("Wichtige Schaltfläche: „{0}“", lab[:80])
    if name == "browser_type" and args.get("submit") and ctx.perm < 3:
        # Enter schickt das Formular ab und umgeht die Prüfung heikler Schaltflächen. Ausnahme: Suchfelder (type="search"), dort ist Enter
        # harmlos und häufig. Die Rückfrage hat einen Grund und gilt damit nie als „Immer erlauben“.
        s = browser.SESSIONS.get((ctx.agent or {}).get("id", ""))
        el = (getattr(s, "view", None) or {}).get(_int(args.get("id"))) or {}
        if el.get("type") != "search":
            return "ask", tr("Formular mit Enter absenden")
    if name in ("browser_click", "browser_type"):
        return ("auto", "") if ctx.perm == 3 else ("ask", "")
    if name == "browser_download":
        # Jede Datei fragt nach, auch in Klasse 3, und nie als „Immer erlauben“ (der Grund ist nicht leer). Die Freigabe zeigt die Adresse.
        s = browser.SESSIONS.get((ctx.agent or {}).get("id", ""))
        el = (getattr(s, "view", None) or {}).get(_int(args.get("id"))) or {}
        what = el.get("href") or el.get("label") or "[%s]" % args.get("id", "?")
        warn = {"size": tr("AUSNAHME: Datei über 100 MB (bis 2 GB). Gefahr: füllt den Speicher und kann sehr große oder präparierte Archive enthalten."),
                "host": tr("AUSNAHME: nicht freigegebener Server. Gefahr: unbekannter Anbieter, die Datei kann manipuliert oder Schadsoftware sein."),
                "html": tr("AUSNAHME: Es wird auch eine Webseite statt einer Datei gespeichert. Gefahr: Die Seite kann Skripte oder Phishing enthalten; "
                           "nicht im Browser öffnen, wenn du ihr nicht traust.")}.get(args.get("override"))
        if warn:
            return "ask", tr("Datei herunterladen: {0}", what) + "\n" + warn + " " + tr("Der Inhalt wird nicht geprüft. Programme und Skripte bleiben immer gesperrt.")
        return "ask", tr("Datei herunterladen: {0}", what)
    return "auto", ""


def _int(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def describe(name: str, args: dict):
    """(Kurzfassung, Detail) für die Anzeige und die Freigabe."""
    a = args or {}
    if name == "browser_type":
        return tr("Browser: In Feld [{0}] eingeben", a.get("id", "?")), str(a.get("text", ""))[:500] + (tr("  (danach Enter)") if a.get("submit") else "")
    if name == "browser_click":
        return tr("Browser: Auf Element [{0}] klicken", a.get("id", "?")), ""
    if name == "browser_download":
        return tr("Browser: Datei [{0}] herunterladen", a.get("id", "?")), str(a.get("filename", ""))
    if name == "run_command":
        return tr("Befehl ausführen"), str(a.get("command", ""))
    if name == "write_file":
        return tr("Datei schreiben: {0}", a.get("path", "")), str(a.get("content", ""))[:1500]
    if name == "edit_file":
        return tr("Datei ändern: {0}", a.get("path", "")), "- %s\n+ %s" % (str(a.get("old", ""))[:700], str(a.get("new", ""))[:700])
    if name == "save_skill":
        return tr("Skill speichern: {0}", a.get("name", "")), str(a.get("instructions", ""))[:1500]
    first = next(iter(a.values()), "")
    return tr("{0}: {1}", _label(name), str(first)[:120]), ""


# ---------------------------------------------------------------- Ausführung

def clip(text: str, limit: int = MAX_OUT) -> str:
    if len(text) <= limit:
        return text
    return text[:int(limit * 0.7)] + tr("\n[… {0} Zeichen ausgelassen …]\n", len(text) - limit) + text[-int(limit * 0.27):]


def _decode(raw: bytes) -> str:
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("cp1252", "replace")


def _read_text(p: str):
    if os.path.isdir(p):
        raise IsADirectoryError(tr("Das ist ein Ordner, nicht eine Datei. list_dir verwenden."))
    if os.path.getsize(p) > 5_000_000:
        raise ValueError(tr("Datei ist größer als 5 MB"))
    with open(p, "rb") as f:
        raw = f.read()
    if raw[:5] == b"%PDF-":
        txt = _pdf_text(p)
        if txt:
            return txt
        raise ValueError(tr("PDF ohne extrahierbaren Text (evtl. gescannt) oder kein PDF-Modul installiert (pip install pypdf)"))
    if raw[:8] == b"\x89PNG\r\n\x1a\n" or raw[:3] == b"\xff\xd8\xff" or raw[:4] in (b"GIF8", b"RIFF"):
        raise ValueError(tr("Bilddatei: Bilder können nicht gelesen werden. Nur Name und Größe sind bekannt."))
    if b"\0" in raw[:4096]:
        raise ValueError(tr("Binärdatei, nicht als Text lesbar"))
    return _decode(raw)


def _pdf_text(p: str) -> str:
    for mod in ("pypdf", "PyPDF2"):
        try:
            m = __import__(mod)
            r = m.PdfReader(p)
            return "\n".join((pg.extract_text() or "") for pg in r.pages).strip()
        except ImportError:
            continue
        except Exception:      # noqa: BLE001  (defekte oder verschlüsselte PDF)
            return ""
    return ""


def t_read_file(a, ctx):
    p = ctx.resolve(a["path"])
    lines = _read_text(p).splitlines()
    if not lines:
        return tr("Die Datei ist leer.")
    off, lim = max(1, int(a.get("offset") or 1)), max(1, int(a.get("limit") or 400))
    chunk = lines[off - 1:off - 1 + lim]
    if not chunk:
        return tr("Die Datei hat nur {0} Zeilen.", len(lines))
    head = tr("[{0}: Zeilen {1}–{2} von {3}]", p, off, off + len(chunk) - 1, len(lines))
    if len(lines) > 300 and _reads(ctx, p) >= 2:
        head += "\n" + tr("[Diese große Datei hast du schon gelesen. Gesuchte Stellen findest du gezielter mit search_files (path = diese "
                          "Datei, liefert Zeilennummern), dann read_file mit offset und limit.]")
    return head + "\n" + "\n".join(chunk)


def _reads(ctx, path: str) -> int:
    """Wie oft wurde diese Datei in diesem Chat schon mit read_file verlangt (der laufende Aufruf zählt mit)?"""
    n = 0
    for m in (ctx.chat or {}).get("messages", []):
        for c in m.get("tool_calls") or []:
            fn = c.get("function") or {}
            if fn.get("name") != "read_file":
                continue
            try:
                n += ctx.resolve(json.loads(fn.get("arguments") or "{}")["path"]) == path
            except (ValueError, KeyError, TypeError, OSError):
                continue
    return n


def t_list_dir(a, ctx):
    p = ctx.resolve(a.get("path") or ".")
    if not os.path.isdir(p):
        raise NotADirectoryError(tr("Kein Ordner: {0}", p))
    names = sorted(os.listdir(p), key=lambda n: (not os.path.isdir(os.path.join(p, n)), n.lower()))
    rows = []
    for n in names[:300]:
        fp = os.path.join(p, n)
        try:
            rows.append(n + "/" if os.path.isdir(fp) else tr("{0} ({1} Byte)", n, os.path.getsize(fp)))
        except OSError:
            rows.append(n + " ?")
    return tr("[{0}: {1} Einträge]", p, len(names)) + "\n" + "\n".join(rows) + (tr("\n[… weitere ausgelassen]") if len(names) > 300 else "")


def t_search_files(a, ctx):
    if len(str(a["pattern"])) > 300:
        raise ValueError(tr("Das Suchmuster ist zu lang (höchstens 300 Zeichen)."))
    rx = re.compile(a["pattern"], re.I)
    root = ctx.resolve(a.get("path") or ".")
    pat = a.get("glob") or "*"
    hits = []
    deadline = time.time() + 25            # ein Muster mit endlosem Zurückgehen oder ein riesiger Ordner darf den Agenten nicht blockieren

    def allowed(path):
        try:
            ctx.resolve(path)              # prüft auch Verknüpfungen und Junctions auf Ziele außerhalb des Arbeitsordners
            return True
        except PermissionError:
            return False
    if os.path.isfile(root):
        # Eine einzelne Datei: os.walk liefert dafür nichts, die Antwort wäre fälschlich „Keine Treffer“.
        if os.path.getsize(root) > 1_000_000:
            raise ValueError(tr("Die Datei ist größer als 1 MB und wird nicht durchsucht. Lies sie abschnittsweise mit read_file."))
        walk, pat = [(os.path.dirname(root), [], [os.path.basename(root)])], "*"      # der Dateifilter gilt nur für Ordner
    elif os.path.isdir(root):
        walk = os.walk(root)
    else:
        raise ValueError(tr("Pfad nicht gefunden: {0}", root))
    for cur, dirs, files in walk:
        if time.time() > deadline:
            return ("\n".join(hits) + "\n" if hits else "") + tr("[Suche nach 25 s abgebrochen, bitte Ordner oder Dateifilter eingrenzen]")
        dirs[:] = [d for d in dirs if d not in (".git", "node_modules", "__pycache__", ".venv", "venv")
                   and allowed(os.path.join(cur, d))]
        for n in files:
            if not fnmatch.fnmatch(n, pat):
                continue
            fp = os.path.join(cur, n)
            try:
                if os.path.islink(fp):
                    ctx.resolve(fp)           # Verknüpfung: Ziel muss selbst erlaubt sein
                if os.path.getsize(fp) > 1_000_000:
                    continue
                text = _read_text(fp)
            except (OSError, ValueError):     # PermissionError gehört zu OSError
                continue
            for i, line in enumerate(text.splitlines(), 1):
                if rx.search(line):
                    hits.append("%s:%d: %s" % (fp, i, line.strip()[:200]))
                    if len(hits) >= 60:
                        return "\n".join(hits) + tr("\n[… nur die ersten 60 Treffer]")
    return "\n".join(hits) or tr("Keine Treffer.")


def _backup(ctx, path: str):
    bid, _ = backups.save((ctx.chat or {}).get("id", ""), ctx.turn, path)
    ctx.undo = bid
    return bid


def _backed_up(ctx, bid: str) -> None:
    backups.note_after((ctx.chat or {}).get("id", ""), bid)


def t_write_file(a, ctx):
    p = ctx.resolve(a["path"])
    os.makedirs(os.path.dirname(p), exist_ok=True)
    existed = os.path.exists(p)
    bid = _backup(ctx, p)
    with open(p, "w", encoding="utf-8", newline="") as f:
        f.write(str(a["content"]))
    _backed_up(ctx, bid)
    if existed:
        return tr("Überschrieben: {0} ({1} Zeichen)", p, len(str(a["content"])))
    return tr("Erstellt: {0} ({1} Zeichen)", p, len(str(a["content"])))


def _closest(text: str, old: str) -> str:
    """Die Stelle der Datei, die dem gesuchten Text am ähnlichsten ist (mit Zeilennummern), oder "" ohne brauchbaren Treffer."""
    have, want = text.replace("\r\n", "\n").split("\n"), old.replace("\r\n", "\n").strip("\n").split("\n")
    key = max(want[:5], key=lambda x: len(x.strip())).strip()
    if not key or len(have) > 20000 or len(old) > 8000:
        return ""
    at = want.index(next(x for x in want if x.strip() == key))
    stripped = [x.strip() for x in have]
    near = difflib.get_close_matches(key, set(stripped), n=3, cutoff=0.6)
    starts = [max(0, i - at) for i, x in enumerate(stripped) if x in near][:40]
    if not starts:
        return ""
    target = "\n".join(x.strip() for x in want)

    def score(i):
        return difflib.SequenceMatcher(None, target, "\n".join(stripped[i:i + len(want)]), autojunk=False).ratio()
    best = max(starts, key=score)
    if score(best) < 0.5:
        return ""
    part = "\n".join(have[best:best + len(want)])
    return "\n" + tr("Am ähnlichsten sind die Zeilen {0}–{1}. Vergleiche und nimm den Wortlaut genau so:", best + 1,
                     min(len(have), best + len(want))) + "\n" + part[:1500]


def t_edit_file(a, ctx):
    p = ctx.resolve(a["path"])
    with open(p, "rb") as f:
        text = _decode(f.read())
    old, new = str(a["old"]), str(a["new"])
    if "\r\n" in text:
        old, new = old.replace("\r\n", "\n").replace("\n", "\r\n"), new.replace("\r\n", "\n").replace("\n", "\r\n")
    n = text.count(old)
    if not old or n == 0:
        raise ValueError(tr("Der alte Text wurde nicht gefunden. Erst mit read_file den genauen Wortlaut prüfen.") + _closest(text, old))
    if n > 1 and not a.get("replace_all"):
        raise ValueError(tr("Der alte Text kommt {0}-mal vor. Mehr Umgebung angeben oder replace_all setzen.", n))
    bid = _backup(ctx, p)
    with open(p, "w", encoding="utf-8", newline="") as f:
        f.write(text.replace(old, new))
    _backed_up(ctx, bid)
    if n > 1:
        return tr("Geändert: {0} ({1} Ersetzungen)", p, n)
    return tr("Geändert: {0} ({1} Ersetzung)", p, n)


MAX_CMD_BYTES = 4_000_000      # mehr Ausgabe wird nicht gesammelt (ein Befehl, der endlos schreibt, füllte sonst den Arbeitsspeicher)


def _collect(pipe, buf: bytearray, flag: dict) -> None:
    while True:
        chunk = pipe.read(65536)
        if not chunk:
            return
        if len(buf) < MAX_CMD_BYTES:
            buf += chunk[:MAX_CMD_BYTES - len(buf)]
        else:
            flag["over"] = True


def t_run_command(a, ctx):
    timeout = max(1, min(int(a.get("timeout") or 60), 600))
    command = str(a["command"])
    if plat.IS_WIN:
        command = "[Console]::OutputEncoding=[Text.UTF8Encoding]::new(); $ProgressPreference='SilentlyContinue'; " + command
    env = dict(os.environ)
    if plat.IS_WIN:
        env.setdefault("PYTHONIOENCODING", "utf-8")      # sonst schreiben Python-Skripte Umlaute in der Windows-Codepage
    if not plat.IS_WIN:
        env.setdefault("LC_ALL", "C.UTF-8")
    proc = subprocess.Popen(plat.shell_argv(command), cwd=ctx.roots[0], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            stdin=subprocess.DEVNULL, env=env, **plat.popen_kwargs(own_group=True))
    stop = getattr(ctx, "stop", None)
    end = time.time() + timeout
    note = ""
    buf, flag = bytearray(), {}
    reader = threading.Thread(target=_collect, args=(proc.stdout, buf, flag), daemon=True)
    reader.start()
    while True:
        try:
            proc.wait(timeout=0.3)
            note = "" if proc.returncode == 0 else tr("\n[Exit-Code {0}]", proc.returncode)
            break
        except subprocess.TimeoutExpired:
            if stop is not None and stop.is_set():
                plat.kill_tree(proc)
                proc.wait()
                note = tr("\n[Vom Nutzer gestoppt]")
                break
            if time.time() > end:
                plat.kill_tree(proc)
                proc.wait()
                note = tr("\n[Abgebrochen nach {0} s]", timeout)
                break
            if flag.get("over"):
                plat.kill_tree(proc)
                proc.wait()
                note = tr("\n[Abgebrochen: Die Ausgabe war größer als 4 MB]")
                break
    reader.join(5)
    return (_output_text(bytes(buf)).strip() or tr("(keine Ausgabe)")) + note


def _output_text(raw: bytes) -> str:
    """Befehlsausgabe zeilenweise lesen: UTF-8, und was das nicht ist, als Windows-Codepage (Programme ohne UTF-8)."""
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return "\n".join(_decode(line) for line in raw.split(b"\n"))


def t_web_search(a, ctx):
    return websearch.search(str(a["query"]))


def t_web_fetch(a, ctx):
    return websearch.fetch(str(a["url"]))


def t_use_skill(a, ctx):
    name = str(a["name"])
    s = skills.get(name) or skills.get(skills.slugify(name))
    if not s:
        have = ", ".join(x["slug"] for x in skills.list_skills()) or tr("keine")
        raise ValueError(tr("Skill nicht gefunden. Vorhanden: {0}", have))
    return tr("Skill „{0}“. Befolge diese Anleitung:\n\n", s["name"]) + s["body"]


def _hist_label(i: int, m: dict) -> str:
    if m["role"] == "user":
        who = tr("Nutzer")
    elif m["role"] == "assistant":
        who = tr("Agent")
    else:
        who = tr("Ergebnis {0}", str(m.get("name", "")))
    return "#%d [%s]" % (i, who)


def _hist_text(m: dict, skip_self: bool = False) -> str:
    text = m.get("content") or ""
    for t in m.get("tool_calls") or []:
        if skip_self and t["function"]["name"] == "search_history":
            continue
        text += tr("\n[Aufruf {0} {1}]", t["function"]["name"], t["function"]["arguments"])
    return text.strip()


def _by_words(query: str, texts: list) -> list:
    """Nachrichten, die mindestens die Hälfte der Suchwörter enthalten (und mindestens zwei). Reihenfolge: mehr Wörter,
    dann Nachrichten des Nutzers, dann neuere."""
    words = list(dict.fromkeys(w.lower() for w in re.findall(r"\w{2,}", query)))[:12]
    if len(words) < 2:
        return []
    need = max(2, (len(words) + 1) // 2)
    ranked = []
    for i, m, text in texts:
        low = text.lower()
        have = [w for w in words if w in low]
        if len(have) >= need:
            mt = re.search("|".join(re.escape(w) for w in have), text, re.I)
            if mt:
                ranked.append(((len(have), m.get("role") == "user", i), (i, m, text, mt)))
    return [f for _, f in sorted(ranked, key=lambda r: r[0], reverse=True)]


def t_search_history(a, ctx):
    chat = ctx.chat
    if not chat:
        return tr("Kein Chat-Verlauf verfügbar.")
    project = groups.project_of(chat)
    archive = groups.members(project) if project else []
    if a.get("chat"):
        chat = next((c for c in archive if c["id"] == str(a["chat"])), None)
        if not chat:
            raise ValueError(tr("Diesen Chat gibt es in diesem Projekt nicht."))
        archive = []
    msgs = chat["messages"]
    if a.get("index") not in (None, ""):
        i = int(a["index"])
        if not 0 <= i < len(msgs):
            raise ValueError(tr("Nachricht #{0} gibt es nicht (gültig: 0 bis {1}).", i, len(msgs) - 1))
        return "%s\n%s" % (_hist_label(i, msgs[i]), _hist_text(msgs[i])[:8000])
    q = str(a.get("query") or "").strip()
    if not q:
        upto = int((chat.get("summary") or {}).get("upto") or 0)
        lines = [tr("{0} Nachrichten, davon #0 bis #{1} zusammengefasst.", len(msgs), max(0, upto - 1))]
        for i, m in enumerate(msgs):
            if m["role"] == "user":
                lines.append(tr("#{0} Nutzer: {1}", i, (m.get("display") or m.get("content") or "")[:100].replace("\n", " ")))
        lines += [tr("Archivchat „{0}“ (chat={1}), {2} Nachrichten.", c.get("title", ""), c["id"], len(c["messages"])) for c in archive]
        return "\n".join(lines[:60])
    try:
        rx = re.compile(q, re.I)
    except re.error:
        rx = re.compile(re.escape(q), re.I)
    found, note = _find(msgs, q, rx)
    found = [(f, "") for f in found]
    for c in archive:
        more_found, more_note = _find(c["messages"], q, rx)
        found += [(f, tr("Archivchat „{0}“ (chat={1})", c.get("title", ""), c["id"]) + " ") for f in more_found]
        note = note or more_note
    if not found:
        return tr("Keine Treffer für „{0}“.", q)
    total, hits = len(found), []
    for (i, m, text, mt), where in found[:8]:
        a0, b0 = max(0, mt.start() - 120), min(len(text), mt.end() + 200)
        hits.append("%s%s …%s…" % (where, _hist_label(i, m), text[a0:b0].replace("\n", " ")))
    more = tr("\n({0} weitere Treffer, bitte genauer suchen)", total - len(hits)) if total > len(hits) else ""
    return note + "\n\n".join(hits) + more + tr("\nMit index=<Nummer> liest du eine Nachricht vollständig.")


def _find(msgs: list, q: str, rx) -> tuple:
    """Treffer in einem Verlauf und ein Hinweis, falls nur einzelne Wörter passten."""
    # frühere Suchergebnisse nicht erneut durchsuchen, sonst findet die Suche sich selbst
    texts = [(i, m, _hist_text(m, skip_self=True)) for i, m in enumerate(msgs)
             if not (m.get("role") == "tool" and m.get("name") == "search_history")]
    found = [(i, m, text, rx.search(text)) for i, m, text in texts]
    found = [f for f in found if f[3]]
    if found:
        return found, ""
    found = _by_words(q, texts)
    note = tr("Nicht als zusammenhängender Text gefunden. Treffer nach einzelnen Wörtern, die besten zuerst:") + "\n\n"
    return found, note if found else ""


def t_show_file(a, ctx):
    if not ctx.chat:
        return tr("Kein Chat verfügbar.")
    p = ctx.resolve(a.get("path", ""))
    if not os.path.isfile(p):
        raise FileNotFoundError(tr("Datei nicht gefunden: {0}", p))
    item = store.media_save(ctx.chat["id"], p)
    item["caption"] = str(a.get("caption") or "")[:300]
    ctx.media.append(item)
    return tr("Im Chat gezeigt: {0}", item["name"])


def t_view_file(a, ctx):
    if not ctx.chat:
        return tr("Kein Chat verfügbar.")
    if not ctx.agent.get("vision"):
        raise ValueError(tr("Dieser Agent hat kein Bildverständnis eingestellt und kann nichts ansehen."))
    p = ctx.resolve(a.get("path", ""))
    if not os.path.isfile(p):
        raise FileNotFoundError(tr("Datei nicht gefunden: {0}", p))

    def allowed(path):
        try:
            ctx.resolve(path)
            return True
        except PermissionError:
            return False
    page = max(1, int(a.get("page") or 1))
    click = a.get("click") or []
    if isinstance(click, str):
        click = [click]
    report = None
    with render.temp_dir() as tmp:
        if os.path.splitext(p)[1].lstrip(".").lower() in store.MEDIA_IMAGE:
            png, pages = p, 0
        else:
            png, pages, report = render.picture(p, tmp, page, bool(a.get("print")), allowed, click)
        item = store.media_save(ctx.chat["id"], png)
    if os.path.getsize(store.media_path(ctx.chat["id"], item["id"])) > store.MAX_IMAGE_BYTES:
        raise ValueError(tr("Das Bild ist zu groß (höchstens 6 MB)"))
    item["caption"] = os.path.basename(p)
    ctx.media.append(item)
    ctx.look.append(item["id"])
    out = tr("Das Bild von {0} folgt in der nächsten Nachricht. Sieh es dir genau an, bevor du etwas über das Ergebnis sagst.",
             os.path.basename(p))
    if pages > 1:
        out += " " + tr("Seite {0} von {1}, weitere mit page.", page, pages)
    if report:
        out += "\n" + render.report_text(report)
    elif click:
        out += "\n" + tr("Die Seite hat keinen Bericht geschickt: Die Klicks sind nicht geprüft.")
    return out


def t_save_skill(a, ctx):
    s = skills.save(str(a["name"]), str(a["description"]), str(a["instructions"]))
    return tr("Als Skill gespeichert: {0}", s["slug"])


def _browser_impl(name):
    def f(a, ctx):
        from . import browser
        return browser.run(ctx, name, a)
    return f


for _n in BROWSER_TOOLS:
    globals()["t_" + _n] = _browser_impl(_n)

IMPL = {n: globals()["t_" + n] for n in SPECS}


def execute(name: str, args: dict, ctx: Ctx) -> tuple:
    """Führt ein Werkzeug aus. Gibt (ok, Text) zurück; Fehler werden zu Text für das Modell."""
    if name not in IMPL:
        return False, tr("Unbekanntes Werkzeug: {0}", name)
    try:
        return True, clip(str(IMPL[name](args, ctx)))
    except KeyError as e:
        return False, tr("Fehlendes Argument: {0}", e)
    except Exception as e:      # noqa: BLE001  (dem Modell als Text zurückgeben, damit es korrigieren kann)
        return False, tr("Fehler: {0}", e)
