"""Browser-Prozess für das Browser-Werkzeug der Agenten (läuft getrennt von LokalAgent, mit Playwright).

Eigenständig, ohne Importe aus LokalAgent. Der Hauptprozess spricht über Zeilen mit JSON: eine Anfrage je Zeile auf stdin,
eine Antwort je Zeile auf stdout. Alles andere (Warnungen, Fehler) geht auf stderr.

Modus „agent“: Der Browser wird vom Agenten bedient. Seitenwechsel auf nicht freigegebene Adressen werden blockiert, Downloads
und file:-Adressen gibt es nie, in Passwortfelder wird nie getippt.
Modus „manual“: Sichtbares Fenster ohne Beschränkung, damit sich der Nutzer anmelden kann. Der Prozess endet mit dem Fenster.
"""

import difflib
import argparse
import json
import os
import re
import sys
import threading
import traceback
from urllib.parse import unquote, urljoin, urlparse, urlsplit

OUT = sys.stdout
sys.stdout = sys.stderr          # versehentliche print-Aufrufe dürfen das Protokoll nicht stören

# Alle sichtbaren, bedienbaren Elemente nummerieren. Die Nummer steht als Attribut am Element und gilt bis zur nächsten Ansicht.
SNAPSHOT_JS = r"""
([start, query]) => {
  const sel = 'a[href],button,input,select,textarea,summary,[role=button],[role=link],[role=tab],[role=menuitem],[role=checkbox],[role=radio],[role=option],[role=switch],[onclick]';
  const vis = (e) => { const r = e.getBoundingClientRect(); const s = getComputedStyle(e); return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none'; };
  document.querySelectorAll('[data-la-id]').forEach((e) => e.removeAttribute('data-la-id'));
  const q = (query || '').toLowerCase();
  const main = document.querySelector('main,[role=main],article');
  let cand = [...document.querySelectorAll(sel)].filter((e) => vis(e) && !e.disabled && e.type !== 'hidden');
  const describe = (e) => {
    const tag = e.tagName.toLowerCase(), type = (e.getAttribute('type') || '').toLowerCase();
    const lab = e.labels && e.labels[0] ? e.labels[0].innerText : '';
    const label = (e.getAttribute('aria-label') || lab || e.innerText || e.getAttribute('placeholder') || e.getAttribute('title') || e.getAttribute('alt') || e.name || e.id || '')
      .trim().replace(/\s+/g, ' ').slice(0, 90);
    return { e, tag, type, label, href: tag === 'a' ? e.href : '' };
  };
  let ds = cand.map(describe);
  if (q) ds = ds.filter((d) => (d.label + ' ' + d.href).toLowerCase().includes(q));
  else if (main) ds = ds.filter((d) => main.contains(d.e)).concat(ds.filter((d) => !main.contains(d.e)));   // Hauptinhalt zuerst, Navigation danach
  const total = ds.length;
  ds = ds.slice(0, q ? 80 : 150);
  let n = start; const els = [];
  for (const d of ds) {
    const e = d.e; n++; e.setAttribute('data-la-id', String(n));
    const secret = d.type === 'password' || /password|one-time-code|cc-/.test(e.getAttribute('autocomplete') || '');
    let value = '';
    if (d.tag === 'input' || d.tag === 'textarea') value = secret ? '' : String(e.value || '').slice(0, 60);
    if (d.tag === 'select') value = (e.selectedOptions[0] ? e.selectedOptions[0].text : '').slice(0, 60);
    const checked = (d.type === 'checkbox' || d.type === 'radio') ? !!e.checked : null;
    els.push({ id: n, tag: d.tag, type: d.type, label: d.label, value, secret, checked, href: d.href });
  }
  const text = (document.body ? document.body.innerText : '') || '';
  return { title: document.title, url: location.href, text, els, more: total - els.length };
}
"""

