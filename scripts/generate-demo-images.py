#!/usr/bin/env python3
# ruff: noqa: RUF001
"""Render the theme demo screenshots embedded in README.org.

Requires PyQt6, Pillow, and QtWebEngine. Run from the repository root:

    QT_QPA_PLATFORM=offscreen python3 scripts/generate-demo-images.py
"""

import os
import runpy
import tempfile
import urllib.parse
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PIL import Image, ImageChops, ImageOps
from PyQt6.QtCore import QEventLoop, QTimer, QUrl, Qt
from PyQt6.QtWidgets import QApplication

from PyQt6.QtWebEngineWidgets import QWebEngineView

QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)

REPO = Path(__file__).resolve().parents[1]
ASSETS = REPO / "assets"

TEXT = (
    "В старых кварталах города дома стоят так близко, что соседи могут передавать "
    "друг другу чашки через окно.\n\n"
    "По утрам здесь пахнет хлебом и кофе, а на крышах греются коты. Туристы редко "
    "заходят сюда, поэтому улицы остаются тихими даже в полдень.\n\n"
    "Именно в таких местах понимаешь: город — это не достопримечательности, "
    "а люди, которые каждый день наполняют его жизнью."
)


def rgb(hex_color):
    return tuple(int(hex_color[index : index + 2], 16) for index in (1, 3, 5))


def main():
    paragraphs = TEXT.split("\n\n")
    text = "\n\n".join(paragraphs + paragraphs[:2])

    userscript = runpy.run_path(str(REPO / "qute-translate-popup"))
    app = QApplication(["qute-demo-generator"])
    view = QWebEngineView()
    view.setZoomFactor(2.0)
    view.show()

    def render(theme_name, theme, temp_dir):
        background = theme["demo_background"]
        background_rgb = rgb(background)
        js = userscript["build_popup_js"](
            urllib.parse.quote(text),
            urllib.parse.quote("Google Translate"),
            theme=theme_name,
        )
        js += """
        (function() {
            var box = document.querySelector('.qute-translate-popup');
            if (box) box.style.width = '540px';
        })();
        """
        html = f"""
        <!doctype html>
        <html>
        <head><meta charset="utf-8"></head>
        <body style="margin:0;background:{background};">
        <script>{js}</script>
        </body>
        </html>
        """
        view.resize(1600, 1000)
        loop = QEventLoop()

        def done(ok):
            QTimer.singleShot(250, loop.quit)

        view.loadFinished.connect(done)
        view.setHtml(html, QUrl("https://example.com/"))
        loop.exec()
        source_path = Path(temp_dir) / f"{theme_name}-source.png"
        view.grab().save(str(source_path))
        view.loadFinished.disconnect(done)

        image = Image.open(source_path).convert("RGBA")
        backdrop = Image.new("RGBA", image.size, (*background_rgb, 255))
        diff = ImageChops.difference(image, backdrop).convert("L")
        bbox = diff.point(lambda value: 255 if value > 5 else 0).getbbox()
        return theme_name, theme, image, bbox

    with tempfile.TemporaryDirectory(prefix="qute-demo-") as temp_dir:
        renders = [
            render(name, theme, temp_dir)
            for name, theme in userscript["THEMES"].items()
        ]

    left = min(bbox[0] for _, _, _, bbox in renders)
    top = min(bbox[1] for _, _, _, bbox in renders)
    right = max(bbox[2] for _, _, _, bbox in renders)
    bottom = max(bbox[3] for _, _, _, bbox in renders)
    crop_box = (left, top, right, bottom)

    ASSETS.mkdir(exist_ok=True)
    for theme_name, theme, image, _ in renders:
        background_rgb = rgb(theme["demo_background"])
        cropped = image.crop(crop_box)
        padded = ImageOps.expand(cropped, border=64, fill=(*background_rgb, 255))
        output = ASSETS / f"demo-{theme_name}.png"
        padded.save(output)
        print(
            f"rendered {output.relative_to(REPO)} ({padded.size[0]}x{padded.size[1]})"
        )

    view.close()
    app.quit()


if __name__ == "__main__":
    main()
