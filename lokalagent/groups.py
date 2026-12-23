"""Ordner und Projekte für Chats.

Ein Ordner sortiert nur: Die Chats darin bleiben, wie sie sind.
Ein Projekt hat einen laufenden Projektchat und einen eigenen Arbeitsordner. Alle anderen Chats mit derselben Gruppe
sind sein Archiv: lesbar und durchsuchbar, aber abgeschlossen. Nimmt man einen Chat wieder heraus, ist er wie vorher.

Gespeichert wird in groups.json im Datenordner; welcher Gruppe ein Chat gehört, steht im Chat selbst (chat["group"]).
"""
import json
import os
import re
import threading
import time

from . import plat, privmark, store
from .i18n import tr

KINDS = ("folder", "project")
KNOWLEDGE_SHARE = 0.2        # Anteil des Kontexts, den das Projektwissen höchstens belegt
_lock = threading.RLock()


def _path() -> str:
    return os.path.join(store.APPDIR, "groups.json")


def all_groups() -> list:
    try:
        with open(_path(), encoding="utf-8") as f:
            data = json.load(f)
        return [g for g in data.get("groups", []) if isinstance(g, dict) and g.get("kind") in KINDS]
    except (OSError, ValueError, AttributeError):
        return []


def _write(groups: list) -> None:
    tmp = _path() + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"groups": groups}, f, ensure_ascii=False, indent=1)
    store._replace(tmp, _path())           # versucht es erneut, falls Windows die Datei kurz sperrt


def get(gid: str):
    return next((g for g in all_groups() if g["id"] == gid), None) if gid else None


def of_chat(chat: dict):
    return get((chat or {}).get("group") or "")


def project_of(chat: dict):
    """Das Projekt, wenn dieser Chat der Projektchat ist, sonst None."""
    g = of_chat(chat)
    return g if g and g["kind"] == "project" and g.get("chat") == chat.get("id") else None


def is_archived(chat: dict) -> bool:
    g = of_chat(chat)
    return bool(g and g["kind"] == "project" and g.get("chat") != chat.get("id"))


def members(group: dict) -> list:
    """Archivchats eines Projekts (vollständig geladen), die neuesten zuerst."""
    out = []
    for entry in store.chat_list():
        if entry.get("group") == group["id"] and entry["id"] != group.get("chat"):
            c = store.chat_get(entry["id"])
            if c:
                out.append(c)
    return out


def _keep(group: dict, leaving: list) -> None:
    """Chats verlassen ein Projekt: Hat der Projektchat schon gearbeitet, bleibt ihr Privates an ihm hängen."""
    main = store.chat_get(group.get("chat") or "") if group and group["kind"] == "project" else None
    if not main or not main.get("messages"):
        return
    for c in leaving:
        if c and c["id"] != main["id"]:
            privmark.keep(main["id"], c)


def save_brief(cid: str, gid: str, brief: dict) -> bool:
    """Kurzfassung nur speichern, wenn es den Chat noch gibt und er noch zum Projekt gehört.
    Frisch geladen: Titel oder Ordner können sich während des Zusammenfassens geändert haben."""
    with _lock:
        chat = store.chat_get(cid)
        if not chat or chat.get("group") != gid:
            return False
        chat["brief"] = brief
        store.chat_save(chat, touch=False)
        return True


def delete_chat(cid: str) -> None:
    """Löscht einen Chat. Unter derselben Sperre wie save_brief, damit ihn niemand zurückspeichert."""
    with _lock:
        chat = store.chat_get(cid)
        if chat:
            forget(chat)
            g = of_chat(chat)
            _keep(g, [chat])
        store.chat_delete(cid)
        privmark.forget(cid)


def default_workspace(name: str) -> str:
    safe = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name).strip(" .")[:60] or "1"
    # Ohne Doppelpunkt: Windows erlaubt ihn in Ordnernamen nicht
    return os.path.join(plat.user_dir(), "Projekte", tr("Arbeitsordner - Projekt {0}", safe))


def _workspace(path: str, name: str) -> str:
    path = os.path.expanduser(str(path or "").strip()) or default_workspace(name)
    if not os.path.isabs(path):
        raise ValueError(tr("Der Arbeitsordner braucht einen vollständigen Pfad."))
    path = os.path.realpath(path)
    appdir = os.path.realpath(store.APPDIR)
    a, b = os.path.normcase(path), os.path.normcase(appdir)
    if a == b or a.startswith(b + os.sep) or b.startswith(a.rstrip(os.sep) + os.sep):
        raise ValueError(tr("Der Arbeitsordner darf den Datenordner von LokalAgent nicht enthalten."))
    try:
        os.makedirs(path, exist_ok=True)
    except OSError as e:
        raise ValueError(tr("Der Arbeitsordner lässt sich nicht anlegen: {0}", e)) from None
    return path


