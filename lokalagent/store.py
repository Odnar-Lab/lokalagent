"""Speicher: Konfiguration, geschützte Schlüssel, Chats, Protokoll.

Alle Daten liegen im Datenordner des Betriebssystems (Windows: %APPDATA%\\LokalAgent, macOS: ~/Library/Application Support/LokalAgent,
Linux: ~/.config/LokalAgent) oder in LOKALAGENT_HOME (zum Testen).
API-Schlüssel: Unter Windows mit der Benutzerverschlüsselung (DPAPI). Unter macOS und Linux gibt es keine
vergleichbare Funktion in der Standardbibliothek: Dort liegen sie in der Konfiguration, die nur für den eigenen
Benutzer lesbar ist (Rechte 600, Ordner 700).
"""

import base64
import copy
import ipaddress
import json
import os
import re
import secrets
import shutil
import threading
import time
import urllib.parse
import uuid

from . import i18n, plat
from .i18n import tr

APPDIR = os.environ.get("LOKALAGENT_HOME") or plat.data_dir()
CHATDIR = os.path.join(APPDIR, "chats")
CONFIG_PATH = os.path.join(APPDIR, "config.json")
AUDIT_PATH = os.path.join(APPDIR, "audit.log")


def _private_dir(path: str) -> None:
    os.makedirs(path, exist_ok=True)
    if not plat.IS_WIN:
        try:
            os.chmod(APPDIR, 0o700)
        except OSError:
            pass


_private_dir(CHATDIR)

_lock = threading.RLock()
_cfg = None


# ---------------------------------------------------------------- Verschlüsselung

def _dpapi(data: bytes, encrypt: bool) -> bytes:
    import ctypes

    class Blob(ctypes.Structure):
        _fields_ = [("cbData", ctypes.c_uint32), ("pbData", ctypes.c_void_p)]

    crypt32, kernel32 = ctypes.windll.crypt32, ctypes.windll.kernel32
    fn = crypt32.CryptProtectData if encrypt else crypt32.CryptUnprotectData
    fn.argtypes = [ctypes.POINTER(Blob), ctypes.c_void_p, ctypes.POINTER(Blob),
                   ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32, ctypes.POINTER(Blob)]
    fn.restype = ctypes.c_int
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    buf = ctypes.create_string_buffer(data, len(data))
    src = Blob(len(data), ctypes.cast(buf, ctypes.c_void_p))
    dst = Blob()
    if not fn(ctypes.byref(src), None, None, None, None, 0, ctypes.byref(dst)):
        raise OSError(tr("Windows-Verschlüsselung (DPAPI) fehlgeschlagen"))
    try:
        return ctypes.string_at(dst.pbData, dst.cbData)
    finally:
        kernel32.LocalFree(dst.pbData)


def seal(text: str) -> str:
    """Schützt einen Schlüssel: unter Windows mit dem Benutzerkonto verschlüsselt, sonst nur durch Dateirechte."""
    if not text:
        return ""
    if not plat.IS_WIN:
        return "plain:" + base64.b64encode(text.encode()).decode()
    return "dpapi:" + base64.b64encode(_dpapi(text.encode(), True)).decode()


def unseal(value: str) -> str:
    """Liefert den Schlüssel. Ein unter Windows verschlüsselter Schlüssel lässt sich auf anderen Systemen nicht lesen (leer)."""
    if not value:
        return ""
    kind, _, body = value.partition(":")
    try:
        raw = base64.b64decode(body)
        if kind == "dpapi":
            return _dpapi(raw, False).decode() if plat.IS_WIN else ""
        return raw.decode()
    except (ValueError, OSError):
        return ""

# ---------------------------------------------------------------- Konfiguration

def new_id() -> str:
    return uuid.uuid4().hex[:12]


