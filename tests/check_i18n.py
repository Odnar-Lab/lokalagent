"""Prüft die Zweisprachigkeit (Deutsch/Englisch) statisch, ohne das Programm zu starten.

  python tests/check_i18n.py            alles prüfen
  python tests/check_i18n.py app.py     nur Dateien, deren Pfad diesen Text enthält

Meldet
  FEHLT      tr("…") / t('…') mit einem deutschen Text, zu dem es keine englische Übersetzung gibt
  UNÜBERSETZT  Textliteral mit deutschem Inhalt, das nicht an tr()/t() übergeben wird (Hinweis, kann gewollt sein)
  VARIABEL   tr(variable): der Schlüssel ist nicht statisch prüfbar
  PLATZHALTER  {0}, {1} … im deutschen und englischen Text unterschiedlich
Rückgabewert 1, wenn FEHLT oder PLATZHALTER vorkommen (VARIABEL ist nur ein Hinweis auf Tabellenwerte).
"""
import ast
import importlib
import os
import pkgutil
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PKG = os.path.join(ROOT, "lokalagent")
sys.path.insert(0, ROOT)

GERMAN = re.compile(r"[äöüÄÖÜß]|\b(der|die|das|und|oder|nicht|kein|keine|wird|werden|wurde|für|mit|von|bei|ist|sind|nur|auch|noch|bitte|"
                    r"Fehler|Datei|Ordner|Modell|Agent|Chat|Einstellungen|Speichern|Löschen|Abbrechen|Starten|Stoppen|gefunden|"
                    r"erlaubt|Nutzer|Schlüssel|Verbindung|Anbieter|Werkzeug|Rechte)\b")
PH = re.compile(r"\{\d+\}")


def py_en() -> dict:
    from lokalagent import lang
    en = {}
    for m in pkgutil.iter_modules(lang.__path__):
        mod = importlib.import_module("lokalagent.lang." + m.name)
        en.update(getattr(mod, "EN", {}))
    return en


# ---------------------------------------------------------------- JavaScript-Scanner (Literale ohne Node)
def js_tokens(src: str):
    """Liefert (Zeile, Wert, Position) aller String-Literale ('…', "…", `…` ohne ${}) und überspringt Kommentare und Regexe grob."""
    i, n, line = 0, len(src), 1
    out = []
    prev = ""
    while i < n:
        c = src[i]
        if c == "\n":
            line += 1
            i += 1
        elif src.startswith("//", i):
            while i < n and src[i] != "\n":
                i += 1
        elif src.startswith("/*", i):
            j = src.find("*/", i + 2)
            j = n if j < 0 else j + 2
            line += src.count("\n", i, j)
            i = j
        elif c in "'\"`":
            q, j, buf, start = c, i + 1, [], line
            while j < n and src[j] != q:
                if src[j] == "\\" and j + 1 < n:
                    e = src[j + 1]
                    if e == "u" and re.match(r"[0-9a-fA-F]{4}", src[j + 2:j + 6]):
                        buf.append(chr(int(src[j + 2:j + 6], 16)))
                        j += 6
                        continue
                    buf.append({"n": "\n", "t": "\t", "r": "\r"}.get(e, e))
                    j += 2
                    continue
                if src[j] == "\n":
                    line += 1
                buf.append(src[j])
                j += 1
            out.append((start, "".join(buf), i, q))
            i = j + 1
            prev = "s"
        elif c == "/" and prev in ("", "(", ",", "=", ":", "[", "!", "&", "|", "?", "{", "}", ";"):
            j = i + 1
            while j < n and src[j] != "/" and src[j] != "\n":
                j += 2 if src[j] == "\\" else 1
            i = j + 1
            prev = "s"
        else:
            if not c.isspace():
                prev = c
            i += 1
    return out


def _end_of(src: str, start: int) -> int:
    q = src[start]
    j = start + 1
    while j < len(src) and src[j] != q:
        j += 2 if src[j] == "\\" else 1
    return j + 1


def js_dict(path: str) -> dict:
    """Liest  I18N.add({ 'de': 'en', … })  aus web/lang/*.js (nur Literalpaare 'schlüssel': 'wert')."""
    if not os.path.isfile(path):
        return {}
    src = open(path, encoding="utf-8").read()
    toks = js_tokens(src)
    d, i = {}, 0
    while i + 1 < len(toks):
        k, v = toks[i], toks[i + 1]
        if re.sub(r"\s+", "", src[_end_of(src, k[2]):v[2]]) == ":":
            d[k[1]] = v[1]
            i += 2
        else:
            i += 1
    return d


