"""Modell-Empfehlungen passend zur Hardware (nur Standardbibliothek).

Die Kandidaten kommen aus den aktuell beliebten GGUF-Modellen auf Hugging Face (nur bekannte Anbieter, nur Anweisungs-
und Chat-Modelle). Ist Hugging Face nicht erreichbar, dient eine kleine feste Liste als Ersatz. Die Größen sind Näherungswerte
für Q4_K_M; die genaue Datei wird erst beim Herunterladen anhand der echten Dateigrößen gewählt (pick_quant).
Modelle, die nicht besser sind als bereits installierte, die gut passen, werden nicht empfohlen.
Es wird nichts ohne Klick heruntergeladen.
"""
import math
import re
import time

from .i18n import lang, tr

GB = 1024 ** 3

# kind: "dense" (alle Parameter bei jedem Token) oder "moe" (nur ein Teil aktiv, läuft auch mit Teilen im RAM gut)
CATALOG = [
    {"repo": "unsloth/Qwen3-4B-Instruct-2507-GGUF", "name": "Qwen3 4B Instruct", "q4": 2.5, "kind": "dense", "vision": False,
     "text": "Sehr klein und schnell, auch auf schwachen Rechnern. Für einfache Aufgaben."},  # i18n
    {"repo": "unsloth/gemma-3-4b-it-GGUF", "name": "Gemma 3 4B", "q4": 2.5, "kind": "dense", "vision": True,
     "text": "Klein, versteht Bilder."},  # i18n
    {"repo": "unsloth/Qwen3-8B-GGUF", "name": "Qwen3 8B", "q4": 5.0, "kind": "dense", "vision": False,
     "text": "Guter Allrounder für Rechner mit 8 GB Grafikspeicher oder 16 GB RAM."},  # i18n
    {"repo": "unsloth/gemma-3-12b-it-GGUF", "name": "Gemma 3 12B", "q4": 7.3, "kind": "dense", "vision": True,
     "text": "Gute Antworten, versteht Bilder."},  # i18n
    {"repo": "unsloth/Qwen3-14B-GGUF", "name": "Qwen3 14B", "q4": 9.0, "kind": "dense", "vision": False,
     "text": "Deutlich stärker beim Schlussfolgern und bei Werkzeugen."},  # i18n
    {"repo": "unsloth/gpt-oss-20b-GGUF", "name": "gpt-oss 20B", "q4": 11.5, "kind": "moe", "vision": False, "params": 21, "active": 3.6,
     "text": "Mixture-of-Experts: nur ein Teil der Parameter ist aktiv, daher schnell. Gut für Werkzeuge."},  # i18n
    {"repo": "unsloth/Qwen3-30B-A3B-Instruct-2507-GGUF", "name": "Qwen3 30B-A3B", "q4": 18.6, "kind": "moe", "vision": False, "params": 30, "active": 3,
     "text": "Mixture-of-Experts mit sehr guter Qualität."},  # i18n
    {"repo": "unsloth/Qwen3-32B-GGUF", "name": "Qwen3 32B", "q4": 19.8, "kind": "dense", "vision": False,
     "text": "Hohe Qualität, braucht aber viel Grafikspeicher."},  # i18n
]

TRUSTED = {"unsloth", "bartowski", "lmstudio-community", "ggml-org", "qwen", "google", "meta-llama", "mistralai", "microsoft",
           "ibm-granite", "openai", "nvidia", "deepseek-ai"}
# Nur bekannte Modellfamilien der großen Hersteller (keine Community-Finetunes, keine Spezialmodelle)
FAMILIES = ("qwen", "gemma", "llama", "mistral", "ministral", "magistral", "devstral", "phi", "gpt-oss", "granite", "glm", "deepseek",
            "nemotron", "smollm", "minicpm", "olmo", "seed-oss")
_BAD = re.compile(r"(base|lora|embed|rerank|reward|draft|eagle|vocab|tiny|test|uncensored|abliterat|heretic|nsfw|roleplay|erp|"
                  r"coder|med|tune|style|math|guard|safeguard|translate|ocr|asr|tts|speech|audio|mtp|pruned|distill)", re.I)
_cache = {"t": 0.0, "items": None}


