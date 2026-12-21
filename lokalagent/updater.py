"""Aktualisierungsskript: lädt die neueste Version von GitHub, prüft sie und tauscht die Programmdateien aus.

Aufruf:  python -m lokalagent.updater [--check] [--yes] [--status-file PFAD]
(unter Windows Aktualisieren.cmd, sonst aktualisieren.sh; in der Oberfläche der Knopf „Automatisch aktualisieren“)

Grundsätze:
- Nichts geschieht ohne Zustimmung. Ohne --yes zeigt das Skript zuerst, was es tun würde, und fragt:
  automatisch aktualisieren, von Hand aktualisieren (nur die Schritte anzeigen) oder jetzt nicht.
- Es gibt genau ein Ziel: das Repository in updates.py, über HTTPS. Weiterleitungen sind nur zu github.com
  und *.githubusercontent.com erlaubt (dort liegen die Dateien eines Releases).
- Vor dem Entpacken wird die SHA256-Prüfsumme gegen SHA256SUMS.txt desselben Releases geprüft. Das schützt vor
  beschädigten Downloads. Vor einem manipulierten Release schützt es nicht, denn beide Dateien liegen am selben Ort.
- Das Archiv wird nie blind entpackt: keine absoluten Pfade, kein „..“, keine Verweise, Größen und Anzahl begrenzt.
- Die alten Programmdateien werden gesichert (im Datenordner, nur die letzte Sicherung bleibt). Geht beim Austauschen
  etwas schief, werden sie zurückgespielt.
- Chats, Agenten, Einstellungen und Schlüssel liegen im Datenordner und werden nicht angefasst.
- Installationen mit Git (Ordner .git) werden nicht überschrieben: dort genügt „git pull“.
- Läuft das Programm schon, arbeitet es bis zum Neustart mit dem alten Code weiter.
"""
import argparse
import hashlib
import hmac
import io
import json
import os
import re
import shutil
import stat
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile

from . import __version__, store, updates
from .i18n import tr

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE = "https://github.com/%s/%s/releases/download/" % (updates.OWNER, updates.REPO)
MAX_ZIP = 60 * 1024 * 1024               # größer darf das Archiv nicht sein (aktuell etwa 6 MB)
MAX_UNPACKED = 250 * 1024 * 1024
MAX_FILES = 5000
TIMEOUT = 30
TOP = "LokalAgent/"                      # oberster Ordner im Archiv (siehe tools/build_release.py)
KEEP = {".git", "_intern", "dist", "CLAUDE.md", "__pycache__"}      # wird nie überschrieben und nie gelöscht
BACKUP_DIR = os.path.join(store.APPDIR, "update-backup")


class UpdateError(Exception):
    """Fehler mit einem Text, den der Nutzer lesen darf."""


# ---------------------------------------------------------------- Status und Ausgabe

class Status:
    """Schreibt den Fortschritt in eine Datei, die die Oberfläche abfragt (atomar, damit nie halbe Dateien gelesen werden)."""

    def __init__(self, path: str = ""):
        self.path = path

    def set(self, state: str, message: str, **extra) -> None:
        _say(message)
        if not self.path:
            return
        try:
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(dict(extra, state=state, message=message, ts=int(time.time())), f, ensure_ascii=False)
            os.replace(tmp, self.path)
        except OSError:
            pass


def _say(text: str) -> None:
    try:
        if sys.stdout is not None:
            print(text, flush=True)
    except (OSError, ValueError):
        pass


def read_status(path: str) -> dict:
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {"state": "idle"}
    except (OSError, ValueError):
        return {"state": "idle"}


def is_running(path: str, now=None) -> bool:
    """Läuft gerade eine Aktualisierung? Ein Stand, der älter als zehn Minuten ist, gilt als abgebrochen."""
    d = read_status(path)
    return d.get("state") in ("starting", "running") and (now or time.time()) - float(d.get("ts") or 0) < 600


def is_git_install(root: str = ROOT) -> bool:
    return os.path.exists(os.path.join(root, ".git"))


# ---------------------------------------------------------------- Herunterladen und Prüfen

def _host_ok(url: str) -> bool:
    p = urllib.parse.urlparse(url)
    h = p.hostname or ""
    return p.scheme == "https" and (h == "github.com" or h.endswith(".githubusercontent.com"))


