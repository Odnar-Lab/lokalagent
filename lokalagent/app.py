"""Webserver: Oberfläche, JSON-Schnittstelle, Fernzugriff über Tailscale.

Sicherheit:
- Standard: nur 127.0.0.1. Fremde Webseiten kommen nicht heran (Host-Prüfung gegen DNS-Rebinding,
  Pflicht-Kopfzeile bei Änderungen, Origin-Prüfung, strenge Content-Security-Policy).
- Fernzugriff nur auf Wunsch, nur über die Tailscale-Adresse und nur mit Zugangsschlüssel.
"""

import hmac
import html
import ipaddress
import json
import mimetypes
import os
import re
import secrets
import shutil
import socket
import subprocess
import sys
import threading
import time
import traceback
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer as _TServer


class ThreadingHTTPServer(_TServer):
    # Unter Windows erlaubt SO_REUSEADDR, einen schon belegten Port ein zweites Mal zu binden:
    # dann liefen zwei LokalAgent-Instanzen gleichzeitig. Daher dort abschalten.
    # Unter macOS und Linux ist es dagegen nötig (sonst scheitert ein Neustart kurz nach dem Beenden) und unschädlich.
    allow_reuse_address = os.name != "nt"
    daemon_threads = True

from . import __version__, agent as agentmod, backups, browser, download, hw, docs, groups, i18n, llama, netguard, optimize, plat, privmark, recommend, skills, store, toast, tools, updater, updates, vision, websearch
from .i18n import tr

WEBDIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web")
DOCSDIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "docs")
ROUTES = []

PERM_CLASSES = [
    {"id": 1, "name": "Nur lesen", "text": "Darf lesen, suchen und recherchieren. Kann nichts ändern oder ausführen."},  # i18n
    {"id": 2, "name": "Mit Rückfrage", "text": "Darf alles, aber jede Änderung und jeder Befehl braucht deine Freigabe."},  # i18n
    {"id": 3, "name": "Selbstständig", "text": "Arbeitet ohne Rückfrage. Gefährliche Befehle und Systempfade fragen trotzdem nach."},  # i18n
]
PRESETS = [
    {"name": "OpenAI", "base_url": "https://api.openai.com/v1", "keys_url": "https://platform.openai.com/api-keys",
     "hint": "ChatGPT-Abos enthalten keinen API-Zugang. Der API-Zugang wird getrennt nach Verbrauch abgerechnet."},  # i18n
    {"name": "Anthropic (Claude)", "base_url": "https://api.anthropic.com/v1", "keys_url": "https://console.anthropic.com/settings/keys",
     "hint": "Gebraucht wird ein API-Schlüssel (beginnt mit sk-ant-). Ein Claude-Abo (Pro oder Max) enthält keinen API-Zugang."},  # i18n
    {"name": "Google Gemini", "base_url": "https://generativelanguage.googleapis.com/v1beta/openai", "keys_url": "https://aistudio.google.com/apikey",
     "hint": "Es gibt eine kostenlose Stufe mit Begrenzungen. Dort können Eingaben zur Verbesserung der Dienste verwendet werden."},  # i18n
    {"name": "OpenRouter", "base_url": "https://openrouter.ai/api/v1", "keys_url": "https://openrouter.ai/keys",
     "hint": "Ein Schlüssel für viele Modelle verschiedener Hersteller. Du lädst Guthaben auf und kannst es begrenzen."},  # i18n
    {"name": "Mistral", "base_url": "https://api.mistral.ai/v1", "keys_url": "https://console.mistral.ai/api-keys", "hint": ""},
    {"name": "Groq", "base_url": "https://api.groq.com/openai/v1", "keys_url": "https://console.groq.com/keys", "hint": "Sehr schnell, mit Begrenzungen in der kostenlosen Stufe."},  # i18n
    {"name": "DeepSeek", "base_url": "https://api.deepseek.com/v1", "keys_url": "https://platform.deepseek.com/api_keys", "hint": ""},
    {"name": "LM Studio (lokal)", "base_url": "http://127.0.0.1:1234/v1", "local": True},
    {"name": "Ollama (lokal)", "base_url": "http://127.0.0.1:11434/v1", "local": True},
]


class ApiError(Exception):
    def __init__(self, msg, code=400):
        super().__init__(msg)
        self.code = code


def route(method, pattern):
    rx = re.compile(pattern)

    def deco(fn):
        ROUTES.append((method, rx, fn))
        return fn
    return deco


# ---------------------------------------------------------------- Fernzugriff

class Remote:
    def __init__(self):
        self.server, self.ip, self.error = None, "", ""
        self._cache = (0.0, {})
        self._lock = threading.Lock()

    def tailscale(self) -> dict:
        import time
        if time.time() - self._cache[0] < 30:
            return self._cache[1]
        info = {"installed": False, "ip": "", "dns": ""}
        exe = plat.tailscale_exe()
        if exe:
            info["installed"] = True
            code, out = hw.run([exe, "ip", "-4"], 8)
            if code == 0 and out.strip():
                info["ip"] = out.split()[0]
            code, out = hw.run([exe, "status", "--json"], 8)
            try:
                info["dns"] = json.loads(out)["Self"]["DNSName"].rstrip(".").lower()
            except (ValueError, KeyError, TypeError):
                pass
        if not info["ip"]:
            try:
                for a in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
                    if ipaddress.ip_address(a[4][0]) in ipaddress.ip_network("100.64.0.0/10"):
                        info["ip"] = a[4][0]
            except (OSError, ValueError):
                pass
        self._cache = (time.time(), info)
        return info

    def host_ok(self, hostname: str) -> bool:
        """Darf diese Adresse in der Host-Kopfzeile stehen? (Schutz vor DNS-Rebinding fremder Webseiten.)
        Erlaubt: lokal, die eigene Tailscale-Adresse und -Namen (auch der kurze Rechnername) und eigene Zusatzadressen.
        Eine fremde Webseite kann keinen dieser Namen für sich beanspruchen."""
        hostname = hostname.lower().strip(".")
        if hostname in {"localhost", "127.0.0.1", "::1"} or hostname in self.allowed_hosts():
            return True
        try:
            ip = ipaddress.ip_address(hostname)
            return ip in ipaddress.ip_network("100.64.0.0/10") or ip in ipaddress.ip_network("fd7a:115c:a1e0::/48")
        except ValueError:
            pass
        if hostname.endswith(".ts.net"):
            return True       # Tailscale-Namen zeigen nur auf 100.x-Adressen; der Zugang ist ohnehin durch Passwort geschützt
        short = {socket.gethostname().lower()}
        dns = self.tailscale()["dns"]
        if dns:
            short.add(dns.split(".")[0])
        return hostname in short

    def allowed_hosts(self) -> set:
        hosts = {h.lower() for h in store.get()["remote"]["extra_hosts"]}
        ts = self.tailscale()
        return hosts | {x for x in (ts["ip"], ts["dns"]) if x}

    def apply(self) -> None:
        with self._lock:
            cfg = store.get()
            want, port = cfg["remote"]["enabled"], cfg["ui_port"]
            ip = self.tailscale()["ip"] if want else ""
            if self.server and (not want or ip != self.ip):
                self.server.shutdown()
                self.server.server_close()
                self.server, self.ip = None, ""
            self.error = ""
            if want and not self.server:
                if not ip:
                    self.error = tr("Keine Tailscale-Adresse gefunden. Ist Tailscale installiert und angemeldet?")
                    return
                try:
                    self.server = ThreadingHTTPServer((ip, port), Handler)
                    self.server.daemon_threads = True
                except OSError as e:
                    self.error = tr("Port {0} auf {1} nicht verfügbar: {2}", port, ip, e)
                    return
                self.ip = ip
                threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def info(self, local: bool = True) -> dict:
        """Zustand des Fernzugriffs. Schlüssel und Adresse mit Schlüssel nur am Rechner selbst."""
        cfg = store.get()["remote"]
        ts = self.tailscale()
        host = ts["dns"] or ts["ip"]
        port = store.get()["ui_port"]
        return {"enabled": cfg["enabled"], "listening": bool(self.server), "error": self.error,
                "tailscale": ts, "downgrade_class3": cfg["downgrade_class3"], "extra_hosts": cfg["extra_hosts"],
                "token": cfg["token"] if local else "",
                "url": ("http://%s:%d/?token=%s" % (host, port, urllib.parse.quote(cfg["token"], safe=""))) if host and local else ""}


REMOTE = Remote()


# ---------------------------------------------------------------- HTTP

_HEARTBEAT = [0.0]       # Zeitpunkt der letzten Meldung der Oberfläche (Programmfenster)
_REMOTE_WRITE = re.compile(r"/api/(groups|groups/\w+|chats|chats/\w+|chats/\w+/send|runs/\w+/approve|runs/\w+/stop|runs/\w+/answer|agents/\w+/browser/input)")
_REMOTE_DENY_GET = re.compile(r"/api/(audit|hf/.*|jobs|local/log|recommend)")


def _remote_allowed(method: str, path: str) -> bool:
    if method == "GET":
        return not _REMOTE_DENY_GET.fullmatch(path)
    return bool(_REMOTE_WRITE.fullmatch(path))


_FAILS: dict = {}        # IP -> Zeitpunkte falscher Eingaben


def _failed(ip: str) -> None:
    import time
    _FAILS.setdefault(ip, []).append(time.time())


