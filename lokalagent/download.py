"""Downloads auf Knopfdruck: GGUF-Modelle (Hugging Face) und llama.cpp (GitHub).

Es wird nur heruntergeladen, wenn der Nutzer in der Oberfläche darauf klickt.
"""

import errno
import hashlib
import http.client
import json
import os
import re
import shutil
import tarfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile

from . import hw, plat, store
from .i18n import tr

UA = {"User-Agent": "LokalAgent/0.1 (+open source)"}
JOBS = {}          # id -> Fortschritt
_lock = threading.Lock()
_REPO_RX = re.compile(r"[\w.-]+/[\w.-]+")


class _Repo:
    """Prüft „Nutzer/Name“: nur erlaubte Zeichen (ganzer Text, auch ohne Zeilenumbruch am Ende) und kein „.“ oder „..“ als Teil."""
    @staticmethod
    def match(s) -> bool:
        s = str(s)
        return bool(_REPO_RX.fullmatch(s)) and all(p not in (".", "..") for p in s.split("/"))


_REPO = _Repo()
_SHARD = re.compile(r"-(\d{5})-of-(\d{5})\.gguf$", re.I)


def _get_json(url, timeout=30):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


# ---------------------------------------------------------------- Hugging Face

_QUANT = re.compile(r"(?<![a-z0-9])(?:ud[-_ ]?)?(?:iq|q)\d(?:_[a-z0-9]+)*(?![a-z0-9])|(?<![a-z0-9])(?:bf16|f16|f32|fp16)(?![a-z0-9])", re.I)


def clean_query(query: str) -> str:
    """Entfernt Quantisierungen („Q4_K_M“, „IQ4_XS“ …) und verirrte Leerzeichen: Sie stehen in Dateinamen, nicht im Namen des Repositories."""
    s = re.sub(r"\s*_\s*", "_", query.strip())          # „q4_ k _m“ → „q4_k_m“
    s = _QUANT.sub(" ", s)
    return re.sub(r"[\s,;]+", " ", s).strip(" -_")


def _search(term: str, limit: int) -> list:
    q = urllib.parse.urlencode({"search": term, "filter": "gguf", "sort": "downloads", "limit": limit})
    data = _get_json("https://huggingface.co/api/models?" + q)
    return [{"id": m["id"], "downloads": m.get("downloads", 0), "likes": m.get("likes", 0)} for m in data]


def hf_search(query: str) -> list:
    term = clean_query(query) or query.strip()
    res = _search(term, 20)
    if res:
        return res
    # Nichts gefunden: Schreibweisen wie „qwen35b“ für „Qwen3.5-35B“ abfangen. Nach dem ersten Wortteil suchen
    # und die Treffer danach selbst filtern (Ziffern und Buchstaben der übrigen Teile müssen im Namen vorkommen).
    toks = [x for x in re.split(r"[\s/]+", term.lower()) if x]
    if not toks:
        return []
    head = re.match(r"[a-z]+", toks[0])
    if not head:
        return []
    pieces = [p for tk in toks for p in re.findall(r"[a-z]+|\d+[a-z]?", tk) if p != head.group(0) and (len(p) > 1 or p.isdigit())]
    out = []
    for m in _search(head.group(0), 100):
        key = re.sub(r"[^a-z0-9]", "", m["id"].lower())
        if all(p in key for p in pieces):
            out.append(m)
    return out[:20]


def hf_trending(pipeline_tag: str) -> list:
    """Aktuell gefragte GGUF-Modelle (nur Metadaten) für die Empfehlungen."""
    q = urllib.parse.urlencode({"filter": "gguf", "pipeline_tag": pipeline_tag, "sort": "trendingScore", "limit": 100})
    return _get_json("https://huggingface.co/api/models?" + q, timeout=12)


