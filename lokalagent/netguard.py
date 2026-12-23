"""Schutz vor Datenabfluss über das Internet (web_search, web_fetch).

Ein Agent kann nur Daten verschicken, die er vorher gelesen hat. Deshalb gilt:
- Chat ohne private Daten: Suche und Abruf laufen ohne Rückfrage (Klasse 1 fragt bei Adressen außerhalb von net_allow).
- Chat mit privaten Daten („befleckt“: Datei gelesen, Befehl ausgeführt, Anhang, Bild):
  - web_fetch: ohne Rückfrage nur Adressen auf net_allow, und nur als schlichte Adresse ohne Abfrageparameter.
  - web_search: ohne Rückfrage nur kurze, unauffällige Suchanfragen. Auffällig sind lange Anfragen, Ziffernfolgen,
    Mail-Adressen, Pfade, lange Zeichenketten und Wörter, die aus den gelesenen privaten Daten stammen und die der
    Nutzer nicht selbst geschrieben hat.
  - Alles andere fragt nach und zeigt die vollständige Anfrage bzw. Adresse.
Ob ein Chat befleckt ist, wird bei jedem Aufruf aus dem Verlauf bestimmt (dazu das in privmark.py Gemerkte). So gilt der Schutz auch für Chats aus älteren
Versionen. Der Schalter net_guard (je Agent, Standard an) schaltet den Schutz ab; das verlangt eine bewusste Bestätigung.
Die Prüfung ist eine Heuristik: Ein manipuliertes Modell kann Daten umschreiben oder verschlüsseln. Kurze Anfragen
begrenzen aber, wie viel auf diesem Weg ohne Rückfrage hinausgehen kann.
"""

import re
import urllib.parse

from . import groups, privmark
from .i18n import tr

MAX_QUERY_CHARS = 100       # längere Suchanfragen fragen nach
MAX_QUERY_WORDS = 12
MAX_URL_CHARS = 150         # schlichte Adresse: höchstens so lang (auch auf net_allow)
PLAIN_OVERLAP_MAX = 2       # so viele gewöhnliche Wörter aus den privaten Daten sind erlaubt, eines mehr fragt nach

_WORD = privmark.WORD
PRIVATE_TOOLS = privmark.PRIVATE_TOOLS
_PLAIN = re.compile(r"[^\W\d_]{3,}", re.U)          # gewöhnliches Wort: nur Buchstaben, mindestens 3
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
_DIGITS = re.compile(r"\d{5,}")                     # Jahreszahlen und Versionen (2025, 3.12) bleiben frei
_PATHLIKE = re.compile(r"(^|\s)(~|[a-z]:)?[\\/][^\s]*[\\/]|[a-z]:\\", re.I)
_LONGTOKEN = re.compile(r"[^\s]{25,}")
_URL = re.compile(r"https?://|www\.", re.I)
_ENCODED = re.compile(r"[A-Za-z0-9+/=_-]{40,}")      # Abschnitt, der wie kodierte Daten aussieht (zum Beispiel Base64)

def general() -> str:
    """Grundtext jeder Rückfrage in einem Chat mit privaten Daten (die Sprache steht erst nach dem Import fest)."""
    return tr("Dieser Chat enthält private Daten. Prüfe, ob in der Adresse oder Suchanfrage etwas davon steckt.")


def _project(chat: dict):
    return groups.project_of(chat) if (chat or {}).get("group") else None


def all_items(chat: dict) -> list:
    """Alle privaten Stücke eines Chats, auch freigegebene: aus dem Verlauf, beim Projektchat aus dem Archiv
    und gemerkt von Chats, die das Projekt verlassen haben (siehe privmark.py)."""
    out = privmark.items(chat)
    project = _project(chat)
    for old in groups.members(project) if project else []:
        out += [dict(i, **{"from": str(old.get("title") or "")}) for i in privmark.items(old)]
        out += privmark.record(old["id"])["kept"]
    out += privmark.record((chat or {}).get("id", ""))["kept"]
    seen, unique = set(), []
    for i in out:
        if i["id"] not in seen:
            seen.add(i["id"])
            unique.append(i)
    return unique


def active_items(chat: dict) -> list:
    """Die Stücke, für die der Schutz gilt (ohne die über das Schloss freigegebenen)."""
    lifted = set(privmark.record((chat or {}).get("id", ""))["lifted"])
    return [i for i in all_items(chat) if i["id"] not in lifted]


def lift(chat: dict, on: bool) -> None:
    """on=True: alles bisher Private freigeben. on=False: Der Schutz gilt wieder."""
    privmark.set_lifted(chat["id"], [i["id"] for i in all_items(chat)] if on else [])


