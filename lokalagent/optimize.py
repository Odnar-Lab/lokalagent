"""Automatische Optimierung: findet die schnellste Einstellung für Modell und Gerät.

Vorgehen (wie von Hand erprobt):
1. Basismessung mit allen Experts bzw. Schichten im RAM.
2. Binäre Suche, wie viele Schichten auf die Grafikkarte passen. Zu viel VRAM lässt die
   Geschwindigkeit einbrechen (Windows lagert aus), das erkennt die Suche an der Messung.
   Dabei bleibt eine Reserve für den Desktop frei.
3. Threads und (falls gewünscht) MTP prüfen. Nur Änderungen ab 3 % Gewinn werden übernommen.
"""

import json
import os
import statistics
import threading
import time
import urllib.request

from . import hw, llama
from .i18n import tr

SENTENCE = "Der Hamburger Hafen ist einer der größten Seehäfen Europas und prägt seit Jahrhunderten die Stadt. "  # i18n
GIB = 1024 ** 3
SEARCH_CTX = 16384            # Kontext während der Suche nach der besten Schichtverteilung
MAX_AUTO_CTX = 131072         # Obergrenze, wenn der Nutzer keine vorgibt
CTX_STEPS = (32768, 65536, 131072, 262144)
MAX_TRIALS = 22


def _kfmt(n: int) -> str:
    return "%dk" % round(n / 1024) if n >= 1024 else str(n)


class Cancelled(Exception):
    pass


