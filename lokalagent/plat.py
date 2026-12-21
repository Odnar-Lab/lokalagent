"""Betriebssystem: alles, was unter Windows, macOS und Linux verschieden ist, steht hier."""

import os
import shutil
import signal
import subprocess
import time
import sys

IS_WIN = os.name == "nt"
IS_MAC = sys.platform == "darwin"
IS_LINUX = sys.platform.startswith("linux")
NAME = "windows" if IS_WIN else "macos" if IS_MAC else "linux"
LABEL = {"windows": "Windows", "macos": "macOS", "linux": "Linux"}[NAME]
NOWIN = 0x08000000 if IS_WIN else 0            # kein Konsolenfenster (nur Windows)
SERVER_NAME = "llama-server.exe" if IS_WIN else "llama-server"


def machine() -> str:
    import platform as _p
    return _p.machine().lower()


def is_apple_silicon() -> bool:
    return IS_MAC and machine() in ("arm64", "aarch64")


def data_dir() -> str:
    """Ordner für Konfiguration, Chats und Protokoll."""
    home = os.path.expanduser("~")
    if IS_WIN:
        return os.path.join(os.environ.get("APPDATA") or home, "LokalAgent")
    if IS_MAC:
        return os.path.join(home, "Library", "Application Support", "LokalAgent")
    return os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.join(home, ".config"), "LokalAgent")


def user_dir() -> str:
    """Standardordner für Arbeitsordner und Modelle (liegt im Benutzerordner)."""
    return os.path.join(os.path.expanduser("~"), "LokalAgent")


def popen_kwargs(own_group: bool = False) -> dict:
    """Zusatzargumente für subprocess: unter Windows ohne Fenster, sonst auf Wunsch in eigener Prozessgruppe."""
    if IS_WIN:
        return {"creationflags": NOWIN}
    return {"start_new_session": True} if own_group else {}


def server_env(exe: str, extra: dict = None) -> dict:
    """Umgebung für llama-server: unter Linux die mitgelieferten Bibliotheken (.so) im Programmordner zuerst suchen."""
    env = dict(os.environ, **(extra or {}))
    if IS_LINUX:
        d = os.path.dirname(os.path.abspath(exe))
        env["LD_LIBRARY_PATH"] = d + (os.pathsep + env["LD_LIBRARY_PATH"] if env.get("LD_LIBRARY_PATH") else "")
    return env


def kill_tree(proc) -> None:
    """Beendet einen Prozess samt Kindprozessen."""
    try:
        if IS_WIN:
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True, creationflags=NOWIN)
        else:
            try:
                os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
            except (ProcessLookupError, PermissionError, OSError):
                proc.kill()
    except Exception:      # noqa: BLE001
        pass


def process_name(pid: int) -> str:
    """Programmname eines laufenden Prozesses ("" wenn er nicht existiert)."""
    try:
        if IS_WIN:
            r = subprocess.run(["tasklist", "/FI", "PID eq %d" % pid, "/FO", "CSV", "/NH"], capture_output=True,
                               text=True, timeout=10, creationflags=NOWIN)
            line = (r.stdout or "").strip().splitlines()
            return line[0].split('","')[0].strip('"') if line and line[0].startswith('"') else ""
        if IS_LINUX:
            with open("/proc/%d/comm" % pid, encoding="utf-8") as f:
                return f.read().strip()
        r = subprocess.run(["ps", "-p", str(pid), "-o", "comm="], capture_output=True, text=True, timeout=10)
        return os.path.basename((r.stdout or "").strip())
    except (OSError, subprocess.SubprocessError, ValueError):
        return ""


def kill_pid(pid: int) -> None:
    try:
        if IS_WIN:
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(pid)], capture_output=True, creationflags=NOWIN)
        else:
            os.kill(pid, signal.SIGTERM)
            for _ in range(50):
                time.sleep(0.2)
                os.kill(pid, 0)          # wirft, sobald der Prozess weg ist
            os.kill(pid, signal.SIGKILL)
    except (OSError, subprocess.SubprocessError):
        pass


def shell_label() -> str:
    return "PowerShell" if IS_WIN else os.path.basename(_posix_shell())


def _posix_shell() -> str:
    for c in (shutil.which("bash"), "/bin/bash", shutil.which("zsh"), "/bin/zsh", shutil.which("sh"), "/bin/sh"):
        if c and os.path.exists(c):
            return c
    return "/bin/sh"


def shell_argv(command: str) -> list:
    """Befehlszeile, mit der ein Agenten-Befehl ausgeführt wird."""
    if IS_WIN:
        return ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", command]
    return [_posix_shell(), "-c", command]


def open_url(url: str) -> None:
    import webbrowser
    webbrowser.open(url)


def tailscale_exe() -> str:
    cands = [shutil.which("tailscale")]
    if IS_WIN:
        cands.append(r"C:\Program Files\Tailscale\tailscale.exe")
    elif IS_MAC:
        cands += ["/Applications/Tailscale.app/Contents/MacOS/Tailscale", "/opt/homebrew/bin/tailscale", "/usr/local/bin/tailscale"]
    else:
        cands += ["/usr/bin/tailscale", "/usr/local/bin/tailscale"]
    return next((p for p in cands if p and os.path.exists(p)), "")