def sources(chat: dict) -> str:
    """Was den Chat privat macht, als kurze Aufzählung für die Rückfrage."""
    found = active_items(chat)
    n = {k: sum(1 for i in found if i["kind"] == k) for k in ("read", "command", "page")}
    n["file"] = sum(len(i["label"].split(", ")) for i in found if i["kind"] == "file" and i["label"])
    n["image"] = sum(int(i["label"]) for i in found if i["kind"] == "image" and str(i["label"]).isdigit())
    parts = [tr(label, n[k]) for label, k in (("Bilder: {0}", "image"), ("angehängte Dateien: {0}", "file"), ("Dateizugriffe: {0}", "read"),
                                             ("Befehle: {0}", "command"), ("Seiten mit Anmeldung: {0}", "page")) if n[k]]
    return ", ".join(parts)


def intro(chat: dict) -> str:
    """Kopf jeder Rückfrage: der Grundtext und woher die privaten Daten stammen."""
    found = sources(chat)
    return general() + ("\n" + tr("Privat ist in diesem Chat: {0}.", found) if found else "")


class Private(str):
    """Text der privaten Daten. words: Prüfsummen von Wörtern, deren Text nicht mehr da ist (gemerkte Stücke)."""
    words: frozenset = frozenset()

    def __bool__(self):
        return len(self) > 0 or bool(self.words)


def private_data(chat: dict):
    """(befleckt, Text der privaten Daten, vom Nutzer getippter Text).
    Der Projektchat liest das Archiv seines Projekts mit, deshalb zählen dessen private Daten auch für ihn."""
    found = active_items(chat)
    priv = Private("\n".join(i.get("text", "") for i in found if i.get("text")))
    priv.words = frozenset(w for i in found for w in i.get("words") or [])
    typed = [privmark.typed(chat)]
    project = _project(chat)
    typed += [privmark.typed(old) for old in (groups.members(project) if project else [])]
    return bool(found), priv, "\n".join(typed)


def is_tainted(chat: dict) -> bool:
    return private_data(chat)[0]


def _ident_like(w: str) -> bool:
    """Wort mit Ziffern, Binnen-Großbuchstaben, Unterstrich, Punkt oder @: typisch für Namen, Kennungen, Dateien."""
    return bool(re.search(r"\d|_|@|\.\w|[a-zäöü][A-ZÄÖÜ]", w))


def _overlap(text: str, private: str, typed: str) -> list:
    """Wörter aus text, die in den privaten Daten stehen und die der Nutzer nicht selbst geschrieben hat."""
    if not private:
        return []
    p_low, t_low = private.lower(), typed.lower()
    p_words = set(_WORD.findall(p_low))
    kept = getattr(private, "words", frozenset())
    t_words = set(_WORD.findall(t_low))
    hits, plain = [], []
    words = [w.strip(".-+") for w in _WORD.findall(text)]
    for w in words:
        lw = w.lower()
        if len(lw) < 3 or lw in t_words or (lw not in p_words and privmark.digest(lw) not in kept):
            continue
        if _ident_like(w):
            hits.append(w)
        elif _PLAIN.fullmatch(w) and len(w) >= 5:
            plain.append(w)
    # Zwei aufeinanderfolgende Wörter, die genau so in den privaten Daten stehen (zum Beispiel Vor- und Nachname)
    seq = [w for w in words if len(w) >= 3]
    for a, b in zip(seq, seq[1:]):
        pair = (a + " " + b).lower()
        # Ein einzelnes vom Nutzer getipptes Wort macht den Namen nicht frei: Das Paar selbst muss von ihm stammen.
        if (pair in p_low or privmark.digest(pair) in kept) and pair not in t_low:
            hits.append(a + " " + b)
    if len(set(x.lower() for x in plain)) > PLAIN_OVERLAP_MAX:
        hits += plain
    out = []
    for h in hits:
        if h not in out:
            out.append(h)
    return out


def query_reason(query: str, chat: dict) -> str:
    """Leer, wenn die Suchanfrage unauffällig ist, sonst der Grund für die Rückfrage."""
    q = str(query or "").strip()
    _, private, typed = private_data(chat)
    found = []
    if len(q) > MAX_QUERY_CHARS or len(q.split()) > MAX_QUERY_WORDS:
        found.append(tr("lange Suchanfrage"))
    if _EMAIL.search(q):
        found.append(tr("Mail-Adresse"))
    if _DIGITS.search(q):
        found.append(tr("lange Ziffernfolge"))
    if _PATHLIKE.search(q):
        found.append(tr("Dateipfad"))
    if _URL.search(q):
        found.append(tr("Adresse"))
    if _LONGTOKEN.search(q):
        found.append(tr("lange Zeichenkette"))
    ov = _overlap(q, private, typed)
    if ov:
        found.append(tr("Begriffe aus deinen Dateien: {0}", ", ".join(ov[:6])))
    if not found:
        return ""
    return intro(chat) + "\n" + tr("Auffällig an der Suchanfrage ({0}):", "; ".join(found)) + "\n" + q