def _parse_candidate(m: dict):
    """Aus einem Eintrag der Hugging-Face-Liste einen Katalogeintrag machen oder None."""
    rid = m.get("id", "")
    if "/" not in rid:
        return None
    owner, name = rid.split("/", 1)
    if owner.lower() not in TRUSTED or "gguf" not in name.lower() or _BAD.search(name):
        return None
    if not name.lower().startswith(FAMILIES):
        return None
    clean = re.sub(r"[-_.]?GGUF$", "", name, flags=re.I)
    act = re.search(r"(?<![\w.])A(\d+(?:\.\d+)?)B(?![a-z])", clean)
    tot = re.search(r"(?<![A-Za-z0-9.])E?(\d+(?:\.\d+)?)B(?![a-z])", clean)
    if not tot:
        return None
    params = float(tot.group(1))
    if params < 1 or params > 130:
        return None
    moe = bool(act) or bool(re.search(r"moe", clean, re.I))
    return {"repo": rid, "name": clean.replace("-", " ").replace("_", " "), "q4": round(params * 0.6, 1), "params": params,
            "active": float(act.group(1)) if act else None,
            "kind": "moe" if moe else "dense", "vision": m.get("pipeline_tag") == "image-text-to-text",
            "text": "Aktuell beliebt auf Hugging Face (%s Downloads)." % format(int(m.get("downloads") or 0), ",").replace(",", "."),
            "dl": int(m.get("downloads") or 0), "rank": 0}


def candidates(fetch) -> list:
    """fetch(pipeline_tag) -> Liste von Modellen (Hugging-Face-Antwort). Ergebnis wird eine Stunde zwischengespeichert."""
    if _cache["items"] is not None and time.time() - _cache["t"] < 3600:
        return _cache["items"]
    items, seen = [], set()
    try:
        for tag in ("text-generation", "image-text-to-text"):
            for i, m in enumerate(fetch(tag)):
                c = _parse_candidate(m)
                key = re.sub(r"[^a-z0-9.]", "", c["name"].lower()) if c else None
                if c and key not in seen:
                    seen.add(key)
                    c["rank"] = i
                    items.append(c)
    except (OSError, ValueError):
        items = []
    if not items:
        return [dict(e, live=False) for e in CATALOG]       # Ersatz, wenn Hugging Face nicht erreichbar ist
    _cache.update(t=time.time(), items=items)
    return items


# Reihenfolge: bevorzugte Quantisierungen zuerst (Qualität gegen Größe).
QUANT_ORDER = ["Q5_K_M", "Q4_K_M", "IQ4_XS", "Q4_K_S", "Q4_0", "Q3_K_M", "IQ3_M", "Q3_K_S", "Q2_K"]
CONTEXT_RESERVE = 1.5 * GB      # Platz für Kontext (KV-Cache) und Arbeitsspeicher des Servers


def budgets(hw: dict) -> dict:
    """Wie viel Speicher steht für Modelle zur Verfügung?  gpu = rein auf der Grafikkarte, mix = Grafikkarte plus RAM."""
    gpu = hw.get("gpu")
    ram_total = (hw.get("ram") or {}).get("total") or 0
    if gpu:
        gpu_b = max(0, gpu["total"] * 0.92)
        return {"mode": "gpu", "gpu": gpu_b, "mix": gpu_b + ram_total * 0.5, "cpu": ram_total * 0.55}
    if hw.get("apple"):
        b = ram_total * 0.65         # Apple Silicon: einheitlicher Speicher, ein Teil bleibt dem System
        return {"mode": "apple", "gpu": b, "mix": b, "cpu": b}
    return {"mode": "cpu", "gpu": 0, "mix": ram_total * 0.55, "cpu": ram_total * 0.55}


