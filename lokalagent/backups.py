"""Sicherungen für „Rückgängig“: Bevor ein Agent eine vorhandene Datei ändert, wird ihr Stand vor dem Auftrag aufgehoben.

Damit sich kein Datenmüll ansammelt:
- nur Dateien, die es schon gab,
- je Auftrag und Datei nur eine Kopie (der Stand vor dem Auftrag),
- höchstens MAX_FILE je Datei und MAX_TOTAL insgesamt (die ältesten fallen zuerst weg),
- gelöscht nach MAX_AGE Sekunden, nach „Rückgängig“ und mit dem Chat.
Die Sicherungen liegen im Datenordner von LokalAgent, der für Agenten gesperrt ist.
"""
import hashlib
import json
import os
import re
import shutil
import time

from . import store
from .i18n import tr

DIR = os.path.join(store.APPDIR, "backups")
MAX_FILE = 10 * 1024 * 1024
MAX_TOTAL = 200 * 1024 * 1024
MAX_AGE = 7 * 24 * 3600
_ID = re.compile(r"^[0-9a-f]{16}$")
_CHAT = re.compile(r"^\w{1,64}$")


class Changed(RuntimeError):
    """Die Datei wurde nach der Änderung durch den Agenten noch einmal verändert."""


def _paths(chat_id: str, bid: str):
    if not _CHAT.match(chat_id or "") or not _ID.match(bid or ""):
        raise ValueError(tr("Ungültige Angabe"))
    base = os.path.join(DIR, chat_id, bid)
    return base + ".bin", base + ".json"


def _sha(path: str) -> str:
    try:
        with open(path, "rb") as f:
            return hashlib.sha256(f.read(MAX_FILE * 4)).hexdigest()
    except OSError:
        return ""


def _meta(path: str) -> dict:
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _write_meta(path: str, meta: dict) -> None:
    with open(path, "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False)


def save(chat_id: str, turn: str, path: str):
    """Vor dem Überschreiben aufrufen. Gibt (Kennung, neu) zurück; ("", False), wenn nichts gesichert wurde."""
    if not chat_id or not os.path.isfile(path):
        return "", False
    bid = hashlib.sha256(("%s|%s" % (turn, os.path.normcase(path))).encode("utf-8")).hexdigest()[:16]
    data, meta = _paths(chat_id, bid)
    if os.path.exists(meta):                 # in diesem Auftrag schon gesichert: der ältere Stand zählt
        return bid, False
    try:
        if os.path.getsize(path) > MAX_FILE:
            return "", False
        os.makedirs(os.path.dirname(data), exist_ok=True)
        shutil.copyfile(path, data)
        _write_meta(meta, {"path": path, "ts": time.time(), "after": ""})
    except OSError:
        return "", False                     # ohne Sicherung weiterarbeiten; die Karte zeigt dann keinen Knopf
    prune(keep=data)
    return bid, True


def note_after(chat_id: str, bid: str) -> None:
    """Nach dem Schreiben: Stand merken, damit spätere eigene Änderungen des Nutzers nicht stillschweigend verloren gehen."""
    if not bid:
        return
    _, meta = _paths(chat_id, bid)
    m = _meta(meta)
    if m:
        m["after"] = _sha(m["path"])
        _write_meta(meta, m)


def restore(chat_id: str, bid: str, force: bool = False) -> str:
    data, meta = _paths(chat_id, bid)
    m = _meta(meta)
    if not m or not os.path.isfile(data):
        raise ValueError(tr("Für diese Änderung gibt es keine Sicherung mehr."))
    path = m["path"]
    if os.path.normcase(os.path.realpath(path)) != os.path.normcase(path):
        raise ValueError(tr("Der Pfad zeigt inzwischen woanders hin. Nicht wiederhergestellt: {0}", path))
    if not force and _sha(path) != m.get("after"):
        raise Changed(tr("Die Datei wurde seit der Änderung noch einmal verändert."))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    shutil.copyfile(data, path)
    for p in (data, meta):
        os.remove(p)
    return path


def delete_chat(chat_id: str) -> None:
    if _CHAT.match(chat_id or ""):
        shutil.rmtree(os.path.join(DIR, chat_id), ignore_errors=True)


def prune(keep: str = "") -> None:
    """Alte Sicherungen löschen und die Gesamtgröße begrenzen. keep: die gerade angelegte Kopie."""
    now, found = time.time(), []
    for d, _, files in os.walk(DIR):
        for n in files:
            if n.endswith(".bin"):
                p = os.path.join(d, n)
                try:
                    st = os.stat(p)
                except OSError:
                    continue
                found.append((_meta(p[:-4] + ".json").get("ts", 0), st.st_size, p))
    total = sum(s for _, s, _ in found)
    for ts, size, p in sorted(found):
        if p != keep and (now - ts > MAX_AGE or total > MAX_TOTAL):
            for q in (p, p[:-4] + ".json"):
                try:
                    os.remove(q)
                except OSError:
                    pass
            total -= size
    for n in os.listdir(DIR) if os.path.isdir(DIR) else []:
        try:
            os.rmdir(os.path.join(DIR, n))       # nur leere Ordner verschwinden
        except OSError:
            pass