def agent_defaults() -> dict:
    from . import tools      # erst hier, weil tools selbst store braucht
    # Neue Agenten dürfen zunächst nicht ins Internet. Das schaltet man bewusst pro Agent ein.
    no_net = [n for n, s in tools.SPECS.items() if s[0] not in ("net", "browser")]
    return {
        "id": "", "name": tr("Neuer Agent"), "emoji": "🤖",
        "provider": "lokal", "model": "",
        "permission": 2,            # 1 = nur lesen, 2 = mit Rückfrage, 3 = selbstständig
        "thinking": "default",      # off | low | default | high
        "temperature": None,
        "system_prompt": "",
        "workspace": "", "extra_dirs": [],
        "tools": no_net,            # None = alle, sonst Liste von Werkzeugnamen
        "browser_allow": [],        # Browser-Werkzeug: Adressen, die ohne Rückfrage geöffnet werden dürfen („*“ = alle)
        "net_allow": [],            # web_fetch: Adressen, die auch in Chats mit privaten Daten ohne Rückfrage abgerufen werden
        "net_guard": True,          # Schutz vor Datenabfluss (siehe netguard.py); Abschalten nur mit bewusster Bestätigung
        "context": 32768, "max_steps": 30,
        "auto_summary": True,       # volle Kontexte: ältere Runden zusammenfassen und auslagern
        "vision": False,            # Bildverständnis: angehängte Bilder werden an das Modell gesendet
    }


def _new_config() -> dict:
    return {
        "version": 1,
        "language": "auto",         # auto (Sprache des Systems) | de | en
        "ui_port": 8765,
        "remote": {"enabled": False, "token": secrets.token_urlsafe(24),
                   "downgrade_class3": True, "extra_hosts": []},
        "llama": {"server_exe": "", "models_dirs": [], "download_dir": "",
                  "port": 8090, "idle_seconds": 3600, "preload_model": "", "profiles": {}},
        "providers": [{"id": "lokal", "name": tr("Lokal (llama.cpp)"), "type": "llama",
                       "base_url": "", "api_key": "", "models": []}],
        "agents": [],
        "updates": {"check": False, "last_check": 0, "latest": "", "notes": "", "notes_url": "",
                    "ignored": "", "error": ""},      # Update-Anzeige: standardmäßig aus, siehe updates.py
        "websearch": {"provider": "duckduckgo", "searxng_url": "", "google_cx": "", "api_key": "",
                      "max_results": 5, "blocklist": [], "add_date": True, "fetch_chars": 8000},
    }


def _fill(data, defaults):
    for k, v in defaults.items():
        if k not in data:
            data[k] = copy.deepcopy(v)
        elif isinstance(v, dict) and isinstance(data[k], dict):
            _fill(data[k], v)
    return data


def _first_agent() -> dict:
    a = agent_defaults()
    a.update(id=new_id(), name="James", emoji="🧑‍💼",
             system_prompt=tr("Du bist James, ein zuverlässiger persönlicher Assistent. "
                                    "Antworte auf Deutsch, knapp und klar."))
    return a


def _keep_broken_config() -> None:
    try:
        shutil.copy2(CONFIG_PATH, CONFIG_PATH + ".defekt-" + time.strftime("%Y%m%d-%H%M%S"))
    except OSError:
        pass


def _replace(tmp: str, dst: str) -> None:
    """os.replace mit Wiederholung: Unter Windows scheitert es kurz, wenn ein Virenscanner oder Leser die Datei offen hat."""
    for attempt in range(6):
        try:
            os.replace(tmp, dst)
            return
        except PermissionError:
            if attempt == 5:
                raise
            time.sleep(0.05 * (attempt + 1))


