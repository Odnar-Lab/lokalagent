"""Hardware-Erkennung: GPU (NVIDIA, Apple Silicon), RAM, CPU, Stromversorgung. Windows, macOS und Linux."""

import glob
import json
import os
import re
import shutil
import struct
import subprocess
import threading
import time

from . import plat

NOWIN = plat.NOWIN


def run(cmd, timeout=20):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout,
                           errors="replace", stdin=subprocess.DEVNULL, **plat.popen_kwargs())
        return r.returncode, r.stdout
    except (OSError, subprocess.SubprocessError):
        return -1, ""


def _read(path: str) -> str:
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return ""


# ---------------------------------------------------------------- Arbeitsspeicher

def ram() -> dict:
    if plat.IS_WIN:
        import ctypes

        class MemStatus(ctypes.Structure):
            _fields_ = [("dwLength", ctypes.c_uint32), ("dwMemoryLoad", ctypes.c_uint32),
                        ("ullTotalPhys", ctypes.c_uint64), ("ullAvailPhys", ctypes.c_uint64),
                        ("ullTotalPageFile", ctypes.c_uint64), ("ullAvailPageFile", ctypes.c_uint64),
                        ("ullTotalVirtual", ctypes.c_uint64), ("ullAvailVirtual", ctypes.c_uint64),
                        ("ullAvailExtendedVirtual", ctypes.c_uint64)]
        s = MemStatus()
        s.dwLength = ctypes.sizeof(s)
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(s))
        return {"total": s.ullTotalPhys, "free": s.ullAvailPhys}
    if plat.IS_MAC:
        return _ram_mac()
    return _ram_linux()


def _ram_linux() -> dict:
    info = {}
    for line in _read("/proc/meminfo").splitlines():
        k, _, v = line.partition(":")
        m = re.match(r"\s*(\d+)", v)
        if m:
            info[k] = int(m.group(1)) * 1024
    total = info.get("MemTotal", 0)
    free = info.get("MemAvailable", info.get("MemFree", 0))
    return {"total": total, "free": min(free, total) if total else free}


def _ram_mac() -> dict:
    code, out = run(["sysctl", "-n", "hw.memsize"], 5)
    total = int(out.strip()) if code == 0 and out.strip().isdigit() else 0
    free = 0
    code, out = run(["vm_stat"], 5)
    if code == 0:
        m = re.search(r"page size of (\d+) bytes", out)
        page = int(m.group(1)) if m else 4096
        pages = 0
        for key in ("Pages free", "Pages inactive", "Pages speculative"):
            mm = re.search(key + r":\s+(\d+)", out)
            if mm:
                pages += int(mm.group(1))
        free = pages * page
    return {"total": total, "free": min(free, total) if total else free}


# ---------------------------------------------------------------- Grafikkarte

def _nvidia_smi():
    cands = [shutil.which("nvidia-smi")]
    if plat.IS_WIN:
        cands += [os.path.expandvars(r"%SystemRoot%\System32\nvidia-smi.exe"),
                  os.path.expandvars(r"%ProgramFiles%\NVIDIA Corporation\NVSMI\nvidia-smi.exe")]
    else:
        cands += ["/usr/bin/nvidia-smi", "/usr/local/bin/nvidia-smi", "/usr/lib/wsl/lib/nvidia-smi"]
    for p in cands:
        if p and os.path.exists(p):
            return p
    return None


_gpu_cache = (0.0, None)


def gpu(fresh: bool = False):
    """Erste NVIDIA-Karte oder None. Speicherangaben in Byte. Kurz zwischengespeichert (2 s)."""
    global _gpu_cache
    if not fresh and time.time() - _gpu_cache[0] < 2:
        return _gpu_cache[1]
    result = _gpu_query()
    _gpu_cache = (time.time(), result)
    return result


def _gpu_query():
    exe = _nvidia_smi()
    if not exe:
        return None
    code, out = run([exe, "--query-gpu=name,memory.total,memory.used,memory.free,driver_version,"
                          "clocks.sm,clocks.max.sm,temperature.gpu",
                     "--format=csv,noheader,nounits"], 10)
    if code != 0 or not out.strip():
        return None
    f = [x.strip() for x in out.strip().splitlines()[0].split(",")]
    try:
        mib = 1024 * 1024
        return {"vendor": "nvidia", "name": f[0], "total": int(f[1]) * mib, "used": int(f[2]) * mib,
                "free": int(f[3]) * mib, "driver": f[4],
                "clock": int(f[5]) if f[5].isdigit() else 0,
                "clock_max": int(f[6]) if f[6].isdigit() else 0,
                "temp": int(f[7]) if f[7].isdigit() else 0}
    except (ValueError, IndexError):
        return None


