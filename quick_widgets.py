"""Compact controls shared by the quick settings pages."""

from PyQt6 import QtCore as C
from PyQt6 import QtGui as G
from PyQt6 import QtWidgets as W
from PyQt6.QtSvg import QSvgRenderer

Qt = C.Qt
ICONS = {
    "wifi": "M2 8q10-9 20 0 M5 12q7-6 14 0 M8 16q4-4 8 0 M12 20h.01",
    "bt": "M5 6l14 12-7 4V2l7 5L5 18",
    "moon": "M20 14A9 9 0 0 1 10 3a9 9 0 1 0 10 11Z",
    "battery": "M4 6h13a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2Z M22 10v4 M6 10v4 M10 10v4",
    "mic": "M9 6a3 3 0 0 1 6 0v6a3 3 0 0 1-6 0Z M5 11a7 7 0 0 0 14 0 M12 18v4",
    "volume": "M3 9h4l6-5v16l-6-5H3z M16 9q3 3 0 6 M19 6q6 6 0 12",
    "mute": "M3 9h4l6-5v16l-6-5H3z M17 10l5 5 M22 10l-5 5",
    "mic-off": "M9 5a3 3 0 0 1 6 1v5 M9 9v3a3 3 0 0 0 5 2 M5 11a7 7 0 0 0 12 5 M12 18v4 M3 3l18 18",
    "sun": "M17 12a5 5 0 1 1-10 0a5 5 0 1 1 10 0Z M12 2v2 M12 20v2 M2 12h2 M20 12h2 M5 5l1 1 M18 18l1 1 M5 19l1-1 M18 6l1-1",
    "settings": "M3 7h4 M13 7h8 M3 17h8 M17 17h4 M13 7a3 3 0 1 1-6 0a3 3 0 1 1 6 0 M17 17a3 3 0 1 1-6 0a3 3 0 1 1 6 0",
    "lock": "M5 10h14v11H5z M8 10V7a4 4 0 0 1 8 0v3 M12 15v2",
    "exit": "M10 4H4v16h6 M9 12h12 M16 7l5 5-5 5",
    "power": "M12 2v9 M6 6a9 9 0 1 0 12 0",
    "refresh": "M20 5v6h-6 M20 11a8 8 0 1 0-1 6",
    "close": "M6 6l12 12 M6 18L18 6",
    "next": "M9 5l7 7-7 7",
    "back": "M15 5l-7 7 7 7",
    "check": "M4 13l5 5L20 6",
}


def icon(name, color="#c6d4e7"):
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path d="{ICONS[name]}" stroke="{color}" fill="none" stroke-width="1.8" stroke-linejoin="round" stroke-linecap="round"/></svg>'
    pix = G.QPixmap(48, 48)
    pix.fill(Qt.GlobalColor.transparent)
    painter = G.QPainter(pix)
    QSvgRenderer(svg.encode()).render(painter)
    painter.end()
    return G.QIcon(pix)


def block(horizontal=False, name="", margin=0, gap=8):
    widget = W.QFrame(objectName=name)
    layout = (W.QHBoxLayout if horizontal else W.QVBoxLayout)(widget)
    layout.setContentsMargins(margin, margin, margin, margin)
    layout.setSpacing(gap)
    return widget, layout


def label(text, name=""):
    item = W.QLabel(text, objectName=name)
    item.setTextFormat(Qt.TextFormat.PlainText)
    return item


def button(text, action, glyph="", name=""):
    item = W.QPushButton(
        "" if glyph else text, objectName=name or ("glyph" if glyph else "action")
    )
    item.setAccessibleName(text)
    item.setCursor(Qt.CursorShape.PointingHandCursor)
    item.clicked.connect(lambda: action())
    if glyph:
        item.setIcon(icon(glyph))
        item.setIconSize(C.QSize(20, 20))
        item.setToolTip(text)
        item.setFixedSize(36, 36)
    return item


def marker(widget, name, value):
    if widget.property(name) != value:
        widget.setProperty(name, value)
        widget.style().unpolish(widget)
        widget.style().polish(widget)


class Tile(W.QFrame):
    def __init__(self, title, glyph, accent, action, more=None, tooltip=""):
        super().__init__(objectName="tile")
        self.glyph, self.accent = glyph, accent
        self.setSizePolicy(W.QSizePolicy.Policy.Ignored, W.QSizePolicy.Policy.Expanding)
        layout = W.QHBoxLayout(self)
        layout.setContentsMargins(5, 4, 5, 4)
        layout.setSpacing(0)
        self.action = button(title, action, name="tileAction")
        self.action.setText("")
        self.action.setToolTip(
            "Включить или выключить " + title if more else "Не беспокоить"
        )
        self.action.setSizePolicy(
            W.QSizePolicy.Policy.Ignored, W.QSizePolicy.Policy.Expanding
        )
        content = W.QVBoxLayout(self.action)
        content.setContentsMargins(9, 3, 0, 3)
        content.setSpacing(4)
        content.addStretch()
        self.symbol = label("", "symbol")
        self.symbol.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.symbol.setFixedSize(34, 34)
        content.addWidget(self.symbol)
        content.addStretch()
        content.addWidget(label(title, "field"))
        self.caption = label("…", "hint")
        self.caption.setSizePolicy(
            W.QSizePolicy.Policy.Ignored, W.QSizePolicy.Policy.Preferred
        )
        content.addWidget(self.caption)
        content.addStretch()
        layout.addWidget(self.action, 1)
        if more:
            arrow = button(tooltip, more, "next", "tileAction")
            arrow.setFixedSize(34, 52)
            arrow.setIconSize(C.QSize(15, 15))
            layout.addWidget(arrow)
        self.show_state(None, "…")

    def show_state(self, on, detail):
        self.action.setEnabled(on is not None)
        marker(self, "on", bool(on))
        marker(self.symbol, "on", bool(on))
        self.caption.setStyleSheet(f"color:{self.accent};" if on else "")
        self.symbol.setPixmap(
            icon(self.glyph, "#162433" if on else "#c5d5ea").pixmap(21, 21)
        )
        self.caption.setText(
            self.caption.fontMetrics().elidedText(
                detail,
                Qt.TextElideMode.ElideRight,
                118 if self.glyph in ("wifi", "bt") else 147,
            )
        )
        self.action.setAccessibleDescription(detail)