def _set_group(chat: dict, gid: str) -> None:
    if gid:
        chat["group"] = gid
    else:
        chat.pop("group", None)
    store.chat_save(chat, touch=False)


def create(kind: str, name: str, workspace: str = "", agent_id: str = "") -> dict:
    name = str(name or "").strip()[:60]
    if kind not in KINDS or not name:
        raise ValueError(tr("Bitte einen Namen eingeben."))
    with _lock:
        g = {"id": store.new_id(), "kind": kind, "name": name, "created": time.time()}
        if kind == "project":
            if not any(a["id"] == agent_id for a in store.get()["agents"]):
                raise ValueError(tr("Agent nicht gefunden"))
            g["workspace"] = _workspace(workspace, name)
            chat = store.chat_new(agent_id, name)
            g["chat"] = chat["id"]
            chat["group"] = g["id"]
            store.chat_save(chat)
        _write(all_groups() + [g])
        return g


def rename(gid: str, name: str) -> None:
    name = str(name or "").strip()[:60]
    with _lock:
        groups = all_groups()
        g = next((x for x in groups if x["id"] == gid), None)
        if not g or not name:
            raise ValueError(tr("Bitte einen Namen eingeben."))
        g["name"] = name
        _write(groups)
        chat = store.chat_get(g["chat"]) if g.get("chat") else None
        if chat:
            chat["title"] = name
            store.chat_save(chat, touch=False)


def dissolve(gid: str) -> None:
    """Löst die Gruppe auf. Kein Chat wird gelöscht, alle stehen danach wieder einzeln in der Liste."""
    with _lock:
        _keep(get(gid), [store.chat_get(e["id"]) for e in store.chat_list() if e.get("group") == gid])
        for entry in store.chat_list():
            if entry.get("group") == gid:
                c = store.chat_get(entry["id"])
                if c:
                    _set_group(c, "")
        _write([g for g in all_groups() if g["id"] != gid])


def move(chat: dict, gid: str) -> None:
    with _lock:
        target = get(gid)
        if gid and not target:
            raise ValueError(tr("Ordner oder Projekt nicht gefunden."))
        if project_of(chat):
            raise ValueError(tr("Der Projektchat bleibt in seinem Projekt."))
        if chat.get("group") != gid:
            _keep(of_chat(chat), [chat])
        _set_group(chat, gid)


def forget(chat: dict) -> None:
    """Vor dem Löschen eines Chats: War er ein Projektchat, wird das Projekt aufgelöst."""
    g = project_of(chat) if chat else None
    if g:
        dissolve(g["id"])


def apply_agent(chat: dict, agent: dict) -> dict:
    """Im Projektchat arbeitet der Agent im Arbeitsordner des Projekts."""
    g = project_of(chat)
    return dict(agent, workspace=g["workspace"]) if g else agent


def brief_of(chat: dict) -> str:
    """Kurzfassung eines Archivchats: die vom Modell erstellte, sonst Zusammenfassung oder die Anliegen des Nutzers."""
    brief = chat.get("brief") or {}
    if brief.get("text") and brief.get("count") == len(chat["messages"]):
        return brief["text"]
    text = (chat.get("summary") or {}).get("text") or ""
    if text:
        return text
    asked = [(m.get("display") or m.get("content") or "").strip().replace("\n", " ")[:200]
             for m in chat["messages"] if m.get("role") == "user"]
    return "\n".join("- " + a for a in asked[-8:] if a)


def knowledge(chat: dict, limit: int) -> str:
    """Block für den Systemprompt des Projektchats."""
    g = project_of(chat)
    if not g:
        return ""
    old = members(g)
    head = tr("Du arbeitest im Projekt „{0}“. Arbeitsordner des Projekts: {1}.", g["name"], g["workspace"])
    if not old:
        return head
    budget = int(limit * KNOWLEDGE_SHARE * 3)          # etwa 3 Zeichen je Token
    each = max(300, budget // len(old))
    parts, used = [], 0
    for c in old:
        entry = "### %s (chat=%s)\n%s" % (c.get("title", ""), c["id"], brief_of(c)[:each])
        if used + len(entry) > budget and parts:
            parts.append(tr("({0} weitere Chats nur über search_history.)", len(old) - len(parts)))
            break
        parts.append(entry)
        used += len(entry)
    return head + "\n\n" + tr(
        "Frühere Chats dieses Projekts, nur zusammengefasst. Einzelheiten liest du mit search_history nach "
        "(mit chat=<Kennung> und index auch einzelne Nachrichten). Rate nicht, was dort stand.") + "\n\n" + "\n\n".join(parts)