def load() -> dict:
    global _cfg
    with _lock:
        data = {}
        for attempt in range(4):
            try:
                with open(CONFIG_PATH, encoding="utf-8") as f:
                    data = json.load(f)
                break
            except FileNotFoundError:
                break
            except ValueError:
                _keep_broken_config()          # nicht still überschreiben: Die Datei bleibt als Sicherung erhalten
                break
            except OSError:
                if attempt == 3:
                    raise                      # kurz gesperrt (Virenscanner) oder nicht lesbar: nicht mit Vorgaben überschreiben
                time.sleep(0.25)
        if not isinstance(data, dict):
            _keep_broken_config()
            data = {}
        i18n.set_language(data.get("language", "auto") if isinstance(data, dict) else "auto")
        _cfg = _fill(data, _new_config())
        for a in _cfg.get("agents", []):               # Umbenennung: run_powershell -> run_command (gilt nun für alle Systeme)
            if isinstance(a.get("tools"), list):
                a["tools"] = list(dict.fromkeys("run_command" if n == "run_powershell" else n for n in a["tools"]))
            elif a.get("tools") is None:      # „alle Werkzeuge“ aus älteren Versionen: Das Browser-Werkzeug bleibt bewusst aus
                from . import tools
                a["tools"] = [n for n, s in tools.SPECS.items() if s[0] != "browser"]
            a.setdefault("browser_allow", [])
            a.setdefault("net_allow", [])
            a.setdefault("net_guard", True)               # kam in 0.4.1 nach; ältere Agenten bekommen den Schutz eingeschaltet
            if "browser_open" in a["tools"] and "browser_download" not in a["tools"]:
                a["tools"].append("browser_download")      # kam in 0.3.12 nach; fragt bei jeder Datei nach
            if "read_file" in a["tools"] and "show_file" not in a["tools"]:
                a["tools"].append("show_file")             # kam in 0.3.24 nach; zeigt dem Nutzer Bilder und Dateien im Chat
        if not _cfg["agents"]:
            _cfg["agents"].append(_first_agent())
        save()
        return copy.deepcopy(_cfg)


def save() -> None:
    with _lock:
        i18n.set_language((_cfg or {}).get("language", "auto"))
        _private_dir(APPDIR)
        tmp = CONFIG_PATH + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(_cfg, f, ensure_ascii=False, indent=2)
        if not plat.IS_WIN:
            os.chmod(tmp, 0o600)
        _replace(tmp, CONFIG_PATH)


def get() -> dict:
    with _lock:
        if _cfg is None:
            load()
        return copy.deepcopy(_cfg)


def update(fn) -> dict:
    """Ändert die Konfiguration unter Sperre und speichert sie."""
    with _lock:
        global _cfg
        if _cfg is None:
            load()
        work = copy.deepcopy(_cfg)
        fn(work)                      # wirft fn, bleibt _cfg unverändert
        _cfg = work
        save()
        return copy.deepcopy(_cfg)


def is_online(prov: dict) -> bool:
    """Geht der Verkehr dieses Anbieters über das Internet? (Der lokale llama.cpp-Server sowie Adressen auf diesem Rechner
    oder im privaten Netz, zum Beispiel LM Studio oder Ollama, zählen nicht.)"""
    if prov.get("type") == "llama":
        return False
    host = (urllib.parse.urlparse(prov.get("base_url") or "").hostname or "").lower()
    if host == "localhost" or host.endswith(".localhost"):
        return False
    try:
        ip = ipaddress.ip_address(host)
        return not (ip.is_loopback or ip.is_private)
    except ValueError:
        return True


def public(cfg: dict) -> dict:
    """Konfiguration ohne Schlüssel, für die Oberfläche."""
    c = copy.deepcopy(cfg)
    for p in c["providers"]:
        p["online"] = is_online(p)
        p["has_key"] = bool(p.get("api_key"))
        p["online"] = is_online(p)         # für den Hinweis im Projektdialog
        p["api_key"] = ""
    c["websearch"]["has_key"] = bool(c["websearch"].get("api_key"))
    c["websearch"]["api_key"] = ""
    return c


# ---------------------------------------------------------------- Chats

_ID = re.compile(r"^[0-9a-f]{12}$")


def _chat_path(cid: str) -> str:
    if not _ID.match(cid or ""):
        raise ValueError(tr("ungültige Chat-ID"))
    return os.path.join(CHATDIR, cid + ".json")


def chat_new(agent_id: str, title: str = "") -> dict:
    title = title or tr("Neuer Chat")
    now = time.time()
    chat = {"id": new_id(), "agent_id": agent_id, "title": title,
            "created": now, "updated": now, "messages": [], "always_allow": []}
    chat_save(chat)
    return chat


