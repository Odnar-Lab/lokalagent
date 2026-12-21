"""Verknüpfungen und Autostart, damit LokalAgent wie ein normales Programm startet.

Windows: .lnk-Dateien im Startmenü und auf dem Desktop. macOS: ein kleines App-Paket (LokalAgent.app) in „Programme“ des
Benutzers und auf dem Schreibtisch. Linux: .desktop-Dateien im Anwendungsmenü und auf dem Schreibtisch.
Autostart: Windows-Autostartordner, macOS LaunchAgent, Linux ~/.config/autostart."""

import os
import plistlib
import struct
import subprocess
import sys

from . import plat
from .i18n import tr

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ICON = os.path.join(ROOT, "assets", "lokalagent.ico")
PNG = os.path.join(ROOT, "lokalagent", "web", "icon.png")
NAME = {"windows": "LokalAgent.lnk", "macos": "LokalAgent.app", "linux": "lokalagent.desktop"}[plat.NAME]


def _home() -> str:
    return os.path.expanduser("~")


def _linux_desktop() -> str:
    """Schreibtischordner laut ~/.config/user-dirs.dirs (deutsch meist „Schreibtisch“), sonst ~/Desktop."""
    cfg = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.join(_home(), ".config"), "user-dirs.dirs")
    try:
        with open(cfg, encoding="utf-8") as f:
            for line in f:
                k, _, v = line.strip().partition("=")
                if k == "XDG_DESKTOP_DIR" and v:
                    d = v.strip().strip('"').replace("$HOME", _home())
                    if os.path.isabs(d) and os.path.normpath(d) != os.path.normpath(_home()):
                        return d
    except OSError:
        pass
    return os.path.join(_home(), "Desktop")


def _dirs() -> dict:
    forced = os.environ.get("LOKALAGENT_SHORTCUT_DIR")          # nur für Tests
    if forced:
        return {"start_menu": forced, "desktop": forced}
    if plat.IS_WIN:
        return {"start_menu": os.path.join(os.environ.get("APPDATA", ""), "Microsoft", "Windows", "Start Menu", "Programs"),
                "desktop": os.path.join(_home(), "Desktop")}
    if plat.IS_MAC:
        return {"start_menu": os.path.join(_home(), "Applications"), "desktop": os.path.join(_home(), "Desktop")}
    return {"start_menu": os.path.join(os.environ.get("XDG_DATA_HOME") or os.path.join(_home(), ".local", "share"), "applications"),
            "desktop": _linux_desktop()}


def status() -> dict:
    return {k: os.path.exists(os.path.join(d, NAME)) for k, d in _dirs().items()}


def launcher() -> str:
    """Python-Programm, mit dem gestartet wird (unter Windows ohne Konsolenfenster)."""
    if plat.IS_WIN:
        pyw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
        return pyw if os.path.isfile(pyw) else sys.executable
    return sys.executable


# ---------------------------------------------------------------- Windows

PS = ("$s=(New-Object -ComObject WScript.Shell).CreateShortcut($env:LA_LNK);"
      "$s.TargetPath=$env:LA_TARGET;$s.Arguments=$env:LA_ARGS;$s.WorkingDirectory=$env:LA_WD;"
      "$s.IconLocation=$env:LA_ICON+',0';$s.Description=$env:LA_DESC;$s.Save()")


def _make_lnk(path: str, args: str, icon: str = ICON) -> None:
    env = dict(os.environ, LA_LNK=path, LA_TARGET=launcher(), LA_ARGS=args, LA_WD=ROOT, LA_ICON=icon, LA_DESC=tr("Lokale KI-Agenten"))
    r = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", PS], env=env,
                       capture_output=True, text=True, timeout=30, **plat.popen_kwargs())
    if r.returncode != 0 or not os.path.isfile(path):
        raise RuntimeError(tr("Verknüpfung konnte nicht angelegt werden: {0}", (r.stderr or r.stdout).strip()[:200]))


# ---------------------------------------------------------------- Linux

def _desktop_quote(s: str) -> str:
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"').replace("$", "\\$").replace("`", "\\`") + '"'


def _desktop_text(args: str, autostart: bool = False) -> str:
    lines = ["[Desktop Entry]", "Type=Application", "Name=LokalAgent", "Comment=" + tr("Lokale KI-Agenten"),
             "Exec=%s -m lokalagent %s" % (_desktop_quote(launcher()), args),
             "Path=%s" % ROOT, "Icon=%s" % PNG, "Terminal=false", "Categories=Utility;Office;"]
    if autostart:
        lines.append("X-GNOME-Autostart-enabled=true")
    return "\n".join(lines) + "\n"