def apple_chip():
    """Name des Apple-Chips (zum Beispiel „Apple M2 Pro“) oder None. Die GPU nutzt dort den normalen Arbeitsspeicher."""
    if not plat.is_apple_silicon():
        return None
    code, out = run(["sysctl", "-n", "machdep.cpu.brand_string"], 5)
    return out.strip() if code == 0 and out.strip() else "Apple Silicon"


# ---------------------------------------------------------------- Prozessor

_cpu_cache = {}
_cpu_lock = threading.Lock()


def _perf_cores_win() -> int:
    """Anzahl der Performance-Kerne bei Hybrid-CPUs (Intel P/E-Kerne), sonst 0."""
    try:
        import ctypes
        k = ctypes.windll.kernel32
        k.GetLogicalProcessorInformationEx.argtypes = [ctypes.c_int, ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32)]
        size = ctypes.c_uint32(0)
        k.GetLogicalProcessorInformationEx(0, None, ctypes.byref(size))
        buf = ctypes.create_string_buffer(size.value)
        if not k.GetLogicalProcessorInformationEx(0, buf, ctypes.byref(size)):
            return 0
        raw, off, classes = buf.raw[:size.value], 0, []
        while off + 10 <= len(raw):
            rel, sz = struct.unpack_from("<II", raw, off)
            if rel == 0:
                classes.append(raw[off + 9])      # EfficiencyClass: höher = schneller
            off += max(sz, 8)
        if classes and min(classes) != max(classes):
            return classes.count(max(classes))
    except Exception:       # noqa: BLE001
        pass
    return 0


