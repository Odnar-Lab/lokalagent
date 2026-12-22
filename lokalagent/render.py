"""Macht aus einer HTML- oder PDF-Datei ein Bild, damit ein Agent sein Ergebnis ansehen kann (Werkzeug view_file).

Der Browser läuft unsichtbar und ohne Netz: Er bekommt die Datei nicht als file://, sondern über einen kleinen Zwischenserver,
der zugleich sein einziger „Proxy“ ist. So kann eine Seite weder Daten verschicken noch andere Dateien des Rechners einbinden:
file:// ist aus einer http-Seite gesperrt, ausgeliefert wird nur, was der Agent ohnehin lesen darf, alles andere endet hier."""

import http.server
import mimetypes
import os
import shutil
import subprocess
import tempfile
import threading
import time
import urllib.parse

from . import plat, window
from .i18n import tr

HOST = "vorschau.invalid"
WIDTH, HEIGHT = 1280, 1800
MAX_SOURCE = 20_000_000

# Windows bringt eine PDF-Darstellung mit (Windows.Data.Pdf). Pfade und Seite gehen als Umgebungsvariablen hinein.
PDF_SCRIPT = r"""
$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null=[Windows.Storage.StorageFile,Windows.Storage,ContentType=WindowsRuntime]
$null=[Windows.Data.Pdf.PdfDocument,Windows.Data.Pdf,ContentType=WindowsRuntime]
$m=[System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 }
$op1=$m | Where-Object { $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' } | Select-Object -First 1
$op0=$m | Where-Object { $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncAction' } | Select-Object -First 1
function Wait-Result($o,$t){ $k=$op1.MakeGenericMethod($t).Invoke($null,@($o)); $k.Wait(); $k.Result }
function Wait-Done($o){ $op0.Invoke($null,@($o)).Wait() }
$src=Wait-Result ([Windows.Storage.StorageFile]::GetFileFromPathAsync($env:LA_PDF)) ([Windows.Storage.StorageFile])
$doc=Wait-Result ([Windows.Data.Pdf.PdfDocument]::LoadFromFileAsync($src)) ([Windows.Data.Pdf.PdfDocument])
$n=[int]$env:LA_PAGE
if($n -le $doc.PageCount){
  $page=$doc.GetPage($n-1)
  $opt=New-Object Windows.Data.Pdf.PdfPageRenderOptions
  $opt.DestinationWidth=1280
  $dir=Wait-Result ([Windows.Storage.StorageFolder]::GetFolderFromPathAsync((Split-Path $env:LA_PNG))) ([Windows.Storage.StorageFolder])
  $file=Wait-Result ($dir.CreateFileAsync((Split-Path $env:LA_PNG -Leaf))) ([Windows.Storage.StorageFile])
  $stream=Wait-Result ($file.OpenAsync([Windows.Storage.FileAccessMode]::ReadWrite)) ([Windows.Storage.Streams.IRandomAccessStream])
  Wait-Done ($page.RenderToStreamAsync($stream,$opt))
  $stream.Dispose()
}
$doc.PageCount
"""


def browser_exe():
    exe = window.default_browser()
    return exe if exe and window.is_chromium(exe) and os.path.isfile(exe) else window.fallback_browser()