class _Redirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not _host_ok(newurl):
            raise urllib.error.URLError("Weiterleitung abgelehnt")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _get(url: str, limit: int) -> bytes:
    """Holt eine Datei mit Größenbegrenzung. Wirft UpdateError bei jedem Fehler."""
    if not _host_ok(url):
        raise UpdateError(tr("Unerlaubte Adresse für die Aktualisierung."))
    req = urllib.request.Request(url, headers={"User-Agent": "LokalAgent/" + __version__})
    try:
        with urllib.request.build_opener(_Redirect).open(req, timeout=TIMEOUT) as r:
            raw = r.read(limit + 1)
    except urllib.error.HTTPError as e:
        raise UpdateError(tr("Download fehlgeschlagen (HTTP {0}).", e.code))
    except (urllib.error.URLError, OSError, ValueError) as e:
        raise UpdateError(tr("Download fehlgeschlagen: {0}", type(e).__name__))
    if len(raw) > limit:
        raise UpdateError(tr("Die Datei ist größer als erlaubt."))
    return raw


def parse_sums(text: str, name: str) -> str:
    """Liest den SHA256-Wert für genau diese Datei aus SHA256SUMS.txt ('<64 Hexzeichen>  <Name>')."""
    for line in text.splitlines():
        m = re.fullmatch(r"([0-9a-fA-F]{64}) [ *]?(\S+)", line.strip())
        if m and m.group(2) == name:
            return m.group(1).lower()
    return ""


def download_release(version: str, status: Status) -> bytes:
    """Lädt das Archiv und prüft die Prüfsumme. Gibt die Bytes erst nach erfolgreicher Prüfung zurück."""
    if not updates.parse(version):
        raise UpdateError(tr("Unleserliche Versionsnummer."))
    name = "LokalAgent-%s.zip" % version
    folder = "%sv%s/" % (BASE, version)
    status.set("running", tr("Lade die Prüfsumme …"), step=1)
    want = parse_sums(_get(folder + "SHA256SUMS.txt", 8192).decode("utf-8", "replace"), name)
    if not want:
        raise UpdateError(tr("In SHA256SUMS.txt steht keine Prüfsumme für {0}.", name))
    status.set("running", tr("Lade {0} …", name), step=2)
    data = _get(folder + name, MAX_ZIP)
    status.set("running", tr("Prüfe die Prüfsumme (SHA256) …"), step=3)
    if not hmac.compare_digest(hashlib.sha256(data).hexdigest(), want):
        raise UpdateError(tr("Die Prüfsumme stimmt nicht. Die Datei wurde nicht verwendet."))
    return data


def unpack(data: bytes, dest: str) -> str:
    """Entpackt das Archiv sicher nach dest und gibt den Ordner mit dem Programm zurück."""
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile:
        raise UpdateError(tr("Das Archiv ist beschädigt."))
    infos = z.infolist()
    if not infos or len(infos) > MAX_FILES or sum(i.file_size for i in infos) > MAX_UNPACKED:
        raise UpdateError(tr("Das Archiv hat einen unerwarteten Umfang."))
    root = os.path.realpath(dest)
    for i in infos:
        n = i.filename
        parts = n.split("/")
        if (not n.startswith(TOP) or n.startswith("/") or "\\" in n or ":" in n or ".." in parts
                or stat.S_ISLNK(i.external_attr >> 16)):
            raise UpdateError(tr("Unsicherer Pfad im Archiv: {0}", n[:80]))
        target = os.path.realpath(os.path.join(dest, n))
        if target != root and not target.startswith(root + os.sep):
            raise UpdateError(tr("Unsicherer Pfad im Archiv: {0}", n[:80]))
    for i in infos:
        target = os.path.join(dest, i.filename)
        if i.is_dir():
            os.makedirs(target, exist_ok=True)
            continue
        os.makedirs(os.path.dirname(target), exist_ok=True)
        with z.open(i) as src, open(target, "wb") as out:
            shutil.copyfileobj(src, out)
        mode = (i.external_attr >> 16) & 0o777
        if mode & 0o100:
            os.chmod(target, 0o755)
    return os.path.join(dest, TOP.rstrip("/"))


