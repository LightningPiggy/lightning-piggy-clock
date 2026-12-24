"""Build a reproducible MicroPythonOS package from the release files only."""

from pathlib import Path
import json
from zipfile import ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parent
APP = ROOT / "app"
FILES = (
    "MANIFEST.JSON",
    "assets/piggy_clock.py",
    "assets/piggy_blocks.py",
    "res/sectigo-r46.der",
    "icon_64x64.png",
    "res/lightning-piggy.png",
    "res/box.png",
    "res/clock.png",
    "res/eye.png",
    "res/eye-off.png",
    "res/settings.png",
)


def build(destination):
    manifest = json.loads((APP / FILES[0]).read_text(encoding="utf-8"))
    prefix = manifest["fullname"] + "/"
    with ZipFile(destination, "w") as archive:
        # The MicroPythonOS streaming extractor checks the first directory
        # before stripping it. The manifest must precede the payload.
        root = ZipInfo(prefix)
        root.external_attr = (0o40755 << 16) | 0x10
        archive.writestr(root, b"")
        for name in FILES:
            archive.writestr(ZipInfo(prefix + name), (APP / name).read_bytes())
        archive.writestr(
            ZipInfo(prefix + "NOTICE.txt"), (ROOT / "docs/asset-licence.txt").read_bytes()
        )


if __name__ == "__main__":
    build(ROOT / "Piggy-Clock.mpk")
