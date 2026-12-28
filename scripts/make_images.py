"""Render the release screenshot, social card and icons from the native widgets."""

from __future__ import annotations

import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPixmap
from PySide6.QtWidgets import QApplication

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from serum2vital.art import mark, Scope
from serum2vital.desktop import Window

STATIC = ROOT / "site" / "static"


def main():
    app = QApplication([])
    app.setStyle("Fusion")
    window = Window()
    window.show()
    app.processEvents()
    assert window.grab().save(str(STATIC / "desktop.png"))
    window.close()
    for name, size in [
        ("favicon-32", 32),
        ("icon-192", 192),
        ("icon-512", 512),
        ("apple-touch-icon", 180),
    ]:
        assert mark(size).save(str(STATIC / (name + ".png")))
    image = QPixmap(1200, 630)
    image.fill(QColor("#0e0f14"))
    p = QPainter(image)
    p.setRenderHint(QPainter.Antialiasing)
    p.drawPixmap(76, 80, mark(86))
    scope = Scope()
    scope.setAttribute(Qt.WA_TranslucentBackground)
    scope.setMaximumHeight(400)
    scope.resize(590, 380)
    p.drawPixmap(600, 115, scope.grab())
    for text, x, y, size, color in [
        ("Serum to Vital", 72, 284, 76, "#f2f2fa"),
        ("Offline converter", 74, 365, 55, "#b6a2ff"),
        ("macOS  /  Windows", 77, 506, 30, "#85e7d8"),
        (".fxp  +  .SerumPreset    →    .vital", 77, 555, 26, "#c8cada"),
    ]:
        font = QFont(app.font())
        font.setWeight(QFont.Bold if size > 30 else QFont.Medium)
        font.setPixelSize(size)
        p.setFont(font)
        p.setPen(QColor(color))
        p.drawText(x, y, text)
    p.end()
    assert image.save(str(STATIC / "og.png"))


if __name__ == "__main__":
    main()