def check_layout(tree: str, version: str) -> None:
    """Passt der Inhalt zur versprochenen Version? Verhindert, dass ein falsches Archiv das Programm zerstört."""
    try:
        with open(os.path.join(tree, "lokalagent", "__init__.py"), encoding="utf-8") as f:
            text = f.read()
    except OSError:
        raise UpdateError(tr("Im Archiv fehlt das Programm."))
    m = re.search(r'__version__\s*=\s*"([^"]+)"', text)
    if not m or m.group(1) != version:
        raise UpdateError(tr("Die Version im Archiv ({0}) passt nicht zur angekündigten ({1}).", m.group(1) if m else "?", version))
    for must in ("lokalagent/__main__.py", "lokalagent/app.py", "start.cmd", "start.sh"):
        if not os.path.isfile(os.path.join(tree, must)):
            raise UpdateError(tr("Im Archiv fehlt {0}.", must))


# ---------------------------------------------------------------- Austauschen mit Sicherung

def _files(folder: str) -> list:
    out = []
    for r, dirs, fs in os.walk(folder):
        dirs[:] = [d for d in dirs if d != "__pycache__"]
        out += [os.path.relpath(os.path.join(r, f), folder) for f in fs]
    return out


def _copy(src: str, dst: str) -> None:
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    shutil.copy2(src, dst)


def apply(tree: str, root: str, backup: str) -> None:
    """Sichert die Dateien, die ersetzt werden, und tauscht sie aus. Bei einem Fehler wird alles zurückgespielt.
    Ordner des Programms (zum Beispiel lokalagent/) werden gleichgezogen: alte Dateien, die es nicht mehr gibt, entfallen.
    Eigene Dateien im Programmordner (ohne Gegenstück im Archiv) bleiben liegen."""
    if os.path.isdir(backup):
        shutil.rmtree(backup)
    os.makedirs(backup)
    names = sorted(n for n in os.listdir(tree) if n not in KEEP)
    touched, created = [], []            # touched: gesicherte Dateien, created: neu angelegte (für das Zurückrollen)
    try:
        for n in names:
            new = os.path.join(tree, n)
            old = os.path.join(root, n)
            if os.path.isdir(new):
                new_files = set(_files(new))
                old_files = set(_files(old)) if os.path.isdir(old) else set()
                for rel in sorted(old_files):                           # sichern, dann Überholtes löschen
                    _copy(os.path.join(old, rel), os.path.join(backup, n, rel))
                    touched.append(os.path.join(n, rel))
                for rel in sorted(old_files - new_files):
                    os.remove(os.path.join(old, rel))
                for rel in sorted(new_files):
                    if rel not in old_files:
                        created.append(os.path.join(n, rel))
                    _copy(os.path.join(new, rel), os.path.join(old, rel))
            else:
                if os.path.isfile(old):
                    _copy(old, os.path.join(backup, n))
                    touched.append(n)
                else:
                    created.append(n)
                _copy(new, old)
    except Exception:
        for rel in created:
            try:
                os.remove(os.path.join(root, rel))
            except OSError:
                pass
        for rel in touched:
            try:
                _copy(os.path.join(backup, rel), os.path.join(root, rel))
            except OSError:
                pass
        raise


# ---------------------------------------------------------------- Ablauf

def latest() -> dict:
    """Fragt GitHub nach dem neuesten Release, ohne etwas in der Konfiguration zu ändern."""
    try:
        data = updates._fetch()
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return {}
        raise UpdateError(tr("Die Prüfung ist nicht gelungen (HTTP {0}).", e.code))
    except Exception as e:
        raise UpdateError(tr("Die Prüfung ist nicht gelungen (kein Netz?) ({0})", type(e).__name__))
    tag = str(data.get("tag_name") or "")
    if data.get("draft") or data.get("prerelease") or not updates.parse(tag):
        return {}
    return {"version": ".".join(str(x) for x in updates.parse(tag)), "notes": str(data.get("body") or "")[:updates.NOTES_MAX],
            "url": updates.safe_url(data.get("html_url"))}