def _server(root: str, allowed):
    """Zwischenserver für genau einen Ordner. allowed(Pfad) prüft die Rechte des Agenten je Datei."""
    root = os.path.realpath(root)

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            u = urllib.parse.urlsplit(self.path)            # als Proxy bekommt der Server die volle Adresse
            path = os.path.realpath(os.path.join(root, urllib.parse.unquote(u.path).lstrip("/")))
            try:
                ok = u.hostname == HOST and os.path.commonpath([path, root]) == root and os.path.isfile(path) and allowed(path)
            except ValueError:
                ok = False
            if not ok or os.path.getsize(path) > MAX_SOURCE:
                return self.send_error(403)
            with open(path, "rb") as f:
                data = f.read()
            self.send_response(200)
            ctype = mimetypes.guess_type(path)[0] or "application/octet-stream"
            self.send_header("Content-Type", ctype + ("; charset=utf-8" if ctype.startswith("text/") else ""))
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_CONNECT(self):                              # https: keine Verbindung nach außen
            self.send_error(403)

        do_POST = do_PUT = do_CONNECT

        def log_message(self, *a):
            pass

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def _browser(path: str, out: str, as_print: bool, allowed, tmp: str) -> None:
    exe = browser_exe()
    if not exe:
        raise ValueError(tr("Zum Ansehen wird Edge, Chrome oder ein anderer Chromium-Browser gebraucht."))
    srv = _server(os.path.dirname(path), allowed)
    try:
        cmd = [exe, "--headless=new", "--disable-gpu", "--no-first-run", "--no-default-browser-check",
               "--disable-extensions", "--disable-background-networking", "--disable-component-update",
               "--user-data-dir=" + os.path.join(tmp, "profil"),
               "--proxy-server=http://127.0.0.1:%d" % srv.server_address[1], "--proxy-bypass-list=<-loopback>",
               "--force-webrtc-ip-handling-policy=disable_non_proxied_udp", "--disable-features=HttpsUpgrades,Translate",
               "--virtual-time-budget=5000", "--hide-scrollbars", "--window-size=%d,%d" % (WIDTH, HEIGHT)]
        cmd += ["--no-pdf-header-footer", "--print-to-pdf=" + out] if as_print else ["--screenshot=" + out]
        cmd.append("http://%s/%s" % (HOST, urllib.parse.quote(os.path.basename(path))))
        subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, timeout=60, **plat.popen_kwargs())
        for _ in range(50):          # manche Starter enden, bevor die Datei fertig geschrieben ist
            if os.path.isfile(out) and os.path.getsize(out):
                return
            time.sleep(0.2)
        raise ValueError(tr("Der Browser hat kein Bild erzeugt."))
    finally:
        srv.shutdown()
        srv.server_close()


def _pdf_page(pdf: str, png: str, page: int, tmp: str) -> int:
    """Eine PDF-Seite als PNG. Gibt die Seitenzahl des Dokuments zurück (0: unbekannt)."""
    if plat.IS_WIN:
        exe = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), r"System32\WindowsPowerShell\v1.0\powershell.exe")
        r = subprocess.run([exe, "-NoProfile", "-NonInteractive", "-Command", PDF_SCRIPT], capture_output=True, timeout=60,
                           env=dict(os.environ, LA_PDF=pdf, LA_PNG=png, LA_PAGE=str(page)), stdin=subprocess.DEVNULL,
                           **plat.popen_kwargs())
        out = r.stdout.decode("ascii", "replace").split()
        if r.returncode or not out or not out[-1].isdigit():
            raise ValueError(tr("Die PDF-Datei lässt sich nicht darstellen (beschädigt oder verschlüsselt?)."))
        return int(out[-1])
    tool = shutil.which("pdftoppm")
    if not tool:
        raise ValueError(tr("Zum Ansehen von PDF-Dateien wird pdftoppm gebraucht (Paket poppler-utils)."))
    base = os.path.join(tmp, "seite")
    subprocess.run([tool, "-png", "-singlefile", "-f", str(page), "-l", str(page), "-scale-to-x", str(WIDTH),
                    "-scale-to-y", "-1", pdf, base], capture_output=True, timeout=60, **plat.popen_kwargs())
    if os.path.isfile(base + ".png"):
        os.replace(base + ".png", png)
    return 0


def picture(path: str, out_dir: str, page: int = 1, as_print: bool = False, allowed=lambda p: True):
    """Schreibt das Bild nach out_dir. Gibt (PNG-Pfad, Seitenzahl) zurück; Seitenzahl 0 heißt: nicht zutreffend oder unbekannt."""
    ext = os.path.splitext(path)[1].lower()
    if ext not in (".html", ".htm", ".svg", ".pdf"):
        raise ValueError(tr("Ansehen lassen sich HTML, SVG, PDF und Bilder (PNG, JPG, GIF, WebP)."))
    png = os.path.join(out_dir, os.path.splitext(os.path.basename(path))[0][:60] + ".png")
    if ext == ".pdf":
        pages = _pdf_page(path, png, page, out_dir)
    elif as_print:
        pdf = os.path.join(out_dir, "druck.pdf")
        _browser(path, pdf, True, allowed, out_dir)
        pages = _pdf_page(pdf, png, page, out_dir)
    else:
        _browser(path, png, False, allowed, out_dir)
        pages = 0
    if not os.path.isfile(png):
        raise ValueError(tr("Die Seite {0} gibt es nicht, das Dokument hat {1} Seiten.", page, pages))
    return png, pages


def temp_dir():
    return tempfile.TemporaryDirectory(prefix="la-ansehen-", ignore_cleanup_errors=True)
