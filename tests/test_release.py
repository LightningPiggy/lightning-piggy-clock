"""Public release checks. Keep fixtures and local configuration out of the MPK."""

import ast
import io
import json
import re
import struct
import unittest
from pathlib import Path
from xml.etree import ElementTree
from zipfile import ZipFile, ZIP_STORED

import package

ROOT = Path(__file__).resolve().parents[1]
APP_ID = "com.lightningpiggy.clock"


class ReleaseTests(unittest.TestCase):
    def test_installer_layout(self):
        first, second = io.BytesIO(), io.BytesIO()
        package.build(first)
        package.build(second)
        self.assertEqual(first.getvalue(), second.getvalue())
        prefix = APP_ID + "/"
        with ZipFile(first) as mpk:
            self.assertIsNone(mpk.testzip())
            self.assertEqual(
                mpk.namelist(),
                [
                    prefix + path
                    for path in (
                        "",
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
                        "NOTICE.txt",
                    )
                ],
            )
            self.assertTrue(mpk.infolist()[0].is_dir())
            self.assertTrue(all(i.compress_type == ZIP_STORED for i in mpk.infolist()))
            manifest = json.loads(mpk.read(prefix + "MANIFEST.JSON"))
            self.assertEqual(manifest["fullname"], APP_ID)
            self.assertRegex(manifest["version"], r"^\d+\.\d+\.\d+$")
            activity = manifest["activities"][0]
            module = ast.parse(mpk.read(prefix + activity["entrypoint"]))
            self.assertIn(
                activity["classname"],
                [node.name for node in module.body if isinstance(node, ast.ClassDef)],
            )
            names = [
                node
                for node in module.body
                if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", None) == "APP"
            ]
            self.assertEqual(ast.literal_eval(names[0].value), APP_ID)

    def test_links_and_images(self):
        for doc in ("README.md", "CONTRIBUTE.md", "SECURITY.md"):
            body = (ROOT / doc).read_text(encoding="utf-8")
            for url in re.findall(r'(?:src="|\]\()([^"\s)]+)', body):
                if not url.startswith("https://"):
                    self.assertTrue((ROOT / url).is_file(), url)
        for file in (ROOT / "docs/images").glob("*.svg"):
            ElementTree.parse(file)
        for file, size in (
            ("app/icon_64x64.png", (64, 64)),
            ("app/res/lightning-piggy.png", (24, 24)),
            ("docs/images/face.png", (800, 480)),
            ("docs/images/blockclock.png", (800, 480)),
            ("docs/images/piglet-blockclock.png", (320, 240)),
            ("docs/images/piglet-classic.png", (320, 240)),
            ("docs/images/piglet-dim.png", (320, 240)),
            ("docs/images/piglet-million.png", (320, 240)),
            ("docs/images/settings.png", (800, 480)),
            ("docs/images/display-layouts.png", (1200, 953)),
            ("docs/images/alarm.png", (800, 480)),
        ):
            data = (ROOT / file).read_bytes()
            self.assertEqual(data[:8], b"\x89PNG\r\n\x1a\n")
            self.assertEqual(struct.unpack(">II", data[16:24]), size)
            if file == "app/res/lightning-piggy.png":
                self.assertEqual(data[25], 6)  # PNG truecolour with alpha

    def test_display_gallery(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        images = set(re.findall(r"!\[[^\]]*\]\(([^)]+)\)", readme))
        for view in ("classic", "blockclock", "settings", "alarm"):
            self.assertIn(f"docs/images/nodie-orb/{view}.png", images)
            for width, height in (
                (720, 720),
                (800, 800),
                (800, 480),
                (1024, 600),
                (1280, 720),
                (1280, 800),
                (1920, 1080),
            ):
                path = f"docs/images/screens/{width}x{height}-{view}.png"
                self.assertIn(path, images)
                with (ROOT / path).open("rb") as png:
                    self.assertEqual(
                        struct.unpack(">II", png.read(24)[16:24]), (width, height), path
                    )

    def test_banner_uses_fixed_shapes(self):
        svg = (ROOT / "docs/images/logo.svg").read_text(encoding="utf-8")
        self.assertNotIn("<text", svg)
        self.assertIn("<path", svg)

    def test_public_links(self):
        # Only the opt-in Bitcoin feed may contact a public endpoint.
        for path in [
            *ROOT.glob("*.md"),
            *ROOT.glob("docs/**/*.svg"),
            *ROOT.glob("app/**/*.py"),
            ROOT / "app/MANIFEST.JSON",
        ]:
            text = path.read_text(encoding="utf-8")
            hosts = re.findall(r"[\w+.-]+://([^/\s)\"]+)", text)
            allowed = (
                {"github.com", "docs.micropython.org", "www.w3.org", "mempool.space"}
                if "app" not in path.relative_to(ROOT).parts
                else ({"mempool.space"} if path.name == "piggy_blocks.py" else set())
            )
            self.assertTrue(set(hosts) <= allowed, f"Unexpected host in {path.name}")
