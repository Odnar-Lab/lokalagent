"""Fehlt einem lokalen Modell die Bild-Datei (mmproj)? Und wenn ja, woher bekommt man sie?

Zustände: present (Datei liegt beim Modell), download (bei Hugging Face zu holen, aus dem eigenen Repository oder dem eines
verwandten Modells), maybe (kann vermutlich Bilder, eine passende Datei ist aber nicht zu erkennen), none (reines Textmodell),
unknown (nicht zu klären). Behauptet wird nur, was geprüft ist.
"""
import os
import re

from . import download, llama
from .i18n import tr

_QUANT = re.compile(r"[-_.](?:i?q\d\w*|ud|bf16|f16|f32|fp16)(?=[-_.]|$)", re.I)


def _stem(path: str) -> str:
    """„mmproj-Qwen4-35B-A3B-f16.gguf“ → „qwen4-35b-a3b“"""
    name = os.path.basename(path).lower()
    name = re.sub(r"\.gguf$", "", name).replace("mmproj", "")
    return _QUANT.sub("", name).strip("-_. ")


def sibling(model: dict, models: list):
    """Bild-Datei eines anderen Modells, deren Name eindeutig zu diesem Modell passt, sonst None."""
    name = model["name"].lower()
    hits = {}
    for m in models:
        mm = m.get("mmproj")
        if not mm or m["id"] == model["id"]:
            continue
        stem = _stem(mm)
        if len(stem) >= 5 and stem != "model" and re.match(re.escape(stem) + r"(?![0-9a-z])", name):
            hits.setdefault(len(stem), {})[os.path.basename(mm).lower()] = mm
    if not hits:
        return None
    best = hits[max(hits)]                      # der längste passende Name gewinnt
    return sorted(best.values())[0] if len(best) == 1 else None


def _offer(repo: str, name: str = ""):
    """Bild-Datei in einem Repository bei Hugging Face. name: genau diese Datei, sonst die beste vorhandene."""
    if not download._REPO.match(repo):
        return None
    try:
        files = [f for f in download.hf_files(repo) if f.get("mmproj")]
    except (OSError, ValueError):
        return None
    if name:
        files = [f for f in files if os.path.basename(f["file"]).lower() == name.lower()]
    if not files:
        return None
    pick = next((f for f in files if "f16" in f["file"].lower()), files[0])
    return {"state": "download", "repo": repo, "file": pick["file"], "size": pick["size"],
            "url": "https://huggingface.co/%s/blob/main/%s" % (repo, pick["file"])}


def check(model_id: str) -> dict:
    models = llama.scan_models()
    model = next((m for m in models if m["id"] == model_id), None) or llama.find_model(model_id)
    if not model:
        return {"state": "unknown"}
    if model.get("mmproj"):
        return {"state": "present"}
    repo = model.get("repo", "")
    found = _offer(repo)
    if found:
        return found
    other = sibling(model, models)          # ein verwandtes Modell mit Bild-Datei: dieselbe Datei dort holen
    if other:
        source = next((m.get("repo", "") for m in models if m.get("mmproj") == other), "")
        found = _offer(source, os.path.basename(other))
        if found:
            return found
        return {"state": "maybe", "url": "https://huggingface.co/" + source} if download._REPO.match(source) else {"state": "maybe"}
    if not download._REPO.match(repo):
        return {"state": "unknown"}
    page = "https://huggingface.co/" + repo
    try:
        tag = download.hf_task(repo)
    except (OSError, ValueError):
        return {"state": "unknown"}
    if tag == "image-text-to-text":
        return {"state": "maybe", "url": page}
    return {"state": "none"} if tag == "text-generation" else {"state": "unknown", "url": page}


def fetch(model_id: str) -> str:
    """Lädt die Bild-Datei in den Ordner des Modells: eine eigene Datei, unabhängig von anderen Modellen.
    Gibt die Kennung des Downloads zurück."""
    info = check(model_id)
    if info["state"] != "download":
        raise ValueError(tr("Zu diesem Modell ist keine Bild-Datei zum Herunterladen bekannt."))
    model = llama.find_model(model_id)
    return download.hf_download(info["repo"], info["file"], os.path.dirname(model["path"]))