def rate(entry: dict, hw: dict) -> dict:
    """Passt das Modell? fit: gut / geht / langsam / zu_gross."""
    b = budgets(hw)
    need = entry["q4"] * GB + CONTEXT_RESERVE
    text = entry.get("text", "")
    if entry.get("dl") is not None:
        n = format(int(entry["dl"]), ",")
        text = tr("Aktuell beliebt auf Hugging Face ({0} Downloads).", n.replace(",", ".") if lang() == "de" else n)
    elif text:
        text = tr(text)
    if need <= b["gpu"]:
        fit, why = "gut", tr("Passt komplett in den Grafikspeicher. Das ist die schnellste Variante.")
        if b["mode"] == "apple":
            why = tr("Passt in den gemeinsamen Speicher des Macs.")
    elif entry["kind"] == "moe" and need <= b["mix"]:
        fit, why = "geht", tr("Läuft mit Teilen im Arbeitsspeicher. Bei Mixture-of-Experts bleibt das erstaunlich schnell.")
    elif need <= b["cpu"] and b["mode"] in ("cpu", "gpu"):
        fit, why = "langsam", tr("Läuft nur mit dem Prozessor und dem Arbeitsspeicher. Das geht, aber deutlich langsamer.")
        if b["mode"] == "gpu":
            why = tr("Passt nicht ganz in den Grafikspeicher und läuft zum Teil über den Arbeitsspeicher. Spürbar langsamer.")
        if entry["kind"] == "moe":
            fit, why = "geht", tr("Läuft im Arbeitsspeicher. Bei Mixture-of-Experts bleibt das brauchbar schnell.")
    elif need <= b["mix"]:
        fit, why = "langsam", tr("Passt nur zum Teil in den Grafikspeicher, der Rest läuft über den Arbeitsspeicher. Langsam.")
    else:
        fit, why = "zu_gross", tr("Zu groß für diesen Rechner.")
    tps = speed(entry, hw) if fit != "zu_gross" else 0.0
    if tps:
        why += " " + tr("Geschätzt etwa {0} Token pro Sekunde.", int(round(tps)))
    return dict(entry, text=text, fit=fit, why=why, size=int(entry["q4"] * GB), tps=tps)


TOP_N = 8

# Grobe Geschwindigkeitsschätzung: Pro Token muss der aktive Teil des Modells einmal aus dem Speicher gelesen werden.
# Das begrenzt die Geschwindigkeit (Speicherbandbreite), nicht die Rechenleistung. Es sind Näherungswerte, kein Messwert.
BW_GPU_LAPTOP, BW_GPU_DESKTOP, BW_RAM, BW_APPLE = 250.0, 450.0, 55.0, 200.0     # GB/s
EFFICIENCY = 0.7                # Wie viel der Bandbreite in der Praxis ankommt
TPS_USABLE, TPS_GOOD = 8.0, 15.0        # ab 8 Token/s brauchbar, ab 15 flüssig


def params_of(e: dict) -> float:
    return float(e.get("params") or e["q4"] / 0.6)


def active_of(e: dict) -> float:
    """Aktive Parameter je Token (Milliarden): bei dichten Modellen alle, bei Mixture-of-Experts nur ein Teil."""
    if e.get("kind") != "moe":
        return params_of(e)
    return float(e.get("active") or params_of(e) * 0.15)


def speed(e: dict, hw: dict) -> float:
    """Geschätzte Token pro Sekunde beim Erzeugen."""
    b = budgets(hw)
    need = e["q4"] * GB + CONTEXT_RESERVE
    on_gpu = min(1.0, b["gpu"] / need) if b["gpu"] else 0.0
    active_gb = active_of(e) * (e["q4"] / params_of(e))          # aktive Parameter in GB (gleiche Quantisierung wie das Modell)
    gpu_bw = BW_APPLE if b["mode"] == "apple" else BW_GPU_LAPTOP if "laptop" in str((hw.get("gpu") or {}).get("name", "")).lower() else BW_GPU_DESKTOP
    if b["mode"] == "apple":
        on_gpu = 1.0
    t = active_gb * (on_gpu / gpu_bw + (1 - on_gpu) / BW_RAM)
    return round(EFFICIENCY / t, 1) if t > 0 else 0.0


def rate_local(m: dict, hw: dict) -> dict:
    """Bewertung eines vorhandenen Modells aus Dateigröße und Aufbau (Experten): {fit, tps}. Nur eine Schätzung."""
    q4 = (m.get("size") or 0) / GB
    if q4 <= 0:
        return {"fit": "", "tps": 0.0}
    e = {"q4": q4, "kind": "moe" if m.get("experts") else "dense"}
    if m.get("experts") and m.get("experts_used"):
        e["active"] = (q4 / 0.6) * min(1.0, m["experts_used"] / m["experts"] + 0.05)
    r = rate(e, hw)
    if r["fit"] == "zu_gross":              # liegt schon auf der Platte: läuft vermutlich über Auslagerung, nur sehr langsam
        return {"fit": "langsam", "tps": speed(e, hw)}
    return {"fit": r["fit"], "tps": r["tps"]}


