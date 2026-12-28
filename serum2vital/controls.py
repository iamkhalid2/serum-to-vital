"""Shared presentation of the main window, file queue and export options."""

from __future__ import annotations

from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import (
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QStyle,
    QStyledItemDelegate,
    QVBoxLayout,
)

from .art import icon

STYLE = """
QWidget { color: #f2f2fa; font-size: 14px; }
QWidget#window, QDialog, QMessageBox { background: #0e0f14; }
QLabel, QWidget#clear { background: transparent; border: none; }
QLabel#brand { font-size: 21px; font-weight: 700; letter-spacing: -0.1px; }
QLabel#heading { font-size: 19px; font-weight: 650; letter-spacing: -0.3px; }
QLabel#title { font-size: 27px; font-weight: 700; letter-spacing: -0.3px; }
QLabel#field { font-size: 14px; color: #e2e3ed; font-weight: 550; }
QLabel#body { font-size: 15px; color: #adaebe; }
QLabel#muted { font-size: 13px; color: #a3a6b9; }
QLabel#hint { font-size: 12px; color: #9b9eb1; }
QLabel#offline { font-size: 13px; color: #83e8c3; font-weight: 550; }
QLabel#status { font-size: 13px; color: #c8cada; }
QLabel#stat { font-size: 12px; font-weight: 600; color: #b7a8ff; }
QLabel#detail { font-size: 15px; font-weight: 600; }
QFrame#panel, QFrame#area {
    background: #181920; border: 1px solid #30313c; border-radius: 18px;
}
QFrame#area {
    background: qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #1b1c2a,stop:1 #15161e);
    border: 1px solid #3c3d55;
}
QFrame#area[drag="true"], QFrame#panel[drag="true"] {border: 2px solid #92efd0; background:#1c2930;}
QFrame#line { background:#2d2e39; border:none; }
QPushButton {
    font-weight: 550; border: 1px solid #40414e; background: #272833; color:#e9eaf5;
    border-radius: 9px; padding: 0 13px;
}
QPushButton:hover { background:#333442; border-color:#646377; }
QPushButton:pressed { background:#22232f; }
QPushButton:disabled { color:#787987; background:#1f2029; border-color:#30313b; }
QPushButton#large, QPushButton#primary { border-radius: 10px; font-size: 15px; padding: 0 21px; }
QPushButton#primary { background: #b6a2ff; color:#18132a; font-weight:650; border-color:#c4b4ff; }
QPushButton#primary:hover { background: #c8b9ff; }
QPushButton#primary:pressed { background: #a58bf8; }
QPushButton#primary:disabled { background:#353440; border-color:#3d3c49; color:#9392a2; }
QPushButton#soft { background:transparent; border-color:transparent; color:#b7b8ca; font-size:13px; padding:0 7px; border-radius:7px; }
QPushButton#soft:hover { color:white; background:#2e303e; }
QPushButton#soft:disabled { color:#797b87; }
QFrame#options { background:#101117; border:1px solid #30313b; border-radius:10px; }
QPushButton#choice { background:transparent; color:#acaebf; font-size:13px; border:1px solid transparent; padding:0 3px; border-radius:7px; }
QPushButton#choice:hover { background:#23242e; color:#f9f9ff; }
QPushButton#choice:checked { background:#343045; color:#d2c6ff; border-color:#554970; }
QPushButton#path { text-align:left; color:#d4d6e5; background:#121319; border-color:#343544; padding:0 12px; font-size:13px; }
QPushButton#path:hover {border-color:#8c7eca; background:#22232c;}
QPushButton:focus, QPushButton#choice:focus, QPushButton#path:focus, QPushButton#soft:focus {border:1px solid #c8b8ff;}
QToolTip { color:#f7f7ff; background:#282935; padding:4px; border:1px solid #505061; }
QListWidget, QTextEdit { background:transparent; border:0; outline:none; padding:0; }
QTextEdit { background:#14151b; border:1px solid #343541; padding:10px; border-radius:9px; }
QScrollBar:vertical { width:7px; margin:2px 0; background:transparent; }
QScrollBar::handle:vertical { background:#454657; min-height:30px; border-radius:3px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {height:0;}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background:transparent; }
QProgressBar { border:none; height:4px; background:#333342; border-radius:2px; }
QProgressBar::chunk { background:#8ee5ce; border-radius:2px; }
"""


