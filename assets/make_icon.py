"""Erzeugt die Symboldateien aus zwei Vorlagen (1024 x 1024, transparente Ecken):
  assets/icon-dark-source.png   dunkle Kachel mit Rahmen und Funke (für das dunkle Design)
  assets/icon-light-source.png  grüne Kachel ohne Rahmen (für das helle Design, Taskleiste und Fenster)
Ergebnis: lokalagent/web/icon-dark.png, icon-light.png, icon.png (= hell) und assets/lokalagent.ico (= hell).
Aufruf:  python assets/make_icon.py        (braucht Pillow, nur für diesen Schritt)
"""

import os

from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.join(os.path.dirname(HERE), "lokalagent", "web")
SIZES = [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]


def load(name):
    return Image.open(os.path.join(HERE, name)).convert("RGBA").resize((256, 256), Image.LANCZOS)


dark, light = load("icon-dark-source.png"), load("icon-light-source.png")
dark.save(os.path.join(WEB, "icon-dark.png"), optimize=True)
light.save(os.path.join(WEB, "icon-light.png"), optimize=True)
light.save(os.path.join(WEB, "icon.png"), optimize=True)
light.save(os.path.join(HERE, "lokalagent.ico"), sizes=SIZES)
print("Symbole geschrieben")