BAD_EXT = {".exe", ".msi", ".bat", ".cmd", ".com", ".scr", ".pif", ".ps1", ".psm1", ".vbs", ".vbe", ".js", ".jse", ".wsf", ".wsh",
           ".lnk", ".jar", ".dll", ".reg", ".hta", ".cpl", ".msc", ".appx", ".msix", ".sh", ".app", ".dmg", ".apk",
           ".bash", ".zsh", ".command", ".pkg", ".deb", ".rpm", ".appimage", ".run", ".bin", ".py", ".pl", ".rb", ".desktop"}
RESERVED = {"CON", "PRN", "AUX", "NUL"} | {"COM%d" % i for i in range(1, 10)} | {"LPT%d" % i for i in range(1, 10)}
MAX_DOWNLOAD = 100 * 1024 * 1024
MAX_OVERRIDE = 2 * 1024 * 1024 * 1024       # mit ausdrücklicher Freigabe des Nutzers (override="size")
OVERRIDES = ("size", "host", "html")


HINT_SIZE = ("Die Datei ist größer als %d MB. Nur mit ausdrücklicher Freigabe des Nutzers: browser_download erneut aufrufen mit "
             "override=\"size\" (der Nutzer wird dann mit Warnung gefragt, Grenze 2 GB).")
HINT_HOST = ("Adresse nicht freigegeben: %s. Nur mit ausdrücklicher Freigabe des Nutzers: browser_download erneut aufrufen mit "
             "override=\"host\" (der Nutzer wird dann mit Warnung gefragt).")
HINT_HTML = ("Statt einer Datei kam eine Webseite (vermutlich ist die Anmeldung abgelaufen oder der Link braucht einen Klick). "
             "Nur mit ausdrücklicher Freigabe des Nutzers: browser_download erneut aufrufen mit override=\"html\" "
             "(der Nutzer wird dann mit Warnung gefragt).")


def safe_name(name: str) -> str:
    """Dateiname ohne Pfad, ohne Sonderzeichen, ohne Windows-Gerätenamen."""
    name = os.path.basename(unquote(str(name or "")).replace("\\", "/"))
    name = re.sub(r'[<>:"|?*\x00-\x1f]', "_", name).strip(" .")[:120] or "download"
    if os.path.splitext(name)[0].upper() in RESERVED:
        name = "_" + name
    return name


def unique_path(folder: str, name: str) -> str:
    base, ext = os.path.splitext(name)
    path, i = os.path.join(folder, name), 1
    while os.path.exists(path):
        i += 1
        path = os.path.join(folder, "%s (%d)%s" % (base, i, ext))
    return path


def disposition_name(header: str) -> str:
    m = re.search(r"filename\*\s*=\s*[\w-]*'[^']*'([^;]+)", header or "", re.I) or re.search(r'filename\s*=\s*"?([^";]+)"?', header or "", re.I)
    return m.group(1).strip() if m else ""


def host_ok(host: str, allow) -> bool:
    host = (host or "").lower().strip(".")
    for a in allow:
        a = a.lower().strip().strip(".")
        if a == "*" or host == a or host.endswith("." + a):
            return True
    return False


def same_page(before, url, text) -> bool:
    """Gleiche Seite mit anderen Angaben in der Adresse (Filter, Sortierung, Seitenwahl), aber fast unveränderter Anfang:
    Dann hat die Änderung vermutlich nicht gewirkt. before ist (Adresse, Text) der vorigen Seite."""
    if not before:
        return False
    old, new = urlsplit(before[0]), urlsplit(url)
    if old[:3] != new[:3] or old.query == new.query:
        return False
    a, b = before[1].split("\n"), text.split("\n")
    return len(b) >= 30 and difflib.SequenceMatcher(None, a, b, autojunk=False).ratio() >= 0.97