class Level(W.QFrame):
    def __init__(self, glyph, title, changed, toggle=None):
        super().__init__()
        self.glyph = glyph
        row = W.QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(9)
        if toggle:
            self.symbol = button(title, toggle, glyph)
        else:
            self.symbol = label("")
            self.symbol.setPixmap(icon(glyph).pixmap(20, 20))
            self.symbol.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.symbol.setFixedSize(36, 36)
        row.addWidget(self.symbol)
        self.slider = W.QSlider(Qt.Orientation.Horizontal)
        self.slider.setAccessibleName(title)
        self.slider.setRange(1 if glyph == "sun" else 0, 100)
        self.slider.valueChanged.connect(self.move_level)
        row.addWidget(self.slider, 1)
        self.value = label("—", "amount")
        self.value.setFixedWidth(55)
        self.value.setAlignment(Qt.AlignmentFlag.AlignCenter)
        row.addWidget(self.value)
        self.delay = C.QTimer(self, singleShot=True, interval=100)
        self.delay.timeout.connect(lambda: changed(self.slider.value()))
        self.setEnabled(False)

    def move_level(self, value):
        self.value.setText(f"{value} %")
        self.delay.start()

    def show_level(self, value, muted=False):
        if self.slider.isSliderDown() or self.delay.isActive():
            return
        self.setEnabled(value is not None)
        if value is None:
            self.value.setText("—")
            return
        with C.QSignalBlocker(self.slider):
            self.slider.setValue(value)
        if self.glyph != "sun":
            off = "mic-off" if self.glyph == "mic" else "mute"
            self.symbol.setIcon(
                icon(off if muted else self.glyph, "#ffb4a9" if muted else "#d5e3f7")
            )
        self.value.setText(f"{value} %")


def styles(accent):
    color = G.QColor(accent)
    rgb = f"{color.red()},{color.green()},{color.blue()}"
    return (
        (
            """
    QWidget {color:#f2f5ff; font:14px Inter; border:0; background:transparent;}
    QFrame#panel {background:rgba(16,21,34,237); border:1px solid rgba(210,228,252,51); border-radius:18px;}
    QLabel#title {font-size:21px; font-weight:650;}
    QLabel#field {font-weight:600;}
    QLabel#hint {font-size:13px; color:#b8c5d9;}
    QLabel#amount {font-size:13px; font-weight:500; color:#d5e0f3;}
    QLabel#error {color:#ffc1b6;font-size:13px;}
    QLabel#symbol {background:rgba(184,207,242,21); border-radius:12px;}
    QLabel#symbol[on=true] {background:@AC@;}
    QFrame#tile,QFrame#card {background:rgba(182,202,243,19); border-radius:15px; border:1px solid rgba(216,233,255,24);}
    QFrame#tile[on=true],QPushButton#network[on=true] {background:rgba(@RGB@,38); border-color:rgba(@RGB@,73);}
    
    QPushButton,QLineEdit {background:rgba(194,218,255,20); border-radius:10px; border:1px solid transparent;}
    QPushButton#action,QPushButton#primary,QPushButton#danger,QLineEdit {padding:10px 12px; font-weight:500;}
    QPushButton#primary {background:@AC@; color:#111526;}
    QPushButton#danger {background:#ffb4a9; color:#271310;}
    QPushButton#flat,QPushButton#tileAction,QPushButton#network {background:transparent;}
    QPushButton#network {border-radius:12px;}
    QPushButton#action:hover,QPushButton#flat:hover,QPushButton#tileAction:hover,QPushButton#network:hover,QPushButton#glyph:hover {background:rgba(213,230,255,34);}
    QPushButton#primary:hover,QPushButton#danger:hover {background:#e4eeff;}
    QPushButton:focus,QSlider:focus,QLineEdit:focus {border:1px solid @AC@;}
    QPushButton:disabled {color:#73829b;}
    QPushButton#primary:disabled {background:rgba(194,218,255,20);}
    QSlider {min-height:24px; border:1px solid transparent; border-radius:6px;}
    QSlider::groove:horizontal {height:7px; background:#43526a; border-radius:3px;}
    QSlider::sub-page:horizontal {background:@AC@; border-radius:3px;}
    QSlider::handle:horizontal {width:17px; margin:-5px 0; border-radius:8px; background:#f5fbff;}
    QSlider::handle:horizontal:disabled,QSlider::sub-page:horizontal:disabled {background:#75839b;}
    QScrollBar:vertical {width:5px;}
    QScrollBar::handle:vertical {background:#54647c; border-radius:2px; min-height:30px;}
    QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {height:0;}
    QToolTip {background:#212e44; color:#fff; padding:4px;}
    """
        )
        .replace("@AC@", color.name())
        .replace("@RGB@", rgb)
    )
