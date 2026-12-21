"""Fähigkeiten (Skills): wiederverwendbare Arbeitsabläufe als Markdown-Dateien.

Format wie bei Claude-Skills: Ordner mit SKILL.md, oben ein Kopf mit name und description.
Der Agent sieht nur Name und Kurzbeschreibung und lädt die Anleitung bei Bedarf
(spart Kontext bei kleinen Modellen). Die Dateien lassen sich einfach teilen.
"""

import os
import re
import shutil

from . import store
from .i18n import tr

DIR = os.path.join(store.APPDIR, "skills")
_SLUG = re.compile(r"^[a-z0-9][a-z0-9-]{0,47}$")


def slugify(name: str) -> str:
    s = name.strip().lower()
    for a, b in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
        s = s.replace(a, b)
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")[:48].strip("-")
    return s


def parse(text: str) -> dict:
    """Zerlegt den Text einer SKILL.md in Name, Beschreibung und Anleitung."""
    text = text.replace("\r\n", "\n").lstrip("﻿")
    meta, body = {}, text
    m = re.match(r"^---\n(.*?)\n---\n?(.*)$", text, re.S)
    if m:
        for line in m.group(1).splitlines():
            k, _, v = line.partition(":")
            if k.strip() in ("name", "description"):
                meta[k.strip()] = v.strip().strip("\"'")
        body = m.group(2)
    return {"name": meta.get("name", ""), "description": meta.get("description", ""), "body": body.strip()}


def render(name: str, description: str, body: str) -> str:
    desc = " ".join(description.split())
    return "---\nname: %s\ndescription: %s\n---\n\n%s\n" % (name.strip(), desc, body.strip())


def _path(slug: str) -> str:
    if not _SLUG.match(slug or ""):
        raise ValueError(tr("Ungültiger Name des Skills"))
    return os.path.join(DIR, slug)


BUILTIN = {
    "browser-verlauf": ("Browser-Verlauf durchsuchen",
                        "Findet besuchte Seiten in Chrome, Edge und Firefox (nur lesend). Nutzen bei Fragen wie „wann war ich auf Seite X“.",
                        """Ziel: Den Browser-Verlauf nach Begriffen durchsuchen, ohne etwas zu verändern.

1. Datenbanken (Windows; auf macOS und Linux liegen sie in den entsprechenden Profilordnern):
   - Chrome: %LOCALAPPDATA%\\Google\\Chrome\\User Data\\<Profil>\\History
   - Edge: %LOCALAPPDATA%\\Microsoft\\Edge\\User Data\\<Profil>\\History
   - Firefox: %APPDATA%\\Mozilla\\Firefox\\Profiles\\<Profil>\\places.sqlite (nicht unter LOCALAPPDATA)
   Profile heißen bei Chrome und Edge „Default“, „Profile 1“ und so weiter, bei Firefox zufällig mit Endung (zum Beispiel xxxx.default-release).
   Nennt der Nutzer keinen Browser, durchsuche alle vorhandenen Browser und Profile.
2. Die Datei ist gesperrt, solange der Browser läuft: Zuerst in den Arbeitsordner kopieren (bei Firefox auch places.sqlite-wal mit), dort lesen, danach die Kopie löschen.
3. Keine verschachtelten Anführungszeichen in einem Befehl (kein python -c mit SQL). Lege stattdessen mit write_file ein kleines Python-Skript an, das den Suchbegriff als Argument nimmt, und starte es mit python skript.py begriff. Ist Python nicht vorhanden, prüfe mit Get-Command python und sqlite3.
4. Abfragen mit Platzhaltern (?) und den Parametern %begriff%:
   - Chrome und Edge: select u.url, u.title, datetime(v.visit_time/1000000-11644473600,'unixepoch','localtime') from visits v join urls u on u.id=v.url where u.url like ? or u.title like ? order by v.visit_time desc limit 50
   - Firefox: select p.url, p.title, datetime(v.visit_date/1000000,'unixepoch','localtime') from moz_historyvisits v join moz_places p on p.id=v.place_id where p.url like ? or p.title like ? order by v.visit_date desc limit 50
5. Gib nur die Treffer zum Suchbegriff aus (Zeit, Titel, Adresse), keinen weiteren Verlauf. Nenne, welche Browser und Profile durchsucht wurden."""),
}


def _seed_builtin() -> None:
    """Legt mitgelieferte Skills einmalig an. Hat der Nutzer sie gelöscht oder geändert, kommen sie nicht wieder."""
    os.makedirs(DIR, exist_ok=True)
    for slug, (name, desc, body) in BUILTIN.items():
        mark = os.path.join(DIR, "." + slug + ".seeded")
        if os.path.exists(mark) or os.path.exists(os.path.join(DIR, slug)):
            continue
        try:
            save(name, desc, body, slug)
            with open(mark, "w", encoding="utf-8") as f:
                f.write("1")
        except OSError:
            pass


_SEEDED = [False]


def list_skills() -> list:
    out = []
    if not _SEEDED[0]:
        _SEEDED[0] = True
        _seed_builtin()
    if os.path.isdir(DIR):
        for slug in sorted(os.listdir(DIR)):
            f = os.path.join(DIR, slug, "SKILL.md")
            if _SLUG.match(slug) and os.path.isfile(f):
                with open(f, encoding="utf-8") as fh:
                    s = parse(fh.read())
                out.append({"slug": slug, "name": s["name"] or slug, "description": s["description"]})
    return out


def get(slug: str):
    if not _SLUG.match(slug or ""):
        return None
    f = os.path.join(_path(slug), "SKILL.md")
    if not os.path.isfile(f):
        return None
    with open(f, encoding="utf-8") as fh:
        s = parse(fh.read())
    return {"slug": slug, "name": s["name"] or slug, "description": s["description"], "body": s["body"]}


def save(name: str, description: str, body: str, slug: str = "") -> dict:
    name = name.strip()
    if not name or not body.strip():
        raise ValueError(tr("Name und Anleitung dürfen nicht leer sein"))
    slug = slug or slugify(name)
    if not slug:
        raise ValueError(tr("Der Name enthält keine verwertbaren Zeichen"))
    folder = _path(slug)
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, "SKILL.md"), "w", encoding="utf-8") as f:
        f.write(render(name, description, body))
    return get(slug)


def delete(slug: str) -> None:
    folder = _path(slug)
    if os.path.isdir(folder):
        shutil.rmtree(folder)


def prompt_block(limit: int = 40) -> str:
    """Kurze Liste für den Systemprompt."""
    items = list_skills()[:limit]
    if not items:
        return ""
    lines = [tr("Verfügbare Skills (mit use_skill laden, wenn eine passt):")]
    lines += ["- %s: %s" % (s["slug"], s["description"][:160]) for s in items]
    return "\n".join(lines)