def chat_get(cid: str):
    try:
        with open(_chat_path(cid), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def chat_save(chat: dict, touch: bool = True) -> None:
    """touch=False: nur Verwaltungsangaben ändern (Ordner, Kurzfassung), die Reihenfolge der Chats bleibt."""
    if touch:
        chat["updated"] = time.time()
    path = _chat_path(chat["id"])
    tmp = "%s.%s.tmp" % (path, uuid.uuid4().hex[:8])      # eindeutig: Zwei Speichervorgänge zugleich stören sich nicht
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(chat, f, ensure_ascii=False, separators=(",", ":"))      # kompakt: schneller und kleiner
        _replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            try:
                os.remove(tmp)
            except OSError:
                pass


_LIST_CACHE = {}      # Dateiname -> ((Änderungszeit, Größe), Eintrag): Unveränderte Chats werden nicht erneut gelesen


def chat_list() -> list:
    out, seen = [], set()
    for name in os.listdir(CHATDIR):
        if not name.endswith(".json"):
            continue
        path = os.path.join(CHATDIR, name)
        try:
            st = os.stat(path)
            sig = (st.st_mtime_ns, st.st_size)
            hit = _LIST_CACHE.get(name)
            if hit and hit[0] == sig:
                entry = hit[1]
            else:
                with open(path, encoding="utf-8") as f:
                    c = json.load(f)
                entry = {"id": c["id"], "agent_id": c.get("agent_id", ""), "title": c.get("title", ""),
                         "updated": c.get("updated", 0), "count": len(c.get("messages", [])), "group": c.get("group", "")}
                _LIST_CACHE[name] = (sig, entry)
            seen.add(name)
            out.append(dict(entry))
        except (OSError, ValueError, KeyError):
            continue
    for name in [n for n in _LIST_CACHE if n not in seen]:      # gelöschte Chats aus dem Zwischenspeicher nehmen
        del _LIST_CACHE[name]
    out.sort(key=lambda c: c["updated"], reverse=True)
    return out


def chat_delete(cid: str) -> None:
    try:
        os.remove(_chat_path(cid))
    except OSError:
        pass
    shutil.rmtree(os.path.join(CHATDIR, cid), ignore_errors=True)      # angehängte Bilder (cid ist durch _chat_path geprüft)


# ---------------------------------------------------------------- Angehängte Bilder

_IMG_NAME = re.compile(r"^[0-9a-f]{12}\.(jpg|png|webp|gif)$")
_IMG_TYPES = {"png": (b"\x89PNG", "png"), "jpeg": (b"\xff\xd8", "jpg"), "gif": (b"GIF8", "gif"), "webp": (b"RIFF", "webp")}
MAX_IMAGE_BYTES = 6 * 1024 * 1024


def image_save(cid: str, data_url: str) -> str:
    """Speichert ein Bild (Data-URL) im Chat-Unterordner und gibt den Dateinamen zurück. Prüft Typ und Inhalt."""
    _chat_path(cid)
    head, _, b64 = str(data_url or "").partition(",")
    m = re.fullmatch(r"data:image/(png|jpeg|gif|webp);base64", head)
    if not m:
        raise ValueError(tr("Nur PNG, JPEG, GIF und WebP werden als Bild angenommen"))
    try:
        raw = base64.b64decode("".join(b64.split()), validate=True)
    except ValueError:
        raise ValueError(tr("Das Bild ist beschädigt"))
    magic, ext = _IMG_TYPES[m.group(1)]
    if not raw.startswith(magic) or (m.group(1) == "webp" and raw[8:12] != b"WEBP"):
        raise ValueError(tr("Der Bildinhalt passt nicht zum Dateityp"))
    if len(raw) > MAX_IMAGE_BYTES:
        raise ValueError(tr("Das Bild ist zu groß (höchstens 6 MB)"))
    d = os.path.join(CHATDIR, cid)
    os.makedirs(d, exist_ok=True)
    name = new_id() + "." + ext
    with open(os.path.join(d, name), "wb") as f:
        f.write(raw)
    return name


# Vom Agenten im Chat gezeigte Dateien (Werkzeug show_file): Kopien im Chat-Ordner, Namen und Endungen streng geprüft
MEDIA_IMAGE = {"png", "jpg", "jpeg", "gif", "webp"}
MEDIA_FILE = {"pdf", "txt", "md", "csv", "docx", "xlsx", "pptx", "odt", "ods", "odp", "rtf"}
MAX_MEDIA_IMAGE, MAX_MEDIA_FILE = 15 * 1024 * 1024, 50 * 1024 * 1024
_MEDIA_NAME = re.compile(r"^[0-9a-f]{12}\.(png|jpg|gif|webp|pdf|txt|md|csv|docx|xlsx|pptx|odt|ods|odp|rtf)$")


def media_save(cid: str, src: str) -> dict:
    """Kopiert eine Datei zur Anzeige in den Chat. Gibt {id, name, kind, size} zurück."""
    _chat_path(cid)
    ext = os.path.splitext(src)[1].lstrip(".").lower()
    if ext not in MEDIA_IMAGE | MEDIA_FILE:
        raise ValueError(tr("Dieser Dateityp lässt sich nicht im Chat zeigen. Erlaubt sind Bilder (PNG, JPG, GIF, WebP) und PDF, TXT, MD, CSV, DOCX, XLSX, PPTX, ODT, ODS, ODP und RTF."))
    size = os.path.getsize(src)
    if size > (MAX_MEDIA_IMAGE if ext in MEDIA_IMAGE else MAX_MEDIA_FILE):
        raise ValueError(tr("Die Datei ist zu groß (Bilder höchstens 15 MB, andere Dateien höchstens 50 MB)."))
    if ext in MEDIA_IMAGE:
        with open(src, "rb") as f:
            head = f.read(12)
        ok = (head.startswith(b"\x89PNG") if ext == "png" else head.startswith(b"\xff\xd8") if ext in ("jpg", "jpeg")
              else head.startswith(b"GIF8") if ext == "gif" else (head.startswith(b"RIFF") and head[8:12] == b"WEBP"))
        if not ok:
            raise ValueError(tr("Der Bildinhalt passt nicht zum Dateityp."))
    ext = "jpg" if ext == "jpeg" else ext
    d = os.path.join(CHATDIR, cid)
    os.makedirs(d, exist_ok=True)
    mid = new_id() + "." + ext
    shutil.copyfile(src, os.path.join(d, mid))
    return {"id": mid, "name": os.path.basename(src), "kind": "image" if ext in ("png", "jpg", "gif", "webp") else "file", "size": size}


def media_path(cid: str, name: str):
    if not _ID.match(cid or "") or not _MEDIA_NAME.match(name or ""):
        return None
    p = os.path.join(CHATDIR, cid, name)
    return p if os.path.isfile(p) else None


def image_path(cid: str, name: str):
    """Pfad eines gespeicherten Bildes oder None (Namen und Chat-ID sind streng geprüft)."""
    if not _ID.match(cid or "") or not _IMG_NAME.match(name or ""):
        return None
    p = os.path.join(CHATDIR, cid, name)
    return p if os.path.isfile(p) else None


def image_data_url(cid: str, name: str) -> str:
    p = image_path(cid, name)
    if not p:
        return ""
    ext = name.rsplit(".", 1)[1]
    with open(p, "rb") as f:
        return "data:image/%s;base64,%s" % ("jpeg" if ext == "jpg" else ext, base64.b64encode(f.read()).decode())


# ---------------------------------------------------------------- Protokoll

def audit(kind: str, **data) -> None:
    """Hängt eine Zeile an audit.log an (Werkzeugaufrufe, Freigaben, Fernzugriff)."""
    try:
        if os.path.exists(AUDIT_PATH) and os.path.getsize(AUDIT_PATH) > 5_000_000:
            os.replace(AUDIT_PATH, AUDIT_PATH + ".1")
        with _lock, open(AUDIT_PATH, "a", encoding="utf-8") as f:
            f.write(json.dumps({"ts": time.strftime("%Y-%m-%d %H:%M:%S"), "kind": kind, **data},
                               ensure_ascii=False) + "\n")
    except OSError:
        pass