class Optimizer:
    def __init__(self, manager=None):
        self.mgr = manager or llama.MANAGER
        self.state, self.log, self.result, self.error = "idle", [], None, ""
        self.model_id = ""
        self.cancel = threading.Event()
        self.thread = None
        self.trials = 0
        self.measure = self._measure      # austauschbar für Tests

    # ------------------------------------------------------------ Steuerung
    def say(self, text: str) -> None:
        self.log.append({"t": time.strftime("%H:%M:%S"), "text": text})

    def status(self) -> dict:
        return {"state": self.state, "log": self.log[-80:], "result": self.result,
                "error": self.error, "trials": self.trials, "model": self.model_id}

    def start(self, model_id: str, ctx: int, reserve_mb: int = 900, try_mtp: bool = False) -> None:
        if self.state == "running":
            raise RuntimeError(tr("Die Optimierung läuft bereits."))
        model = llama.find_model(model_id)
        if not model:
            raise RuntimeError(tr("Modell nicht gefunden."))
        self.state, self.log, self.result, self.error, self.trials = "running", [], None, "", 0
        self.model_id = model_id
        self.cancel.clear()

        def run():
            try:
                self.result = self.optimize(model, ctx, reserve_mb * 1024 * 1024, try_mtp)
                self.state = "done"
            except Cancelled:
                self.state = "cancelled"
                self.say(tr("Abgebrochen. Es wurde nichts gespeichert."))
            except Exception as e:      # noqa: BLE001
                self.state, self.error = "error", str(e)
                self.say(tr("Fehler: {0}", e))
            finally:
                self.mgr.stop()

        self.thread = threading.Thread(target=run, daemon=True)
        self.thread.start()

    def stop(self) -> None:
        self.cancel.set()

    # ------------------------------------------------------------ Messung
    def _request(self, reps: int, max_tokens: int) -> dict:
        prompt = "[%s] %s\n%s" % (time.time_ns(), tr(SENTENCE) * reps, tr("Fasse den Text in wenigen Sätzen zusammen."))
        body = json.dumps({"model": "lokal", "temperature": 0, "max_tokens": max_tokens, "cache_prompt": False,
                           "messages": [{"role": "user", "content": prompt}]}).encode()
        req = urllib.request.Request(self.mgr.base_url() + "/chat/completions", data=body,
                                     headers={"Content-Type": "application/json", **self.mgr.auth()})
        with urllib.request.urlopen(req, timeout=900) as r:
            data = json.load(r)
        t = data.get("timings") or {}
        return {"gen": float(t.get("predicted_per_second") or 0), "pp": float(t.get("prompt_per_second") or 0)}

    def _measure(self, model: dict, prof: dict) -> dict:
        try:
            self.mgr.start(model["id"], prof)
            self.mgr.wait_ready(900, self.cancel)
        except RuntimeError as e:
            if self.cancel.is_set():
                raise Cancelled()
            return {"ok": False, "error": str(e).splitlines()[0][:200]}
        try:
            self._request(8, 8)                      # Aufwärmen: Experts in den RAM holen
            runs = [self._request(60, 96) for _ in range(2)]
        except Exception as e:      # noqa: BLE001
            return {"ok": False, "error": tr("Messung fehlgeschlagen: {0}", e)}
        g = hw.gpu(fresh=True) or {}
        return {"ok": True, "gen": statistics.mean(r["gen"] for r in runs),
                "pp": statistics.mean(r["pp"] for r in runs), "vram": g.get("used", 0),
                "throttle": bool(g.get("clock_max")) and g.get("clock", 0) < 0.55 * g["clock_max"]}

    # ------------------------------------------------------------ Ablauf
    def trial(self, model: dict, prof: dict, label: str, total: int, reserve: int) -> dict:
        if self.cancel.is_set():
            raise Cancelled()
        self.trials += 1
        self.say(tr("Test {0}: {1}", self.trials, label))
        res = self.measure(model, prof)
        if self.cancel.is_set():
            raise Cancelled()
        if not res["ok"]:
            res.update(good=False)
            self.say("   ✗ %s" % res["error"])
            return res
        res["good"] = res["vram"] <= total - reserve
        nums = ("%.1f" % res["gen"], "%.0f" % res["pp"], "%.1f" % (res["vram"] / GIB))
        if res["good"]:
            self.say(tr("   ✓ {0} Token/s beim Schreiben, {1} beim Einlesen, VRAM {2} GB", *nums))
        else:
            self.say(tr("   ✗ {0} Token/s beim Schreiben, {1} beim Einlesen, VRAM {2} GB (zu wenig Reserve)", *nums))
        return res

    def optimize(self, model: dict, ctx: int, reserve: int, try_mtp: bool) -> dict:
        g = hw.gpu()
        if not g:
            raise RuntimeError(tr("Die automatische Optimierung braucht eine NVIDIA-Karte. "
                               "Bei anderen Karten bitte die Einstellungen von Hand setzen."))
        if hw.power()["ac"] is False:
            raise RuntimeError(tr("Bitte das Netzteil anschließen: Im Akkubetrieb sind die Messungen nicht aussagekräftig."))
        if self.mgr.status()["state"] == "extern":
            raise RuntimeError(tr("Auf dem Port läuft ein fremder llama-Server. Bitte beenden und neu starten."))
        self.mgr.stop()
        total, size = g["total"], model["size"]
        blocks = model["blocks"] or 40
        moe = model["experts"] > 0
        # ctx ist die Obergrenze (0 = automatisch bis höchstens 128k). Die Schichtsuche läuft mit
        # einem mittleren Kontext, danach wird der Kontext so weit erhöht, wie Speicher und Tempo es zulassen.
        cap = int(ctx or 0) or MAX_AUTO_CTX
        if model.get("ctx_train"):
            cap = min(cap, int(model["ctx_train"]))
        cap = max(2048, cap)
        ctx = min(cap, SEARCH_CTX)
        base = llama.default_profile(model)
        base.update(ctx=ctx, ngl=99, ncmoe=0, mtp=False)
        dev = (g["name"], "%.1f" % (total / GIB), "%.1f" % (size / GIB), blocks)
        if moe:
            self.say(tr("Gerät: {0} mit {1} GB VRAM, Modell {2} GB (Mixture-of-Experts, {3} Schichten).", *dev))
        else:
            self.say(tr("Gerät: {0} mit {1} GB VRAM, Modell {2} GB ({3} Schichten).", *dev))

        def prof_for(x: int) -> dict:        # x = Schichten (Experts) auf der GPU
            p = dict(base)
            if moe:
                p["ncmoe"] = blocks - x
            else:
                p["ngl"] = x
            return p

        def label(x: int) -> str:
            return tr("Experts von {0} Schichten im RAM", blocks - x) if moe else tr("{0} von {1} Schichten auf der GPU", x, blocks)

        overhead = 1.4 * GIB + ctx / 65536 * 1.2 * GIB
        per_layer = size * (0.92 if moe else 1.0) / blocks
        fixed = 0.08 * size if moe else 0
        est = int((total - reserve - overhead - fixed) / per_layer)
        est = max(1, min(blocks, est))

        best, ref, base_gen = None, 0.0, None
        if size * 1.1 + 0.6 * GIB < total - reserve:       # passt voraussichtlich komplett
            full = self.trial(model, prof_for(blocks), label(blocks), total, reserve)
            if full["good"]:
                best, x_best = full, blocks
        if best is None:
            lo, hi = 0, blocks + 1
            if moe:
                b = self.trial(model, prof_for(0), tr("{0} (Basismessung)", label(0)), total, reserve)
                if not b["ok"]:
                    raise RuntimeError(tr("Das Modell lässt sich nicht laden: {0}", b["error"]))
                best, x_best, ref, base_gen = b, 0, b["gen"], b["gen"]
            x = max(lo + 1, min(hi - 1, est))
            while hi - lo > 1 and self.trials < 10:
                r = self.trial(model, prof_for(x), label(x), total, reserve)
                if r["good"] and r["gen"] >= 0.9 * max(ref, r["gen"] if best is None else best["gen"]):
                    lo = x
                    ref = max(ref, r["gen"])
                    if best is None or r["gen"] >= best["gen"] * 0.99:
                        best, x_best = r, x
                else:
                    hi = x
                x = (lo + hi) // 2
            if best is None:
                raise RuntimeError(tr("Das Modell passt in dieser Größe nicht auf das Gerät. "
                                   "Ein kleineres Modell oder kleinerer Kontext hilft."))
        prof = prof_for(x_best)
        self.say(tr("→ Beste Verteilung: {0}.", label(x_best)))

        cpu = hw.cpu()
        offloads = (blocks - x_best > 0) if moe else (x_best < blocks)
        if offloads:
            for th in sorted({max(2, prof["threads"] - 2), cpu["physical"]} - {prof["threads"]})[:2]:
                p = dict(prof, threads=th)
                r = self.trial(model, p, tr("{0} CPU-Threads (bisher {1})", th, prof["threads"]), total, reserve)
                if r["good"] and r["gen"] > best["gen"] * 1.03:
                    best, prof = r, p
        if try_mtp and model.get("nextn", 0) > 0:
            p = dict(prof, mtp=True, mtp_n=1)
            r = self.trial(model, p, tr("MTP mit 1 Entwurfs-Token"), total, reserve)
            if r["good"] and r["gen"] > best["gen"] * 1.03:
                best, prof = r, p

        # Kontext erhöhen: größter Wert, der mit Reserve in den VRAM passt und das Tempo kaum senkt.
        ref_gen = best["gen"]
        cands = [c for c in CTX_STEPS if ctx < c <= cap]
        if cap > ctx and cap not in cands and cap not in CTX_STEPS:
            cands.append(cap)
        for c in sorted(cands):
            if self.trials >= MAX_TRIALS:
                self.say(tr("Weitere Kontext-Tests übersprungen (Testlimit erreicht)."))
                break
            ok = None
            tries = [prof]
            if moe:                                   # notfalls bis zu 2 Schichten mehr in den RAM schieben
                tries += [dict(prof, ncmoe=min(blocks, prof["ncmoe"] + k)) for k in (1, 2) if prof["ncmoe"] + k <= blocks]
            elif prof["ngl"] < 99:
                tries += [dict(prof, ngl=max(0, prof["ngl"] - k)) for k in (1, 2) if prof["ngl"] - k >= 0]
            for p0 in tries:
                p = dict(p0, ctx=c)
                if p0 is prof:
                    lbl = tr("Kontext {0}", _kfmt(c))
                else:
                    lbl = tr("Kontext {0}, dafür {1} Schichten weniger auf der GPU", _kfmt(c),
                             abs((p0["ncmoe"] - prof["ncmoe"]) if moe else (prof["ngl"] - p0["ngl"])))
                r = self.trial(model, p, lbl, total, reserve)
                if r["good"] and r["gen"] >= 0.9 * ref_gen:
                    ok = (r, p)
                    break
            if not ok:
                self.say(tr("→ Größerer Kontext lohnt sich nicht (Speicher oder Tempo). Es bleibt bei {0}.", _kfmt(prof["ctx"])))
                break
            best, prof = ok
        ctx = prof["ctx"]
        self.say(tr("→ Kontext: {0} Token.", _kfmt(ctx)))

        info = {"gen": round(best["gen"], 1), "pp": round(best["pp"]), "vram": best["vram"],
                "baseline_gen": round(base_gen, 1) if base_gen else None, "ctx": ctx, "gpu": g["name"], "date": time.strftime("%Y-%m-%d"),
                "reserve_mb": reserve // (1024 * 1024), "throttle": bool(best.get("throttle"))}
        llama.save_profile(model["id"], prof, info)
        if base_gen:
            self.say(tr("Fertig: {0} Token/s beim Schreiben (Basis {1}, {2} %), VRAM {3} GB. Profil gespeichert.",
                        "%.1f" % best["gen"], "%.1f" % base_gen, "%+.0f" % ((best["gen"] / base_gen - 1) * 100),
                        "%.1f" % (best["vram"] / GIB)))
        else:
            self.say(tr("Fertig: {0} Token/s beim Schreiben, VRAM {1} GB. Profil gespeichert.",
                        "%.1f" % best["gen"], "%.1f" % (best["vram"] / GIB)))
        if best.get("throttle") or best["gen"] < 4:
            self.say(tr("Hinweis: Sehr niedrige Werte deuten auf Drosselung hin. Bitte mit dem Original-Netzteil statt am USB-C-Dock messen."))
        return {"profile": prof, "info": info}


OPTIMIZER = Optimizer()
