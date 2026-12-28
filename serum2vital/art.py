"""Vector artwork for the converter. All graphics render locally at display scale."""

from __future__ import annotations

from math import sin, pi
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QIcon,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRadialGradient,
)
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QWidget

PATHS = {
    "plus": "M12 5v14M5 12h14",
    "folder": "M3 7V5a1 1 0 0 1 1-1h5l2 3h9a1 1 0 0 1 1 1v10a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7z M3 10h18",
    "wave": "M2 12h3l3-8 4 16 4-16 3 8h3",
    "shield": "M12 2 4 5v6q0 7 8 11 8-4 8-11V5z M8.5 12l2.4 2.4 4.8-5",
    "adjust": "M3 6h8m4 0h6M3 12h3m4 0h11M3 18h10m4 0h4M11 4v4M6 10v4M13 16v4",
    "files": "M5 4q0-1 1-1h8l5 5v12q0 1-1 1H6q-1 0-1-1z M14 3v6h5 M8.5 14h7M8.5 17h5",
    "archive": "M4 8h16v11q0 1-1 1H5q-1 0-1-1z M3 4h18v4H3z M10 12h4",
    "arrow": "M3 12h17m-7-7 7 7-7 7",
    "right": "M9 5l7 7-7 7",
    "x": "M6 6l12 12M6 18 18 6",
    "help": "M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M9 9a3 3 0 1 1 4.5 2.6Q12 12.5 12 14m0 3v.1",
    "check": "M4 12l5 5L20 6",
    "back": "M4 11a8 8 0 1 1 1.5 6M4 4v7h7",
    "open": "M14 4h6v6M20 4 10 14M10 5H5q-1 0-1 1v13q0 1 1 1h13q1 0 1-1v-5",
}


def icon(key, color="#e1e2ed") -> QIcon:
    svg = (
        f'<svg viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg"><path '
        f'd="{PATHS[key]}" fill="none" stroke="{color}" stroke-width="1.8" '
        'stroke-linejoin="round" stroke-linecap="round"/></svg>'
    )
    pix = QPixmap(72, 72)
    pix.fill(Qt.transparent)
    painter = QPainter(pix)
    QSvgRenderer(svg.encode()).render(painter)
    painter.end()
    return QIcon(pix)


def mark(size=128) -> QPixmap:
    pix = QPixmap(size, size)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)
    p.scale(size / 64, size / 64)
    gradient = QLinearGradient(8, 0, 58, 64)
    gradient.setColorAt(0, QColor("#b4ffdf"))
    gradient.setColorAt(0.42, QColor("#a6cef9"))
    gradient.setColorAt(1, QColor("#a98afa"))
    p.setBrush(gradient)
    p.setPen(Qt.NoPen)
    p.drawRoundedRect(QRectF(1, 1, 62, 62), 16, 16)
    p.setPen(QPen(QColor("#171931"), 4.5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    path = QPainterPath(QPointF(10, 33))
    path.cubicTo(15, 33, 14, 17, 19, 17)
    path.cubicTo(24, 17, 22, 47, 27, 47)
    path.cubicTo(32, 47, 31, 32, 36, 32)
    path.lineTo(53, 32)
    path.moveTo(45, 24)
    path.lineTo(53, 32)
    path.lineTo(45, 40)
    p.drawPath(path)
    p.end()
    return pix


class Scope(QWidget):
    """A perspective stack of harmonic waveforms or a real first-frame thumbnail."""

    def __init__(self, small=False):
        super().__init__()
        self.wave = b""
        self.small = small
        if small:
            self.setFixedSize(115, 60)
        else:
            self.setMinimumHeight(152)
            self.setMaximumHeight(260)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)

    def paintEvent(self, event):
        w, h = self.width(), self.height()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        if not self.small:
            g = QRadialGradient(w / 2, h * 0.51, min(w * 0.47, h * 0.5))
            g.setColorAt(0, QColor(98, 81, 198, 46))
            g.setColorAt(1, QColor(71, 60, 153, 0))
            p.fillRect(self.rect(), g)
        p.setPen(QPen(QColor("#363849"), 0.7))
        step = 13 if self.small else 22
        for x in range(int((w % step) / 2), w, step):
            for y in range(int((h % step) / 2), h, step):
                p.drawPoint(x, y)
        path = QPainterPath()
        if self.small:
            for i, sample in enumerate(self.wave):
                xy = (2 + i * (w - 4) / 255, h / 2 - (sample - 127) * h * 0.39 / 127)
                (path.lineTo if i else path.moveTo)(*xy)
            p.setPen(QPen(QColor("#86e9de"), 1.55))
            p.drawPath(path)
            return
        scale = min(w / 495, h / 242)
        p.translate(w / 2, h / 2 - 5)
        p.scale(scale, scale)
        for j in range(34):
            z = j / 33
            path = QPainterPath()
            for k in range(321):
                t = k / 320
                a = 2 * pi * t
                env = sin(pi * t) ** 1.22
                amp = (
                    0.76 * sin(2 * a - 2.5 * z + 0.3)
                    + 0.31 * sin(4 * a + 3.8 * z)
                    + 0.19 * sin(6 * a + 1.7 - 2 * z)
                    + 0.12 * sin(8 * a + 4 * z)
                )
                x = (t - 0.5) * 313 + (0.5 - z) * 83
                y = (z - 0.5) * 91 - 62 * env * amp
                (path.lineTo if k else path.moveTo)(x, y)
            grad = QLinearGradient(-190, -30, 180, 15)
            for pos, color in [(0, "#9277fe"), (0.36, "#bdabff"), (0.7, "#8edaff"), (1, "#78ffd5")]:
                c = QColor(color)
                c.setAlpha(round(100 + 130 * z))
                grad.setColorAt(pos, c)
            p.setPen(QPen(grad, 1.13 if j not in (0, 33) else 1.85))
            p.drawPath(path)
        p.end()