def _make_desktop(path: str, args: str, autostart: bool = False) -> None:
    with open(path, "w", encoding="utf-8") as f:
        f.write(_desktop_text(args, autostart))
    os.chmod(path, 0o755)
    if not autostart and os.path.dirname(path) == _dirs()["desktop"] and _has("gio"):
        try:
            subprocess.run(["gio", "set", path, "metadata::trusted", "true"], capture_output=True, timeout=10)
        except (OSError, subprocess.SubprocessError):
            pass


def _has(cmd: str) -> bool:
    import shutil
    return shutil.which(cmd) is not None


# ---------------------------------------------------------------- macOS

def _icns() -> bytes:
    """ICNS-Symbol aus dem 256-Pixel-PNG (Typ ic08 = 256x256 PNG)."""
    try:
        with open(PNG, "rb") as f:
            png = f.read()
    except OSError:
        return b""
    body = b"ic08" + struct.pack(">I", len(png) + 8) + png
    return b"icns" + struct.pack(">I", len(body) + 8) + body


def _make_app(path: str, args: str) -> None:
    """Kleines App-Paket, das LokalAgent mit dem Python von dieser Installation startet."""
    macos = os.path.join(path, "Contents", "MacOS")
    res = os.path.join(path, "Contents", "Resources")
    os.makedirs(macos, exist_ok=True)
    os.makedirs(res, exist_ok=True)
    script = os.path.join(macos, "LokalAgent")
    q = lambda s: "'" + s.replace("'", "'\\''") + "'"    # noqa: E731
    with open(script, "w", encoding="utf-8") as f:
        f.write("#!/bin/sh\ncd %s || exit 1\nexec %s -m lokalagent %s\n" % (q(ROOT), q(launcher()), args))
    os.chmod(script, 0o755)
    icns = _icns()
    if icns:
        with open(os.path.join(res, "LokalAgent.icns"), "wb") as f:
            f.write(icns)
    with open(os.path.join(path, "Contents", "Info.plist"), "wb") as f:
        plistlib.dump({"CFBundleName": "LokalAgent", "CFBundleDisplayName": "LokalAgent",
                       "CFBundleIdentifier": "org.lokalagent.app", "CFBundleExecutable": "LokalAgent",
                       "CFBundleIconFile": "LokalAgent", "CFBundlePackageType": "APPL", "CFBundleVersion": "1",
                       "CFBundleShortVersionString": "1", "LSUIElement": False, "NSHighResolutionCapable": True}, f)


def _rm(path: str) -> None:
    import shutil
    if os.path.isdir(path):
        shutil.rmtree(path, ignore_errors=True)
    else:
        try:
            os.remove(path)
        except OSError:
            pass


# ---------------------------------------------------------------- Verknüpfungen

def create(kinds: list) -> list:
    made = []
    dirs = _dirs()
    for k in kinds:
        if k not in dirs:
            continue
        os.makedirs(dirs[k], exist_ok=True)
        path = os.path.join(dirs[k], NAME)
        if plat.IS_WIN:
            _make_lnk(path, "-m lokalagent --app")
        elif plat.IS_MAC:
            _rm(path)
            _make_app(path, "--app")
        else:
            _make_desktop(path, "--app")
        made.append(path)
    return made


def remove(kinds: list) -> None:
    dirs = _dirs()
    for k in kinds:
        if k in dirs:
            _rm(os.path.join(dirs[k], NAME))


# ---------------------------------------------------------------- Autostart

def _startup_path() -> str:
    forced = os.environ.get("LOKALAGENT_STARTUP_DIR")           # nur für Tests
    if plat.IS_WIN:
        d = forced or os.path.join(os.environ.get("APPDATA", ""), r"Microsoft\Windows\Start Menu\Programs\Startup")
        return os.path.join(d, "LokalAgent.lnk")
    if plat.IS_MAC:
        return os.path.join(forced or os.path.join(_home(), "Library", "LaunchAgents"), "org.lokalagent.app.plist")
    d = forced or os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.join(_home(), ".config"), "autostart")
    return os.path.join(d, "lokalagent.desktop")


def autostart_enabled() -> bool:
    return os.path.exists(_startup_path())


def autostart_set(enabled: bool) -> bool:
    path = _startup_path()
    if not enabled:
        _rm(path)
        return False
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if plat.IS_WIN:
        _make_lnk(path, "-m lokalagent --no-browser")
    elif plat.IS_MAC:
        with open(path, "wb") as f:
            plistlib.dump({"Label": "org.lokalagent.app", "RunAtLoad": True, "WorkingDirectory": ROOT,
                           "ProgramArguments": [launcher(), "-m", "lokalagent", "--no-browser"]}, f)
    else:
        _make_desktop(path, "--no-browser", autostart=True)
    return True