def manual_steps(version: str, url: str) -> str:
    return "\n".join([
        tr("So aktualisierst du von Hand:"),
        tr("1. LokalAgent beenden."),
        tr("2. Von {0} die Dateien LokalAgent-{1}.zip und SHA256SUMS.txt laden.", url, version),
        tr("3. Die Prüfsumme der ZIP-Datei berechnen und mit SHA256SUMS.txt vergleichen (Windows: certutil -hashfile LokalAgent-{0}.zip SHA256).", version),
        tr("4. Das Archiv entpacken und den Inhalt über den alten Programmordner kopieren. Chats und Einstellungen liegen im Datenordner und bleiben."),
        tr("5. LokalAgent neu starten."),
    ])


def run(check_only: bool = False, yes: bool = False, status_path: str = "", root: str = ROOT, ask=input) -> int:
    """0 = fertig oder nichts zu tun, 1 = Fehler, 2 = Nutzer hat abgelehnt."""
    st = Status(status_path)
    try:
        st.set("running", tr("Suche nach einer neueren Version …"), step=0)
        info = latest()
        if not info or not updates.newer(info["version"]):
            st.set("done", tr("Du hast die neueste Version ({0}).", __version__), changed=False)
            return 0
        v = info["version"]
        if is_git_install(root):
            st.set("error", tr("Dieser Ordner ist eine Git-Installation. Aktualisiere dort mit „git pull“."))
            return 1
        _say(tr("Version {0} ist verfügbar (du hast {1}).", v, __version__))
        if info["notes"]:
            _say(info["notes"][:800])
        if check_only:
            st.set("done", tr("Version {0} ist verfügbar (du hast {1}).", v, __version__), changed=False, latest=v)
            return 0
        if not yes:
            _say("")
            _say(tr("Was möchtest du tun?"))
            _say("  1  " + tr("Automatisch aktualisieren (laden, Prüfsumme prüfen, alte Dateien sichern, austauschen)"))
            _say("  2  " + tr("Von Hand aktualisieren (nur die Schritte anzeigen)"))
            _say("  3  " + tr("Jetzt nicht aktualisieren"))
            choice = ""
            try:
                choice = ask(tr("Auswahl (1, 2 oder 3): ")).strip()
            except (EOFError, OSError):
                pass
            if choice == "2":
                _say(manual_steps(v, info["url"]))
                return 0
            if choice != "1":
                st.set("done", tr("Nichts geändert."), changed=False)
                return 2
        data = download_release(v, st)
        tmp = tempfile.mkdtemp(prefix="lokalagent-update-")
        try:
            st.set("running", tr("Entpacke und prüfe …"), step=4)
            tree = unpack(data, tmp)
            check_layout(tree, v)
            st.set("running", tr("Sichere die alten Dateien und tausche sie aus …"), step=5)
            backup = os.path.join(BACKUP_DIR, __version__)
            apply(tree, root, backup)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        store.audit("update_applied", von=__version__, nach=v)
        st.set("done", tr("Aktualisiert auf Version {0}. Beende LokalAgent und starte es neu, damit die neue Version läuft. Die alten Dateien liegen in {1}.", v, backup),
               changed=True, latest=v, backup=backup)
        return 0
    except UpdateError as e:
        st.set("error", str(e))
    except OSError as e:
        st.set("error", tr("Die Dateien konnten nicht ausgetauscht werden: {0}. Alles wurde zurückgespielt.", e.strerror or type(e).__name__))
    except Exception as e:                            # noqa: BLE001 - der Nutzer soll immer einen lesbaren Text bekommen
        st.set("error", tr("Unerwarteter Fehler: {0}", type(e).__name__))
    return 1


def main(argv=None) -> int:
    store.get()                                       # setzt die Sprache für die Texte
    p = argparse.ArgumentParser(prog="lokalagent.updater", description=tr("LokalAgent aktualisieren"))
    p.add_argument("--check", action="store_true", help=tr("Nur nachsehen, nichts ändern"))
    p.add_argument("--yes", action="store_true", help=tr("Ohne Rückfrage automatisch aktualisieren"))
    p.add_argument("--status-file", default="", help=tr("Fortschritt in diese Datei schreiben (für die Oberfläche)"))
    a = p.parse_args(argv)
    return run(check_only=a.check, yes=a.yes, status_path=a.status_file)


if __name__ == "__main__":
    sys.exit(main())