def box(parent=None, *, margin=0, gap=0, horizontal=False):
    layout = QHBoxLayout(parent) if horizontal else QVBoxLayout(parent)
    layout.setContentsMargins(*((margin,) * 4 if isinstance(margin, int) else margin))
    layout.setSpacing(gap)
    return layout


def row(parent=None, *, margin=0, gap=0):
    return box(parent, margin=margin, gap=gap, horizontal=True)


def label(text="", role="muted", center=False):
    widget = QLabel()
    widget.setTextFormat(Qt.PlainText)
    widget.setText(text)
    widget.setObjectName(role)
    if center:
        widget.setAlignment(Qt.AlignCenter)
    return widget


def glyph(key, color="#b5b6c9", size=18):
    widget = label()
    widget.setFixedSize(size, size)
    widget.setPixmap(icon(key, color).pixmap(QSize(size, size), widget.devicePixelRatioF()))
    return widget


def button(text, action, key=None, role="", height=36, hint=""):
    btn = QPushButton(text)
    btn.setObjectName(role)
    btn.setAutoDefault(False)
    btn.setFixedHeight(height)
    btn.setCursor(Qt.PointingHandCursor)
    if key:
        btn.setIcon(icon(key, "#19172a" if role == "primary" else "#c7c8dc"))
        btn.setIconSize(QSize(17, 17))
    if hint:
        btn.setToolTip(hint)
        btn.setAccessibleName(hint)
    if action:
        btn.clicked.connect(action)
    return btn


def panel(role="panel"):
    frame = QFrame()
    frame.setObjectName(role)
    return frame


def rule():
    line = panel("line")
    line.setFixedHeight(1)
    return line


class Choice(QFrame):
    def __init__(self, choices, index):
        super().__init__()
        self.setObjectName("options")
        layout = row(self, margin=4, gap=3)
        self.group = QButtonGroup(self)
        for i, (caption, key) in enumerate(choices):
            btn = button(caption, None, key, "choice", 34)
            btn.setCheckable(True)
            self.group.addButton(btn, i)
            btn.setChecked(i == index)
            layout.addWidget(btn, 1)
        self.setFixedHeight(42)

    @property
    def index(self):
        return self.group.checkedId()


class FileRow(QStyledItemDelegate):
    """Only visible rows are painted, including for large folders."""

    def sizeHint(self, option, index):
        return QSize(190, 58)

    def paint(self, p: QPainter, option, index):
        p.save()
        rect = option.rect.adjusted(1, 2, -2, -2)
        p.setRenderHint(QPainter.Antialiasing)
        p.translate(rect.topLeft())
        w = rect.width()
        selected = bool(option.state & QStyle.State_Selected)
        if selected or option.state & QStyle.State_MouseOver:
            p.setPen(QPen(QColor("#48415f" if selected else "#30313e")))
            p.setBrush(QColor("#2a273b" if selected else "#21222c"))
            p.drawRoundedRect(QRectF(0.5, 0.5, w - 1, rect.height() - 1), 9, 9)
        name, fmt, status, color = index.data(Qt.UserRole)
        violet = fmt == "S1"
        p.setBrush(QColor("#3b3458" if violet else "#1d4041"))
        p.setPen(Qt.NoPen)
        p.drawRoundedRect(QRectF(12, 10, 34, 34), 8, 8)
        font = QFont(option.font)
        font.setPixelSize(12)
        font.setWeight(QFont.DemiBold)
        p.setFont(font)
        p.setPen(QColor("#c6b8ff" if violet else "#85e7d8"))
        p.drawText(QRectF(12, 10, 34, 34), Qt.AlignCenter, fmt)
        p.setPen(QColor(color))
        p.drawText(QRectF(w - 119, 0, 104, 54), Qt.AlignRight | Qt.AlignVCenter, status)
        font.setPixelSize(14)
        font.setWeight(QFont.Medium)
        p.setFont(font)
        p.setPen(QColor("#f1f0fa"))
        p.drawText(
            QRectF(59, 0, w - 182, 54),
            Qt.AlignLeft | Qt.AlignVCenter,
            p.fontMetrics().elidedText(name, Qt.ElideMiddle, max(0, w - 182)),
        )
        p.restore()
