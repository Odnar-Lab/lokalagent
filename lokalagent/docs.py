"""Text aus Dokumenten lesen (nur Standardbibliothek; PDF zusätzlich mit pypdf, falls installiert).

Word, Excel und PowerPoint sind ZIP-Dateien mit XML. Gelesen wird nur Text, nichts wird verändert.
"""
import os
import re
import zipfile
import xml.etree.ElementTree as ET

from .i18n import tr

MAX_PART = 30 * 1024 * 1024      # größter entpackter Teil, den wir lesen (Schutz vor ZIP-Bomben)
TEXT_EXT = {".txt", ".md", ".csv", ".tsv", ".json", ".xml", ".yaml", ".yml", ".toml", ".ini", ".log", ".py", ".js", ".ts",
            ".html", ".htm", ".css", ".sql", ".sh", ".ps1", ".bat", ".cmd", ".c", ".cpp", ".h", ".java", ".cs", ".go", ".rs",
            ".tex", ".bib", ".rtf"}
IMAGE_EXT = {".png": "png", ".jpg": "jpeg", ".jpeg": "jpeg", ".gif": "gif", ".webp": "webp"}
OFFICE_EXT = {".docx", ".xlsx", ".pptx"}


def _part(z: zipfile.ZipFile, name: str) -> bytes:
    info = z.getinfo(name)
    if info.file_size > MAX_PART:
        raise ValueError(tr("Dokumentteil zu groß"))
    return z.read(name)


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _docx(z) -> str:
    root = ET.fromstring(_part(z, "word/document.xml"))
    out = []
    for p in root.iter():
        if _local(p.tag) == "p":
            out.append("".join((t.text or "") if _local(t.tag) == "t" else "\t" if _local(t.tag) == "tab" else ""
                               for t in p.iter() if _local(t.tag) in ("t", "tab")))
    return "\n".join(out)


def _pptx(z) -> str:
    slides = sorted((n for n in z.namelist() if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)),
                    key=lambda n: int(re.findall(r"\d+", n)[-1]))
    out = []
    for i, n in enumerate(slides, 1):
        root = ET.fromstring(_part(z, n))
        paras = ["".join(t.text or "" for t in p.iter() if _local(t.tag) == "t") for p in root.iter() if _local(p.tag) == "p"]
        out.append(tr("--- Folie {0} ---", i) + "\n" + "\n".join(x for x in paras if x.strip()))
    return "\n".join(out)


def _xlsx(z) -> str:
    shared = []
    if "xl/sharedStrings.xml" in z.namelist():
        for si in ET.fromstring(_part(z, "xl/sharedStrings.xml")):
            shared.append("".join(t.text or "" for t in si.iter() if _local(t.tag) == "t"))
    names = {}
    if "xl/workbook.xml" in z.namelist():
        wb = ET.fromstring(_part(z, "xl/workbook.xml"))
        for i, s in enumerate([e for e in wb.iter() if _local(e.tag) == "sheet"], 1):
            names[i] = s.get("name", tr("Blatt{0}", i))
    sheets = sorted((n for n in z.namelist() if re.fullmatch(r"xl/worksheets/sheet\d+\.xml", n)),
                    key=lambda n: int(re.findall(r"\d+", n)[-1]))
    out = []
    for n in sheets:
        idx = int(re.findall(r"\d+", n)[-1])
        out.append(tr("--- Blatt: {0} ---", names.get(idx, idx)))
        for row in ET.fromstring(_part(z, n)).iter():
            if _local(row.tag) != "row":
                continue
            cells = []
            for c in row:
                if _local(c.tag) != "c":
                    continue
                v = next((x.text or "" for x in c if _local(x.tag) == "v"), "")
                if c.get("t") == "s" and v.isdigit() and int(v) < len(shared):
                    v = shared[int(v)]
                elif c.get("t") == "inlineStr":
                    v = "".join(t.text or "" for t in c.iter() if _local(t.tag) == "t")
                cells.append("%s=%s" % (c.get("r", ""), v) if v != "" else "")
            line = "\t".join(x for x in cells if x)
            if line:
                out.append(line)
    return "\n".join(out)


def _pdf(path: str):
    try:
        from pypdf import PdfReader      # optional
    except ImportError:
        return None
    r = PdfReader(path)
    return "\n\n".join(tr("--- Seite {0} ---", i) + "\n" + (p.extract_text() or "").strip() for i, p in enumerate(r.pages, 1))


def extract(path: str, limit: int = 60000):
    """Gibt (text, hinweis) zurück. text ist None, wenn das Format nicht gelesen werden kann; hinweis erklärt dann warum."""
    ext = os.path.splitext(path)[1].lower()
    try:
        if ext in TEXT_EXT:
            with open(path, "rb") as f:
                raw = f.read(limit * 4 + 1)
            if b"\x00" in raw[:4096]:
                return None, tr("Die Datei ist keine Textdatei.")
            text = raw.decode("utf-8", "replace")
        elif ext in OFFICE_EXT:
            with zipfile.ZipFile(path) as z:
                text = {".docx": _docx, ".pptx": _pptx, ".xlsx": _xlsx}[ext](z)
        elif ext == ".pdf":
            text = _pdf(path)
            if text is None:
                return None, tr("PDF-Text wird nur mit dem Paket pypdf gelesen (pip install pypdf). Der Agent kann die Datei per Pfad mit einem Befehl öffnen.")
            if not text.replace("-", "").strip() or len(re.sub(r"--- \S+ \d+ ---", "", text).strip()) < 20:
                return None, tr("Das PDF enthält keinen Text (vermutlich ein Scan).")
        else:
            return None, tr("Dieses Format wird nicht direkt gelesen. Der Agent kann die Datei per Pfad mit einem Befehl öffnen.")
    except (OSError, ValueError, KeyError, zipfile.BadZipFile, ET.ParseError) as e:
        return None, tr("Die Datei ließ sich nicht lesen ({0}).", e)
    text = text.strip()
    if len(text) > limit:
        return text[:limit] + "\n" + tr("[… gekürzt, die ganze Datei liegt unter dem Pfad]"), ""
    return text, ""
