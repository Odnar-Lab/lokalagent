"""Zwei Sprachen: Deutsch (Quelltext) und Englisch.

Der deutsche Text ist zugleich der Schlüssel:  tr("Modell „{0}“ gelöscht", name)
Platzhalter heißen {0}, {1} usw. (kein str.format, damit geschweifte Klammern im Text unkritisch sind).
Die englischen Übersetzungen stehen in lokalagent/lang/*.py, jede Datei mit einem Wörterbuch  EN = {"deutsch": "english"}.
Fehlt ein Eintrag, erscheint der deutsche Text (und im Debug-Modus LOKALAGENT_I18N_DEBUG=1 eine Meldung auf stderr).
"""
import importlib
import locale
import os
import pkgutil
import sys

LANGS = ("de", "en")
_lang = "de"
_en: dict = {}
_loaded = False
DEBUG = bool(os.environ.get("LOKALAGENT_I18N_DEBUG"))


def system_language() -> str:
    """Sprache des Betriebssystems („de“ oder „en“); alles außer Deutsch wird Englisch."""
    cands = [os.environ.get("LOKALAGENT_LANG", "")]
    try:
        if os.name == "nt":
            import ctypes
            lid = ctypes.windll.kernel32.GetUserDefaultUILanguage()
            cands.append(locale.windows_locale.get(lid, ""))
        cands.append((locale.getlocale()[0] or ""))
        cands += [os.environ.get(k, "") for k in ("LC_ALL", "LC_MESSAGES", "LANG")]
    except Exception:
        pass
    for c in cands:
        c = (c or "").lower()
        if c:
            return "de" if c.startswith("de") else "en"
    return "de"


def resolve(setting: str) -> str:
    return setting if setting in LANGS else system_language()


def _load() -> None:
    global _loaded
    if _loaded:
        return
    _loaded = True
    from . import lang
    for m in pkgutil.iter_modules(lang.__path__):
        mod = importlib.import_module(lang.__name__ + "." + m.name)
        _en.update(getattr(mod, "EN", {}))


def set_language(setting: str) -> str:
    """Setzt die aktive Sprache aus der Einstellung „auto“, „de“ oder „en“ und gibt „de“ oder „en“ zurück."""
    global _lang
    _lang = resolve(setting)
    if _lang == "en":
        _load()
    return _lang


def lang() -> str:
    return _lang


def tr(de: str, *args) -> str:
    s = de
    if _lang == "en":
        _load()
        s = _en.get(de)
        if s is None:
            s = de
            if DEBUG:
                print("[i18n] fehlt: %r" % de, file=sys.stderr)
    for i, v in enumerate(args):
        s = s.replace("{%d}" % i, str(v))
    return s


def dec(x, nd: int = 1) -> str:
    """Zahl mit passendem Dezimalzeichen: Komma auf Deutsch, Punkt auf Englisch. Beispiel: dec(4.75, 1) -> „4,8“ / „4.8“."""
    s = ("%.*f" % (nd, x)) if isinstance(x, float) or nd else str(x)
    return s.replace(".", ",") if _lang == "de" else s


def table() -> dict:
    _load()
    return _en
