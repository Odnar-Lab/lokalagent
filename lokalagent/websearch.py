"""Websuche und Seitenabruf. Anbieter: DuckDuckGo (ohne Schlüssel), SearXNG, Brave, Tavily."""

import base64
import html
import html.parser
import http.client
import ipaddress
import json
import re
import socket
import urllib.error
import urllib.parse
import urllib.request
from datetime import date

from . import store
from .i18n import tr

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) LokalAgent/0.1"

PROVIDERS = {
    "brave": {"label": "Brave Search (API-Schlüssel, kostenpflichtig)", "key": True, "url": False},  # i18n
    "duckduckgo": {"label": "Kostenlos ohne Schlüssel (DuckDuckGo, Bing, Wikipedia)", "key": False, "url": False},  # i18n
    "searxng": {"label": "SearXNG (selbst gehostet)", "key": False, "url": True},  # i18n
    "tavily": {"label": "Tavily (API-Schlüssel)", "key": True, "url": False},  # i18n
    "google": {"label": "Google (Programmable Search, Schlüssel + Suchmaschinen-ID)", "key": True, "url": False, "cx": True},  # i18n
}


def providers() -> dict:
    """Kopie von PROVIDERS mit übersetzten Beschriftungen (zum Zeitpunkt des Aufrufs, in der aktiven Sprache)."""
    return {k: dict(v, label=tr(v["label"])) for k, v in PROVIDERS.items()}


