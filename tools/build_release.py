"""Baut dist/LokalAgent-<Version>.zip und dist/SHA256SUMS.txt aus dem Repository.

Aufruf: python tools/build_release.py [--tag v0.4.0]
Mit --tag wird geprüft, dass das Tag zur Version in lokalagent/__init__.py passt.
"""
import argparse
import hashlib
import os
import re
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKIP_DIRS = {"__pycache__", ".git", ".github", "tools", "dist", "_intern", ".claude"}
SKIP_FILES = {".gitattributes", ".gitignore"}


def version() -> str:
    text = open(os.path.join(ROOT, "lokalagent", "__init__.py"), encoding="utf-8").read()
    m = re.search(r'__version__\s*=\s*"([^"]+)"', text)
    if not m:
        sys.exit("Version nicht gefunden")
    return m.group(1)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", default="")
    args = ap.parse_args()
    v = version()
    if args.tag and args.tag.lstrip("v") != v:
        sys.exit("Tag %s passt nicht zur Version %s" % (args.tag, v))
    out_dir = os.path.join(ROOT, "dist")
    os.makedirs(out_dir, exist_ok=True)
    out = os.path.join(out_dir, "LokalAgent-%s.zip" % v)
    n = 0
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for root, dirs, files in os.walk(ROOT):
            dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
            for f in sorted(files):
                if f.endswith((".pyc", ".pyo", ".zip", ".part")) or f in SKIP_FILES:
                    continue
                full = os.path.join(root, f)
                arc = "LokalAgent/" + os.path.relpath(full, ROOT).replace(os.sep, "/")
                zi = zipfile.ZipInfo.from_file(full, arc)
                zi.compress_type = zipfile.ZIP_DEFLATED
                exe = f.endswith((".sh", ".command"))
                zi.external_attr = ((0o755 if exe else 0o644) | 0o100000) << 16
                with open(full, "rb") as fh:
                    z.writestr(zi, fh.read())
                n += 1
    digest = hashlib.sha256(open(out, "rb").read()).hexdigest()
    with open(os.path.join(out_dir, "SHA256SUMS.txt"), "w", encoding="utf-8", newline="\n") as f:
        f.write("%s  %s\n" % (digest, os.path.basename(out)))
    print("%d Dateien -> %s" % (n, out))
    print("SHA256", digest)


if __name__ == "__main__":
    main()