def _locked(ip: str, limit: int = 5, window: float = 300.0) -> bool:
    import time
    now = time.time()
    _FAILS[ip] = [t for t in _FAILS.get(ip, []) if now - t < window]
    return len(_FAILS[ip]) >= limit


LOGIN_PAGE = """<!DOCTYPE html><html lang="{{lang}}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>LokalAgent</title><link rel="icon" href="/icon.png"><style>
body{margin:0;min-height:100vh;display:grid;place-items:center;background:#f4f6f8;font:16px system-ui,sans-serif;color:#1c2430}
@media(prefers-color-scheme:dark){body{background:#16191d;color:#e8ecf1}form{background:#20252b!important;border-color:#2e353d!important}input{background:#16191d!important;color:inherit!important;border-color:#3a424b!important}}
form{background:#fff;border:1px solid #e3e7ec;border-radius:18px;padding:28px;width:min(360px,88vw);box-shadow:0 8px 30px rgba(16,24,40,.08)}
img{width:56px;height:56px;border-radius:14px}h1{font-size:20px;margin:12px 0 4px}p{margin:0 0 16px;color:#6b7683;font-size:14px}
input{width:100%;box-sizing:border-box;padding:12px 14px;font-size:16px;border:1px solid #d5dbe2;border-radius:12px;margin-bottom:12px}
button{width:100%;padding:12px;font-size:16px;font-weight:600;color:#fff;background:#00b96b;border:0;border-radius:12px}
.err{color:#d6453d;font-size:14px;margin:-4px 0 12px}.err[hidden]{display:none}
</style></head><body><form method="post" action="/login" autocomplete="on">
<img src="/icon.png" alt=""><h1>LokalAgent</h1><p>{{sub}}</p>
<input type="password" name="password" placeholder="{{pw}}" autofocus required autocomplete="current-password">
<div class="err" {{hide}}>{{msg}}</div><button type="submit">{{btn}}</button></form></body></html>"""


_PROXY_HEADERS = ("X-Forwarded-For", "X-Forwarded-Host", "X-Forwarded-Proto", "X-Real-IP", "Forwarded", "Via",
                  "Tailscale-User-Login", "Tailscale-User-Name", "CF-Connecting-IP", "CF-Ray")


def _eq(a: str, b: str) -> bool:
    """Konstante Zeit, auch mit Nicht-ASCII-Zeichen (hmac.compare_digest wirft bei str mit Umlauten)."""
    return hmac.compare_digest((a or "").encode("utf-8", "replace"), (b or "").encode("utf-8", "replace"))


