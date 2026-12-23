"""Was einen Chat privat macht, und was davon dauerhaft gemerkt wird (private.json im Datenordner).

Zwei Dinge lassen sich nicht aus dem Verlauf des Chats selbst ablesen und stehen deshalb hier:
- „kept“: Ein Projektchat kennt sein Archiv. Verlässt ein Archivchat das Projekt (herausgenommen, verschoben, gelöscht,
  Projekt aufgelöst), bleibt der Projektchat privat. Gemerkt werden Art und Name der Quelle und von den Wörtern nur
  Prüfsummen, nicht der Text.
- „lifted“: Was der Nutzer über das Schloss freigegeben hat. Alles, was danach privat gelesen wird, zählt wieder.

Eine eigene Datei statt eines Feldes im Chat, weil ein laufender Auftrag seinen Chat mehrfach speichert und dabei
Änderungen von außen überschreiben würde.
"""
import hashlib
import json
import os
import re
import threading

from . import store

# Werkzeuge, deren Ergebnis private Daten enthalten kann
# search_history zählt bewusst nicht: Es liest nur diesen Chat, und was darin privat ist, wird schon an der Ursprungsnachricht erkannt.
# Sonst gälten auch die Ergebnisse früherer Websuchen als private Daten.
PRIVATE_TOOLS = {"read_file", "list_dir", "search_files", "show_file", "view_file", "run_command"}
# Browser-Werkzeuge zählen als privat, wenn die Seite mit Anmeldung geöffnet war (Nachricht trägt dann das Feld "private").

WORD = re.compile(r"[\w.@+-]+", re.U)
MAX_HASHES = 50000            # je Eintrag
_lock = threading.RLock()


def _path() -> str:
    return os.path.join(store.APPDIR, "private.json")


def _load() -> dict:
    try:
        with open(_path(), encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _save(data: dict) -> None:
    tmp = _path() + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
    store._replace(tmp, _path())


def record(cid: str) -> dict:
    r = _load().get(cid or "") or {}
    return {"kept": list(r.get("kept") or []), "lifted": list(r.get("lifted") or [])}


def digest(text: str) -> str:
    return hashlib.sha256(text.lower().encode("utf-8", "replace")).hexdigest()[:12]


def word_hashes(text: str) -> list:
    """Prüfsummen aller Wörter und aller Paare aufeinanderfolgender Wörter (ab 3 Zeichen, wie in netguard)."""
    words = [w.strip(".-+") for w in WORD.findall(text)]
    words = [w for w in words if len(w) >= 3]
    out = dict.fromkeys(digest(w) for w in words)
    out.update(dict.fromkeys(digest(a + " " + b) for a, b in zip(words, words[1:])))
    return list(out)[:MAX_HASHES]


def _label(args) -> str:
    try:
        a = json.loads(args or "{}")
        return str(a.get("path") or a.get("command") or a.get("pattern") or a.get("url") or "")[:200]
    except (ValueError, AttributeError):
        return ""


def items(chat: dict) -> list:
    """Die privaten Stücke im Verlauf dieses Chats: {"id", "kind", "label", "text"}."""
    out, calls = [], {}
    for m in (chat or {}).get("messages", []):
        role = m.get("role")
        for tc in m.get("tool_calls") or []:
            calls[tc.get("id")] = (tc.get("function") or {}).get("arguments")
        content = str(m.get("content") or "")
        ident = digest("%s|%s|%s|%s" % (role, m.get("tool_call_id"), m.get("ts"), content))
        if role == "tool" and (m.get("name") in PRIVATE_TOOLS or m.get("private")) and m.get("ok", True):
            kind = "page" if m.get("private") else "command" if m.get("name") == "run_command" else "read"
            out.append({"id": ident, "kind": kind, "label": _label(calls.get(m.get("tool_call_id"))) or str(m.get("name") or ""),
                        "text": content})
        elif role == "user" and (m.get("images") or m.get("files")):
            shown = str(m.get("display") or "")
            if m.get("images"):
                out.append({"id": "i" + ident, "kind": "image", "label": str(len(m["images"])), "text": ""})
            if m.get("files"):
                text = content[len(shown):] if content.startswith(shown) else content
                out.append({"id": "f" + ident, "kind": "file", "label": ", ".join(str(f) for f in m["files"])[:200], "text": text})
    return out


def typed(chat: dict) -> str:
    """Was der Nutzer selbst geschrieben hat (ohne angehängte Dateiinhalte)."""
    return "\n".join(str(m.get("display") or ("" if m.get("files") else m.get("content")) or "")
                     for m in (chat or {}).get("messages", []) if m.get("role") == "user")


def keep(cid: str, old: dict) -> None:
    """Vor dem Weggang eines Archivchats: Sein Privates am Projektchat cid festhalten."""
    own = set(word_hashes(typed(old)))
    with _lock:
        data = _load()
        r = data.get(cid) or {}
        kept = list(r.get("kept") or [])
        have = {e.get("id") for e in kept} | set(r.get("lifted") or [])
        new = [{"id": i["id"], "kind": i["kind"], "label": i["label"], "from": str(old.get("title") or ""),
                "words": [h for h in word_hashes(i["text"]) if h not in own]}
               for i in items(old) if i["id"] not in have]
        new += [e for e in record(old.get("id", ""))["kept"] if e.get("id") not in have]     # was er selbst schon geerbt hatte
        if not new:
            return
        data[cid] = {"kept": kept + new, "lifted": list(r.get("lifted") or [])}
        _save(data)


def set_lifted(cid: str, ids: list) -> None:
    """Freigegebene Stücke merken. Leere Liste: Der Schutz gilt wieder für alles."""
    with _lock:
        data = _load()
        r = data.get(cid) or {}
        data[cid] = {"kept": list(r.get("kept") or []), "lifted": list(ids)}
        _save(data)


def forget(cid: str) -> None:
    with _lock:
        data = _load()
        if data.pop(cid, None) is not None:
            _save(data)
