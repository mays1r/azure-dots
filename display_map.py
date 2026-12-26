"""Interactive preview of the logical output positions in Niri."""

from PyQt6 import QtCore as C
from PyQt6 import QtGui as G
from PyQt6 import QtWidgets as W

Qt = C.Qt


class DisplayMap(W.QWidget):
    choose = C.pyqtSignal(str)
    moveTo = C.pyqtSignal(int, int)

    def __init__(self):
        super().__init__()
        self.setFixedHeight(135)
        self.setAccessibleName("Расположение экранов")
        self.setToolTip(
            "Щелчок выбирает экран. Перетащи его и нажми «Проверить режим»."
        )
        self.devices = {}
        self.selected = ""
        self.drag = None
        self.frames = {}
        self.scale = 1.0

    def load(self, entries, selected):
        self.devices = {
            name: C.QRect(geo["x"], geo["y"], geo["width"], geo["height"])
            for name, item in entries.items()
            if (geo := item.get("logical"))
        }
        self.selected = selected
        self.frames.clear()
        self.setVisible(bool(self.devices))
        self.setCursor(
            Qt.CursorShape.OpenHandCursor
            if len(self.devices) > 1
            else Qt.CursorShape.ArrowCursor
        )
        self.update()

    def change(self, width, height, x, y):
        if self.selected in self.devices:
            self.devices[self.selected] = C.QRect(x, y, width, height)
            self.update()

    def paintEvent(self, _event):
        if not self.devices:
            return
        p = G.QPainter(self)
        p.setRenderHint(G.QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(G.QColor(160, 205, 255, 16))
        p.drawRoundedRect(self.rect(), 13, 13)
        for x in range(12, self.width() - 10, 16):
            for y in range(12, self.height() - 10, 16):
                p.fillRect(x, y, 2, 2, G.QColor(145, 175, 220, 40))
        extents = C.QRect()
        for area in self.devices.values():
            extents = extents.united(area)
        if self.drag is None:
            self.scale = min(
                (self.width() - 42) / max(extents.width(), 1),
                (self.height() - 32) / max(extents.height(), 1),
            )
            self.origin = C.QPointF(
                (self.width() - extents.width() * self.scale) / 2
                - extents.x() * self.scale,
                (self.height() - extents.height() * self.scale) / 2
                - extents.y() * self.scale,
            )
        accent = G.QColor(W.QApplication.instance().property("accent") or "#a8dcff")
        for name, geo in sorted(
            self.devices.items(), key=lambda pair: pair[0] == self.selected
        ):
            selected = name == self.selected
            rect = C.QRectF(
                self.origin.x() + geo.x() * self.scale,
                self.origin.y() + geo.y() * self.scale,
                max(geo.width() * self.scale, 6),
                max(geo.height() * self.scale, 6),
            )
            self.frames[name] = rect
            p.setPen(
                G.QPen(
                    accent if selected else G.QColor("#7186a3"), 1.8 if selected else 1
                )
            )
            color = G.QColor("#17263e")
            if selected:
                color = G.QColor.fromRgbF(
                    accent.redF() * 0.23, accent.greenF() * 0.29, accent.blueF() * 0.37
                )
            p.setBrush(color)
            p.drawRoundedRect(rect.adjusted(2, 2, -2, -2), 9, 9)
            if rect.width() < 42 or rect.height() < 20:
                continue
            p.setPen(G.QColor("#f2f7ff"))
            text = p.fontMetrics().elidedText(
                name, Qt.TextElideMode.ElideRight, int(rect.width()) - 10
            )
            if rect.height() > 56 and rect.width() > 124:
                text += f"\n{geo.width()} × {geo.height()}"
            p.drawText(rect, Qt.AlignmentFlag.AlignCenter, text)
        p.end()

    def mousePressEvent(self, event):
        if len(self.devices) < 2 or event.button() != Qt.MouseButton.LeftButton:
            return
        for name, rect in reversed(list(self.frames.items())):
            if rect.contains(event.position()):
                if name != self.selected:
                    self.choose.emit(name)
                self.drag = (event.position(), self.devices[name].topLeft())
                self.setCursor(Qt.CursorShape.ClosedHandCursor)
                return

    def mouseMoveEvent(self, event):
        if self.drag is None:
            return
        initial, corner = self.drag
        point = (
            corner + ((event.position() - initial) / max(self.scale, 0.001)).toPoint()
        )
        x, y = point.x(), point.y()
        tile = self.devices[self.selected]
        # Snap neighbouring edges when they are within eight preview pixels.
        for name, geo in self.devices.items():
            if name == self.selected:
                continue
            for snap in (
                geo.left(),
                geo.right() + 1,
                geo.left() - tile.width(),
                geo.right() + 1 - tile.width(),
            ):
                if abs(snap - x) * self.scale < 8:
                    x = snap
                    break
            for snap in (
                geo.top(),
                geo.bottom() + 1,
                geo.top() - tile.height(),
                geo.bottom() + 1 - tile.height(),
            ):
                if abs(snap - y) * self.scale < 8:
                    y = snap
                    break
        self.moveTo.emit(x, y)

    def mouseReleaseEvent(self, event):
        if self.drag is not None:
            self.drag = None
            self.setCursor(Qt.CursorShape.OpenHandCursor)
            self.update()