class Worker:
    last = None

    def _compare(self, snap):
        """Nach Öffnen oder Klicken: mit der vorigen Seite vergleichen und diese merken."""
        snap["unchanged"] = same_page(self.last, snap.get("url", ""), snap.get("text", ""))
        self.last = (snap.get("url", ""), snap.get("text", ""))
        return snap

    def __init__(self, ns):
        from playwright.sync_api import sync_playwright
        self.ns = ns
        self.pw = sync_playwright().start()
        kw = dict(headless=ns.headless, accept_downloads=True, viewport={"width": 1280, "height": 860},
                  args=["--no-first-run", "--no-default-browser-check", "--disable-features=Translate"])
        if ns.channel:
            kw["channel"] = ns.channel
        elif ns.exe:
            kw["executable_path"] = ns.exe      # Chromium, Brave, Vivaldi …: der installierte Browser, kein Download
        self.ctx = self.pw.chromium.launch_persistent_context(ns.profile, **kw)
        self.ctx.set_default_timeout(20000)
        self.ctx.set_default_navigation_timeout(30000)
        self.allow = []
        self.approved = []
        self.blocked = []
        self.frames = {}                 # Element-Nummer -> Frame
        self.page = self.ctx.pages[0] if self.ctx.pages else self.ctx.new_page()
        self.closed = threading.Event()
        self.want_download = False
        for pg in self.ctx.pages:
            pg.on("download", self._on_download)
        self.ctx.on("page", self._new_page)
        self.ctx.on("close", lambda *_: self.closed.set())
        if ns.mode == "agent":
            self.ctx.route("**/*", self._route)

    def _on_download(self, d):
        """Downloads gibt es nur über browser_download; alles andere (Klick auf Link, Skript der Seite) wird verworfen."""
        if not self.want_download:
            try:
                d.cancel()
            except Exception:      # noqa: BLE001
                pass

    def _new_page(self, page):
        page.on("download", self._on_download)
        self.page = page          # Neues Fenster oder neuer Reiter (zum Beispiel durch einen Link): ab jetzt dort weiterarbeiten

    def _route(self, route, request):
        try:
            if request.is_navigation_request():
                u = urlparse(request.url)
                if u.scheme in ("http", "https"):
                    if not host_ok(u.hostname, self.allow + self.approved):
                        self.blocked.append(u.hostname or request.url)
                        return route.abort("blockedbyclient")
                elif request.url != "about:blank":
                    self.blocked.append(request.url[:60])
                    return route.abort("blockedbyclient")
            route.continue_()
        except Exception:      # noqa: BLE001  (Seite schon geschlossen)
            try:
                route.abort()
            except Exception:      # noqa: BLE001
                pass

    # ---------------------------------------------------------------- Ansicht
    def snapshot(self, offset=0, limit=5000, query=''):
        pg = self.page
        try:
            pg.wait_for_load_state("domcontentloaded", timeout=8000)
        except Exception:      # noqa: BLE001
            pass
        try:
            pg.wait_for_load_state("networkidle", timeout=2500)
        except Exception:      # noqa: BLE001
            pass
        self.frames = {}
        els, texts, main = [], [], None
        for fr in pg.frames:
            try:
                if fr != pg.main_frame and (fr.url in ("", "about:blank") or fr.is_detached()):
                    continue
                snap = fr.evaluate(SNAPSHOT_JS, [len(els), query])
            except Exception:      # noqa: BLE001  (Frame verschwunden oder gesperrt)
                continue
            if fr == pg.main_frame:
                main = snap
                texts.insert(0, snap["text"])
            elif snap["text"].strip():
                texts.append(snap["text"])
            for e in snap["els"]:
                self.frames[e["id"]] = fr
                els.append(e)
        if main is None:
            return {"title": "", "url": pg.url, "text": "", "total": 0, "els": els, "blocked": self._take_blocked()}
        text = "\n".join(t for t in texts if t.strip())
        text = "\n".join(line.strip() for line in text.splitlines() if line.strip())
        total = len(text)
        return {"title": main["title"], "url": main["url"], "text": text[offset:offset + limit], "total": total,
                "offset": offset, "els": els, "more": (main or {}).get("more", 0), "query": query, "blocked": self._take_blocked()}

    def _take_blocked(self):
        b, self.blocked = self.blocked, []
        return sorted(set(b))

    def _settle(self):
        try:
            self.page.wait_for_timeout(400)
        except Exception:      # noqa: BLE001
            pass

    def _ensure_page(self):
        """Hat der Nutzer den Tab geschlossen, wird ein anderer genommen oder ein neuer geöffnet."""
        try:
            if not self.page.is_closed():
                return
        except Exception:      # noqa: BLE001
            pass
        pages = [p for p in self.ctx.pages if not p.is_closed()]
        self.page = pages[-1] if pages else self.ctx.new_page()
        self.frames = {}

    def _click(self, el):
        """Normal klicken; wenn etwas verdeckt (Banner, Overlay), per Skript direkt am Element."""
        try:
            el.click(timeout=4000)
            return
        except Exception as first:      # noqa: BLE001
            if "closed" in str(first):
                raise
        el.evaluate("e => e.click()")

    # ---------------------------------------------------------------- Download
    def _may(self, host):
        return host_ok(host, self.allow + self.approved)

    def _check_file(self, name):
        ext = os.path.splitext(name)[1].lower()
        if ext in BAD_EXT:
            raise ValueError("Programme und Skripte (%s) lädt der Agent nie herunter." % ext)

    def download(self, req):
        el = self._element(req["id"])
        dest = str(req["dest"])
        os.makedirs(dest, exist_ok=True)
        want = str(req.get("filename") or "")
        ov = req.get("override") if req.get("override") in OVERRIDES else ""
        limit = MAX_OVERRIDE if ov == "size" else MAX_DOWNLOAD
        href = el.evaluate("e => { const a = e.closest('a'); return a ? a.href : ''; }")
        if href:
            return self._fetch(href, dest, want, ov)
        self.want_download = True            # Schaltfläche, die eine Datei auslöst
        try:
            with self.page.expect_download(timeout=15000) as di:
                self._click(el)
            d = di.value
        finally:
            self.want_download = False
        host = urlparse(d.url).hostname or ""
        if ov != "host" and not self._may(host):
            d.delete()
            raise ValueError(HINT_HOST % host)
        name = safe_name(want or d.suggested_filename)
        self._check_file(name)
        path = unique_path(dest, name)
        d.save_as(path)
        size = os.path.getsize(path)
        if size > limit:
            os.remove(path)
            raise ValueError(HINT_SIZE % (limit // 1048576))
        return {"path": path, "size": size, "url": d.url}

    def _fetch(self, href, dest, want, ov=""):
        """Link direkt laden und in Stücken auf die Platte schreiben (nichts liegt ganz im Arbeitsspeicher), mit den Cookies des
        Browsers (PDFs gingen sonst im Betrachter auf). Jede Weiterleitung wird geprüft. Lehnt der Server diesen Abruf ab oder
        scheitert er technisch, wird der Link über die Netzwerkschicht des Browsers geladen (_fetch_buffered)."""
        import urllib.error
        import urllib.request
        limit = MAX_OVERRIDE if ov == "size" else MAX_DOWNLOAD

        class NoRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, *a, **k):
                return None
        opener = urllib.request.build_opener(NoRedirect)
        try:
            ua = self.page.evaluate("navigator.userAgent")
            referer = self.page.url
        except Exception:      # noqa: BLE001
            ua, referer = "Mozilla/5.0", ""
        url, r = href, None
        for _ in range(6):
            u = urlparse(url)
            if u.scheme not in ("http", "https"):
                raise ValueError("Nur http- und https-Adressen sind erlaubt.")
            if ov != "host" and not self._may(u.hostname or ""):
                raise ValueError(HINT_HOST % (u.hostname or url))
            hdr = {"User-Agent": ua, "Accept": "*/*"}
            if referer.startswith("http"):
                hdr["Referer"] = referer
            try:
                cookies = self.ctx.cookies(url)
            except Exception:      # noqa: BLE001
                cookies = []
            if cookies:
                hdr["Cookie"] = "; ".join("%s=%s" % (c["name"], c["value"]) for c in cookies)
            try:
                r = opener.open(urllib.request.Request(url, headers=hdr), timeout=60)
            except urllib.error.HTTPError as e:
                loc = e.headers.get("Location") if e.headers else None
                e.close()
                if e.code in (301, 302, 303, 307, 308) and loc:
                    url = urljoin(url, loc)
                    continue
                return self._fetch_buffered(href, dest, want, ov)
            except Exception:      # noqa: BLE001  (TLS, Proxy, Zeitüberschreitung …)
                return self._fetch_buffered(href, dest, want, ov)
            break
        else:
            raise ValueError("Zu viele Weiterleitungen.")
        with r:
            if int(r.headers.get("Content-Length") or 0) > limit:
                raise ValueError(HINT_SIZE % (limit // 1048576))
            ctype = (r.headers.get("Content-Type") or "").lower()
            name = safe_name(want or disposition_name(r.headers.get("Content-Disposition", "")) or os.path.basename(urlparse(url).path))
            if ov != "html" and "text/html" in ctype and not name.lower().endswith((".htm", ".html")):
                raise ValueError(HINT_HTML)
            if "." not in name and "pdf" in ctype:
                name += ".pdf"
            self._check_file(name)
            path = unique_path(dest, name)
            part, size = path + ".part", 0
            try:
                with open(part, "wb") as f:
                    while True:
                        chunk = r.read(1 << 20)
                        if not chunk:
                            break
                        size += len(chunk)
                        if size > limit:
                            raise ValueError(HINT_SIZE % (limit // 1048576))
                        f.write(chunk)
                os.replace(part, path)
            finally:
                if os.path.exists(part):
                    os.remove(part)
        return {"path": path, "size": size, "url": url}

    def _fetch_buffered(self, href, dest, want, ov=""):
        """Ersatzweg über die Netzwerkschicht des Browsers: Die Antwort liegt dabei ganz im Arbeitsspeicher, deshalb höchstens 200 MB."""
        url = href
        for _ in range(6):
            u = urlparse(url)
            if u.scheme not in ("http", "https"):
                raise ValueError("Nur http- und https-Adressen sind erlaubt.")
            if ov != "host" and not self._may(u.hostname or ""):
                raise ValueError(HINT_HOST % (u.hostname or url))
            r = self.ctx.request.get(url, max_redirects=0, timeout=60000)
            if r.status in (301, 302, 303, 307, 308) and r.headers.get("location"):
                url = urljoin(url, r.headers["location"])
                continue
            break
        else:
            raise ValueError("Zu viele Weiterleitungen.")
        if not r.ok:
            raise ValueError("Der Server antwortet mit Status %d." % r.status)
        limit = min(MAX_OVERRIDE, 200 * 1024 * 1024) if ov == "size" else MAX_DOWNLOAD
        if int(r.headers.get("content-length") or 0) > limit:
            raise ValueError(HINT_SIZE % (limit // 1048576))
        body = r.body()
        if len(body) > limit:
            raise ValueError(HINT_SIZE % (limit // 1048576))
        name = safe_name(want or disposition_name(r.headers.get("content-disposition", "")) or os.path.basename(urlparse(url).path))
        ctype = (r.headers.get("content-type") or "").lower()
        if ov != "html" and "text/html" in ctype and not name.lower().endswith((".htm", ".html")):
            raise ValueError(HINT_HTML)
        if "." not in name and "pdf" in ctype:
            name += ".pdf"
        self._check_file(name)
        path = unique_path(dest, name)
        with open(path, "wb") as f:
            f.write(body)
        return {"path": path, "size": len(body), "url": url}

    def _element(self, eid):
        fr = self.frames.get(int(eid))
        if fr is None:
            raise ValueError("Element [%s] gibt es nicht (mehr). Erst browser_read aufrufen, dann die aktuelle Nummer nehmen." % eid)
        return fr.locator('[data-la-id="%d"]' % int(eid)).first

    def user_input(self, req):
        pg, kind = self.page, req.get("kind")
        x, y = float(req.get("x") or 0), float(req.get("y") or 0)
        if kind == "click":
            pg.mouse.click(x, y, button=req.get("button") if req.get("button") in ("left", "right", "middle") else "left",
                           click_count=max(1, min(3, int(req.get("count") or 1))))
        elif kind == "move":
            pg.mouse.move(x, y)
        elif kind == "wheel":
            pg.mouse.move(x, y)
            pg.mouse.wheel(float(req.get("dx") or 0), float(req.get("dy") or 0))
        elif kind == "key":
            pg.keyboard.press(str(req.get("key") or "")[:40])
        elif kind == "text":
            txt = str(req.get("text") or "")[:2000]
            if req.get("paste"):
                pg.keyboard.insert_text(txt)
            else:
                pg.keyboard.type(txt)
        else:
            raise ValueError("Unbekannte Eingabe: %s" % kind)
        pg.wait_for_timeout(120)
        return {}

    def _authed(self) -> bool:
        """Hat das Profil Cookies für die aktuelle Seite? Dann kann sie Inhalte eines angemeldeten Kontos zeigen (Datenabfluss-Schutz)."""
        try:
            return bool(self.ctx.cookies(self.page.url))
        except Exception:      # noqa: BLE001
            return False

    # ---------------------------------------------------------------- Aktionen
    def op(self, req):
        name = req.get("op")
        if name == "policy":
            self.allow = [str(x) for x in req.get("allow") or []]
            self.approved = [str(x) for x in req.get("approved") or []]
            return {}
        self._ensure_page()
        if name == "open":
            self.page.goto(str(req["url"]), wait_until="domcontentloaded")
            self._settle()
            return dict(self._compare(self.snapshot()), authed=self._authed())
        if name == "read":
            return dict(self.snapshot(int(req.get("offset") or 0), query=str(req.get("find") or "").strip()[:80]), authed=self._authed())
        if name == "click":
            el = self._element(req["id"])
            n_pages = len(self.ctx.pages)
            self._click(el)
            self._settle()
            if len(self.ctx.pages) > n_pages:
                self.page = self.ctx.pages[-1]
            return self._compare(self.snapshot())
        if name == "download":
            return self.download(req)
        if name == "type":
            el = self._element(req["id"])
            info = el.evaluate("""e => ({tag: e.tagName.toLowerCase(), type: (e.getAttribute('type') || '').toLowerCase(),
                                          ac: e.getAttribute('autocomplete') || '',
                                          editable: e.isContentEditable || ['input', 'textarea'].includes(e.tagName.toLowerCase())})""")
            if info["type"] == "password" or any(k in info["ac"] for k in ("password", "one-time-code", "cc-")):
                raise ValueError("In Passwort- und Zahlungsfelder tippt der Agent nie. Das macht der Nutzer selbst im Browserfenster.")
            text = str(req.get("text", ""))
            if info["tag"] == "select":
                try:
                    el.select_option(label=text)
                except Exception:      # noqa: BLE001
                    el.select_option(value=text)
            elif info["type"] in ("checkbox", "radio"):
                el.set_checked(text.strip().lower() not in ("0", "false", "nein", "aus", ""))
            elif info["editable"]:
                el.fill(text)
            else:      # kein Eingabefeld (zum Beispiel ein Menüpunkt): anklicken und tippen
                self._click(el)
                self.page.keyboard.type(text)
            if req.get("submit"):
                el.press("Enter")
            self._settle()
            return self.snapshot()
        if name == "back":
            self.page.go_back(wait_until="domcontentloaded")
            self._settle()
            return self.snapshot()
        if name == "shot":             # Live-Ansicht in LokalAgent: Bild der Seite (nur für die Oberfläche, nie für das Modell)
            import base64
            try:                       # Seitengröße an das Fenster der Ansicht anpassen, damit die Seite es ausfüllt
                w, h = int(req.get("w") or 0), int(req.get("h") or 0)
                cur = self.page.viewport_size or {"width": 0, "height": 0}
                if w and h:
                    w, h = max(320, min(w, 1920)), max(240, min(h, 1400))
                    if abs(cur["width"] - w) > 16 or abs(cur["height"] - h) > 16:
                        self.page.set_viewport_size({"width": w, "height": h})
            except (TypeError, ValueError):
                pass
            png = self.page.screenshot(type="jpeg", quality=60, timeout=8000)
            vp = self.page.viewport_size or {"width": 1280, "height": 860}
            return {"img": base64.b64encode(png).decode("ascii"), "w": vp["width"], "h": vp["height"],
                    "url": self.page.url, "title": self.page.title()}
        if name == "input":            # Eingaben des Nutzers aus der Live-Ansicht (Maus, Tastatur)
            return self.user_input(req)
        if name == "front":            # Anmeldung durch den Nutzer: Fenster nach vorn, es gilt allow=["*"] aus der Richtlinie
            self.page.bring_to_front()
            return {}
        if name == "blank":            # Seite weglegen; der Browser bleibt offen, damit Anmeldungen (Sitzungs-Cookies) erhalten bleiben
            self.page.goto("about:blank")
            return {}
        if name == "close":
            self.closed.set()
            return {}
        raise ValueError("Unbekannte Anfrage: %s" % name)

    def shutdown(self):
        try:
            self.ctx.close()
        except Exception:      # noqa: BLE001
            pass
        try:
            self.pw.stop()
        except Exception:      # noqa: BLE001
            pass


def send(obj):
    # Nur ASCII auf der Leitung: Unter Windows ist die Standardkodierung von stdout/stdin (cp1252) und kennt zum Beispiel das schmale
    # Leerzeichen U+202F nicht, das auf vielen Webseiten steht. Das Programm wäre sonst beim Antworten abgestürzt.
    OUT.write(json.dumps(obj, ensure_ascii=True) + "\n")
    OUT.flush()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--profile", required=True)
    ap.add_argument("--channel", default="")
    ap.add_argument("--exe", default="")
    ap.add_argument("--mode", choices=("agent", "manual"), default="agent")
    ap.add_argument("--headless", action="store_true")
    ns = ap.parse_args()
    try:
        w = Worker(ns)
    except Exception as e:      # noqa: BLE001
        send({"ready": False, "error": "%s: %s" % (type(e).__name__, e)})
        return 1
    send({"ready": True})
    if ns.mode == "manual":
        try:
            w.ctx.wait_for_event("close", timeout=0)          # bis der Nutzer das Fenster schließt
        except Exception:      # noqa: BLE001
            pass
        w.shutdown()
        return 0
    # Playwrights sync-Schnittstelle gehört dem Thread, der sie gestartet hat: Anfragen deshalb hier im Hauptthread bearbeiten.
    # Während des Wartens müssen Playwrights Ereignisse weiterlaufen, sonst bleiben die abgefangenen Seitenanfragen
    # (context.route) unbeantwortet und das Fenster hängt, wenn der Nutzer sich selbst anmeldet. Deshalb liest ein
    # Hilfsthread stdin, und der Hauptthread wartet in kurzen Schlägen über Playwright.
    import queue
    import threading
    import time
    inbox = queue.Queue()

    def _reader():
        for ln in sys.stdin:
            inbox.put(ln)
        inbox.put(None)
    threading.Thread(target=_reader, daemon=True).start()
    w.ctx.on("close", lambda *_: w.closed.set())
    while not w.closed.is_set():
        try:
            line = inbox.get_nowait()
        except queue.Empty:
            try:
                w._ensure_page()
                w.page.wait_for_timeout(100)
            except Exception:      # noqa: BLE001
                time.sleep(0.1)
            continue
        if line is None:
            break
        line = line.strip()
        if not line:
            continue
        rid = None
        try:
            req = json.loads(line)
            rid = req.get("rid")
            send({"rid": rid, "ok": True, "result": w.op(req)})
        except Exception as e:      # noqa: BLE001
            msg = str(e).strip().splitlines()[0] if str(e).strip() else type(e).__name__
            send({"rid": rid, "ok": False, "error": msg[:400]})
            traceback.print_exc()
    w.shutdown()
    return 0

if __name__ == "__main__":
    sys.exit(main())