def rate_file(name: str, total: int, hw: dict) -> dict:
    """Bewertung einer Datei auf Hugging Face (Gesamtgröße aller Teile). Mixture-of-Experts erkennt man am Namen („…-35B-A3B“)."""
    q4 = (total or 0) / GB
    if q4 <= 0:
        return {"fit": "", "tps": 0.0}
    e = {"q4": q4, "kind": "dense"}
    m = re.search(r"(?<![\w.])A(\d+(?:\.\d+)?)B(?![\w])", name, re.I)
    if m:
        e.update(kind="moe", active=float(m.group(1)))
    r = rate(e, hw)
    return {"fit": r["fit"], "tps": r["tps"]}


def quality(e: dict) -> float:
    """Grobes Maß für die Leistungsfähigkeit: dichte Modelle nach Größe, Mixture-of-Experts nach dem geometrischen Mittel aus
    Gesamt- und aktiven Parametern; die Beliebtheit (Downloads) entscheidet nur bei Gleichstand mit."""
    p = params_of(e)
    q = math.sqrt(p * active_of(e)) if e.get("kind") == "moe" else p
    return q * (1 + 0.01 * math.log10((e.get("dl") or 0) + 10))


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9.]", "", s.lower())


def _installed_best(hw: dict, installed: list) -> dict:
    """Größtes bereits installiertes Modell (in GB) und ob eines Bilder versteht."""
    best, vision = 0.0, False
    for m in installed or []:
        size = (m.get("size") or 0) / GB
        best = max(best, size)
        vision = vision or bool(m.get("mmproj"))
    return {"best": best, "vision": vision}


def recommend(hw: dict, cands=None, installed=None) -> dict:
    cands = CATALOG if cands is None else cands
    have = _installed_best(hw, installed)
    names = " ".join(_norm(m.get("name", "") + " " + str(m.get("label", ""))) for m in installed or [])
    items = []
    for e in cands:
        r = rate(e, hw)
        r["installed"] = _norm(e["name"]) in names      # schon vorhanden: wird gezeigt und markiert
        r["score"] = round(quality(e), 2)
        items.append(r)
    usable = [i for i in items if i["fit"] != "zu_gross"]

    def tier(i):        # flüssig und im Speicher > brauchbar > langsam
        if i["fit"] in ("gut", "geht") and i["tps"] >= TPS_GOOD:
            return 0
        if i["tps"] >= TPS_USABLE:
            return 1
        return 2
    usable.sort(key=lambda i: (tier(i), -i["score"]))
    best = usable[0] if usable else None
    if best:
        best["recommended"] = True           # auch wenn es schon installiert ist: dann ist es eben das passende Modell
    items = usable[:TOP_N]                   # die besten Modelle für dieses Gerät
    b = budgets(hw)
    return {"items": items, "hidden": 0, "have_best": int(have["best"] * GB), "mode": b["mode"], "budget_gpu": int(b["gpu"]), "budget_mix": int(b["mix"]),
            "have_best_match": bool(best and best.get("installed")),
            "ram_total": (hw.get("ram") or {}).get("total") or 0,
            "low_ram": ((hw.get("ram") or {}).get("total") or 0) < 6 * GB}


def pick_quant(files: list, budget: float, order: list = None):
    """Wählt aus den Dateien eines Repositories die beste Quantisierung, die in budget (Byte) passt.
    Gibt (datei, mmproj_datei_oder_None) zurück oder (None, None)."""
    plain = [f for f in files if not f.get("mmproj")]
    mm = [f for f in files if f.get("mmproj")]
    chosen = None
    for q in order or QUANT_ORDER:
        rx = re.compile(r"(?<![A-Za-z0-9])%s(?![A-Za-z0-9])" % q, re.I)
        c = [f for f in plain if rx.search(f["file"]) and f["size"] <= budget]
        if c:
            chosen = max(c, key=lambda f: f["size"] if "UD-" not in f["file"] else f["size"] - 1)
            break
    if not chosen:
        c = [f for f in plain if f["size"] <= budget]
        chosen = max(c, key=lambda f: f["size"]) if c else None
    mmproj = None
    if mm:
        for pref in ("f16", "bf16", "f32"):
            hit = [f for f in mm if pref in f["file"].lower()]
            if hit:
                mmproj = hit[0]
                break
        mmproj = mmproj or mm[0]
    return chosen, mmproj