def _cpu_win(info: dict) -> None:
    code, out = run(["powershell.exe", "-NoProfile", "-Command",
                     "Get-CimInstance Win32_Processor | Select-Object Name,NumberOfCores,"
                     "NumberOfLogicalProcessors | ConvertTo-Json -Compress"], 30)
    try:
        data = json.loads(out)
        if isinstance(data, list):
            data = data[0]
        info.update(name=str(data["Name"]).strip(), physical=int(data["NumberOfCores"]),
                    logical=int(data["NumberOfLogicalProcessors"]))
    except (ValueError, KeyError, TypeError):
        info["physical"] = max(1, info["logical"] // 2)
    info["perf"] = _perf_cores_win() or info["physical"]      # schnelle Kerne: beste Thread-Zahl für llama.cpp


def _cpulist(text: str) -> set:
    out = set()
    for part in text.strip().split(","):
        a, _, b = part.partition("-")
        if a.strip().isdigit():
            out.update(range(int(a), int(b or a) + 1))
    return out


def _cpu_linux(info: dict) -> None:
    text = _read("/proc/cpuinfo")
    m = re.search(r"model name\s*:\s*(.+)", text) or re.search(r"Hardware\s*:\s*(.+)", text) or re.search(r"Model\s*:\s*(.+)", text)
    if m:
        info["name"] = m.group(1).strip()
    cores = set()
    for d in glob.glob("/sys/devices/system/cpu/cpu[0-9]*/topology"):
        cid = _read(os.path.join(d, "core_id")).strip()
        pid = _read(os.path.join(d, "physical_package_id")).strip()
        if cid:
            cores.add((pid, cid))
    info["physical"] = len(cores) or max(1, info["logical"] // 2)
    # Intel-Hybrid-CPUs: nur die Performance-Kerne zählen
    perf = 0
    pset = _cpulist(_read("/sys/devices/cpu_core/cpus"))
    if pset:
        pc = {(_read("/sys/devices/system/cpu/cpu%d/topology/physical_package_id" % i).strip(),
               _read("/sys/devices/system/cpu/cpu%d/topology/core_id" % i).strip()) for i in pset}
        if len(pc) < info["physical"]:
            perf = len(pc)
    info["perf"] = perf or info["physical"]


def _cpu_mac(info: dict) -> None:
    def sysctl(key):
        code, out = run(["sysctl", "-n", key], 5)
        return out.strip() if code == 0 else ""
    info["name"] = sysctl("machdep.cpu.brand_string") or "Apple"
    for key, field in (("hw.physicalcpu", "physical"), ("hw.logicalcpu", "logical")):
        v = sysctl(key)
        if v.isdigit():
            info[field] = int(v)
    if not info["physical"]:
        info["physical"] = max(1, info["logical"] // 2)
    p = sysctl("hw.perflevel0.physicalcpu")          # Apple Silicon: schnelle Kerne
    info["perf"] = int(p) if p.isdigit() and int(p) > 0 else info["physical"]


def cpu() -> dict:
    with _cpu_lock:
        if _cpu_cache:
            return dict(_cpu_cache)
        info = {"name": "", "physical": 0, "logical": os.cpu_count() or 1, "perf": 0}
        try:
            (_cpu_win if plat.IS_WIN else _cpu_mac if plat.IS_MAC else _cpu_linux)(info)
        except Exception:       # noqa: BLE001
            pass
        info["physical"] = info["physical"] or max(1, info["logical"] // 2)
        info["perf"] = info["perf"] or info["physical"]
        _cpu_cache.update(info)
        return dict(info)


# ---------------------------------------------------------------- Strom

# Gehäusetypen laut SMBIOS, die keinen eingebauten Akku haben (Desktop, Tower, Mini-PC, All-in-One …)
_DESKTOP_CHASSIS = {3, 4, 5, 6, 7, 13, 15, 16, 17, 23, 24, 35, 36}


def _linux_power(root: str = "/sys") -> dict:
    """Linux: nur der Akku des Rechners zählt, nicht der von Funkmaus, Tastatur oder Controller (scope „Device“)."""
    chassis = _read(os.path.join(root, "class", "dmi", "id", "chassis_type")).strip()
    if chassis.isdigit() and int(chassis) in _DESKTOP_CHASSIS:
        return {"ac": True, "battery": None}
    ac, pct, system_bat = None, None, False
    for d in sorted(glob.glob(os.path.join(root, "class", "power_supply", "*"))):
        kind = _read(os.path.join(d, "type")).strip()
        scope = _read(os.path.join(d, "scope")).strip().lower()
        name = os.path.basename(d).lower()
        if scope == "device" or name.startswith(("hid", "hidpp", "wacom", "ps-controller", "sony_controller",
                                                  "nintendo", "xpadneo", "apple-magic", "magicmouse")):
            continue
        if kind == "Mains":
            on = _read(os.path.join(d, "online")).strip() == "1"
            ac = on if ac is None else (ac or on)
        elif kind == "Battery":
            system_bat = True
            cap = _read(os.path.join(d, "capacity")).strip()
            pct = int(cap) if cap.isdigit() else pct
            if ac is None:
                st = _read(os.path.join(d, "status")).strip()
                if st:
                    ac = st in ("Charging", "Full", "Not charging")
    if not system_bat:          # kein Akku im Rechner: läuft am Stromnetz
        return {"ac": True, "battery": None}
    return {"ac": ac, "battery": pct}


def power() -> dict:
    if plat.IS_WIN:
        import ctypes

        class Power(ctypes.Structure):
            _fields_ = [("ACLineStatus", ctypes.c_ubyte), ("BatteryFlag", ctypes.c_ubyte),
                        ("BatteryLifePercent", ctypes.c_ubyte), ("SystemStatusFlag", ctypes.c_ubyte),
                        ("BatteryLifeTime", ctypes.c_uint32), ("BatteryFullLifeTime", ctypes.c_uint32)]
        s = Power()
        if not ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(s)):
            return {"ac": None, "battery": None}
        if s.BatteryFlag != 255 and s.BatteryFlag & 128:     # 128 = kein Akku im System
            return {"ac": True, "battery": None}
        pct = s.BatteryLifePercent if s.BatteryLifePercent <= 100 else None
        return {"ac": {0: False, 1: True}.get(s.ACLineStatus), "battery": pct}
    if plat.IS_MAC:
        code, out = run(["pmset", "-g", "batt"], 5)
        if code != 0 or not out:
            return {"ac": None, "battery": None}
        if "InternalBattery" not in out:                   # Mac mini, iMac, Mac Studio
            return {"ac": True, "battery": None}
        m = re.search(r"(\d+)%", out)
        return {"ac": "AC Power" in out if "drawing from" in out else None,
                "battery": int(m.group(1)) if m else None}
    return _linux_power()


def disk_free(path: str) -> int:
    """Freier Platz in Bytes auf dem Laufwerk, auf dem der Ordner liegt (oder sein nächster vorhandener Elternordner)."""
    p = os.path.abspath(path)
    while p and not os.path.exists(p):
        parent = os.path.dirname(p)
        if parent == p:
            break
        p = parent
    try:
        return shutil.disk_usage(p).free
    except OSError:
        return -1


def snapshot() -> dict:
    return {"gpu": gpu(), "ram": ram(), "cpu": cpu(), "power": power(), "ts": time.time(),
            "os": plat.NAME, "apple": apple_chip()}
