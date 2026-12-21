"""Update-Anzeige: fragt bei GitHub nach, ob es eine neuere Version gibt.

Grundsätze:
- Die automatische Prüfung ist standardmäßig AUS. Ohne Zustimmung geht keine Anfrage hinaus.
- Es gibt genau ein Ziel: api.github.com, Repository fest im Code (nicht in der Konfiguration).
- Die Anfrage enthält nur einen User-Agent mit der Programmversion. Keine Kennung, keine Telemetrie.
- Diese Anzeige lädt nie etwas herunter. Aktualisieren geschieht erst auf ausdrücklichen Klick im Skript updater.py (mit Rückfrage, Prüfsumme und Sicherung).
- Fehler (kein Netz, Zeitüberschreitung, kaputte Antwort) bleiben still und blockieren nichts.
"""
import json
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

from . import __version__, store

OWNER = "Odnar-Lab"
REPO = "lokalagent"
API_URL = "https://api.github.com/repos/%s/%s/releases/latest" % (OWNER, REPO)
PAGE_PREFIX = "https://github.com/%s/%s/" % (OWNER, REPO)
TIMEOUT = 5                      # Sekunden
MAX_BYTES = 262144               # größer darf die Antwort nicht sein
INTERVAL = 24 * 3600             # automatische Prüfung höchstens einmal pro Tag
NOTES_MAX = 3000                 # Zeichen der Release-Hinweise, die gespeichert werden
_HOSTS = ("api.github.com", "github.com")

_lock = threading.Lock()


def defaults() -> dict:
    return {"check": False, "last_check": 0, "latest": "", "notes": "", "notes_url": "",
            "ignored": "", "error": ""}


def parse(version) -> tuple:
    """'v0.4.10' -> (0, 4, 10). Alles, was keine reine Versionsnummer ist (Vorabversion, Text), gibt () zurück."""
    m = re.fullmatch(r"[vV]?(\d{1,4})\.(\d{1,4})\.(\d{1,4})", str(version or "").strip())
    return tuple(int(x) for x in m.groups()) if m else ()


def _own(version) -> tuple:
    """Die eigene Version darf eine Vorabversion sein (0.4.0-rc1): sie zählt als älter als 0.4.0."""
    m = re.fullmatch(r"[vV]?(\d{1,4})\.(\d{1,4})\.(\d{1,4})(-[0-9A-Za-z.]{1,20})?", str(version or "").strip())
    return tuple(int(x) for x in m.groups()[:3]) + (0 if m.group(4) else 1,) if m else ()


def newer(candidate, current=None) -> bool:
    """True nur, wenn candidate eine echt höhere Version ist (nie ein Downgrade, nie bei Unleserlichem).
    Gemeldet werden nur fertige Versionen. Wer 0.4.0-rc1 hat, bekommt 0.4.0 gemeldet, aber nicht umgekehrt."""
    a, b = parse(candidate), _own(__version__ if current is None else current)
    return bool(a) and bool(b) and a + (1,) > b


def safe_url(url) -> str:
    """Nur Links in dieses Repository zulassen (https), sonst die Release-Seite."""
    u = str(url or "")
    return u if u.startswith(PAGE_PREFIX) and len(u) < 500 and not re.search(r"[\s\"'<>]", u) else PAGE_PREFIX + "releases"


class _SameHostRedirect(urllib.request.HTTPRedirectHandler):
    """Weiterleitungen nur zu GitHub-Hosts über HTTPS."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        p = urllib.parse.urlparse(newurl)
        if p.scheme != "https" or p.hostname not in _HOSTS:
            raise urllib.error.URLError("Weiterleitung abgelehnt")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _fetch() -> dict:
    """Holt die neueste Release-Beschreibung. Wirft bei jedem Fehler."""
    req = urllib.request.Request(API_URL, headers={
        "User-Agent": "LokalAgent/" + __version__, "Accept": "application/vnd.github+json"})
    opener = urllib.request.build_opener(_SameHostRedirect)
    with opener.open(req, timeout=TIMEOUT) as r:
        raw = r.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("Antwort zu groß")
    data = json.loads(raw.decode("utf-8", "replace"))
    if not isinstance(data, dict):
        raise ValueError("unerwartete Antwort")
    return data


def check() -> dict:
    """Fragt GitHub jetzt ab und speichert das Ergebnis. Gibt state() zurück."""
    error = ""
    found = None
    try:
        data = _fetch()
        tag = str(data.get("tag_name") or "")
        if data.get("draft") or data.get("prerelease") or not parse(tag):
            found = {}                                   # Entwurf, Vorabversion oder unleserlicher Tag: ignorieren
        else:
            found = {"latest": ".".join(str(x) for x in parse(tag)),
                     "notes": str(data.get("body") or "")[:NOTES_MAX],
                     "notes_url": safe_url(data.get("html_url"))}
    except urllib.error.HTTPError as e:
        if e.code == 404:
            found = {}                                   # es gibt noch kein veröffentlichtes Release: kein Fehler
        else:
            error = "HTTP %d" % e.code
    except Exception as e:                                # still: nur ein Kurztext für die Oberfläche
        error = type(e).__name__

    def fn(c):
        u = c.setdefault("updates", defaults())
        u["last_check"] = int(time.time())
        u["error"] = error
        if found is not None:
            u["latest"] = found.get("latest", "")
            u["notes"] = found.get("notes", "")
            u["notes_url"] = found.get("notes_url", "")
    with _lock:
        store.update(fn)
    return state()


def state() -> dict:
    """Was die Oberfläche braucht. Macht selbst keine Anfrage."""
    u = dict(defaults(), **(store.get().get("updates") or {}))
    available = newer(u["latest"])
    return {"enabled": bool(u["check"]), "current": __version__, "latest": u["latest"],
            "available": available, "ignored": bool(available and u["ignored"] == u["latest"]),
            "notes": u["notes"] if available else "", "url": safe_url(u["notes_url"]),
            "last_check": u["last_check"], "error": u["error"], "repo": OWNER + "/" + REPO}


def due(now=None) -> bool:
    u = store.get().get("updates") or {}
    return bool(u.get("check")) and (now or time.time()) - float(u.get("last_check") or 0) >= INTERVAL


def background() -> None:
    """Beim Start: prüft höchstens einmal pro Tag, und nur, wenn der Nutzer es eingeschaltet hat."""
    try:
        if due():
            check()
    except Exception:
        pass


def start_background() -> None:
    threading.Thread(target=background, daemon=True).start()


def set_options(check_enabled=None, ignore=None) -> dict:
    def fn(c):
        u = c.setdefault("updates", defaults())
        if check_enabled is not None:
            u["check"] = bool(check_enabled)
        if ignore is not None:
            u["ignored"] = str(ignore)[:20] if ignore else ""
    store.update(fn)
    return state()
