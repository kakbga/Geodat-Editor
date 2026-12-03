"""Rebuild the app icons from assets/icon-source.png.

`assets/icon-source.png` is the master artwork (square, rounded corners
transparent). To change the icon: drop a new master there and run

    python tools/make_icon.py

Everything else (window icon, web favicon, installer/uninstaller icon) is
derived from `assets/ruleforge.ico`, which this script regenerates.
"""
from __future__ import annotations

import os

from PIL import Image

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS = os.path.join(HERE, "assets")
SIZES = [16, 24, 32, 48, 64, 128, 256]


def main() -> int:
    source = os.path.join(ASSETS, "icon-source.png")
    if not os.path.isfile(source):
        raise SystemExit(f"missing master artwork: {source}")

    master = Image.open(source).convert("RGBA")
    if master.width != master.height:
        raise SystemExit("icon-source.png must be square")
    if master.width > 256:
        master_ico = master.resize((256, 256), Image.LANCZOS)
    else:
        master_ico = master

    master_ico.save(os.path.join(ASSETS, "icon-256.png"), optimize=True)
    master_ico.save(os.path.join(HERE, "src", "web", "icon.png"), optimize=True)
    master_ico.save(os.path.join(ASSETS, "ruleforge.ico"),
                    sizes=[(size, size) for size in SIZES])
    print("wrote assets/icon-256.png, src/web/icon.png, assets/ruleforge.ico")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