class Handler(BaseHTTPRequestHandler):
    _raw = None          # bereits gelesener Anfragetext (siehe dispatch)
    server_version = "LokalAgent/" + __version__

    def log_message(self, fmt, *args):
        pass

    # --- Antworten
    def send_json(self, obj, code=200, headers=None):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_bytes(body, "application/json; charset=utf-8", code, headers)

    def send_bytes(self, body: bytes, ctype: str, code=200, headers=None):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        # „same-origin“ statt „no-referrer“: Letzteres lässt Browser bei POST „Origin: null“ senden, und das scheitert an der Herkunftsprüfung.
        self.send_header("Referrer-Policy", "same-origin")
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
                         "connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def json_body(self) -> dict:
        n = max(0, int(self.headers.get("Content-Length") or 0))      # negativ würde bis zum Verbindungsende lesen
        if n > 10_000_000:
            raise ApiError(tr("Anfrage zu groß"), 413)
        if not n:
            return {}
        try:
            data = json.loads(self._raw if self._raw is not None else self.rfile.read(n))
        except ValueError:
            raise ApiError(tr("Kein gültiges JSON"))
        return data if isinstance(data, dict) else {}

    # --- Zugriffsschutz
    @property
    def loopback(self) -> bool:
        ip = self.client_address[0]
        if any(self.headers.get(k) for k in _PROXY_HEADERS):
            return False                      # kommt über einen Proxy auf diesem Rechner: nicht vertrauen
        if ip in ("127.0.0.1", "::1", "::ffff:127.0.0.1"):
            return True
        # Aufruf der eigenen Tailscale-Adresse am selben Rechner: Quelle und Ziel sind dieselbe Adresse.
        # Das lässt sich von außen nicht vortäuschen, denn Antworten gingen sonst an den eigenen Rechner.
        try:
            return ip == self.request.getsockname()[0]
        except OSError:
            return False

    def _cookie_token(self) -> str:
        for part in (self.headers.get("Cookie") or "").split(";"):
            k, _, v = part.strip().partition("=")
            if k == "la_token":
                return v
        return ""

    def check_access(self, method: str, query: dict) -> bool:
        host = (self.headers.get("Host") or "").lower()
        hostname = host[1:host.index("]")] if host.startswith("[") and "]" in host else host.split(":")[0]
        if not REMOTE.host_ok(hostname):
            store.audit("host_denied", host=hostname[:80], where="access", client=self.client_address[0])
            self.send_json({"error": tr("Host nicht erlaubt: {0}. Erlaubt sind localhost, die Tailscale-Adresse und der Tailscale-Name dieses Rechners.", hostname[:80])}, 403)
            return False
        if method != "GET":
            if self.headers.get("X-LokalAgent") != "1":
                self.send_json({"error": tr("Kopfzeile X-LokalAgent fehlt")}, 403)
                return False
            origin = self.headers.get("Origin")
            if origin and urllib.parse.urlparse(origin).netloc.lower() != host:
                self.send_json({"error": tr("Fremder Ursprung")}, 403)
                return False
        if self.loopback:
            return True
        if method == "GET" and urllib.parse.urlparse(self.path).path == "/icon.png":
            return True                          # Symbol für die Anmeldeseite
        token = store.get()["remote"]["token"]
        explicit = query.get("token") or (self.headers.get("Authorization") or "").removeprefix("Bearer ").strip()
        given = explicit or self._cookie_token()
        if given and _locked(self.client_address[0]):
            self.send_bytes(tr("Zu viele Versuche. Bitte in ein paar Minuten erneut probieren.").encode(), "text/plain; charset=utf-8", 429)
            return False
        if not given or not _eq(given, token):
            if explicit:                       # ein altes Cookie nach einem Passwortwechsel zählt nicht als Angriff
                _failed(self.client_address[0])
            if method == "GET" and not urllib.parse.urlparse(self.path).path.startswith("/api/"):
                self.send_login()               # im Browser: Eingabemaske statt nackter Fehlermeldung
            else:
                self.send_bytes(tr("Zugriff nur mit Zugangsschlüssel.").encode(), "text/plain; charset=utf-8", 401)
            return False
        if query.get("token"):       # Schlüssel einmal übergeben, danach Cookie
            self.give_cookie(token)
            return False
        return True

    def give_cookie(self, token: str):
        store.audit("remote_login", client=self.client_address[0])
        self.send_response(302)
        self.send_header("Location", "/")
        self.send_header("Set-Cookie", "la_token=%s; HttpOnly; SameSite=Strict; Path=/; Max-Age=31536000" % token)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def send_login(self, message: str = "", code: int = 401):
        page = LOGIN_PAGE.replace("{{lang}}", i18n.lang()).replace("{{sub}}", html.escape(tr("Zugang nur mit Passwort.")))
        page = page.replace("{{pw}}", html.escape(tr("Passwort"))).replace("{{btn}}", html.escape(tr("Anmelden")))
        page = page.replace("{{msg}}", html.escape(message)).replace("{{hide}}", "" if message else "hidden")
        self.send_bytes(page.encode("utf-8"), "text/html; charset=utf-8", code)

    def do_login(self):
        """Eingabemaske: Passwort per Formular senden, bei Erfolg Cookie setzen."""
        ip = self.client_address[0]
        if _locked(ip):
            return self.send_login(tr("Zu viele Versuche. Bitte in ein paar Minuten erneut probieren."), 429)
        n = min(int(self.headers.get("Content-Length") or 0), 4096)
        raw = self._raw if self._raw is not None else self.rfile.read(n)
        form = urllib.parse.parse_qs(raw[:4096].decode("utf-8", "replace"))
        given = (form.get("password") or [""])[0].strip()
        token = store.get()["remote"]["token"]
        if given and _eq(given, token):
            return self.give_cookie(token)
        _failed(ip)
        store.audit("remote_login_failed", client=ip)
        self.send_login(tr("Das Passwort stimmt nicht."), 401)

    # --- Verteilung
    def dispatch(self, method: str):
        u = urllib.parse.urlparse(self.path)
        query = {k: v[0] for k, v in urllib.parse.parse_qs(u.query).items()}
        self.query = query
        # Anfragetext sofort ganz lesen: Antwortet der Server (zum Beispiel mit 403), ohne ihn gelesen zu haben, bricht Windows
        # die Verbindung ab, bevor der Client die Antwort liest.
        self._raw = None
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            n = 0
        if method != "GET" and 0 < n <= 12_000_000:
            self._raw = self.rfile.read(n)
        if u.path == "/login" and method == "POST" and not self.loopback:
            host = (self.headers.get("Host") or "").lower().split(":")[0]
            origin = self.headers.get("Origin")
            if not REMOTE.host_ok(host):
                store.audit("host_denied", host=host[:80], where="login", client=self.client_address[0])
                return self.send_json({"error": tr("Anmeldung: Adresse nicht erlaubt ({0}).", host[:80])}, 403)
            if origin and urllib.parse.urlparse(origin).netloc.lower() != (self.headers.get("Host") or "").lower():
                store.audit("origin_denied", origin=origin[:80], host=host[:80], where="login", client=self.client_address[0])
                return self.send_json({"error": tr("Anmeldung: Herkunft der Seite stimmt nicht ({0}).", origin[:80])}, 403)
            return self.do_login()
        if not self.check_access(method, query):
            return
        path = u.path
        if not self.loopback and not _remote_allowed(method, path):
            # Fernzugriff darf chatten und Freigaben erteilen, aber keine Einstellungen ändern
            # (Agenten, Modelle, Programmpfade, Autostart, Protokoll).
            return self.send_json({"error": tr("Das geht nur am Rechner selbst.")}, 403)
        try:
            if path.startswith("/api/"):
                for m, rx, fn in ROUTES:
                    mt = rx.fullmatch(path) if m == method else None
                    if mt:
                        return fn(self, *[urllib.parse.unquote(g) for g in mt.groups()])
                raise ApiError(tr("Nicht gefunden"), 404)
            if method != "GET":
                raise ApiError(tr("Nicht erlaubt"), 405)
            self.static(path)
        except ApiError as e:
            self.send_json({"error": str(e)}, e.code)
        except (BrokenPipeError, ConnectionResetError):
            pass
        except (ValueError, TypeError) as e:
            self.send_json({"error": tr("Ungültige Eingabe: {0}", e)}, 400)
        except Exception as e:      # noqa: BLE001
            traceback.print_exc(file=sys.stderr) if sys.stderr else None
            try:
                self.send_json({"error": "%s: %s" % (type(e).__name__, e)}, 500)
            except OSError:
                pass

    do_GET = lambda self: self.dispatch("GET")        # noqa: E731
    do_POST = lambda self: self.dispatch("POST")      # noqa: E731
    do_PUT = lambda self: self.dispatch("PUT")        # noqa: E731
    do_DELETE = lambda self: self.dispatch("DELETE")  # noqa: E731

    def static(self, path: str):
        base, headers = WEBDIR, None
        if path == "/handbuch":        # mit Schrägstrich, sonst finden die Bilder ihren Pfad nicht
            return self.send_bytes(b"", "text/plain", 301, {"Location": "/handbuch/"})
        if path.startswith("/handbuch/"):
            # Handbuch aus dem Ordner „docs“ neben dem Programm: nur HTML, PDF und PNG-Bilder
            base = DOCSDIR
            # ohne Dateiname: das Handbuch in der Sprache der Oberfläche (Deutsch oder Englisch)
            rel = path[len("/handbuch/"):] or ("LokalAgent-Manual.html" if i18n.lang() == "en" else "LokalAgent-Handbuch.html")
            if not rel.lower().endswith((".html", ".pdf", ".png")):
                raise ApiError(tr("Nicht gefunden"), 404)
            if rel.lower().endswith(".pdf"):
                headers = {"Content-Disposition": 'attachment; filename="%s"' % os.path.basename(rel)}
        else:
            rel = "index.html" if path in ("", "/") else path.lstrip("/")
        full = os.path.realpath(os.path.join(base, rel))
        if not full.startswith(os.path.realpath(base) + os.sep) or not os.path.isfile(full):
            raise ApiError(tr("Nicht gefunden"), 404)
        ctype = mimetypes.guess_type(full)[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype in ("application/javascript", "application/json"):
            ctype += "; charset=utf-8"
        with open(full, "rb") as f:
            self.send_bytes(f.read(), ctype, headers=headers)


# ---------------------------------------------------------------- Zustand

def _local_models():
    out = []
    snap = hw.snapshot()
    for m in llama.scan_models():
        prof = llama.profile_for(m)
        try:
            est = recommend.rate_local(m, snap)
        except Exception:
            est = {"fit": "", "tps": 0.0}
        out.append(dict(m, profile=prof, est_fit=est["fit"], est_tps=est["tps"],
                        optimized=prof.pop("optimized", None) or
                        store.get()["llama"]["profiles"].get(m["id"], {}).get("optimized")))
    return out


@route("GET", "/api/ping")
def r_ping(h):
    if h.loopback and h.query.get("ui"):
        _HEARTBEAT[0] = time.time()          # die Oberfläche im Fenster meldet sich regelmäßig
    h.send_json({"ok": True, "version": __version__})


def _perm_classes() -> list:
    """Rechteklassen in der aktiven Sprache (erst beim Senden übersetzt, die Tabelle bleibt deutsch)."""
    return [dict(p, name=tr(p["name"]), text=tr(p["text"])) for p in PERM_CLASSES]


def _presets() -> list:
    """Anbieter-Vorlagen in der aktiven Sprache."""
    return [dict(p, hint=tr(p["hint"])) if p.get("hint") else dict(p) for p in PRESETS]


@route("GET", "/api/state")
def r_state(h):
    cfg = store.get()
    pub = store.public(cfg)
    if not h.loopback:
        pub["remote"]["token"] = ""
    h.send_json({"version": __version__, "lang": i18n.lang(), "config": pub, "hw": hw.snapshot(),
                 "llama": llama.MANAGER.status(), "tools": tools.catalog(), "perm_classes": _perm_classes(),
                 "presets": _presets(), "websearch_providers": websearch.providers(),
                 "skills": skills.list_skills(), "remote": REMOTE.info(h.loopback),
                 "local": h.loopback, "os": plat.NAME, "datadir": store.APPDIR if h.loopback else "",
                 "update": updates.state() if h.loopback else {}})


@route("GET", "/api/hw")
def r_hw(h):
    h.send_json(hw.snapshot())


# ---------------------------------------------------------------- Agenten

def _clean_agent(data: dict, base: dict) -> dict:
    a = dict(base)
    for k in ("name", "emoji", "provider", "model", "system_prompt", "workspace"):
        if k in data:
            a[k] = str(data[k]).strip() if k != "system_prompt" else str(data[k])
    if "permission" in data:
        a["permission"] = min(3, max(1, int(data["permission"])))
    if "thinking" in data:
        a["thinking"] = data["thinking"] if data["thinking"] in ("off", "low", "default", "high") else "default"
    if "temperature" in data:
        t = data["temperature"]
        a["temperature"] = None if t in (None, "") else min(2.0, max(0.0, float(t)))
    for k, lo, hi in (("context", 2048, 1_000_000), ("max_steps", 1, 200)):
        if k in data:
            a[k] = min(hi, max(lo, int(data[k])))
    if "auto_summary" in data:
        a["auto_summary"] = bool(data["auto_summary"])
    if "vision" in data:
        a["vision"] = bool(data["vision"])
    if "extra_dirs" in data:
        a["extra_dirs"] = [str(d).strip() for d in data["extra_dirs"] if str(d).strip()]
    if "tools" in data:
        # None („alle“) gilt hier ohne das Browser-Werkzeug: Das schaltet man bewusst und ausdrücklich ein.
        a["tools"] = [n for n, s in tools.SPECS.items() if s[0] != "browser"] if data["tools"] is None \
            else [t for t in data["tools"] if t in tools.SPECS]
    if "browser_allow" in data:
        a["browser_allow"] = [str(x).strip() for x in (data["browser_allow"] or []) if str(x).strip()][:50]
    if "net_allow" in data:
        a["net_allow"] = [str(x).strip() for x in (data["net_allow"] or []) if str(x).strip()][:50]
    if "net_guard" in data:
        on = data["net_guard"] is not False
        if not on and base.get("net_guard", True) is not False and data.get("net_guard_confirm") is not True:
            # Auch serverseitig: Abschalten nur mit ausdrücklicher Bestätigung der Warnung in der Oberfläche
            raise ApiError(tr("Der Schutz vor Datenabfluss lässt sich nur nach Bestätigung der Warnung abschalten."))
        a["net_guard"] = on
    if not a["name"]:
        raise ApiError(tr("Der Agent braucht einen Namen"))
    return a


@route("POST", "/api/agents")
def r_agent_new(h):
    a = _clean_agent(h.json_body(), store.agent_defaults())
    a["id"] = store.new_id()
    store.update(lambda c: c["agents"].append(a))
    h.send_json(a)


@route("PUT", r"/api/agents/(\w+)")
def r_agent_put(h, aid):
    data = h.json_body()
    out = {}

    def fn(c):
        for i, a in enumerate(c["agents"]):
            if a["id"] == aid:
                out.update(_clean_agent(data, a))
                c["agents"][i] = out
                return
        raise ApiError(tr("Agent nicht gefunden"), 404)
    store.update(fn)
    h.send_json(out)


@route("DELETE", r"/api/agents/(\w+)")
def r_agent_del(h, aid):
    def fn(c):
        if len(c["agents"]) <= 1:
            raise ApiError(tr("Der letzte Agent kann nicht gelöscht werden"))
        c["agents"] = [a for a in c["agents"] if a["id"] != aid]
    store.update(fn)
    try:
        browser.reset_profile(aid)          # Browserprofil (Anmeldungen) des gelöschten Agenten mit entfernen
    except ValueError:
        pass
    h.send_json({"ok": True})


# ---------------------------------------------------------------- Browser-Werkzeug (nur am Rechner selbst)

def _local_only(h):
    if not h.loopback:
        raise ApiError(tr("Nur am Rechner selbst"), 403)


@route("GET", "/api/browser/status")
def r_browser_status(h):
    _local_only(h)
    h.send_json(browser.status())


@route("POST", "/api/browser/install")
def r_browser_install(h):
    _local_only(h)
    try:
        h.send_json({"ok": True, "log": browser.install(), **browser.status()})
    except (RuntimeError, OSError, subprocess.SubprocessError) as e:
        raise ApiError(str(e))


@route("POST", r"/api/agents/(\w+)/browser/login")
def r_browser_login(h, aid):
    _local_only(h)
    if not any(a["id"] == aid for a in store.get()["agents"]):
        raise ApiError(tr("Agent nicht gefunden"), 404)
    try:
        browser.start_login(aid)
    except (RuntimeError, ValueError, OSError) as e:
        raise ApiError(str(e))
    h.send_json({"ok": True})


def _agent_or_404(aid):
    if not any(a["id"] == aid for a in store.get()["agents"]):
        raise ApiError(tr("Agent nicht gefunden"), 404)


@route("GET", r"/api/agents/(\w+)/browser/shot")
def r_browser_shot(h, aid):
    # Nur ansehen: auch aus der Ferne erlaubt (wer dort angemeldet ist, sieht im Chat ohnehin alle Ergebnisse). Eingaben bleiben am Rechner.
    _agent_or_404(aid)
    def num(k):
        try:
            return int(float(h.query.get(k, "0")))
        except ValueError:
            return 0
    h.send_json(browser.live_shot(aid, h.query.get("k", ""), num("w"), num("h")))


@route("POST", r"/api/agents/(\w+)/browser/input")
def r_browser_input(h, aid):
    _agent_or_404(aid)
    data = h.json_body()
    if not h.loopback and data.get("kind") != "wheel":
        raise ApiError(tr("Nur am Rechner selbst"), 403)      # aus der Ferne ist nur Scrollen erlaubt
    try:
        h.send_json(browser.live_input(aid, {k: data.get(k) for k in ("kind", "x", "y", "dx", "dy", "button", "count", "key", "text", "paste")},
                                       remote=not h.loopback))
    except (RuntimeError, ValueError, OSError) as e:
        raise ApiError(str(e))


@route("POST", r"/api/agents/(\w+)/browser/open")
def r_browser_open(h, aid):
    _local_only(h)
    _agent_or_404(aid)
    try:
        browser.open_live(aid)
    except (RuntimeError, ValueError, OSError) as e:
        raise ApiError(str(e))
    h.send_json({"ok": True})


@route("POST", r"/api/agents/(\w+)/browser/stop")
def r_browser_stop(h, aid):
    _local_only(h)
    _agent_or_404(aid)
    browser.stop(aid)
    h.send_json({"ok": True})


@route("POST", r"/api/agents/(\w+)/browser/reset")
def r_browser_reset(h, aid):
    _local_only(h)
    if not any(a["id"] == aid for a in store.get()["agents"]):
        raise ApiError(tr("Agent nicht gefunden"), 404)
    browser.reset_profile(aid)
    h.send_json({"ok": True})


# ---------------------------------------------------------------- Anbieter

@route("POST", "/api/providers")
def r_prov_new(h):
    d = h.json_body()
    if not str(d.get("base_url", "")).startswith(("http://", "https://")):
        raise ApiError(tr("Die Adresse muss mit http:// oder https:// beginnen"))
    p = {"id": store.new_id(), "name": str(d.get("name") or tr("Online-Anbieter")).strip(), "type": "openai",
         "base_url": d["base_url"].strip().rstrip("/"), "api_key": store.seal(str(d.get("api_key", "")).strip()),
         "models": []}
    store.update(lambda c: c["providers"].append(p))
    h.send_json({"id": p["id"]})


@route("PUT", r"/api/providers/(\w+)")
def r_prov_put(h, pid):
    d = h.json_body()

    def fn(c):
        p = next((x for x in c["providers"] if x["id"] == pid), None)
        if not p or p["type"] == "llama":
            raise ApiError(tr("Anbieter nicht gefunden"), 404)
        if "name" in d:
            p["name"] = str(d["name"]).strip() or p["name"]
        if "base_url" in d:
            p["base_url"] = str(d["base_url"]).strip().rstrip("/")
        if d.get("api_key"):
            p["api_key"] = store.seal(str(d["api_key"]).strip())
        if d.get("clear_key"):
            p["api_key"] = ""
    store.update(fn)
    h.send_json({"ok": True})


@route("DELETE", r"/api/providers/(\w+)")
def r_prov_del(h, pid):
    def fn(c):
        if pid == "lokal":
            raise ApiError(tr("Der lokale Anbieter kann nicht gelöscht werden"))
        c["providers"] = [p for p in c["providers"] if p["id"] != pid]
    store.update(fn)
    h.send_json({"ok": True})


@route("POST", r"/api/providers/(\w+)/models")
def r_prov_models(h, pid):
    prov = next((p for p in store.get()["providers"] if p["id"] == pid and p["type"] != "llama"), None)
    if not prov:
        raise ApiError(tr("Anbieter nicht gefunden"), 404)
    key = store.unseal(prov["api_key"])
    req = urllib.request.Request(prov["base_url"] + "/models", headers=agentmod.auth_headers(prov["base_url"], key, models=True))
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            data = json.load(r)
    except urllib.error.HTTPError as e:
        hint = ""
        if e.code in (401, 403):
            hint = tr(" Tipp: Der Schlüssel wurde abgelehnt. Bei Anthropic wird ein API-Schlüssel (beginnt mit sk-ant-) aus der Entwicklerkonsole gebraucht. Ein Claude-Abo (Pro oder Max) enthält keinen API-Zugang.")
        raise ApiError(tr("Der Anbieter meldet Fehler {0}: {1}{2}", e.code, e.read().decode("utf-8", "replace")[:300], hint))
    except (OSError, ValueError) as e:
        raise ApiError(tr("Anbieter nicht erreichbar: {0}", e))
    items = data.get("data", data.get("models", [])) if isinstance(data, dict) else data
    ids = sorted({str(m.get("id") or m.get("name", "")).removeprefix("models/") for m in items if isinstance(m, dict)} - {""})

    def fn(c):
        for p in c["providers"]:
            if p["id"] == pid:
                p["models"] = ids
    store.update(fn)
    h.send_json({"models": ids})


# ---------------------------------------------------------------- Lokale Modelle

@route("GET", "/api/local/models")
def r_local_models(h):
    h.send_json({"models": _local_models(), "dirs": llama.model_dirs(), "download_dir": llama.download_dir(),
                 "status": llama.MANAGER.status(),
                 "disk": {"models": hw.disk_free(llama.download_dir()), "app": hw.disk_free(store.APPDIR),
                          "app_dir": store.APPDIR}})


@route("PUT", "/api/local/profile")
def r_local_profile(h):
    d = h.json_body()
    model = llama.find_model(d.get("model", ""))
    if not model:
        raise ApiError(tr("Modell nicht gefunden"), 404)
    p = llama.profile_for(model)
    for k in llama.PROFILE_KEYS:
        if k in d.get("profile", {}):
            p[k] = d["profile"][k]
    for k in ("ctx", "ngl", "ncmoe", "threads", "np", "mtp_n", "batch", "ubatch"):
        p[k] = max(0, int(p[k]))
    p["ctx"] = max(512, p["ctx"])
    p["threads"], p["np"] = max(1, p["threads"]), max(1, p["np"])
    for k in ("flash", "mtp", "mmproj"):
        p[k] = bool(p[k])
    if p["kv"] not in ("f16", "q8_0", "q4_0"):
        p["kv"] = "f16"
    p["temp"] = None if p["temp"] in (None, "") else float(p["temp"])
    p["extra"] = str(p.get("extra") or "")
    llama.save_profile(model["id"], p)
    h.send_json({"ok": True})


@route("PUT", "/api/local/settings")
def r_local_settings(h):
    d = h.json_body()

    def fn(c):
        L = c["llama"]
        if "server_exe" in d:
            L["server_exe"] = str(d["server_exe"]).strip()
        if "models_dirs" in d:
            L["models_dirs"] = [str(x).strip() for x in d["models_dirs"] if str(x).strip()]
        if "download_dir" in d:
            L["download_dir"] = str(d["download_dir"]).strip()
        if "port" in d:
            L["port"] = min(65535, max(1024, int(d["port"])))
            if L["port"] == int(c.get("ui_port") or 0):
                raise ApiError(tr("Dieser Port wird schon von der Oberfläche von LokalAgent benutzt."))
        if "idle_seconds" in d:
            L["idle_seconds"] = max(0, int(d["idle_seconds"]))
        if "preload_model" in d:
            mid = str(d["preload_model"] or "")
            if mid and not llama.find_model(mid):
                raise ApiError(tr("Modell nicht gefunden: {0}", mid))
            L["preload_model"] = mid
    store.update(fn)
    h.send_json({"ok": True})


@route("POST", "/api/local/start")
def r_local_start(h):
    d = h.json_body()
    try:
        llama.MANAGER.start(d.get("model", ""))
    except RuntimeError as e:
        raise ApiError(str(e))
    h.send_json(llama.MANAGER.status())


@route("POST", "/api/local/delete")
def r_local_delete(h):
    """Modell endgültig löschen. Nur am Rechner selbst, nach Bestätigung in der Oberfläche."""
    mid = str(h.json_body().get("model", ""))
    try:
        r = llama.delete_model(mid)
    except RuntimeError as e:
        raise ApiError(str(e))
    except OSError as e:
        raise ApiError(tr("Löschen nicht möglich: {0}", e))
    store.audit("model_deleted", model=os.path.basename(mid), files=r["removed"], bytes=r["freed"])
    h.send_json(r)


@route("POST", "/api/local/stop")
def r_local_stop(h):
    llama.MANAGER.stop()
    h.send_json(llama.MANAGER.status())


@route("GET", "/api/local/status")
def r_local_status(h):
    h.send_json(llama.MANAGER.status())


@route("GET", "/api/local/log")
def r_local_log(h):
    h.send_json({"log": llama.MANAGER.log_tail(60)})


@route("POST", "/api/optimize/start")
def r_opt_start(h):
    d = h.json_body()
    try:
        optimize.OPTIMIZER.start(d.get("model", ""), int(d.get("ctx") or 0),
                                 int(d.get("reserve_mb") or 900), bool(d.get("try_mtp")))
    except RuntimeError as e:
        raise ApiError(str(e))
    h.send_json(optimize.OPTIMIZER.status())


@route("GET", "/api/optimize/status")
def r_opt_status(h):
    h.send_json(optimize.OPTIMIZER.status())


@route("POST", "/api/optimize/cancel")
def r_opt_cancel(h):
    optimize.OPTIMIZER.stop()
    h.send_json({"ok": True})


# ---------------------------------------------------------------- Downloads

def _net(fn, *a):
    try:
        return fn(*a)
    except ValueError as e:
        raise ApiError(str(e))
    except urllib.error.HTTPError as e:
        raise ApiError(tr("Der Server meldet Fehler {0}", e.code))
    except OSError as e:
        raise ApiError(tr("Keine Verbindung: {0}", e))


@route("GET", "/api/local/mmproj")
def r_mmproj(h):
    h.send_json(vision.check(h.query.get("model", "")))


@route("POST", "/api/local/mmproj/get")
def r_mmproj_get(h):
    h.send_json({"job": _net(vision.fetch, h.json_body().get("model", ""))})


@route("GET", "/api/hf/search")
def r_hf_search(h):
    h.send_json({"results": _net(download.hf_search, h.query.get("q", ""))})


@route("GET", "/api/hf/files")
def r_hf_files(h):
    files = _net(download.hf_files, h.query.get("repo", ""))
    snap = hw.snapshot()
    shard = re.compile(r"-\d{5}-of-\d{5}(?=\.gguf$)", re.I)
    groups = {}
    for f in files:
        groups[shard.sub("", f["file"])] = groups.get(shard.sub("", f["file"]), 0) + int(f.get("size") or 0)
    for f in files:
        if f.get("mmproj") or f["file"].lower().startswith("ple-"):
            continue
        total = groups[shard.sub("", f["file"])]
        try:
            f.update(total=total, **recommend.rate_file(f["file"], total, snap))
        except Exception:
            pass
    h.send_json({"files": files})


@route("POST", "/api/hf/download")
def r_hf_dl(h):
    d = h.json_body()
    h.send_json({"job": _net(download.hf_download, d.get("repo", ""), d.get("file", ""))})


@route("GET", "/api/recommend")
def r_recommend(h):
    cands = recommend.candidates(download.hf_trending)
    h.send_json(dict(recommend.recommend(hw.snapshot(), cands, llama.scan_models()), live=all(c.get("live", True) for c in cands)))


@route("POST", "/api/recommend/get")
def r_recommend_get(h):
    """Lädt das empfohlene Modell (beste passende Quantisierung, bei Bildmodellen samt mmproj) und bei Bedarf llama.cpp."""
    repo = str(h.json_body().get("repo", ""))
    pool = (recommend._cache["items"] or []) + recommend.CATALOG
    entry = next((e for e in pool if e["repo"] == repo), None)
    if not entry:
        raise ApiError(tr("Unbekanntes Modell. Bitte die Seite neu laden."))
    snap = hw.snapshot()
    rated = recommend.rate(entry, snap)
    b = recommend.budgets(snap)
    if rated["fit"] == "zu_gross":
        raise ApiError(tr("Dieses Modell ist zu groß für diesen Rechner."))
    # Dieselbe Grenze wie bei der Bewertung: Passt es ganz auf die Grafikkarte, zählt nur deren Speicher.
    # Sonst läuft es ohnehin teilweise im Arbeitsspeicher (Grafikkarte plus RAM), dann lieber Q4 statt Q5 (schneller).
    fast = rated["fit"] == "gut"
    budget = (b["gpu"] if fast else max(b["mix"], b["cpu"])) - recommend.CONTEXT_RESERVE
    files = _net(download.hf_files, repo)
    f, mm = recommend.pick_quant(files, budget, None if fast else recommend.QUANT_ORDER[1:])
    if not f:
        raise ApiError(tr("In diesem Repository wurde keine passende Datei gefunden."))
    jobs = []
    if not llama.find_exe():
        jobs.append(download.llama_install("auto"))
    jobs.append(_net(download.hf_download, repo, f["file"]))
    if entry["vision"] and mm:
        jobs.append(_net(download.hf_download, repo, mm["file"]))
    h.send_json({"jobs": jobs, "file": f["file"], "size": f["size"]})


@route("POST", "/api/llama/install")
def r_llama_install(h):
    h.send_json({"job": download.llama_install(h.json_body().get("backend", "auto"))})


@route("GET", "/api/jobs")
def r_jobs(h):
    h.send_json({"jobs": download.public_jobs()})


@route("POST", r"/api/jobs/(\w+)/remove")
def r_job_remove(h, jid):
    download.remove("" if jid == "all" else jid)
    h.send_json({"ok": True})


@route("POST", r"/api/jobs/(\w+)/cancel")
def r_job_cancel(h, jid):
    download.cancel(jid)
    h.send_json({"ok": True})


# ---------------------------------------------------------------- Websuche

@route("PUT", "/api/websearch")
def r_ws_put(h):
    d = h.json_body()

    def fn(c):
        w = c["websearch"]
        if d.get("provider") in websearch.PROVIDERS:
            w["provider"] = d["provider"]
        for k in ("searxng_url", "google_cx"):
            if k in d:
                w[k] = str(d[k]).strip()
        if d.get("api_key"):
            w["api_key"] = store.seal(str(d["api_key"]).strip())
        if d.get("clear_key"):
            w["api_key"] = ""
        if "max_results" in d:
            w["max_results"] = min(15, max(1, int(d["max_results"])))
        if "fetch_chars" in d:
            w["fetch_chars"] = min(50000, max(1000, int(d["fetch_chars"])))
        if "add_date" in d:
            w["add_date"] = bool(d["add_date"])
        if "blocklist" in d:
            bl = d["blocklist"]
            w["blocklist"] = [x.strip() for x in (bl.splitlines() if isinstance(bl, str) else bl) if x.strip()]
    store.update(fn)
    h.send_json({"ok": True})


@route("POST", "/api/websearch/test")
def r_ws_test(h):
    q = str(h.json_body().get("query") or tr("Hamburg Wetter"))
    try:
        h.send_json({"ok": True, "text": websearch.search(q)})
    except Exception as e:      # noqa: BLE001
        h.send_json({"ok": False, "text": str(e)})


# ---------------------------------------------------------------- Fähigkeiten

@route("GET", "/api/skills")
def r_skills(h):
    h.send_json({"skills": skills.list_skills()})


@route("GET", r"/api/skills/([a-z0-9-]+)")
def r_skill_get(h, slug):
    s = skills.get(slug)
    if not s:
        raise ApiError(tr("Skill nicht gefunden"), 404)
    h.send_json(s)


@route("POST", "/api/skills")
def r_skill_save(h):
    d = h.json_body()
    try:
        h.send_json(skills.save(d.get("name", ""), d.get("description", ""), d.get("body", ""), d.get("slug", "")))
    except ValueError as e:
        raise ApiError(str(e))


@route("DELETE", r"/api/skills/([a-z0-9-]+)")
def r_skill_del(h, slug):
    skills.delete(slug)
    h.send_json({"ok": True})


@route("POST", "/api/skills/import")
def r_skill_import(h):
    s = skills.parse(str(h.json_body().get("text", "")))
    if not s["name"]:
        raise ApiError(tr("In der Datei fehlt der Kopf mit „name:“"))
    try:
        h.send_json(skills.save(s["name"], s["description"], s["body"]))
    except ValueError as e:
        raise ApiError(str(e))


@route("GET", r"/api/skills/([a-z0-9-]+)/export")
def r_skill_export(h, slug):
    s = skills.get(slug)
    if not s:
        raise ApiError(tr("Skill nicht gefunden"), 404)
    h.send_bytes(skills.render(s["name"], s["description"], s["body"]).encode("utf-8"), "text/markdown; charset=utf-8",
                 200, {"Content-Disposition": 'attachment; filename="%s-SKILL.md"' % slug})


# ---------------------------------------------------------------- Chats

@route("GET", "/api/chats")
def r_chats(h):
    h.send_json({"chats": store.chat_list(), "groups": groups.all_groups()})


@route("POST", "/api/chats")
def r_chat_new(h):
    aid = h.json_body().get("agent_id", "")
    if not any(a["id"] == aid for a in store.get()["agents"]):
        raise ApiError(tr("Agent nicht gefunden"), 404)
    h.send_json(store.chat_new(aid))


def _chat(cid):
    try:
        c = store.chat_get(cid)
    except ValueError:
        c = None
    if not c:
        raise ApiError(tr("Chat nicht gefunden"), 404)
    return c


@route("GET", r"/api/chats/(\w+)")
def r_chat_get(h, cid):
    c = _chat(cid)
    run = agentmod.active_run(cid)
    if run:
        c = dict(c, messages=c["messages"][:run.base_len], run_id=run.id)
    private = netguard.is_tainted(c)
    h.send_json(dict(c, private=private, lifted=not private and bool(privmark.record(cid)["lifted"]), archived=groups.is_archived(c)))


@route("GET", r"/api/chats/(\w+)/private")
def r_chat_private(h, cid):
    """Für das Schloss: was den Chat privat macht (Art, Name, Herkunft, nie der Inhalt)."""
    c = _chat(cid)
    lifted = set(privmark.record(cid)["lifted"])
    h.send_json({"items": [{"kind": i["kind"], "label": i["label"], "from": i.get("from", ""), "lifted": i["id"] in lifted}
                           for i in netguard.all_items(c)]})


@route("POST", r"/api/chats/(\w+)/private")
def r_chat_private_set(h, cid):
    """Schutz für diesen Chat aufheben oder wieder einschalten (nur am Rechner selbst, siehe _REMOTE_WRITE)."""
    c = _chat(cid)
    if agentmod.active_run(cid):
        raise ApiError(tr("In diesem Chat läuft gerade eine Antwort. Bitte zuerst stoppen."), 409)
    lifted = bool(h.json_body().get("lifted"))
    netguard.lift(c, lifted)
    store.audit("private_lifted" if lifted else "private_restored", chat=cid)
    h.send_json({"ok": True})


@route("GET", r"/api/chats/(\w+)/img/([\w.]+)")
def r_chat_img(h, cid, name):
    p = store.image_path(cid, name)
    if not p:
        raise ApiError(tr("Bild nicht gefunden"), 404)
    with open(p, "rb") as f:
        h.send_bytes(f.read(), {"jpg": "image/jpeg", "png": "image/png", "webp": "image/webp", "gif": "image/gif"}[name.rsplit(".", 1)[1]])


@route("GET", r"/api/chats/(\w+)/media/([\w.]+)")
def r_chat_media(h, cid, name):
    p = store.media_path(cid, name)
    if not p:
        raise ApiError(tr("Datei nicht gefunden"), 404)
    ext = name.rsplit(".", 1)[1]
    images = {"jpg": "image/jpeg", "png": "image/png", "webp": "image/webp", "gif": "image/gif"}
    with open(p, "rb") as f:
        body = f.read()
    if ext in images:
        h.send_bytes(body, images[ext])
        return
    fn = re.sub(r"[^\w .()-]", "_", h.query.get("n", "") or name)[:100] or name      # Anzeigename, keine Steuerzeichen
    if not fn.lower().endswith("." + ext):
        fn += "." + ext
    h.send_bytes(body, "application/octet-stream", headers={"Content-Disposition": 'attachment; filename="%s"' % fn})


@route("GET", r"/api/chats/(\w+)/context")
def r_chat_context(h, cid):
    c = _chat(cid)
    ag = next((a for a in store.get()["agents"] if a["id"] == c["agent_id"]), None)
    if not ag:
        raise ApiError(tr("Der Agent dieses Chats existiert nicht mehr"), 404)
    h.send_json(agentmod.context_info(c, ag))


@route("PUT", r"/api/chats/(\w+)")
def r_chat_put(h, cid):
    c = _chat(cid)
    run = agentmod.active_run(cid)
    if run is not None and getattr(run, "chat", None) is not None:
        c = run.chat          # läuft gerade eine Antwort, gilt der Stand des Laufs (sonst überschreibt dessen nächstes Speichern den Titel)
    c["title"] = str(h.json_body().get("title", c["title"])).strip()[:80] or c["title"]
    store.chat_save(c)
    h.send_json({"ok": True})


@route("DELETE", r"/api/chats/(\w+)")
def r_chat_del(h, cid):
    if agentmod.active_run(cid):
        raise ApiError(tr("In diesem Chat läuft gerade eine Antwort. Bitte zuerst stoppen."), 409)      # sonst legt der Lauf den Chat beim Speichern neu an
    _delete_chat(cid)
    h.send_json({"ok": True})


def _delete_chat(cid: str) -> None:
    groups.delete_chat(cid)
    backups.delete_chat(cid)


def _chat_ids(h) -> list:
    ids = [str(i) for i in h.json_body().get("ids") or []][:2000]
    chats = [_chat(i) for i in ids]        # erst alle prüfen, dann ändern
    if any(agentmod.active_run(i) for i in ids):
        raise ApiError(tr("In einem dieser Chats läuft gerade eine Antwort. Bitte zuerst stoppen."), 409)
    return chats


@route("POST", "/api/chats/delete")
def r_chats_delete(h):
    chats = _chat_ids(h)
    for c in chats:
        _delete_chat(c["id"])
    h.send_json({"ok": True, "count": len(chats)})


@route("POST", "/api/chats/move")
def r_chats_move(h):
    chats = _chat_ids(h)
    gid = str(h.json_body().get("group") or "")
    try:
        if any(groups.project_of(c) for c in chats):
            raise ValueError(tr("Der Projektchat bleibt in seinem Projekt."))
        for c in chats:
            groups.move(c, gid)
    except ValueError as e:
        raise ApiError(str(e))
    h.send_json({"ok": True, "count": len(chats)})


# ---------------------------------------------------------------- Ordner und Projekte

@route("GET", r"/api/groups/(\w+)/knowledge")
def r_group_knowledge(h, gid):
    g = groups.get(gid)
    if not g or g["kind"] != "project":
        raise ApiError(tr("Ordner oder Projekt nicht gefunden."), 404)
    h.send_json({"chats": [{"id": c["id"], "title": c.get("title", ""), "brief": groups.brief_of(c),
                            "done": (c.get("brief") or {}).get("count") == len(c["messages"])} for c in groups.members(g)]})


@route("POST", "/api/pick-folder")
def r_pick_folder(h):
    """Ordnerauswahl des Systems für den Arbeitsordner eines Projekts. Nur lokal."""
    if not h.loopback:
        raise ApiError(tr("Das Auswahlfenster gibt es nur am Rechner selbst."), 403)
    script = ("import tkinter as tk\nfrom tkinter import filedialog\nr=tk.Tk(); r.withdraw()\n"
              "try: r.attributes('-topmost', True)\nexcept Exception: pass\n"
              "import sys\nsys.stdout.reconfigure(encoding='utf-8')\n"
              "print(filedialog.askdirectory(title=" + repr(tr("Arbeitsordner auswählen")) + ", parent=r) or '')\n")
    if not _PICK_LOCK.acquire(blocking=False):
        raise ApiError(tr("Das Auswahlfenster ist schon geöffnet."), 409)
    try:
        try:
            r = subprocess.run([sys.executable, "-I", "-c", script], capture_output=True, encoding="utf-8", timeout=600,
                               **plat.popen_kwargs())
        except (OSError, subprocess.TimeoutExpired):
            r = None
    finally:
        _PICK_LOCK.release()
    if r is None or r.returncode != 0:
        raise ApiError(tr("Das Auswahlfenster ist auf diesem System nicht verfügbar."), 501)
    h.send_json({"path": r.stdout.strip()})

@route("POST", "/api/groups")
def r_group_new(h):
    d = h.json_body()
    kind = str(d.get("kind", ""))
    if kind == "project" and not h.loopback:       # ein Arbeitsordner gibt Dateizugriff: nur am Rechner selbst
        raise ApiError(tr("Projekte lassen sich nur am Rechner selbst anlegen."), 403)
    chats = _chat_ids(h)
    try:
        if any(groups.project_of(c) for c in chats):
            raise ValueError(tr("Der Projektchat bleibt in seinem Projekt."))
        g = groups.create(kind, d.get("name", ""), d.get("workspace", "") if h.loopback else "", str(d.get("agent_id", "")))
        for c in chats:
            groups.move(c, g["id"])
    except ValueError as e:
        raise ApiError(str(e))
    h.send_json(g)


@route("PUT", r"/api/groups/(\w+)")
def r_group_put(h, gid):
    try:
        groups.rename(gid, h.json_body().get("name", ""))
    except ValueError as e:
        raise ApiError(str(e))
    h.send_json({"ok": True})


@route("DELETE", r"/api/groups/(\w+)")
def r_group_del(h, gid):
    g = groups.get(gid)
    if not g:
        raise ApiError(tr("Ordner oder Projekt nicht gefunden."), 404)
    if g.get("chat") and agentmod.active_run(g["chat"]):
        raise ApiError(tr("In diesem Chat läuft gerade eine Antwort. Bitte zuerst stoppen."), 409)
    groups.dissolve(gid)
    h.send_json({"ok": True})


@route("POST", r"/api/chats/(\w+)/undo")
def r_chat_undo(h, cid):
    """„Rückgängig“: eine von einem Agenten geänderte Datei wiederherstellen (nur am Rechner selbst, siehe _REMOTE_WRITE)."""
    if agentmod.active_run(cid):
        raise ApiError(tr("In diesem Chat läuft gerade eine Antwort. Bitte zuerst stoppen."), 409)
    d = h.json_body()
    try:
        path = backups.restore(cid, str(d.get("id", "")), bool(d.get("force")))
    except backups.Changed as e:
        h.send_json({"changed": True, "message": str(e)})
        return
    except (ValueError, OSError) as e:
        raise ApiError(str(e), 400)
    store.audit("undo", chat=cid, file=path)
    h.send_json({"ok": True, "path": path})


def _pick_script() -> str:
    return (
    "import json,sys\n"
    "import tkinter as tk\n"
    "from tkinter import filedialog\n"
    "r=tk.Tk(); r.withdraw()\n"
    "try: r.attributes('-topmost', True)\n"
    "except Exception: pass\n"
    "p=filedialog.askopenfilenames(title=" + repr(tr("Datei für den Agenten auswählen")) + ", parent=r)\n"
    "print(json.dumps(list(p)))\n"
    )

_PICKED: set = set()          # Pfade, die der Nutzer selbst im Auswahlfenster gewählt hat (nur diese dürfen freigegeben werden)
_PICK_LOCK = threading.Lock()


@route("POST", "/api/pick-files")
def r_pick_files(h):
    """Öffnet das Dateiauswahlfenster des Systems auf diesem Rechner. Nur lokal. Es wird nichts kopiert, nur der Pfad gemerkt."""
    if not h.loopback:
        raise ApiError(tr("Das Auswahlfenster gibt es nur am Rechner selbst."), 403)
    if not _PICK_LOCK.acquire(blocking=False):
        raise ApiError(tr("Das Auswahlfenster ist schon geöffnet."), 409)
    try:
        import subprocess
        try:
            r = subprocess.run([sys.executable, "-I", "-c", _pick_script()], capture_output=True, text=True, timeout=600,
                               **plat.popen_kwargs())
            paths = json.loads(r.stdout.strip().splitlines()[-1]) if r.returncode == 0 and r.stdout.strip() else None
        except (OSError, ValueError, subprocess.TimeoutExpired):
            paths = None
        if paths is None:
            raise ApiError(tr("Das Auswahlfenster ist auf diesem System nicht verfügbar."), 501)
    finally:
        _PICK_LOCK.release()
    out = []
    for p in paths[:20]:
        rp = os.path.realpath(p)
        if os.path.isfile(rp):
            _PICKED.add(os.path.normcase(rp))
            out.append({"path": rp, "name": os.path.basename(rp), "size": os.path.getsize(rp)})
    h.send_json({"files": out})


def _attach_paths(h, ag, paths, images, files):
    """Gewählte Dateien freigeben (genau diese Datei, keine Kopie) und Text bzw. Bild für die Nachricht vorbereiten."""
    if not paths:
        return ag
    if not h.loopback:
        raise ApiError(tr("Dateien per Pfad gehen nur am Rechner selbst."), 403)
    new_roots = []
    for p in paths[:20]:
        rp = os.path.realpath(str(p))
        if os.path.normcase(rp) not in _PICKED or not os.path.isfile(rp):
            raise ApiError(tr("Diese Datei wurde nicht über das Auswahlfenster gewählt."), 403)
        if tools._inside(rp, os.path.realpath(store.APPDIR)):
            raise ApiError(tr("Dateien aus dem Datenordner von LokalAgent sind gesperrt."), 403)
        ext = os.path.splitext(rp)[1].lower()
        roots = [os.path.realpath(x) for x in [ag.get("workspace") or os.path.join(plat.user_dir(), "Arbeitsordner")] + list(ag.get("extra_dirs") or []) if x]
        if not any(tools._inside(rp, r) for r in roots) and rp not in new_roots:
            new_roots.append(rp)
        name = os.path.basename(rp)
        if ext in docs.IMAGE_EXT and os.path.getsize(rp) <= store.MAX_IMAGE_BYTES:
            with open(rp, "rb") as f:
                import base64
                images.append("data:image/%s;base64,%s" % (docs.IMAGE_EXT[ext], base64.b64encode(f.read()).decode()))
            continue
        text, note = docs.extract(rp)
        files.append({"name": name, "path": rp,
                      "text": text if text is not None else tr("[Inhalt nicht eingelesen: {0}]", note)})
    if new_roots:
        def fn(c):
            a = next(x for x in c["agents"] if x["id"] == ag["id"])
            a["extra_dirs"] = list(a.get("extra_dirs") or []) + [r for r in new_roots if r not in (a.get("extra_dirs") or [])]
        store.update(fn)
        store.audit("file_shared", agent=ag["name"], files=len(new_roots))
        ag = next(a for a in store.get()["agents"] if a["id"] == ag["id"])
    return ag


@route("POST", r"/api/chats/(\w+)/send")
def r_chat_send(h, cid):
    c = _chat(cid)
    body = h.json_body()
    text = str(body.get("text", "")).strip()
    images = [str(u) for u in body.get("images") or [] if isinstance(u, str)]
    files = [{"name": str(f.get("name", "")), "text": str(f.get("text", ""))}
             for f in body.get("files") or [] if isinstance(f, dict)]
    paths = [str(p) for p in body.get("paths") or [] if isinstance(p, str)]
    if not text and not images and not files and not paths:
        raise ApiError(tr("Leere Nachricht"))
    text = text or tr("Siehe Anhang.")
    ag = next((a for a in store.get()["agents"] if a["id"] == c["agent_id"]), None)
    if not ag:
        raise ApiError(tr("Der Agent dieses Chats existiert nicht mehr"))
    ag = _attach_paths(h, ag, paths, images, files)
    try:
        run = agentmod.start(c, ag, text, remote=not h.loopback, images=images, files=files)
    except RuntimeError as e:
        raise ApiError(str(e), 409)
    except ValueError as e:
        raise ApiError(str(e))
    if not h.loopback:
        store.audit("remote_send", chat=cid, agent=ag["name"], client=h.client_address[0], text=text[:200])
    h.send_json({"run_id": run.id})


@route("GET", r"/api/runs/(\w+)/events")
def r_run_events(h, rid):
    run = agentmod.RUNS.get(rid)
    if not run:
        raise ApiError(tr("Lauf nicht gefunden"), 404)
    h.send_response(200)
    h.send_header("Content-Type", "text/event-stream")
    h.send_header("Cache-Control", "no-store")
    h.send_header("X-Accel-Buffering", "no")
    h.end_headers()
    i = int(h.query.get("from") or 0)
    try:
        while True:
            evs, done = run.wait(i)
            for e in evs:
                h.wfile.write(b"data: " + json.dumps(e, ensure_ascii=False).encode("utf-8") + b"\n\n")
            i += len(evs)
            if not evs:
                if done:
                    break
                h.wfile.write(b": ping\n\n")
            h.wfile.flush()
    except (BrokenPipeError, ConnectionResetError, OSError):
        pass


@route("POST", r"/api/runs/(\w+)/approve")
def r_run_approve(h, rid):
    d = h.json_body()
    if not agentmod.approve(rid, str(d.get("call_id", "")), bool(d.get("allow")), bool(d.get("always"))):
        raise ApiError(tr("Keine offene Freigabe"), 404)
    h.send_json({"ok": True})


@route("POST", r"/api/runs/(\w+)/stop")
def r_run_stop(h, rid):
    run = agentmod.RUNS.get(rid)
    if run:
        run.stop.set()
    h.send_json({"ok": True})


@route("POST", r"/api/runs/(\w+)/answer")
def r_run_answer(h, rid):
    if not agentmod.answer_now(rid):
        raise ApiError(tr("Der Agent arbeitet nicht mehr."), 404)
    h.send_json({"ok": True})


# ---------------------------------------------------------------- Fernzugriff und System

@route("GET", "/api/remote")
def r_remote(h):
    h.send_json(REMOTE.info(h.loopback))


@route("PUT", "/api/language")
def r_language(h):
    d = h.json_body()
    lg = d.get("language")
    if lg not in ("auto", "de", "en"):
        raise ApiError(tr("Unbekannte Sprache"), 400)
    store.update(lambda c: c.update(language=lg))
    h.send_json({"ok": True, "lang": i18n.lang(), "language": lg})


@route("PUT", "/api/remote")
def r_remote_put(h):
    if not h.loopback:
        raise ApiError(tr("Der Fernzugriff lässt sich nur am Rechner selbst ändern"), 403)
    d = h.json_body()

    def fn(c):
        r = c["remote"]
        if "enabled" in d:
            r["enabled"] = bool(d["enabled"])
        if "downgrade_class3" in d:
            r["downgrade_class3"] = bool(d["downgrade_class3"])
        if "extra_hosts" in d:
            r["extra_hosts"] = [str(x).strip().lower() for x in d["extra_hosts"] if str(x).strip()]
        if d.get("new_token"):
            r["token"] = secrets.token_urlsafe(24)
        if "password" in d:
            pw = str(d["password"]).strip()
            if len(pw) < 8:
                raise ApiError(tr("Das Passwort braucht mindestens 8 Zeichen"))
            if any(ch in pw for ch in ';,"\\ \r\n\t'):
                raise ApiError(tr("Bitte keine Leerzeichen, Kommas, Semikolons, Anführungszeichen oder Backslashes verwenden"))
            r["token"] = pw
    store.update(fn)
    REMOTE.apply()
    store.audit("remote_config", enabled=store.get()["remote"]["enabled"])
    h.send_json(REMOTE.info())


@route("GET", "/api/autostart")
def r_autostart(h):
    from . import shortcuts
    h.send_json({"enabled": shortcuts.autostart_enabled()})


@route("POST", "/api/autostart")
def r_autostart_set(h):
    from . import shortcuts
    try:
        on = shortcuts.autostart_set(bool(h.json_body().get("enabled")))
    except (OSError, RuntimeError):
        raise ApiError(tr("Der Autostart-Eintrag konnte nicht angelegt werden"))
    h.send_json({"enabled": on})


# ---------------------------------------------------------------- Update-Anzeige (standardmäßig aus)

def _busy() -> list:
    """Was ein Neustart abbrechen würde (für die Warnung in der Update-Karte)."""
    out = []
    if any(j.get("state") == "running" for j in list(download.JOBS.values())):
        out.append(tr("Downloads"))
    if optimize.OPTIMIZER.state == "running":
        out.append(tr("eine Optimierung"))
    if any(not r.done for r in list(agentmod.RUNS.values())):
        out.append(tr("laufende Agentenaufträge"))
    return out


@route("POST", "/api/notify")
def r_notify(h):
    """Windows-Meldung unter eigenem Namen. Nur am Rechner selbst; der Text entsteht hier aus Chatname und Zustand.
    Antwort native=False: Der Browser zeigt dann seine eigene Meldung."""
    _local_only(h)
    d = h.json_body()
    if not toast.available():
        return h.send_json({"native": False})
    if d.get("off"):
        toast.unregister()
        return h.send_json({"native": True})
    state = {"ask": tr("Freigabe nötig"), "done": tr("Fertig")}.get(d.get("state"))
    if not state:                      # nur nachfragen, ob dieser Rechner eigene Meldungen kann
        return h.send_json({"native": True})
    chat = store.chat_get(str(d.get("chat_id") or "")) or {}
    h.send_json({"native": toast.show("LokalAgent", (chat.get("title") or tr("Neuer Chat")) + " · " + state)})


@route("GET", "/api/update")
def r_update(h):
    h.send_json(dict(updates.state(), busy=_busy(), git=updater.is_git_install()))


@route("PUT", "/api/update")
def r_update_set(h):
    """Prüfung ein- oder ausschalten, eine Version ignorieren. Nur am Rechner selbst."""
    _local_only(h)
    d = h.json_body()
    s = updates.set_options(d.get("check") if "check" in d else None,
                            (d.get("ignore") or "") if "ignore" in d else None)
    h.send_json(dict(s, busy=_busy()))


@route("POST", "/api/update/check")
def r_update_check(h):
    """Jetzt bei GitHub nachfragen (nur auf Klick, am Rechner selbst)."""
    _local_only(h)
    h.send_json(dict(updates.check(), busy=_busy(), git=updater.is_git_install()))


UPDATE_STATUS = os.path.join(store.APPDIR, "update-status.json")


@route("GET", "/api/update/run")
def r_update_run_status(h):
    """Fortschritt der Aktualisierung (das Skript schreibt ihn in eine Datei)."""
    h.send_json(updater.read_status(UPDATE_STATUS))


@route("POST", "/api/update/run")
def r_update_run(h):
    """Startet das Aktualisierungsskript (updater.py) als eigenen Prozess. Nur am Rechner selbst und nur auf Klick."""
    _local_only(h)
    d = h.json_body()
    if updater.is_git_install():
        raise ApiError(tr("Dieser Ordner ist eine Git-Installation. Aktualisiere dort mit „git pull“."))
    s = updates.state()
    if not s["available"]:
        raise ApiError(tr("Es gibt keine neuere Version. Bitte zuerst prüfen."))
    if _busy() and not d.get("force"):
        raise ApiError(tr("Es laufen noch Aufgaben: {0}", ", ".join(_busy())), 409)
    if updater.is_running(UPDATE_STATUS):
        raise ApiError(tr("Eine Aktualisierung läuft bereits."), 409)
    updater.Status(UPDATE_STATUS).set("starting", tr("Starte die Aktualisierung …"), step=0)
    store.audit("update_started", von=__version__, nach=s["latest"])
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    subprocess.Popen([sys.executable, "-m", "lokalagent.updater", "--yes", "--status-file", UPDATE_STATUS],
                     cwd=updater.ROOT, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     creationflags=flags)
    h.send_json(updater.read_status(UPDATE_STATUS))


@route("GET", "/api/audit")
def r_audit(h):
    n = min(500, int(h.query.get("n") or 100))
    try:
        with open(store.AUDIT_PATH, encoding="utf-8") as f:
            lines = f.read().splitlines()[-n:]
    except OSError:
        lines = []
    h.send_json({"lines": lines})


@route("GET", "/api/shortcuts")
def r_sc_get(h):
    from . import shortcuts
    h.send_json(shortcuts.status())


@route("POST", "/api/shortcuts")
def r_sc_post(h):
    from . import shortcuts
    if not h.loopback:
        raise ApiError(tr("Nur am Rechner selbst"), 403)
    d = h.json_body()
    kinds = [k for k in ("start_menu", "desktop") if d.get(k)]
    try:
        shortcuts.create(kinds)
        shortcuts.remove([k for k in ("start_menu", "desktop") if d.get("remove_" + k)])
    except RuntimeError as e:
        raise ApiError(str(e), 500)
    store.audit("shortcuts", kinds=kinds)
    h.send_json(shortcuts.status())


@route("POST", "/api/quit")
def r_quit(h):
    if not h.loopback:
        raise ApiError(tr("Nur am Rechner selbst"), 403)
    h.send_json({"ok": True})
    llama.MANAGER.stop()
    browser.stop_all()
    threading.Timer(0.3, lambda: os._exit(0)).start()


def busy() -> str:
    """Grund, warum LokalAgent noch nicht enden soll (leer = untätig)."""
    if store.get()["remote"]["enabled"]:
        return "Fernzugriff"
    if any(not r.done for r in agentmod.RUNS.values()):
        return "Agent arbeitet"
    if any(j["state"] == "running" for j in download.public_jobs()):
        return "Download"
    return ""


def _stop_heavy() -> None:
    """Fenster zu: eine laufende Optimierung sofort abbrechen. Der Server wird mit beendet, damit auch eine gerade
    laufende Messung sofort endet. Es wird nichts gespeichert. Ein Download darf zu Ende laufen."""
    if optimize.OPTIMIZER.state == "running":
        optimize.OPTIMIZER.stop()
        llama.MANAGER.stop()


def _quit_when_idle(poll: float = 2.0) -> None:
    import time
    _stop_heavy()
    while busy():
        time.sleep(poll)
    llama.MANAGER.stop()
    browser.stop_all()
    os._exit(0)


@route("POST", "/api/window-closed")
def r_window_closed(h):
    """Das Programmfenster wurde geschlossen: beenden, sobald nichts mehr läuft."""
    if not h.loopback:
        raise ApiError(tr("Nur am Rechner selbst"), 403)
    h.send_json({"waiting_for": busy()})
    threading.Thread(target=_quit_when_idle, daemon=True).start()


# ---------------------------------------------------------------- Start

def _show(url: str, window: bool):
    """Öffnet Programmfenster oder Browser. Gibt den Fensterprozess zurück, falls es einen gibt."""
    import webbrowser
    from . import window as win
    if window:
        proc = win.open_window(url)
        if proc:
            return proc
    webbrowser.open(url)
    return None


def serve(port: int = 0, open_browser: bool = True, window: bool = False) -> None:
    import time
    cfg = store.load()
    port = port or cfg["ui_port"]
    url = "http://127.0.0.1:%d/" % port
    try:
        srv = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    except OSError:
        try:
            with urllib.request.urlopen(url + "api/ping", timeout=3):
                if open_browser:
                    started = time.time()
                    proc = _show(url, window)    # läuft schon: nur ein Fenster dazu öffnen
                    if proc:
                        proc.wait()
                        if time.time() - started > 3:     # echtes Fenster (kein Übergeben an ein offenes): nach Schließen beenden
                            req = urllib.request.Request(url + "api/window-closed", data=b"{}", method="POST",
                                                         headers={"X-LokalAgent": "1", "Content-Type": "application/json"})
                            try:
                                urllib.request.urlopen(req, timeout=5).close()
                            except OSError:
                                pass
                return
        except OSError:
            raise SystemExit(tr("Port {0} ist belegt. In {1} lässt sich ein anderer Port einstellen.", port, store.CONFIG_PATH))
    srv.daemon_threads = True
    if threading.current_thread() is threading.main_thread():
        import signal

        def _term(*_a):            # kill / Abmelden / Schließen des Terminals: llama-server nicht verwaist zurücklassen
            llama.MANAGER.stop()
            browser.stop_all()
            os._exit(0)
        for sig in ("SIGTERM", "SIGHUP"):
            if hasattr(signal, sig):
                try:
                    signal.signal(getattr(signal, sig), _term)
                except (ValueError, OSError):
                    pass
    REMOTE.apply()
    if sys.stdout:
        print(tr("LokalAgent läuft auf {0} (Beenden: Strg+C)", url))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    threading.Thread(target=llama.MANAGER.preload, daemon=True).start()      # Modell beim Start laden, wenn eingestellt
    backups.prune()                                                          # abgelaufene Sicherungen löschen
    updates.start_background()                                               # Update-Prüfung nur, wenn eingeschaltet (höchstens täglich)
    proc = _show(url, window) if open_browser else None
    try:
        if window and proc:
            # Edge übergibt ein neues Fenster manchmal an einen noch laufenden Prozess und beendet sich sofort.
            # Daher zählt nicht nur der Prozess: Solange die Oberfläche sich meldet, ist das Fenster offen.
            _HEARTBEAT[0] = time.time()
            while proc.poll() is None or time.time() - _HEARTBEAT[0] < 30:
                time.sleep(1)
            # Fenster zu: Optimierung und Modellserver sofort stoppen; beenden, sobald sonst nichts mehr läuft
            # (Fernzugriff an, Agent aktiv oder Download hält es offen).
            _stop_heavy()
            while busy():
                time.sleep(2)
        else:
            while True:
                time.sleep(3600)
    except KeyboardInterrupt:
        pass
    finally:
        llama.MANAGER.stop()
        browser.stop_all()
        srv.shutdown()
