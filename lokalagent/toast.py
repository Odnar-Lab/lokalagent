"""Eigene Windows-Meldung mit Name und Zeichen von LokalAgent statt der Meldung des Browsers.

Dafür stehen zwei Einträge im Benutzerteil der Registrierung (HKCU, ohne Adminrechte): Name und Zeichen der Meldung sowie
die Adresse „lokalagent-focus:“, die beim Klick das Fenster nach vorn holt. Beim Ausschalten werden beide entfernt.
Die Texte gehen als Umgebungsvariable an PowerShell und werden nie Teil des Befehls."""

import os
import subprocess
import sys
from xml.sax.saxutils import escape

from . import plat

APP_ID = "LokalAgent.Notify"
PROTOCOL = "lokalagent-focus"
_APP_KEY = r"Software\Classes\AppUserModelId" + "\\" + APP_ID
_PROTO_KEY = r"Software\Classes" + "\\" + PROTOCOL
_HERE = os.path.dirname(os.path.abspath(__file__))

SCRIPT = (
    "$ErrorActionPreference='Stop';"
    "$null=[Windows.UI.Notifications.ToastNotificationManager,Windows.UI.Notifications,ContentType=WindowsRuntime];"
    "$null=[Windows.Data.Xml.Dom.XmlDocument,Windows.Data.Xml.Dom.XmlDocument,ContentType=WindowsRuntime];"
    "$x=New-Object Windows.Data.Xml.Dom.XmlDocument; $x.LoadXml($env:LA_TOAST);"
    "[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier('" + APP_ID + "')"
    ".Show((New-Object Windows.UI.Notifications.ToastNotification $x))"
)


def available() -> bool:
    return plat.IS_WIN


def xml(title: str, body: str) -> str:
    """Meldung, die lange stehen bleibt (rund 25 s) und beim Klick das Fenster holt."""
    def clean(s):
        return escape("".join(c for c in str(s) if c >= " "))[:200]
    return ('<toast duration="long" activationType="protocol" launch="%s:"><visual><binding template="ToastGeneric">'
            '<text>%s</text><text>%s</text></binding></visual></toast>' % (PROTOCOL, clean(title), clean(body)))


def focus_command() -> str:
    exe = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
    if not os.path.isfile(exe):
        exe = sys.executable
    return '"%s" -I "%s"' % (exe, os.path.join(_HERE, "focuswin.py"))      # ohne %1: die Adresse wird nicht übergeben


def register() -> None:
    import winreg
    values = {
        _APP_KEY: {"DisplayName": "LokalAgent", "IconUri": os.path.join(_HERE, "web", "icon.png")},
        _PROTO_KEY: {"": "URL:LokalAgent", "URL Protocol": ""},
        _PROTO_KEY + r"\shell\open\command": {"": focus_command()},
    }
    for path, entries in values.items():
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, path) as k:
            for name, value in entries.items():
                winreg.SetValueEx(k, name, 0, winreg.REG_SZ, value)


def unregister() -> None:
    import winreg
    for path in (_PROTO_KEY + r"\shell\open\command", _PROTO_KEY + r"\shell\open", _PROTO_KEY + r"\shell", _PROTO_KEY, _APP_KEY):
        try:
            winreg.DeleteKey(winreg.HKEY_CURRENT_USER, path)
        except OSError:
            pass            # nicht vorhanden


def show(title: str, body: str) -> bool:
    """Meldung anzeigen. False, wenn Windows sie nicht annimmt: Dann meldet sich der Browser wie bisher."""
    try:
        register()
        exe = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), r"System32\WindowsPowerShell\v1.0\powershell.exe")
        r = subprocess.run([exe, "-NoProfile", "-NonInteractive", "-Command", SCRIPT], env=dict(os.environ, LA_TOAST=xml(title, body)),
                           stdin=subprocess.DEVNULL, capture_output=True, timeout=20, **plat.popen_kwargs())
        return r.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False