def js_calls(src: str):
    """Literale, die direkt als erstes Argument von t( stehen, und alle übrigen Literale."""
    toks = js_tokens(src)
    called, other = [], []
    for line, val, pos, q in toks:
        before = src[max(0, pos - 12):pos]
        if re.search(r"(?<![\w.$])t\(\s*$", before):
            called.append((line, val))
        else:
            other.append((line, val, pos, q))
    # t(variable): ein t( ohne folgendes Literal
    variable = []
    for m in re.finditer(r"(?<![\w.$])t\(\s*([^'\"`\s)])", src):
        variable.append(src.count("\n", 0, m.start()) + 1)
    return called, other, variable


def main(argv) -> int:
    flt = argv[1:] or [""]
    en = py_en()
    jen = {}
    langdir = os.path.join(PKG, "web", "lang")
    if os.path.isdir(langdir):
        for fn in sorted(os.listdir(langdir)):
            if fn.endswith(".js"):
                jen.update(js_dict(os.path.join(langdir, fn)))
    problems, hints = 0, 0
    for cur, _d, files in os.walk(PKG):
        if "__pycache__" in cur or os.sep + "lang" in cur.replace(PKG, ""):
            continue
        for fn in sorted(files):
            full = os.path.join(cur, fn)
            rel = os.path.relpath(full, ROOT)
            if not any(f in rel for f in flt):
                continue
            if fn.endswith(".py"):
                src = open(full, encoding="utf-8-sig").read()
                tree = ast.parse(src)
                docs = set()
                for node in ast.walk(tree):
                    if isinstance(node, (ast.Module, ast.FunctionDef, ast.ClassDef, ast.AsyncFunctionDef)) and node.body \
                            and isinstance(node.body[0], ast.Expr) and isinstance(getattr(node.body[0], "value", None), ast.Constant):
                        docs.add(id(node.body[0].value))
                wrapped = set()
                for node in ast.walk(tree):
                    if isinstance(node, ast.Call):
                        f = node.func
                        name = f.id if isinstance(f, ast.Name) else f.attr if isinstance(f, ast.Attribute) else ""
                        if name == "tr" and node.args:
                            a = node.args[0]
                            if isinstance(a, ast.Constant) and isinstance(a.value, str):
                                wrapped.add(id(a))
                                if a.value not in en:
                                    print("FEHLT        %s:%d  %r" % (rel, a.lineno, a.value[:90])); problems += 1
                                elif sorted(PH.findall(a.value)) != sorted(PH.findall(en[a.value])):
                                    print("PLATZHALTER  %s:%d  %r" % (rel, a.lineno, a.value[:90])); problems += 1
                            else:
                                print("VARIABEL     %s:%d" % (rel, node.lineno)); hints += 1
                lines = src.split("\n")
                for node in ast.walk(tree):
                    if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in wrapped \
                            and id(node) not in docs and GERMAN.search(node.value) and len(node.value.strip()) > 3:
                        if "# i18n" in lines[node.lineno - 1] or (node.end_lineno and "# i18n" in lines[node.end_lineno - 1]):
                            if node.value not in en:                       # Tabellenwert, der später mit tr(variable) übersetzt wird
                                print("FEHLT        %s:%d  %r" % (rel, node.lineno, node.value[:90])); problems += 1
                            continue
                        print("UNÜBERSETZT  %s:%d  %r" % (rel, node.lineno, node.value[:70])); hints += 1
            elif fn.endswith((".js", ".html")) and "lang" + os.sep not in rel and fn not in ("qr.js", "i18n.js"):
                src = open(full, encoding="utf-8-sig").read()
                if fn.endswith(".html"):
                    for m in re.finditer(r">([^<>{}]*[A-Za-zäöüÄÖÜß]{3,}[^<>{}]*)<", src):
                        if GERMAN.search(m.group(1)):
                            print("UNÜBERSETZT  %s  %r" % (rel, m.group(1).strip()[:70])); hints += 1
                    continue
                called, other, variable = js_calls(src)
                for line, val in called:
                    if val not in jen:
                        print("FEHLT        %s:%d  %r" % (rel, line, val[:90])); problems += 1
                    elif sorted(PH.findall(val)) != sorted(PH.findall(jen[val])):
                        print("PLATZHALTER  %s:%d  %r" % (rel, line, val[:90])); problems += 1
                for line in variable:
                    print("VARIABEL     %s:%d" % (rel, line)); hints += 1
                for line, val, _p, _q in other:
                    if GERMAN.search(val) and len(val.strip()) > 3:
                        print("UNÜBERSETZT  %s:%d  %r" % (rel, line, val[:70])); hints += 1
    print("\n%d Fehler, %d Hinweise auf unübersetzte Texte. Wörterbücher: %d Python-, %d JS-Einträge." % (problems, hints, len(en), len(jen)))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