def hosts(agent: dict) -> list:
    """Erlaubte Adressen für web_fetch: Rechnernamen, ein Eintrag je Zeile (mit oder ohne https://)."""
    out = []
    for x in (agent or {}).get("net_allow") or []:
        x = str(x).strip().lower()
        if not x:
            continue
        if "://" in x:
            x = urllib.parse.urlparse(x).hostname or ""
        x = x.split("/")[0].split(":")[0].strip(".")
        if x and x != "*" and x not in out:          # „*“ ist hier bewusst nicht vorgesehen
            out.append(x)
    return out


def host_allowed(host: str, allow: list) -> bool:
    host = (host or "").lower().strip(".")
    return bool(host) and any(host == a or host.endswith("." + a) for a in allow)


def url_problem(url: str, private: str = "", typed: str = "") -> str:
    """Leer, wenn die Adresse schlicht ist, sonst kurz, was auffällt.
    Schlicht: kein Abfrageparameter, kein Fragment, höchstens 150 Zeichen, kein Abschnitt wie kodierte Daten
    und keine Begriffe aus den privaten Daten im Pfad."""
    raw = str(url or "").strip()
    u = urllib.parse.urlsplit(raw)
    found = []
    if u.query:
        found.append(tr("Abfrageparameter"))
    if u.fragment:
        found.append(tr("Fragment"))
    if len(raw) > MAX_URL_CHARS:
        found.append(tr("lange Adresse"))
    path = urllib.parse.unquote(u.path)
    if _ENCODED.search(path):
        found.append(tr("kodiert wirkender Abschnitt"))
    ov = _overlap(path.replace("/", " "), private, typed)
    if ov:
        found.append(tr("Begriffe aus deinen Dateien: {0}", ", ".join(ov[:6])))
    return "; ".join(found)


def fetch_reason(url: str, agent: dict, chat: dict, perm: int) -> str:
    """Leer, wenn web_fetch ohne Rückfrage laufen darf, sonst der Grund (mit vollständiger Adresse)."""
    u = urllib.parse.urlsplit(str(url or "").strip())
    allowed = host_allowed(u.hostname or "", hosts(agent))
    if perm == 1 and not allowed:          # gilt immer, auch bei abgeschaltetem Schutz: Klasse 1 ist die strengste Stufe
        return tr("Rechteklasse 1: Adresse nicht in der Liste erlaubter Internetadressen.") + "\n" + str(url)
    if not guard_on(agent):
        return ""
    tainted, private, typed = private_data(chat)
    if not tainted:
        return ""
    if not allowed:
        return intro(chat) + "\n" + tr("Die Adresse steht nicht in der Liste erlaubter Internetadressen:") + "\n" + str(url)
    bad = url_problem(url, private, typed)
    if bad:
        return intro(chat) + "\n" + tr("Auffällig an der Adresse ({0}):", bad) + "\n" + str(url)
    return ""


def browser_reason(url: str, agent: dict, chat: dict) -> str:
    """Für browser_open: Leer, wenn die Adresse ohne Rückfrage geöffnet werden darf (ohne private Daten im Chat oder Schutz aus:
    es gilt die bisherige Regel). Im Chat mit privaten Daten nur Adressen der Liste erlaubter Browser-Adressen und schlichte Adressen."""
    from . import browser
    if not guard_on(agent):
        return ""
    tainted, private, typed = private_data(chat)
    if not tainted:
        return ""
    try:
        host = browser.url_host(url)
    except ValueError:
        return ""                          # die Ausführung meldet den Fehler dem Modell
    if not browser.host_allowed(host, browser.hosts_of(agent or {})):
        return intro(chat) + "\n" + tr("Die Adresse steht nicht in der Liste erlaubter Browser-Adressen:") + "\n" + str(url)
    bad = url_problem(url, private, typed)
    if bad:
        return intro(chat) + "\n" + tr("Auffällig an der Adresse ({0}):", bad) + "\n" + str(url)
    return ""


def guard_on(agent: dict) -> bool:
    return (agent or {}).get("net_guard", True) is not False


def classify(name: str, args: dict, agent: dict, chat: dict, perm: int):
    """('ask'|'auto', Grund) für web_search und web_fetch. Jede Rückfrage hat einen Grund, damit es kein „Immer erlauben“ gibt."""
    why = ""
    if name == "web_fetch":
        why = fetch_reason(args.get("url", ""), agent, chat, perm)
    elif name == "web_search" and guard_on(agent) and is_tainted(chat):
        why = query_reason(args.get("query", ""), chat)
    return ("ask", why) if why else ("auto", "")
