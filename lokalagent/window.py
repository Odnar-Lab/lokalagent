"""Eigenes Programmfenster: der Standardbrowser im App-Modus (ohne Adressleiste und Reiter, mit eigenem Symbol).

Den App-Modus (--app) kennen alle Chromium-Browser: Edge, Chrome, Brave, Vivaldi, Opera. Firefox hat keinen App-Modus: Dort startet
LokalAgent eine eigene Instanz mit eigenem Profil, in dem Reiter-, Adress- und Lesezeichenleiste ausgeblendet sind (userChrome.css).
Ist der Standardbrowser ein anderer (zum Beispiel Safari), öffnet LokalAgent ihn normal in einem Reiter.
Läuft unter Windows, macOS und Linux."""

import glob
import os
import plistlib
import re
import shutil
import subprocess

from . import hw, plat, store

# Programmnamen (ohne „.exe“, kleingeschrieben) der Chromium-Browser
CHROMIUM = {"msedge", "microsoft-edge", "microsoft-edge-stable", "microsoft edge", "chrome", "google-chrome",
            "google-chrome-stable", "google chrome", "chromium", "chromium-browser", "brave", "brave-browser",
            "brave-browser-stable", "brave browser", "vivaldi", "vivaldi-stable", "vivaldi-bin", "opera", "launcher"}

MAC_BROWSERS = {   # Bundle-Kennung -> Programmdatei im App-Paket
    "com.google.chrome": "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "com.microsoft.edgemac": "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
    "com.brave.browser": "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser",
    "com.vivaldi.vivaldi": "/Applications/Vivaldi.app/Contents/MacOS/Vivaldi",
    "com.operasoftware.opera": "/Applications/Opera.app/Contents/MacOS/Opera",
    "org.chromium.chromium": "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "org.mozilla.firefox": "/Applications/Firefox.app/Contents/MacOS/firefox",
}


def _default_windows():
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\Shell\Associations\UrlAssociations\https\UserChoice") as k:
            prog = winreg.QueryValueEx(k, "ProgId")[0]
        with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, prog + r"\shell\open\command") as k:
            cmd = winreg.QueryValueEx(k, "")[0]
    except (OSError, ImportError):
        return None
    m = re.match(r'\s*"([^"]+)"', cmd) or re.match(r"\s*(\S+\.exe)", cmd, re.I)
    exe = os.path.expandvars(m.group(1)) if m else ""
    return exe if exe and os.path.isfile(exe) else None


def _default_mac():
    """Standardbrowser aus den Zuordnungen von macOS. Safari und Firefox ergeben einen nicht-Chromium-Pfad (oder None)."""
    code, out = hw.run(["defaults", "export", "com.apple.LaunchServices/com.apple.launchservices.secure", "-"], 8)
    if code != 0 or not out.strip():
        return None
    try:
        data = plistlib.loads(out.encode("utf-8"))
    except Exception:       # noqa: BLE001
        return None
    for h in data.get("LSHandlers", []):
        if str(h.get("LSHandlerURLScheme", "")).lower() in ("https", "http"):
            bid = str(h.get("LSHandlerRoleAll") or h.get("LSHandlerRoleViewer") or "").lower()
            if bid in MAC_BROWSERS:
                return MAC_BROWSERS[bid] if os.path.isfile(MAC_BROWSERS[bid]) else None
            return "/Applications/" + (bid or "unbekannt") + ".app"       # bekannt, aber kein Chromium
    return None


def _default_linux():
    code, out = hw.run(["xdg-settings", "get", "default-web-browser"], 5)
    ident = out.strip()
    if code != 0 or not ident.endswith(".desktop"):
        return None
    dirs = [os.path.expanduser("~/.local/share/applications"), "/usr/local/share/applications", "/usr/share/applications"]
    for d in dirs:
        p = os.path.join(d, ident)
        if os.path.isfile(p):
            try:
                text = open(p, encoding="utf-8", errors="replace").read()
            except OSError:
                continue
            m = re.search(r"^Exec=(.+)$", text, re.M)
            if not m:
                continue
            first = m.group(1).strip().split()[0].strip('"')
            exe = shutil.which(first) or first
            return exe if os.path.isfile(exe) and os.path.basename(exe) != "flatpak" else ident
    return ident


def default_browser():
    """Programmdatei des Standardbrowsers oder None, wenn sie sich nicht ermitteln lässt."""
    try:
        return (_default_windows if plat.IS_WIN else _default_mac if plat.IS_MAC else _default_linux)()
    except Exception:       # noqa: BLE001
        return None


def is_chromium(exe: str) -> bool:
    name = os.path.basename(exe or "").lower()
    if name.endswith(".exe"):
        name = name[:-4]
    return name in CHROMIUM