def _tags(s: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", "", s)).strip()


def _http(url, data=None, headers=None, timeout=20):
    h = {"User-Agent": UA}
    h.update(headers or {})
    req = urllib.request.Request(url, data=data, headers=h)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode(r.headers.get_content_charset() or "utf-8", "replace")


BROWSER_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"


def _ddg_parse(page: str) -> list:
    out = []
    links = list(re.finditer(r'class="result__a"[^>]*href="([^"]+)"[^>]*>(.*?)</a>', page, re.S))
    for i, m in enumerate(links):
        href = html.unescape(m.group(1))
        if "uddg=" in href:
            href = urllib.parse.unquote(urllib.parse.parse_qs(urllib.parse.urlparse(href).query)["uddg"][0])
        elif href.startswith("//"):
            href = "https:" + href
        if "duckduckgo.com/y.js" in href:      # Werbung
            continue
        end = links[i + 1].start() if i + 1 < len(links) else len(page)
        sn = re.search(r'class="result__snippet"[^>]*>(.*?)</a>', page[m.end():end], re.S)
        out.append({"title": _tags(m.group(2)), "url": href, "snippet": _tags(sn.group(1)) if sn else ""})
    return out


def _ddg_lite_parse(page: str) -> list:
    out = []
    links = list(re.finditer(r"<a\b([^>]*class=['\"]result-link['\"][^>]*)>(.*?)</a>", page, re.S))
    for i, m in enumerate(links):
        hm = re.search(r"href=['\"]([^'\"]+)['\"]", m.group(1))
        if not hm:
            continue
        href = html.unescape(hm.group(1))
        if "uddg=" in href:
            href = urllib.parse.unquote(urllib.parse.parse_qs(urllib.parse.urlparse(href).query)["uddg"][0])
        elif href.startswith("//"):
            href = "https:" + href
        end = links[i + 1].start() if i + 1 < len(links) else len(page)
        sn = re.search(r"class=['\"]result-snippet['\"][^>]*>(.*?)</td>", page[m.end():end], re.S)
        out.append({"title": _tags(m.group(2)), "url": href, "snippet": _tags(sn.group(1)) if sn else ""})
    return out


def _wikipedia(q, n, cfg):
    """Notnagel ohne Schlüssel: Wikipedia-Suche. Liefert nur Lexikonwissen, aber zuverlässig und erlaubt."""
    out = []
    for lang in ("de", "en"):
        data = json.loads(_http("https://%s.wikipedia.org/w/api.php?" % lang + urllib.parse.urlencode(
            {"action": "query", "list": "search", "srsearch": q, "srlimit": n, "format": "json"})))
        for r in data.get("query", {}).get("search", []):
            out.append({"title": r["title"] + " (Wikipedia)", "snippet": _tags(r.get("snippet", "")),
                        "url": "https://%s.wikipedia.org/wiki/%s" % (lang, urllib.parse.quote(r["title"].replace(" ", "_")))})
        if len(out) >= 3:
            break
    return out


def _bing_url(href: str) -> str:
    """Bing verpackt Trefferadressen (bing.com/ck/a?...&u=a1<base64>). Hier die echte Adresse herauslösen."""
    href = html.unescape(href)
    if "bing.com/ck/a" in href:
        u = urllib.parse.parse_qs(urllib.parse.urlparse(href).query).get("u", [""])[0]
        if u.startswith("a1"):
            try:
                return base64.urlsafe_b64decode(u[2:] + "=" * (-len(u[2:]) % 4)).decode("utf-8", "replace")
            except (ValueError, TypeError):
                return ""
    return href


def _bing_parse(page: str) -> list:
    out = []
    for blk in re.split(r'<li class="b_algo"', page)[1:]:
        blk = blk.split("</li>")[0]
        h = re.search(r'<h2[^>]*>\s*<a[^>]*href="([^"]+)"[^>]*>(.*?)</a>', blk, re.S)
        if not h:
            continue
        url = _bing_url(h.group(1))
        if not url.startswith("http") or "bing.com" in (urllib.parse.urlparse(url).hostname or ""):
            continue
        sn = re.search(r"<p[^>]*>(.*?)</p>", blk, re.S)
        out.append({"title": _tags(h.group(2)), "url": url, "snippet": _tags(sn.group(1)) if sn else ""})
    return out


_COOL: dict = {}          # Quelle -> Zeitpunkt, bis zu dem sie nach einer Sperre übersprungen wird
_CACHE: dict = {}         # (Anfrage, Anzahl) -> (Zeitpunkt, Treffer); gleiche Suchen kosten keine zweite Abfrage


def _ddg(q, n, cfg):
    """Kostenlose Suche ohne Schlüssel. Keine der Quellen hat eine offizielle Schnittstelle und jede sperrt Programme zeitweise.
    Deshalb mehrere Wege nacheinander: DuckDuckGo (HTML-Seite per POST und GET, Lite-Seite), dann Bing, zuletzt Wikipedia.
    Eine gesperrte Quelle wird fünf Minuten übersprungen, gleiche Suchen kommen zehn Minuten aus dem Zwischenspeicher.
    Der Nutzer erfährt, wenn nur der Notnagel geantwortet hat."""
    import time
    now = time.time()
    hit = _CACHE.get((q, n))
    if hit and now - hit[0] < 600:
        return hit[1]
    form = urllib.parse.urlencode({"q": q}).encode()
    hdr = {"User-Agent": BROWSER_UA, "Accept-Language": "de,en;q=0.8", "Referer": "https://duckduckgo.com/"}
    post = dict(hdr, **{"Content-Type": "application/x-www-form-urlencoded"})
    tries = [
        ("ddg", lambda: _http("https://html.duckduckgo.com/html/", data=form, headers=post), _ddg_parse),
        ("ddg", lambda: _http("https://html.duckduckgo.com/html/?" + urllib.parse.urlencode({"q": q}), headers=hdr), _ddg_parse),
        ("ddg", lambda: _http("https://lite.duckduckgo.com/lite/", data=form, headers=post), _ddg_lite_parse),
        ("bing", lambda: _http("https://www.bing.com/search?" + urllib.parse.urlencode({"q": q, "setlang": "de", "cc": "DE", "count": max(n, 10)}),
                               headers={"User-Agent": BROWSER_UA, "Accept-Language": "de,en;q=0.8"}), _bing_parse),
    ]
    for name, get, parse in tries:
        if _COOL.get(name, 0) > now:
            continue
        try:
            out = parse(get())
        except (OSError, ValueError):
            out = []
        if out:
            _CACHE[(q, n)] = (now, out)
            if len(_CACHE) > 200:
                _CACHE.pop(next(iter(_CACHE)))
            return out
        if name == "bing" or not any(t[0] == name for t in tries[tries.index((name, get, parse)) + 1:]):
            _COOL[name] = now + 300          # alle Wege dieser Quelle erfolglos
    try:
        out = _wikipedia(q, n, cfg)
    except (OSError, ValueError, KeyError):
        out = []
    if out:
        return [dict(out[0], snippet=tr("[Hinweis: DuckDuckGo hat die Anfrage blockiert, diese Treffer stammen nur aus Wikipedia. "
                                         "Für die ganze Websuche in den Einstellungen Brave oder SearXNG wählen.] ") + out[0]["snippet"])] + out[1:]
    raise RuntimeError(tr("DuckDuckGo blockiert automatische Anfragen und der Notnagel Wikipedia ist nicht erreichbar. "
                       "Bitte unter „Websuche“ Brave (kostenloser Schlüssel) oder SearXNG wählen."))


def _searxng(q, n, cfg):
    base = cfg["searxng_url"].rstrip("/")
    if not base:
        raise RuntimeError(tr("Keine SearXNG-Adresse eingetragen"))
    data = json.loads(_http(base + "/search?" + urllib.parse.urlencode({"q": q, "format": "json"})))
    return [{"title": r.get("title", ""), "url": r.get("url", ""), "snippet": r.get("content", "")}
            for r in data.get("results", [])]


def _brave(q, n, cfg):
    key = store.unseal(cfg["api_key"])
    if not key:
        raise RuntimeError(tr("Kein Brave-API-Schlüssel eingetragen"))
    try:
        data = json.loads(_http("https://api.search.brave.com/res/v1/web/search?" +
                                urllib.parse.urlencode({"q": q, "count": n}),
                                headers={"X-Subscription-Token": key, "Accept": "application/json"}))
    except urllib.error.HTTPError as e:
        if e.code in (401, 403, 422):
            raise RuntimeError(tr("Brave lehnt den API-Schlüssel ab (ungültig, abgelaufen oder falsch eingefügt). Ein Brave-Schlüssel "
                                  "beginnt mit „BSA“. Unter Einstellungen → Websuche einen neuen Schlüssel eintragen."))
        if e.code == 429:
            raise RuntimeError(tr("Brave: Das Abfragelimit des Schlüssels ist erreicht. Später erneut versuchen."))
        raise RuntimeError(tr("Brave: HTTP {0}", e.code))
    return [{"title": r.get("title", ""), "url": r.get("url", ""), "snippet": _tags(r.get("description", ""))}
            for r in data.get("web", {}).get("results", [])]


def _tavily(q, n, cfg):
    key = store.unseal(cfg["api_key"])
    if not key:
        raise RuntimeError(tr("Kein Tavily-API-Schlüssel eingetragen"))
    body = json.dumps({"query": q, "max_results": n}).encode()
    data = json.loads(_http("https://api.tavily.com/search", data=body,
                            headers={"Content-Type": "application/json", "Authorization": "Bearer " + key}))
    return [{"title": r.get("title", ""), "url": r.get("url", ""), "snippet": r.get("content", "")}
            for r in data.get("results", [])]


def _google(q, n, cfg):
    """Offizielle Google-Schnittstelle (Custom Search JSON API). Das Abgreifen der normalen
    Google-Seite ist untersagt und wird von Google mit Sperren beantwortet."""
    key = store.unseal(cfg["api_key"])
    cx = (cfg.get("google_cx") or "").strip()
    if not key or not cx:
        raise RuntimeError(tr("Für Google werden API-Schlüssel und Suchmaschinen-ID (cx) gebraucht"))
    url = "https://www.googleapis.com/customsearch/v1?" + urllib.parse.urlencode(
        {"key": key, "cx": cx, "q": q, "num": min(n, 10)})
    try:
        data = json.loads(_http(url))
    except urllib.error.HTTPError as e:
        try:
            msg = json.loads(e.read().decode("utf-8", "replace"))["error"]["message"]
        except Exception:      # noqa: BLE001
            msg = "HTTP %s" % e.code
        raise RuntimeError(tr("Google: {0}", msg))
    return [{"title": r.get("title", ""), "url": r.get("link", ""), "snippet": _tags(r.get("snippet", ""))}
            for r in data.get("items", [])]


_IMPL = {"duckduckgo": _ddg, "searxng": _searxng, "brave": _brave, "tavily": _tavily, "google": _google}


def search(query: str) -> str:
    cfg = store.get()["websearch"]
    n = max(1, min(int(cfg["max_results"]), 15))
    prov = cfg["provider"]
    if prov == "brave" and not store.unseal(cfg["api_key"]):
        prov = "duckduckgo"      # Brave ist Standard, aber ohne Schlüssel hilft der schlüsselfreie Weg weiter
    try:
        results = _IMPL[prov](query, n, cfg)
    except (RuntimeError, OSError) as e:
        if prov in ("duckduckgo", "searxng"):
            raise
        # Schlüssel abgelehnt, Limit erreicht oder Dienst nicht erreichbar: die kostenlosen Quellen übernehmen, damit die Agenten
        # weiterarbeiten. Der Hinweis steht im ersten Treffer, damit der Nutzer den Grund erfährt.
        results = _ddg(query, n, cfg)
        if results:
            results = [dict(results[0], snippet=tr("[Hinweis: {0} ist ausgefallen ({1}), die Treffer kommen aus den kostenlosen Quellen.] ",
                                                   prov.capitalize(), str(e)[:120]) + results[0]["snippet"])] + results[1:]
    block = [d.strip().lower() for d in cfg["blocklist"] if d.strip()]
    results = [r for r in results
               if not any((urllib.parse.urlparse(r["url"]).hostname or "").lower().endswith(d) for d in block)]
    results = results[:n]
    if not results:
        return tr("Keine Treffer.")
    lines = [tr("Heutiges Datum: {0}", date.today().isoformat())] if cfg["add_date"] else []
    for i, r in enumerate(results, 1):
        lines.append("%d. %s\n%s\n%s" % (i, r["title"], r["url"], r["snippet"]))
    return "\n\n".join(lines)


# ---------------------------------------------------------------- Seitenabruf

def check_url(url: str) -> None:
    """Verhindert Zugriffe auf lokale und private Adressen (SSRF)."""
    u = urllib.parse.urlparse(url)
    if u.scheme not in ("http", "https") or not u.hostname:
        raise ValueError(tr("Nur http- und https-Adressen sind erlaubt"))
    for info in socket.getaddrinfo(u.hostname, u.port or (443 if u.scheme == "https" else 80)):
        _check_ip(info[4][0], u.hostname)


def _check_ip(addr: str, host: str) -> None:
    ip = ipaddress.ip_address(addr.split("%")[0])
    if ip.version == 6 and ip.ipv4_mapped:
        ip = ip.ipv4_mapped          # ::ffff:127.0.0.1 ist Loopback, auch wenn es als IPv6 geschrieben wird
    if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast or ip.is_unspecified \
            or ip in ipaddress.ip_network("100.64.0.0/10"):
        raise ValueError(tr("Adresse ist lokal oder privat und wird nicht abgerufen: {0}", host))


def _safe_connect(host: str, port: int, timeout):
    """Löst den Namen einmal auf, prüft ALLE Adressen und verbindet genau mit einer geprüften Adresse.
    So kann ein Name (DNS-Rebinding) zwischen Prüfung und Verbindung nicht mehr auf eine lokale Adresse wechseln."""
    infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    if not infos:
        raise OSError(host)
    for info in infos:
        _check_ip(info[4][0], host)
    return socket.create_connection((infos[0][4][0], port), timeout)


class _HTTPConn(http.client.HTTPConnection):
    def connect(self):
        self.sock = _safe_connect(self.host, self.port, self.timeout)


class _HTTPSConn(http.client.HTTPSConnection):
    def connect(self):
        sock = _safe_connect(self.host, self.port, self.timeout)
        self.sock = self._context.wrap_socket(sock, server_hostname=self.host)


class _PinnedHTTP(urllib.request.HTTPHandler):
    def http_open(self, req):
        return self.do_open(_HTTPConn, req)


class _PinnedHTTPS(urllib.request.HTTPSHandler):
    def https_open(self, req):
        return self.do_open(_HTTPSConn, req, context=self._context)


class _Redirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        check_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class _Text(html.parser.HTMLParser):
    SKIP = {"script", "style", "noscript", "svg", "head", "nav", "footer", "form", "template"}
    BLOCK = {"p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "section", "article", "pre"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts, self.skip = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self.skip += 1
        elif tag in self.BLOCK:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in self.SKIP and self.skip:
            self.skip -= 1
        elif tag in self.BLOCK:
            self.parts.append("\n")

    def handle_data(self, data):
        if not self.skip:
            self.parts.append(data)


def _fetch_error(e, url: str) -> str:
    """Übersetzt rohe Netzwerkfehler in verständliche Meldungen."""
    import ssl
    hint = tr(" Erfinde keine Adressen: nutze nur Adressen aus Suchergebnissen oder Seiten.")
    if isinstance(e, urllib.error.HTTPError):
        if e.code in (404, 410):
            return tr("Seite nicht gefunden (HTTP {0}). Die Adresse existiert vermutlich nicht.", e.code) + hint
        if e.code in (401, 403):
            return tr("Zugriff verweigert (HTTP {0}). Die Seite verlangt Anmeldung oder blockiert Abrufe; ggf. browser_open nutzen.", e.code)
        if e.code == 429:
            return tr("Zu viele Anfragen (HTTP 429). Später erneut versuchen.")
        return tr("Der Server antwortet mit Fehler HTTP {0}.", e.code)
    reason = getattr(e, "reason", e)
    if isinstance(reason, (ssl.SSLCertVerificationError, ssl.SSLError)):
        return tr("Sichere Verbindung zu {0} nicht möglich (Zertifikat oder TLS fehlerhaft). Die Seite ist falsch eingerichtet oder die Adresse ist falsch.", urllib.parse.urlsplit(url).hostname or url) + hint
    if isinstance(reason, socket.gaierror):
        return tr("Der Rechnername {0} lässt sich nicht auflösen. Die Adresse existiert vermutlich nicht.", urllib.parse.urlsplit(url).hostname or url) + hint
    if isinstance(reason, (TimeoutError, socket.timeout)):
        return tr("Zeitüberschreitung: {0} antwortet nicht.", urllib.parse.urlsplit(url).hostname or url)
    return tr("Abruf fehlgeschlagen: {0}", str(reason)[:200])


def fetch(url: str) -> str:
    check_url(url)
    limit = int(store.get()["websearch"]["fetch_chars"])
    # Kein Proxy aus der Umgebung (er würde die Adressprüfung umgehen); jede Verbindung prüft ihre Zieladresse selbst.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _PinnedHTTP, _PinnedHTTPS, _Redirect)
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "text/html,text/plain,*/*"})
    try:
        with opener.open(req, timeout=25) as r:
            ctype = r.headers.get("Content-Type", "")
            raw = r.read(3_000_000)
            text = raw.decode(r.headers.get_content_charset() or "utf-8", "replace")
    except ValueError:
        raise
    except Exception as e:
        raise RuntimeError(_fetch_error(e, url)) from None
    if "html" in ctype or text.lstrip().lower().startswith(("<!doctype", "<html")):
        p = _Text()
        p.feed(text)
        text = "".join(p.parts)
    text = re.sub(r"[ \t\r\f\v]+", " ", text)
    text = re.sub(r"\n\s*\n+", "\n\n", text).strip()
    return text[:limit] + ("\n" + tr("[… gekürzt]") if len(text) > limit else "")