def hf_files(repo: str) -> list:
    if not _REPO.match(repo):
        raise ValueError(tr("Ungültiger Repository-Name (Format: Nutzer/Name)"))
    data = _get_json("https://huggingface.co/api/models/%s?blobs=true" % repo)
    files, shards = [], {}
    for s in data.get("siblings", []):
        n = s["rfilename"]
        if not n.lower().endswith(".gguf"):
            continue
        m = _SHARD.search(n)
        if m:   # mehrteilig als ein Eintrag
            key = _SHARD.sub("", n)
            e = shards.setdefault(key, {"file": n, "size": 0, "parts": 0})
            e["size"] += s.get("size") or 0
            e["parts"] += 1
            if int(m.group(1)) == 1:
                e["file"] = n
            continue
        files.append({"file": n, "size": s.get("size") or 0, "parts": 1,
                      "mmproj": "mmproj" in n.lower()})
    files += [dict(v, mmproj=False) for v in shards.values()]
    return sorted(files, key=lambda f: (f["mmproj"], f["file"].lower()))


def _gb(n: int) -> str:
    return ("%.1f GB" % (n / 1e9)) if n >= 1e8 else ("%d MB" % max(1, n // 1000000))


def _need_space(folder: str, need: int) -> None:
    """Bricht mit verständlicher Meldung ab, wenn auf dem Laufwerk nicht genug Platz ist (plus 200 MB Puffer)."""
    free = hw.disk_free(folder)
    if free >= 0 and need > 0 and free < need + 200 * 1000 * 1000:
        raise RuntimeError(tr("Zu wenig Speicherplatz: {0} frei in {1}, gebraucht werden etwa {2}. "
                              "Bitte Platz schaffen oder einen anderen Ordner wählen.", _gb(free), folder, _gb(need)))


class _Incomplete(RuntimeError):
    """Die Verbindung brach ab, bevor die Datei vollständig war (die .part-Datei bleibt zum Fortsetzen erhalten)."""


def _download(job: dict, url: str, dest: str, expect_sha: str = "") -> None:
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    part = dest + ".part"
    have = os.path.getsize(part) if os.path.exists(part) else 0
    headers = dict(UA)
    if have:
        headers["Range"] = "bytes=%d-" % have
    req = urllib.request.Request(url, headers=headers)
    try:
        r = urllib.request.urlopen(req, timeout=60)
    except urllib.error.HTTPError as e:
        if e.code != 416 or not have:
            raise
        r = None                          # Bereich nicht erfüllbar: die .part-Datei ist schon vollständig
    except (OSError, http.client.HTTPException) as e:       # Verbindung nicht möglich, Zeitüberschreitung
        raise _Incomplete(tr("Keine Verbindung zum Server: {0}", e)) from None
    if r is not None:
        with r:
            if have and r.status != 206:
                have = 0
            rest = int(r.headers.get("Content-Length") or 0)
            _need_space(os.path.dirname(dest), rest)
            total = have + rest
            job["total"] += total - job.get("_counted", 0)
            job["_counted"] = total
            job["done"] += have
            got = 0
            try:
                with open(part, "ab" if have else "wb") as f:
                    while True:
                        if job["cancel"].is_set():
                            raise RuntimeError(tr("Abgebrochen"))
                        try:
                            chunk = r.read(1 << 20)
                        except (OSError, http.client.HTTPException) as e:
                            raise _Incomplete(tr("Verbindung abgebrochen: {0}", e)) from None
                        if not chunk:
                            break
                        f.write(chunk)
                        got += len(chunk)
                        job["done"] += len(chunk)
            except OSError as e:
                if e.errno != errno.ENOSPC:
                    raise
                try:                       # Halbe Datei sofort löschen, damit der Platz wieder frei ist
                    os.remove(part)
                except OSError:
                    pass
                raise RuntimeError(tr("Festplatte voll: In {0} ist kein Platz mehr. Die halbe Datei wurde gelöscht. "
                                      "Bitte Platz schaffen oder einen anderen Ordner wählen.", os.path.dirname(dest))) from None
        if rest and got < rest:
            # http.client meldet ein vorzeitiges Ende der Verbindung nicht als Fehler: Ohne diese Prüfung bliebe eine abgeschnittene Datei als „fertig“ liegen.
            raise _Incomplete(tr("Verbindung abgebrochen: {0} von {1} empfangen.", _gb(got), _gb(rest)))
    if expect_sha:
        job["checking"] = True         # Anzeige: Bei großen Dateien dauert das Nachrechnen eine Weile
        h = hashlib.sha256()
        with open(part, "rb") as f:
            for block in iter(lambda: f.read(1 << 22), b""):
                h.update(block)
        if h.hexdigest().lower() != expect_sha.lower():
            os.remove(part)
            job["checking"] = False
            raise RuntimeError(tr("Prüfsumme stimmt nicht: Datei wurde verworfen"))
        job["checking"] = False
    os.replace(part, dest)
    job["_counted"] = 0


def _download_retry(job: dict, url: str, dest: str, expect_sha: str = "") -> None:
    """Wie _download, aber bei Verbindungsabbruch bis zu sechsmal mit Fortsetzung (Bereichsanfrage) und wachsender Pause."""
    for attempt in range(1, 7):
        d0, t0, c0 = job["done"], job["total"], job.get("_counted", 0)
        try:
            return _download(job, url, dest, expect_sha)
        except (_Incomplete, urllib.error.HTTPError) as e:
            if isinstance(e, urllib.error.HTTPError) and e.code not in (429, 500, 502, 503, 504):
                raise
            if attempt == 6 or job["cancel"].is_set():
                if isinstance(e, _Incomplete):
                    raise _Incomplete(str(e) + " " + tr("Der bisherige Stand bleibt erhalten: Erneut auf „Herunterladen“ klicken setzt fort.")) from None
                raise
            job["done"], job["total"], job["_counted"] = d0, t0, c0      # Zähler zurücksetzen, die Fortsetzung zählt neu
            if job["cancel"].wait(min(30, 4 * attempt)):
                raise RuntimeError(tr("Abgebrochen")) from None


def _start_job(title: str, target) -> str:
    jid = store.new_id()
    with _lock:              # Ältere, beendete Versuche mit gleichem Namen ausblenden
        for k in [k for k, j in JOBS.items() if (j["title"] == title or j["title"].startswith(title + " ")) and j["state"] != "running"]:
            del JOBS[k]
    job = {"id": jid, "title": title, "state": "running", "done": 0, "total": 0,
           "error": "", "cancel": threading.Event(), "started": time.time()}
    with _lock:
        JOBS[jid] = job

    def run():
        try:
            target(job)
            job["state"] = "done"
        except Exception as e:     # noqa: BLE001
            job["state"] = "error"
            job["error"] = str(e)

    threading.Thread(target=run, daemon=True).start()
    return jid


def hf_checksums(repo: str) -> dict:
    """SHA-256 je Datei laut Hugging Face (nur große Dateien im LFS-Speicher haben eine, also alle Modelle)."""
    data = _get_json("https://huggingface.co/api/models/%s?blobs=true" % repo)
    return {s["rfilename"]: (s.get("lfs") or {}).get("sha256", "") for s in data.get("siblings", [])}


def hf_task(repo: str) -> str:
    """Aufgabe laut Hugging Face, zum Beispiel „text-generation“ oder „image-text-to-text“."""
    return str(_get_json("https://huggingface.co/api/models/%s" % repo).get("pipeline_tag") or "")


def hf_download(repo: str, file: str, folder: str = "") -> str:
    if not _REPO.match(repo) or ".." in file or file.startswith(("/", "\\")) or not file.lower().endswith(".gguf"):
        raise ValueError(tr("Ungültige Angabe"))
    names = [file]
    m = _SHARD.search(file)
    if m:
        n = int(m.group(2))
        names = [_SHARD.sub("-%05d-of-%05d.gguf" % (i, n), file) for i in range(1, n + 1)]
    base = folder or os.path.join(__import__("lokalagent.llama", fromlist=["x"]).download_dir(), *repo.split("/"))

    def target(job):
        sums = hf_checksums(repo)
        for n in names:
            url = "https://huggingface.co/%s/resolve/main/%s" % (repo, urllib.parse.quote(n))
            _download_retry(job, url, os.path.join(base, os.path.basename(n)), sums.get(n, ""))
    title = "%s: %s" % (repo, os.path.basename(file))
    with _lock:
        for j in JOBS.values():
            if j["title"] == title and j["state"] == "running":
                return j["id"]
    return _start_job(title, target)


# ---------------------------------------------------------------- llama.cpp

def _arch() -> str:
    return "arm64" if plat.machine() in ("arm64", "aarch64") else "x64"


def _llama_kinds(assets: list, system: str, arch: str) -> dict:
    """Vorhandene Pakete des Releases je Variante: {"cuda-12.4": Asset, "vulkan": Asset, "cpu": Asset, "metal": Asset}."""
    if system == "windows":
        main = re.compile(r"^llama-b\d+-bin-win-(cuda-[\d.]+|vulkan|cpu)-%s\.zip$" % arch)
    elif system == "macos":
        main = re.compile(r"^llama-b\d+-bin-macos-(metal)?%s\.tar\.gz$" % arch)
    else:
        main = re.compile(r"^llama-b\d+-bin-ubuntu-(?:(cuda-[\d.]+|vulkan)-)?%s\.tar\.gz$" % arch)
    kinds = {}
    for a in assets:
        m = main.match(a.get("name", ""))
        if m:
            kinds[m.group(1) or ("metal" if system == "macos" else "cpu")] = a
    return kinds


def cuda_libs_ok(major: str) -> bool:
    """Linux: Sind die CUDA-Bibliotheken (libcudart, libcublas) dieser Hauptversion auf dem System installiert?"""
    import ctypes
    for lib in ("libcudart.so.%s" % major, "libcublas.so.%s" % major):
        try:
            ctypes.CDLL(lib)
        except OSError:
            return False
    return True


def _runtime_asset(by: dict, backend: str, system: str, arch: str):
    pat = (r"^cudart-llama-bin-win-%s-%s\.zip$" if system == "windows"
           else r"^cudart-llama-b\d+-bin-ubuntu-%s-%s\.tar\.gz$") % (re.escape(backend), arch)
    return next((a for n, a in by.items() if re.match(pat, n)), None)


def pick_assets(assets: list, nvidia: bool, backend: str = "auto", system: str = None, arch: str = None, cuda_ok=None):
    """Wählt das passende Paket für das Betriebssystem (CUDA, Vulkan, Metal oder CPU) samt CUDA-Laufzeit.
    cuda_ok(hauptversion) -> bool: nur Linux, ob die CUDA-Bibliotheken auf dem System liegen (Windows bringt sie im Paket mit)."""
    system, arch = system or plat.NAME, arch or _arch()
    by = {a["name"]: a for a in assets}
    kinds = _llama_kinds(assets, system, arch)
    cuda = sorted((k for k in kinds if k.startswith("cuda-")), key=lambda k: [int(x) for x in k[5:].split(".")])
    if system == "linux" and cuda_ok is not None:
        # Unter Linux startet ein CUDA-Paket nur, wenn die Laufzeit im Release liegt oder auf dem System installiert ist
        cuda = [k for k in cuda if _runtime_asset(by, k, system, arch) or cuda_ok(k[5:].split(".")[0])]
    if backend == "auto":
        if system == "macos":
            backend = "metal"
        elif nvidia and cuda:
            # CUDA 12 läuft mit mehr Treibern als die neueste Reihe, daher bevorzugt
            backend = next((k for k in ("cuda-12.4", "cuda-12.8") if k in cuda), cuda[-1])
        elif "vulkan" in kinds and (system == "windows" or nvidia):
            backend = "vulkan"          # Linux mit NVIDIA, aber ohne CUDA-Bibliotheken: Vulkan nutzt die Grafikkarte trotzdem
        else:
            backend = "cpu"
    if backend not in kinds:
        raise RuntimeError(tr("Kein Paket „{0}“ im Release (verfügbar: {1})", backend, ", ".join(sorted(kinds)) or tr("keines")))
    picked = [kinds[backend]]
    if backend.startswith("cuda-"):
        rt = _runtime_asset(by, backend, system, arch)
        if rt:
            picked.append(rt)
    return backend, picked


def _safe_extract(path: str, dest: str) -> None:
    """Entpackt ZIP oder TAR.GZ und lehnt Pfade außerhalb des Zielordners ab."""
    root = os.path.realpath(dest)

    def inside(name: str) -> bool:
        target = os.path.realpath(os.path.join(dest, name))
        return target == root or target.startswith(root + os.sep)

    if path.lower().endswith(".zip"):
        with zipfile.ZipFile(path) as z:
            for info in z.infolist():
                if not inside(info.filename):
                    raise RuntimeError(tr("Unsicherer Pfad im Archiv: {0}", info.filename))
            z.extractall(dest)
        return
    with tarfile.open(path, "r:*") as t:
        for m in t.getmembers():
            if not inside(m.name):
                raise RuntimeError(tr("Unsicherer Pfad im Archiv: {0}", m.name))
            if m.issym() or m.islnk():
                link = os.path.join(os.path.dirname(m.name), m.linkname) if m.issym() else m.linkname
                if os.path.isabs(m.linkname) or not inside(link):
                    raise RuntimeError(tr("Unsicherer Verweis im Archiv: {0}", m.name))
            if not (m.isfile() or m.isdir() or m.issym() or m.islnk()):
                raise RuntimeError(tr("Unerlaubter Eintrag im Archiv: {0}", m.name))
        try:
            t.extractall(dest, filter="data")
        except TypeError:               # Python ohne Extraktionsfilter: die Prüfung oben genügt
            t.extractall(dest)


def find_release(backend: str, nvidia: bool):
    """Neuestes Release, das ein passendes Paket enthält. (Die Markierung „latest“ zeigt bei llama.cpp teils auf eines ohne Dateien.)"""
    last = None
    for rel in _get_json("https://api.github.com/repos/ggml-org/llama.cpp/releases?per_page=15"):
        if not rel.get("assets") or rel.get("draft"):
            continue
        try:
            name, assets = pick_assets(rel["assets"], nvidia, backend, cuda_ok=cuda_libs_ok if plat.IS_LINUX else None)
        except RuntimeError as e:
            last = e
            continue
        return rel, name, assets
    raise last or RuntimeError(tr("Kein passendes llama.cpp-Release gefunden"))


def _find_server(dest: str) -> str:
    found = ""
    for cur, _d, files in os.walk(dest):
        if plat.SERVER_NAME in files:
            found = os.path.join(cur, plat.SERVER_NAME)
    return found


def _make_executable(dest: str) -> None:
    if plat.IS_WIN:
        return
    for cur, _d, files in os.walk(dest):
        for n in files:
            p = os.path.join(cur, n)
            if n == plat.SERVER_NAME or n.startswith("llama-") or ".so" in n or n.endswith(".dylib"):
                try:
                    os.chmod(p, os.stat(p).st_mode | 0o755)
                except OSError:
                    pass


def llama_install(backend: str = "auto") -> str:
    def target(job):
        rel, name, assets = find_release(backend, hw.gpu() is not None)
        job["title"] = "llama.cpp %s (%s)" % (rel.get("tag_name", ""), name)
        dest = os.path.join(store.APPDIR, "llama.cpp")
        tmp = os.path.join(store.APPDIR, "downloads")
        want = {a["name"] for a in assets}
        if os.path.isdir(tmp):         # Reste früherer, abgebrochener Versuche (andere Versionen) belegen nur Platz
            for n in os.listdir(tmp):
                if n.replace(".part", "") not in want:
                    try:
                        os.remove(os.path.join(tmp, n))
                    except OSError:
                        pass
        os.makedirs(tmp, exist_ok=True)
        # Herunterladen und Entpacken: grob das Dreifache der Paketgröße
        _need_space(tmp, 3 * sum(int(a.get("size") or 0) for a in assets))
        files = []
        for a in assets:
            zp = os.path.join(tmp, a["name"])
            sha = (a.get("digest") or "").replace("sha256:", "")
            _download_retry(job, a["browser_download_url"], zp, sha)
            files.append(zp)
        if job["cancel"].is_set():
            raise RuntimeError(tr("Abgebrochen"))
        # Neue Version in einen eigenen Unterordner entpacken. Die alte darf weiterlaufen (Windows sperrt die DLLs einer laufenden
        # Version, ein Überschreiben schlägt dann mit „Permission denied“ fehl).
        sub = os.path.join(dest, re.sub(r"[^\w.-]", "_", "%s-%s" % (rel.get("tag_name", "neu"), name)))
        shutil.rmtree(sub, ignore_errors=True)
        os.makedirs(sub, exist_ok=True)
        for zp in files:
            _safe_extract(zp, sub)
            os.remove(zp)
        _make_executable(sub)
        exe = _find_server(sub)
        if not exe:
            raise RuntimeError(tr("{0} fehlt im Paket", plat.SERVER_NAME))
        problem = check_server(exe)
        if problem:
            shutil.rmtree(sub, ignore_errors=True)
            raise RuntimeError(tr("Diese llama.cpp-Variante ({0}) startet auf diesem Rechner nicht: {1} "
                                  "Bitte eine andere Variante wählen, zum Beispiel „Vulkan“ oder „Nur Prozessor“.", name, problem))
        store.update(lambda c: c["llama"].update(server_exe=exe))
        # Alte Versionen aufräumen; was noch läuft und gesperrt ist, bleibt liegen und wird beim nächsten Mal entfernt
        for old in os.listdir(dest) if os.path.isdir(dest) else []:
            p = os.path.join(dest, old)
            if os.path.abspath(p) == os.path.abspath(sub):
                continue
            if os.path.isdir(p):
                shutil.rmtree(p, ignore_errors=True)
            else:
                try:
                    os.remove(p)
                except OSError:
                    pass
    return _start_job("llama.cpp", target)

def check_server(exe: str) -> str:
    """Probestart mit --version. Gibt eine kurze Fehlerbeschreibung zurück oder "" (läuft)."""
    import subprocess
    try:
        r = subprocess.run([exe, "--version"], capture_output=True, text=True, timeout=60, cwd=os.path.dirname(exe),
                           env=plat.server_env(exe), stdin=subprocess.DEVNULL, **plat.popen_kwargs())
    except (OSError, subprocess.TimeoutExpired) as e:
        return str(e)
    if r.returncode == 0:
        return ""
    out = (r.stderr or "") + (r.stdout or "")
    m = re.search(r"error while loading shared libraries: ([^:\s]+)", out)
    if m:
        return tr("Es fehlt die Bibliothek {0}.", m.group(1))
    lines = [x for x in out.strip().splitlines() if x.strip()]
    return (lines[-1][:300] if lines else tr("Code {0}", r.returncode))


def public_jobs() -> list:
    with _lock:
        return [{k: v for k, v in j.items() if k not in ("cancel", "_counted")} for j in JOBS.values()]


def remove(jid: str = "") -> None:
    """Entfernt einen beendeten Eintrag (fertig, Fehler, abgebrochen) aus der Liste; ohne id alle beendeten."""
    with _lock:
        for k in [k for k, j in JOBS.items() if j["state"] != "running" and (not jid or k == jid)]:
            del JOBS[k]


def cancel(jid: str) -> None:
    j = JOBS.get(jid)
    if j:
        j["cancel"].set()