def fallback_browser():
    env = os.environ
    if plat.IS_WIN:
        cands = [
            os.path.join(env.get("ProgramFiles(x86)", ""), "Microsoft", "Edge", "Application", "msedge.exe"),
            os.path.join(env.get("ProgramFiles", ""), "Microsoft", "Edge", "Application", "msedge.exe"),
            os.path.join(env.get("ProgramFiles", ""), "Google", "Chrome", "Application", "chrome.exe"),
            os.path.join(env.get("ProgramFiles(x86)", ""), "Google", "Chrome", "Application", "chrome.exe"),
            os.path.join(env.get("LOCALAPPDATA", ""), "Google", "Chrome", "Application", "chrome.exe"),
        ]
    elif plat.IS_MAC:
        cands = list(MAC_BROWSERS.values()) + [os.path.expanduser("~" + p) for p in
                                               ("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",)]
    else:
        cands = [shutil.which(n) for n in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser",
                                           "microsoft-edge", "microsoft-edge-stable", "brave-browser", "vivaldi")]
        cands += glob.glob("/opt/google/chrome/chrome")
    return next((c for c in cands if c and os.path.isfile(c)), None)


FIREFOX = {"firefox", "firefox-bin", "firefox-esr", "firefox-developer-edition", "firefox developer edition",
           "librewolf", "waterfox"}


def is_firefox(exe: str) -> bool:
    name = re.split(r"[\\/]", exe or "")[-1].lower()       # auch Windows-Pfade unter Linux und umgekehrt
    if name.endswith(".exe"):
        name = name[:-4]
    return name in FIREFOX


def find_browser():
    """Browser für das Programmfenster: der Standardbrowser, wenn er ein eigenes Fenster kann (Chromium: App-Modus,
    Firefox: eigenes Profil ohne Leisten). Ist der Standardbrowser unbekannt (nicht ermittelbar), dient ein installierter
    Chromium-Browser als Ersatz. Ist er bekannt, aber anders (Safari), gibt es None, und es öffnet sich ein normaler Reiter."""
    exe = default_browser()
    if exe:
        return exe if (is_chromium(exe) or is_firefox(exe)) and os.path.isfile(exe) else None
    return fallback_browser()


USER_JS = """\
user_pref("toolkit.legacyUserProfileCustomizations.stylesheets", true);
user_pref("browser.shell.checkDefaultBrowser", false);
user_pref("browser.startup.homepage_override.mstone", "ignore");
user_pref("browser.startup.page", 0);
user_pref("browser.aboutwelcome.enabled", false);
user_pref("browser.tabs.warnOnClose", false);
user_pref("browser.sessionstore.resume_from_crash", false);
user_pref("datareporting.policy.dataSubmissionEnabled", false);
user_pref("browser.theme.content-theme", 2);
"""
USER_CHROME_CSS = """\
/* Programmfenster: ohne Reiterleiste, Adressleiste und Lesezeichenleiste */
#TabsToolbar, #nav-bar, #PersonalToolbar, #toolbar-menubar, #sidebar-main { visibility: collapse !important; }
"""


def _prepare_firefox_profile(profile: str) -> None:
    os.makedirs(os.path.join(profile, "chrome"), exist_ok=True)
    for rel, text in (("user.js", USER_JS), (os.path.join("chrome", "userChrome.css"), USER_CHROME_CSS)):
        path = os.path.join(profile, rel)
        try:
            with open(path, encoding="utf-8") as f:
                if f.read() == text:
                    continue
        except OSError:
            pass
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)


def command(url: str, exe: str) -> list:
    if is_firefox(exe):
        # Eigenes Profil und eigene Instanz: Der Prozess läuft, solange das Fenster offen ist (Firefox hat keinen App-Modus).
        profile = os.path.join(store.APPDIR, "window-firefox")
        try:
            _prepare_firefox_profile(profile)
        except OSError:
            pass
        return [exe, "-profile", profile, "-no-remote", "-new-instance", "-width", "1280", "-height", "860", url]
    # Eigenes Profil: eigener Prozess und eigene Gruppe in der Taskleiste, getrennt vom normalen Browser.
    profile = os.path.join(store.APPDIR, "window")
    return [exe, "--app=" + url, "--user-data-dir=" + profile, "--window-size=1280,860", "--no-first-run",
            "--no-default-browser-check", "--disable-background-mode", "--disable-features=Translate"]


def open_window(url: str):
    """Öffnet das Programmfenster. Gibt den Prozess zurück (zum Warten, bis das Fenster zu ist) oder None."""
    exe = find_browser()
    if not exe:
        return None
    return subprocess.Popen(command(url, exe), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL)
