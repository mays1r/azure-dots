import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from PyQt6 import QtCore as C
from PyQt6 import QtGui as G
from PyQt6 import QtSvg
from PyQt6 import QtWidgets as W

import design
import displays
import engine as e
import tide
from display_map import DisplayMap

Qt = C.Qt
ICONS = {
    "halo": "M2 12a10 6 0 1 0 20 0a10 6 0 1 0 -20 0 M8 12h8",
    "term": "M3 4h18v16H3z M7 9l3 3-3 3 M13 15h4",
    "privacy": "M5 11h14v10H5z M8 11V7a4 4 0 0 1 8 0v4 M12 15v2",
    "home": "M3 11L12 3l9 8v10h-6v-7H9v7H3z",
    "style": "M3 4h18v16H3z M3 17l6-7 4 4 3-3 5 6 M16 7h1",
    "pad": "M3 4h18v16H3z M3 15h18 M12 15v5",
    "app": "M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z",
    "sound": "M3 9h4l6-5v16l-6-5H3z M16 9q3 3 0 6 M19 6q6 6 0 12",
    "bind": "M5 9a3 3 0 1 1 4-3v12a3 3 0 1 1-3-3h12a3 3 0 1 1-3 3V6a3 3 0 1 1 3 3z",
    "panel": "M3 4h18v16H3z M3 9h18 M6 6.5h2",
    "mouse": "M5 3l14 10-7 1-4 6z",
    "screen": "M2 4h20v13H2z M8 21h8 M12 17v4",
    "chip": "M5 5h14v14H5z M9 9h6v6H9z M9 2v3 M15 2v3 M9 19v3 M15 19v3 M2 9h3 M2 15h3 M19 9h3 M19 15h3",
    "keys": "M2 5h20v14H2z M6 9h.2 M10 9h.2 M14 9h.2 M18 9h.2 M6 12h.2 M10 12h.2 M14 12h.2 M18 12h.2 M8 15h8",
    "update": "M12 3v12 M7 10l5 5 5-5 M4 16v4h16v-4",
    "logo": "M2 19L12 3l10 16-10-5z M12 3v11",
    "close": "M6 6l12 12 M6 18L18 6",
}


def icon(name, color="#aed2f4"):
    svg = f'<svg viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg"><path d="{ICONS[name]}" stroke="{color}" stroke-linecap="round" stroke-linejoin="round" fill="none" stroke-width="1.65"/></svg>'
    pix = G.QPixmap(48, 48)
    pix.fill(Qt.GlobalColor.transparent)
    painter = G.QPainter(pix)
    QtSvg.QSvgRenderer(svg.encode()).render(painter)
    painter.end()
    return G.QIcon(pix)


def box(horizontal=False, name="", pad=0, gap=10):
    widget = W.QFrame(objectName=name)
    layout = (W.QHBoxLayout if horizontal else W.QVBoxLayout)(widget)
    layout.setContentsMargins(pad, pad, pad, pad)
    layout.setSpacing(gap)
    return widget, layout


def label(text, name=""):
    item = W.QLabel(text, objectName=name)
    item.setTextFormat(Qt.TextFormat.PlainText)
    return item


def btn(text, action, style=""):
    b = W.QPushButton(text, objectName=style)
    b.clicked.connect(lambda: action())
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    return b


def row(layout, title, control, note=""):
    card, line = box(True, "card", 12)
    info, content = box(gap=3)
    content.addWidget(label(title, "field"))
    if note:
        sub = label(note, "hint")
        sub.setWordWrap(True)
        content.addWidget(sub)
    line.addWidget(info, 1)
    control.setAccessibleName(title)
    line.addWidget(control)
    layout.addWidget(card)


def number(low, high, value, unit="", step=1):
    spin = W.QSpinBox()
    spin.setRange(low, high)
    spin.setSingleStep(step)
    spin.setValue(value)
    spin.setSuffix(unit)
    return spin


class Switch(W.QAbstractButton):
    def __init__(self, checked):
        super().__init__()
        self.setFixedSize(50, 28)
        self.setCheckable(True)
        self.setChecked(checked)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.position = float(checked)
        self.motion = C.QVariantAnimation(self)
        self.motion.setDuration(140)
        self.motion.setEasingCurve(C.QEasingCurve.Type.OutCubic)
        self.motion.valueChanged.connect(self.move_knob)
        self.toggled.connect(self.animate)

    def animate(self, on):
        self.motion.stop()
        self.motion.setStartValue(self.position)
        self.motion.setEndValue(float(on))
        self.motion.start()

    def move_knob(self, value):
        self.position = value
        self.update()

    def paintEvent(self, event):
        p = G.QPainter(self)
        p.setRenderHint(G.QPainter.RenderHint.Antialiasing)
        active = self.isEnabled()
        p.setPen(G.QColor("#9bdcff") if self.hasFocus() else Qt.PenStyle.NoPen)
        p.setBrush(
            G.QColor(
                (
                    W.QApplication.instance().property("accent")
                    if self.isChecked()
                    else "#475f7e"
                )
                if active
                else "#29394d"
            )
        )
        p.drawRoundedRect(C.QRectF(1, 1, 48, 26), 13, 13)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(
            G.QColor(
                ("#13375c" if self.isChecked() else "#d1e8ff") if active else "#63758c"
            )
        )
        p.drawEllipse(C.QPointF(14 + 22 * self.position, 14), 9, 9)


def toggle(value):
    return Switch(value)


class Swatch(W.QAbstractButton):
    def __init__(self, col, name):
        super().__init__()
        self.col = col
        self.setToolTip(name)
        self.setAccessibleName(name)
        self.setCheckable(True)
        self.setFixedSize(32, 32)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def paintEvent(self, event):
        p = G.QPainter(self)
        p.setRenderHint(G.QPainter.RenderHint.Antialiasing)
        if self.isChecked() or self.underMouse() or self.hasFocus():
            p.setPen(G.QPen(G.QColor(self.col), 2 if self.isChecked() else 1))
            p.drawEllipse(C.QPoint(16, 16), 15, 15)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(G.QColor(self.col))
        p.drawEllipse(C.QPoint(16, 16), 11, 11)
        if self.isChecked():
            p.setPen(G.QPen(G.QColor("#151a2b"), 2))
            p.drawLine(11, 16, 15, 19)
            p.drawLine(15, 19, 21, 12)


class ThemeTile(W.QAbstractButton):
    """A cropped thumbnail and a legible caption at every width."""

    def __init__(self, key, callback):
        name, path, self.accent = design.THEMES[key]
        super().__init__()
        self.setText(name)
        self.photo = G.QPixmap(str(e.ROOT / path))
        self.setCheckable(True)
        self.setFixedHeight(112)
        self.setSizePolicy(W.QSizePolicy.Policy.Ignored, W.QSizePolicy.Policy.Fixed)
        self.clicked.connect(lambda: callback(key))
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(name)
        self.setAccessibleName(name)

    def paintEvent(self, event):
        p = G.QPainter(self)
        p.setRenderHint(G.QPainter.RenderHint.Antialiasing)
        p.setRenderHint(G.QPainter.RenderHint.SmoothPixmapTransform)
        bounds = C.QRectF(self.rect()).adjusted(1.5, 1.5, -1.5, -1.5)
        path = G.QPainterPath()
        path.addRoundedRect(bounds, 13, 13)
        p.setClipPath(path)
        image = self.photo.scaled(
            self.size(),
            Qt.AspectRatioMode.KeepAspectRatioByExpanding,
            Qt.TransformationMode.SmoothTransformation,
        )
        p.drawPixmap(
            (self.width() - image.width()) // 2,
            (self.height() - image.height()) // 2,
            image,
        )
        shade = G.QLinearGradient(0, 0, 0, self.height())
        shade.setColorAt(0.33, G.QColor(10, 17, 32, 0))
        shade.setColorAt(1, G.QColor(7, 13, 26, 229))
        p.fillRect(self.rect(), shade)
        p.setClipping(False)
        if self.isChecked() or self.underMouse() or self.hasFocus():
            p.setPen(
                G.QPen(G.QColor(self.accent if self.isChecked() else "#e0e9ff"), 2)
            )
            p.drawPath(path)
        p.setPen(G.QColor("white"))
        font = G.QFont("Inter")
        font.setPixelSize(13)
        font.setWeight(G.QFont.Weight.DemiBold)
        p.setFont(font)
        p.drawText(
            12,
            self.height() - 13,
            p.fontMetrics().elidedText(
                self.text(), Qt.TextElideMode.ElideRight, self.width() - 24
            ),
        )
        if self.isChecked():
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(G.QColor(self.accent))
            x = self.width() - 21
            p.drawEllipse(C.QPoint(x, 20), 10, 10)
            p.setPen(G.QPen(G.QColor("#101522"), 2))
            p.drawLine(x - 4, 20, x - 1, 23)
            p.drawLine(x - 1, 23, x + 5, 17)


class Banner(W.QFrame):
    def __init__(self):
        super().__init__()
        self.background = G.QPixmap(str(design.wallpaper(e.read())))

    def paintEvent(self, event):
        p = G.QPainter(self)
        p.setRenderHint(G.QPainter.RenderHint.Antialiasing)
        p.setRenderHint(G.QPainter.RenderHint.SmoothPixmapTransform)
        path = G.QPainterPath()
        path.addRoundedRect(C.QRectF(self.rect()), 15, 15)
        p.setClipPath(path)
        scaled = self.background.scaledToWidth(
            self.width(), Qt.TransformationMode.SmoothTransformation
        )
        p.drawPixmap(0, (self.height() - scaled.height()) // 2, scaled)
        shade = G.QLinearGradient(0, 0, self.width(), 0)
        shade.setColorAt(0, G.QColor(6, 21, 48, 220))
        shade.setColorAt(0.48, G.QColor(9, 31, 69, 120))
        shade.setColorAt(1, G.QColor(6, 19, 42, 8))
        p.fillRect(self.rect(), shade)


class Sample(W.QFrame):
    def __init__(self, host):
        super().__init__()
        self.host = host
        self.setFixedHeight(136)
        self.set_photo(host.profile["wallpaper"])

    def set_photo(self, path):
        self.photo = G.QPixmap(path) if path else G.QPixmap()
        if self.photo.isNull():
            self.photo = G.QPixmap(str(design.wallpaper(self.host.profile)))
        self.update()

    def paintEvent(self, event):
        p = G.QPainter(self)
        p.setRenderHint(G.QPainter.RenderHint.Antialiasing)
        p.setRenderHint(G.QPainter.RenderHint.SmoothPixmapTransform)
        clip = G.QPainterPath()
        clip.addRoundedRect(C.QRectF(self.rect()), 13, 13)
        p.setClipPath(clip)
        w, h = self.width(), self.height()
        scaled = self.photo.scaled(
            w,
            h,
            Qt.AspectRatioMode.KeepAspectRatioByExpanding,
            Qt.TransformationMode.SmoothTransformation,
        )
        p.drawPixmap((w - scaled.width()) // 2, (h - scaled.height()) // 2, scaled)
        edge = self.host.edge.currentIndex()
        size = self.host.thick.value() // 2 + 3
        x, y, bw, bh = [
            (0, 0, w, size),
            (0, h - size, w, size),
            (0, 0, size, h),
            (w - size, 0, size, h),
        ][edge]
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(G.QColor(16, 21, 34, round(self.host.alpha.value() * 2.55)))
        inset = 4 if self.host.floating.isChecked() else 0
        p.drawRoundedRect(
            x + inset, y + inset, bw - inset * 2, bh - inset * 2, inset * 2, inset * 2
        )
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(G.QColor("#a1dfff"))
        for offset in (10, 21, 32):
            cx, cy = (offset, y + bh // 2) if edge < 2 else (x + bw // 2, offset)
            p.drawEllipse(C.QPoint(cx, cy), 3, 3)
        if self.host.nimb.isChecked():
            pos = self.host.nimb_side.currentData()
            if pos == "auto":
                pos = "bottom" if edge == 0 else "top"
            p.save()
            p.translate(
                0,
                (h - 30 if pos == "bottom" else 0)
                + (
                    size
                    if pos == "top" and edge == 0
                    else -size
                    if pos == "bottom" and edge == 1
                    else 0
                ),
            )
            p.setBrush(G.QColor("#07182b"))
            p.drawRoundedRect(w // 2 - 44, 6, 88, 18, 9, 9)
            p.setBrush(G.QColor("#8fdcff"))
            p.drawEllipse(C.QPoint(w // 2 - 32, 15), 3, 3)
            p.drawRoundedRect(w // 2 - 20, 14, 49, 2, 1, 1)
            p.restore()
        p.setPen(G.QColor("#ffffff"))
        p.setFont(G.QFont("Inter", 8))
        p.drawText(
            C.QRect(w - 60, y, 54, bh) if edge < 2 else C.QRect(x, h - 38, bw, 34),
            Qt.AlignmentFlag.AlignCenter,
            "12:45" if edge < 2 else "12\n45",
        )


class AppPicker(W.QDialog):
    def __init__(self, parent, apps, old, *, startup=False):
        super().__init__(parent)
        self.setWindowTitle(
            "Добавить в автозагрузку" if startup else "Выбрать приложение"
        )
        area = W.QApplication.primaryScreen().availableGeometry()
        self.resize(min(476, area.width() - 50), min(506, area.height() - 112))
        self.value = old
        layout = W.QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        self.search = W.QLineEdit(placeholderText="Приложение или имя файла")
        self.search.setClearButtonEnabled(True)
        layout.addWidget(self.search)
        self.items = W.QListWidget()
        self.items.setIconSize(C.QSize(24, 24))
        self.items.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.items.setAccessibleName("Приложения")
        layout.addWidget(self.items, 1)
        for key, app in sorted(
            apps.items(),
            key=lambda it: (not it[0].startswith(":"), it[1].name.casefold()),
        ):
            if startup and (key in parent.autostart or key == ":camera"):
                continue
            entry = W.QListWidgetItem(
                G.QIcon.fromTheme(app.icon, icon("app")), app.name
            )
            entry.setData(Qt.ItemDataRole.UserRole, key)
            entry.setData(257, f"{app.name} {app.terms} {key}".casefold())
            entry.setToolTip("LumenOS" if key.startswith(":") else key)
            self.items.addItem(entry)
            if key == old:
                self.items.setCurrentItem(entry)
        if self.items.currentRow() < 0:
            self.items.setCurrentRow(0)
        self.items.itemActivated.connect(self.choose)
        self.search.textChanged.connect(self.find_apps)
        self.search.returnPressed.connect(self.choose)
        G.QShortcut(G.QKeySequence("Down"), self.search, activated=self.items.setFocus)
        bar, actions = box(True)
        if not startup and old:
            actions.addWidget(btn("Очистить", self.clear))
        actions.addStretch()
        actions.addWidget(btn("Отмена", self.reject))
        actions.addWidget(btn("Выбрать", self.choose, "primary"))
        for button in bar.findChildren(W.QPushButton):
            button.setAutoDefault(False)
        layout.addWidget(bar)

    def find_apps(self, text):
        words = text.casefold().split()
        first = -1
        for index in range(self.items.count()):
            item = self.items.item(index)
            shown = all(word in item.data(257) for word in words)
            item.setHidden(not shown)
            if first == -1 and shown:
                first = index
        self.items.setCurrentRow(first)

    def clear(self):
        self.value = ""
        self.accept()

    def choose(self, *_):
        row = self.items.currentItem()
        if row and not row.isHidden():
            self.value = row.data(Qt.ItemDataRole.UserRole)
            self.accept()


class Window(W.QWidget):
    def __init__(self):
        super().__init__()
        self.profile = e.read()
        self.setWindowTitle("LumenOS · Настройки")
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint)
        area = W.QApplication.primaryScreen().geometry()
        horizontal = self.profile["edge"] in ("top", "bottom")
        width = area.width() - (30 if horizontal else self.profile["thickness"] + 52)
        height = area.height() - (self.profile["thickness"] + 90 if horizontal else 85)
        self.narrow = width < 865
        self.resize(min(992, width), min(704, max(285, height)))
        frame, layout = box(True, "glass", 0, 0)
        root = W.QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.addWidget(frame)
        side, menu = box(False, "rail", 14, 7)
        side.setFixedWidth(226)
        side.setVisible(not self.narrow)
        logo, brand = box(True, pad=6)
        shape = label("")
        shape.setPixmap(icon("logo", "#88d7ff").pixmap(29, 29))
        brand.addWidget(shape)
        brand.addWidget(label("LumenOS", "brand"), 1)
        menu.addWidget(logo)
        self.search = W.QLineEdit()
        self.search.setPlaceholderText("Поиск     Ctrl + F")
        self.search.setClearButtonEnabled(True)
        menu.addWidget(self.search)
        self.pages = W.QStackedWidget()
        self.title = label("", "title")
        self.group = W.QButtonGroup(self)
        self.sections = [
            ("home", "Главная", self.home, "профиль путь папка система аккаунт"),
            (
                "panel",
                "Панель задач",
                self.panel,
                "часы прозрачность лоток задачи приложения",
            ),
            (
                "halo",
                "Нимб и виджеты",
                self.halo,
                "островки островок плеер фокус виджет заметка часы календарь дата",
            ),
            (
                "style",
                "Оформление",
                self.appearance,
                "обои фон окна анимации зазор цвет акцент blur размытие тема экран входа",
            ),
            (
                "screen",
                "Экраны",
                self.screens,
                "монитор частота разрешение масштаб поворот ночной свет температура vrr дисплей",
            ),
            ("keys", "Клавиатура", self.keyboard, "язык раскладка повтор"),
            ("mouse", "Мышь и курсор", self.input_page, "указатель прокрутка скорость"),
            ("pad", "Тачпад", self.touchpad, "касание жесты прокрутка"),
            (
                "sound",
                "Звук и сеть",
                self.services,
                "bluetooth wi-fi громкость микрофон",
            ),
            (
                "app",
                "Приложения",
                self.applications,
                "браузер по умолчанию при входе автозапуск автозагрузка закрепить ярлыки сочетания",
            ),
            ("term", "Терминал", self.terminal, "kitty fish консоль шрифт"),
            (
                "privacy",
                "Блокировка",
                self.privacy,
                "буфер обмена история безопасность экран сон",
            ),
            (
                "chip",
                "Оборудование",
                self.configs,
                "железо intel драйверы питание производительность",
            ),
            ("bind", "Сочетания", self.keys, "клавиши быстрые бинды"),
            ("update", "Обновления", self.updates, "github версия"),
        ]
        self.ids = {x[0]: i for i, x in enumerate(self.sections)}
        self.nav, self.links = box(gap=3)
        self.rail = W.QScrollArea()
        self.rail.setWidgetResizable(True)
        self.rail.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.rail.setWidget(self.nav)
        menu.addWidget(self.rail, 1)
        self.controls = {}
        for i, (name, title, build, _keywords) in enumerate(self.sections):
            item = btn("   " + title, lambda i=i: self.select(i), "nav")
            item.setIcon(icon(name))
            item.setIconSize(C.QSize(18, 18))
            item.setCheckable(True)
            self.group.addButton(item, i)
            self.links.addWidget(item)
            page, content = box(gap=10)
            content.setContentsMargins(0, 0, 5, 0)
            self.building = name
            build(content)
            content.addStretch()
            scroll = W.QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setWidget(page)
            self.pages.addWidget(scroll)
        self.empty = label("Нет совпадений", "hint")
        self.empty.hide()
        self.links.addWidget(self.empty)
        self.links.addStretch()
        self.search.textChanged.connect(self.filter_pages)
        self.search.returnPressed.connect(self.open_result)
        if not self.narrow:
            G.QShortcut(G.QKeySequence("Ctrl+F"), self, activated=self.search.setFocus)
        G.QShortcut(G.QKeySequence("Escape"), self, activated=self.escape)
        menu.addWidget(label("   CachyOS   /   niri", "hint"))
        layout.addWidget(side)

        body, settings = box(
            pad=14 if self.narrow else 26, gap=10 if self.narrow else 16
        )
        layout.addWidget(body, 1)
        top, header = box(True)
        if self.narrow:
            self.compact_nav = W.QComboBox()
            for key, title, *_ in self.sections:
                self.compact_nav.addItem(icon(key), title)
            self.compact_nav.activated.connect(self.select)
            header.addWidget(self.compact_nav, 1)
            G.QShortcut(
                G.QKeySequence("Ctrl+F"), self, activated=self.compact_nav.showPopup
            )
        else:
            header.addWidget(self.title, 1)
        close = btn("", self.close, "close")
        close.setIcon(icon("close"))
        close.setToolTip("Закрыть")
        header.addWidget(close)
        settings.addWidget(top)
        settings.addWidget(self.pages, 1)
        bottom, actions = box(True)
        self.message = label("", "hint")
        self.message.setWordWrap(True)
        actions.addWidget(self.message, 1)
        self.save_btn = btn("Применить", lambda: self.safe(self.save), "primary")
        actions.addWidget(self.save_btn)
        settings.addWidget(bottom)
        self.status_timer = C.QTimer(self)
        self.status_timer.setInterval(10000)
        self.status_timer.timeout.connect(self.refresh_state)
        self.status_timer.start()
        self.select(0)
        self.group.button(0).setFocus()
        self.apply_style()

    def apply_style(self):
        accent = self.profile["accent"]
        W.QApplication.instance().setProperty("accent", accent)
        self.setStyleSheet(
            (e.ROOT / "style.qss")
            .read_text()
            .replace("@ASSETS@", str(e.ROOT / "assets"))
            .replace("@ACCENT@", accent)
        )

    def mousePressEvent(self, event):
        if event.position().y() < 82 and event.button() == Qt.MouseButton.LeftButton:
            self.windowHandle().startSystemMove()

    def filter_pages(self, query):
        self.results = []
        for i, (_, title, _, keywords) in enumerate(self.sections):
            show = query.strip().casefold() in (title + " " + keywords).casefold()
            self.group.button(i).setVisible(show)
            if show:
                self.results.append(i)
        self.empty.setVisible(not self.results)

    def open_result(self):
        if self.search.text() and self.results:
            self.select(self.results[0])

    def escape(self):
        if self.search.text():
            self.search.clear()
        else:
            self.close()

    def select(self, index):
        self.search.clear()
        self.group.button(index).setChecked(True)
        self.rail.ensureWidgetVisible(self.group.button(index))
        self.pages.setCurrentIndex(index)
        if self.narrow:
            self.compact_nav.setCurrentIndex(index)
        name, title, _, _ = self.sections[index]
        self.title.setText(title)
        self.save_btn.setVisible(name in self.controls)
        if name == "screen":
            self.scan()
        if name == "sound":
            self.refresh_state()
        if name == "home":
            self.render_status()
        self.message.setText(
            {
                "home": "LumenOS    /    niri · Wayland",
                "screen": "После теста есть 15 секунд на подтверждение",
                "chip": "Автовыбор проверяет оборудование при входе",
                "bind": "Win — клавиша Super",
                "update": "Обновляются только файлы LumenOS",
                "panel": "Нимб и часы на рабочем столе настраиваются отдельно",
                "halo": "Правый щелчок по Нимбу открывает быстрые настройки",
                "term": "Настройки действуют в новых окнах терминала",
                "style": "Выбери обои и акцент, затем нажми «Применить»",
                "app": "Изменения ярлыков и автозапуска сохраняются по кнопке «Применить»",
                "sound": "Звук и подключения общие для пользователя",
            }.get(name, "Изменения применяются к этому разделу")
        )

    def register(self, **fields):
        self.controls.setdefault(self.building, {}).update(fields)

    def option(self, layout, title, key, values, note=""):
        combo = W.QComboBox()
        for value, text in values:
            combo.addItem(text, value)
        combo.setCurrentIndex(max(0, combo.findData(self.profile[key])))
        row(layout, title, combo, note)
        self.register(**{key: combo.currentData})
        return combo

    def switch(self, layout, title, key, note=""):
        control = toggle(self.profile[key])
        row(layout, title, control, note)
        self.register(**{key: control.isChecked})
        return control

    def numeric(self, layout, title, key, lo, hi, unit="", step=1, div=1):
        control = number(lo, hi, round(self.profile[key] * div), unit, step)
        row(layout, title, control)
        self.register(
            **{key: lambda: control.value() / div if div != 1 else control.value()}
        )
        return control

    def home(self, layout):
        hero = Banner()
        hero.setFixedHeight(135)
        self.banner = hero
        stack = W.QVBoxLayout(hero)
        stack.setContentsMargins(22, 20, 22, 18)
        stack.addWidget(label("L U M E N    /    01", "eyebrow"))
        stack.addWidget(
            label(
                "Доброе утро"
                if 5 <= C.QTime.currentTime().hour() < 12
                else "Добрый день"
                if 12 <= C.QTime.currentTime().hour() < 18
                else "Добрый вечер"
                if 18 <= C.QTime.currentTime().hour() <= 23
                else "Доброй ночи",
                "user",
            )
        )
        self.status_line = label("", "status")
        stack.addWidget(self.status_line)
        layout.addWidget(hero)
        strip, metrics = box(True, "metric", 10, 10)
        self.link = label("", "status")
        self.volume = label("", "status")
        self.uptime = label("", "status")
        metrics.addWidget(self.link, 1)
        metrics.addWidget(self.volume, 1)
        metrics.addWidget(self.uptime)
        self.volume_job = C.QProcess(self)
        self.volume_job.finished.connect(self.volume_status)
        layout.addWidget(strip)
        layout.addWidget(label("Быстрый доступ", "subtitle"))
        holder = W.QWidget()
        grid = W.QGridLayout(holder)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(9)
        for pos, key in enumerate(
            ("panel", "halo", "style", "screen", "sound", "chip")
        ):
            item = btn(
                "  " + self.sections[self.ids[key]][1],
                lambda key=key: self.select(self.ids[key]),
                "tile",
            )
            item.setIcon(icon(key, "#8dd9ff"))
            item.setIconSize(C.QSize(21, 21))
            grid.addWidget(item, pos // 3, pos % 3)
        layout.addWidget(holder)
        layout.addSpacing(7)
        pair, buttons = box(True, gap=10)
        for title, command in (
            ("Быстрые настройки", "quick"),
            ("Подключить Wi-Fi", "wifi"),
            ("Меню приложений", "menu"),
        ):
            buttons.addWidget(
                btn(
                    title,
                    lambda c=command: self.safe(
                        lambda: subprocess.Popen([str(e.ROOT / "azure"), c])
                    ),
                )
            )
        layout.addWidget(pair)

    def paths(self, layout):
        layout.addWidget(label("Расположение файлов", "subtitle"))
        for title, path in [("Исходники", e.ROOT), ("Профиль", e.HOME)]:
            item, line = box(True, "card", 10)
            line.addWidget(label(title, "field"))
            text = label("", "hint")
            text.setMinimumWidth(40)
            text.setSizePolicy(
                W.QSizePolicy.Policy.Ignored, W.QSizePolicy.Policy.Preferred
            )
            text.setText(
                text.fontMetrics().elidedText(
                    str(path).replace(str(Path.home()), "~", 1),
                    Qt.TextElideMode.ElideMiddle,
                    325,
                )
            )
            text.setToolTip(str(path))
            line.addWidget(text, 1)
            line.addWidget(btn("Копировать", lambda p=path: self.copy(p)))
            layout.addWidget(item)

    def copy(self, path):
        W.QApplication.clipboard().setText(str(path))
        self.message.setText("Путь скопирован")

    def volume_status(self, code, _status):
        data = bytes(self.volume_job.readAllStandardOutput()).decode(errors="replace")
        if code == 0 and data.startswith("Volume:"):
            try:
                level = round(float(data.split()[1]) * 100)
            except (ValueError, IndexError):
                return
            mute = "MUTED" in data
            self.volume.setText("Звук выключен" if mute else f"Звук   {level} %")
            self.sound_level.setValue(min(level, 100))
            self.sound_level.setEnabled(True)
            self.mute.setText("Включить" if mute else "Выключить")
        else:
            self.volume.setText("Звук   ·   нет данных")
            self.sound_level.setEnabled(False)

    def refresh_state(self):
        if self.pages.currentIndex() not in (self.ids["home"], self.ids["sound"]):
            return
        try:
            mins = int(float(Path("/proc/uptime").read_text().split()[0])) // 60
            self.uptime.setText(f"В работе   {mins // 60} ч {mins % 60:02d} мин")
            devices = [
                f.parent.name
                for f in Path("/sys/class/net").glob("*/operstate")
                if f.parent.name != "lo" and f.read_text().strip() == "up"
            ]
            self.link.setText(
                "Сеть   ·   " + (devices[0][:14] if devices else "отключена")
            )
        except OSError:
            self.link.setText("Сеть   ·   нет данных")
        if not shutil.which("wpctl"):
            self.volume.setText("Звук   ·   нет данных")
        elif (
            not self.sound_level.isSliderDown()
            and self.volume_job.state() == C.QProcess.ProcessState.NotRunning
        ):
            self.volume_job.start("wpctl", ["get-volume", "@DEFAULT_AUDIO_SINK@"])

    def set_sound(self, value):
        args = (
            ["set-mute", "@DEFAULT_AUDIO_SINK@", "toggle"]
            if value is None
            else ["set-volume", "@DEFAULT_AUDIO_SINK@", str(value) + "%"]
        )
        e.run("wpctl", *args)
        self.refresh_state()

    def render_status(self):
        self.refresh_state()
        p = self.profile
        profile = "Intel" if p["intel"] else "Стандартный"
        mode = (
            "LumenOS в SDDM"
            if e.session_link().resolve() == e.ROOT / "start"
            else "Отдельная копия"
        )
        self.status_line.setText(
            f"{mode}     ·     {profile}     ·     {p['layout'].upper().replace(',', '  /  ')}"
        )

    def panel(self, layout):
        p = self.profile
        self.edge = W.QComboBox()
        self.edge.addItems(["Сверху", "Снизу", "Слева", "Справа"])
        self.edge.setCurrentIndex(e.EDGES.index(p["edge"]))
        self.thick = number(32, 64, p["thickness"], " px", 2)
        self.alpha = number(30, 100, p["alpha"], " %", 2)
        self.sample = sample = Sample(self)
        layout.addWidget(sample)
        self.edge.currentIndexChanged.connect(sample.update)
        for spin in (self.thick, self.alpha):
            spin.valueChanged.connect(sample.update)
        row(layout, "Расположение", self.edge)
        self.floating = self.switch(
            layout, "Отступ от края", "bar_float", "Плавающая панель со скруглением"
        )
        self.floating.toggled.connect(sample.update)
        row(layout, "Высота или ширина", self.thick)
        row(layout, "Непрозрачность", self.alpha)
        self.switch(layout, "Значки открытых окон", "show_tasks")
        self.switch(
            layout,
            "Закреплённые приложения",
            "show_pins",
            "Для горизонтальной панели. Выбери ярлыки в разделе «Приложения»",
        )
        layout.addWidget(btn("Выбрать ярлыки…", lambda: self.select(self.ids["app"])))
        self.switch(
            layout, "Заголовок окна", "show_title", "В центре горизонтальной панели"
        )
        self.switch(
            layout,
            "Загрузка процессора и памяти",
            "show_load",
            "На горизонтальной панели",
        )
        self.switch(layout, "Системный лоток", "show_tray")
        self.switch(layout, "Часы на панели", "show_clock")
        self.switch(
            layout, "24-часовой формат", "clock24", "Для панели, Нимба и рабочего стола"
        )
        self.register(
            edge=lambda: e.EDGES[self.edge.currentIndex()],
            thickness=self.thick.value,
            alpha=self.alpha.value,
        )

    def halo(self, layout):
        self.nimb = self.switch(
            layout, "Показывать Нимб", "nimb", "Щелчок или Win + N раскрывает виджеты"
        )
        self.nimb_side = self.option(
            layout,
            "Расположение",
            "nimb_side",
            [("auto", "Напротив панели"), ("top", "Сверху"), ("bottom", "Снизу")],
        )
        self.option(
            layout,
            "При открытии",
            "nimb_widget",
            [
                ("music", "Плеер"),
                ("focus", "Фокус"),
                ("calendar", "Календарь"),
                ("system", "Система"),
            ],
        )
        self.switch(layout, "Компактный вид", "nimb_compact")
        self.switch(layout, "Часы в Нимбе", "nimb_clock")
        layout.addWidget(label("Рабочий стол", "subtitle"))
        self.switch(layout, "Большие часы и дата", "desk_clock")
        self.switch(
            layout, "Заметка", "desk_note", "Щёлкни по ней, чтобы изменить текст"
        )
        self.option(
            layout,
            "Размещение виджетов",
            "desk_side",
            [("left", "Слева"), ("right", "Справа")],
        )

    def appearance(self, layout):
        self.wall = self.profile["wallpaper"]
        self.chosen_theme = self.profile["theme"]
        self.swatches = {}
        self.presets = W.QButtonGroup(self)
        cards, line = box(True, gap=8)
        for key, (name, path, color) in design.THEMES.items():
            tile = ThemeTile(key, self.choose_preset)
            tile.setChecked(self.chosen_theme == key and not self.wall)
            self.presets.addButton(tile)
            line.addWidget(tile, 1)
        layout.addWidget(cards)
        self.pic = label("", "hint")
        self.pic.setSizePolicy(
            W.QSizePolicy.Policy.Ignored, W.QSizePolicy.Policy.Preferred
        )
        pair, buttons = box(True)
        buttons.addWidget(self.pic, 1)
        buttons.addWidget(btn("Свои обои…", self.choose_wall))
        layout.addWidget(pair)
        self.set_wall(self.wall)
        palette, line = box(True, "card", 14)
        line.addWidget(label("Акцент", "field"), 1)
        self.accents = W.QButtonGroup(self)
        for col, name in design.ACCENTS.items():
            control = Swatch(col, name)
            control.setChecked(self.profile["accent"] == col)
            self.accents.addButton(control)
            self.swatches[col] = control
            line.addWidget(control)
        layout.addWidget(palette)
        self.register(
            theme=lambda: self.chosen_theme,
            wallpaper=lambda: self.wall,
            accent=lambda: next(k for k, v in self.swatches.items() if v.isChecked()),
        )
        self.numeric(layout, "Между окнами", "gaps", 0, 36, " px")
        self.numeric(layout, "Радиус углов", "radius", 0, 32, " px")
        self.switch(layout, "Тени окон", "shadow")
        self.switch(
            layout, "Размытие фона", "blur", "Нимб, панель, настройки и терминал"
        )
        self.numeric(layout, "Проходы размытия", "blur_passes", 1, 5)
        self.switch(layout, "Анимации niri", "animations")
        self.switch(
            layout, "Размытие в движении", "motion", "При открытии и закрытии окон"
        )
        self.numeric(layout, "Скорость анимации", "animation_speed", 50, 200, " %", 5)
        self.switch(layout, "Фокус вслед за мышью", "focus_mouse")
        theme_box, actions = box(True)
        actions.addWidget(btn("Просмотр", lambda: self.safe(self.show_login)))
        self.theme_btn = btn(
            "Вернуть" if tide.enabled() else "Включить",
            lambda: self.safe(self.set_login),
        )
        actions.addWidget(self.theme_btn)
        row(layout, "Вход в систему", theme_box, "Lumen Tide  ·  SDDM")

    def choose_preset(self, key):
        self.chosen_theme = key
        self.swatches[design.THEMES[key][2]].setChecked(True)
        self.set_wall("")

    def terminal(self, layout):
        preview = label("󰉋  ~/Проекты       main\n❯  echo «Привет, Lumen»", "terminal")
        preview.setMinimumHeight(100)
        layout.addWidget(preview)
        self.option(
            layout,
            "Оболочка",
            "shell",
            [("fish", "Fish + Starship"), ("system", "Системная")],
            "Только для терминала Lumen",
        )
        size = self.numeric(layout, "Шрифт JetBrains Mono", "kitty_size", 8, 24, " pt")
        alpha = self.numeric(
            layout, "Непрозрачность фона", "kitty_alpha", 40, 100, " %", 2
        )

        def sample():
            preview.setStyleSheet(
                f"color:{self.profile['accent']};background:rgba(16,21,34,{round(alpha.value() * 2.55)});font:{size.value()}pt 'JetBrainsMono Nerd Font';border-radius:14px;padding:14px;"
            )

        size.valueChanged.connect(sample)
        alpha.valueChanged.connect(sample)
        sample()
        layout.addWidget(
            btn(
                "Открыть терминал   ↗",
                lambda: self.safe(
                    lambda: subprocess.Popen([str(e.ROOT / "azure"), "terminal"])
                ),
            )
        )
        for s, cmd in [
            ("Новая вкладка", "Ctrl + Shift + T"),
            ("Копировать текст", "Ctrl + Shift + C"),
            ("Вставить текст", "Ctrl + Shift + V"),
        ]:
            row(layout, s, label(cmd, "key"))

    def privacy(self, layout):
        self.numeric(
            layout, "Блокировка при бездействии", "lock_minutes", 0, 180, " мин", 1
        )
        note = label(
            "Ноль отключает таймер. Блокировка перед сном остаётся включённой. Через минуту после автоматической блокировки экраны гаснут.",
            "hint",
        )
        note.setWordWrap(True)
        layout.addWidget(note)
        row(
            layout,
            "Заблокировать сеанс",
            btn(
                "Win + L",
                lambda: self.safe(
                    lambda: subprocess.Popen([str(e.ROOT / "azure"), "lock"])
                ),
            ),
        )
        self.switch(
            layout,
            "История буфера обмена",
            "clip_history",
            "Только текст   ·   Win + Shift + V",
        )
        text = label(
            "История cliphist хранится на диске и может содержать пароли. Выключение останавливает запись LumenOS, но оставляет сохранённые записи.",
            "hint",
        )
        text.setWordWrap(True)
        layout.addWidget(text)

        def wipe():
            if (
                W.QMessageBox.question(
                    self,
                    "Буфер обмена",
                    "Удалить всю историю cliphist этого пользователя?",
                    W.QMessageBox.StandardButton.Yes | W.QMessageBox.StandardButton.No,
                    W.QMessageBox.StandardButton.No,
                )
                == W.QMessageBox.StandardButton.Yes
            ):
                e.run("cliphist", "wipe")
                self.message.setText("История очищена")

        row(
            layout,
            "Удалить сохранённые записи",
            btn("Очистить", lambda: self.safe(wipe)),
        )

    def show_login(self):
        subprocess.Popen(tide.preview())
        self.message.setText("Закрыть предпросмотр — Win + Q")

    def set_login(self):
        action = "disable" if tide.enabled() else "enable"
        text = (
            "Вернуть прежний экран входа"
            if action == "disable"
            else "Включить Lumen Tide"
        )
        if (
            W.QMessageBox.question(
                self, "SDDM", text + " для всех пользователей компьютера?"
            )
            != W.QMessageBox.StandardButton.Yes
        ):
            return
        self.theme_process = C.QProcess(self)
        self.theme_process.setProcessChannelMode(
            C.QProcess.ProcessChannelMode.MergedChannels
        )
        self.theme_process.finished.connect(self.theme_done)
        self.theme_process.errorOccurred.connect(lambda _: self.theme_done(1))
        self.theme_btn.setEnabled(False)
        self.update_btn.setEnabled(False)
        self.message.setText("Подтверди изменение через системный запрос")
        self.theme_process.start(str(e.ROOT / "theme"), [action])

    def theme_done(self, code):
        self.theme_btn.setText("Вернуть" if tide.enabled() else "Включить")
        self.theme_btn.setEnabled(True)
        self.update_btn.setEnabled(True)
        self.message.setText(
            "Тема не изменена" if code else "Изменение вступит в силу при запуске SDDM"
        )
        if code:
            log = bytes(self.theme_process.readAllStandardOutput()).decode(
                errors="replace"
            )
            W.QMessageBox.warning(
                self, "Lumen Tide", log or self.theme_process.errorString()
            )

    def choose_wall(self):
        path, _ = W.QFileDialog.getOpenFileName(
            self, "Обои", str(Path.home()), "Изображения (*.jpg *.jpeg *.png)"
        )
        if path:
            if G.QImageReader(path).canRead():
                self.set_wall(path)
            else:
                self.message.setText("Не удалось прочитать изображение")

    def set_wall(self, path):
        self.wall = path
        self.pic.setText(Path(path).name[:40] or "Тема меняет обои и цвет акцента")
        if path:
            self.presets.setExclusive(False)
            for button in self.presets.buttons():
                button.setChecked(False)
            self.presets.setExclusive(True)

    def keyboard(self, layout):
        self.option(
            layout,
            "Раскладки",
            "layout",
            [
                ("us,ru", "EN / RU"),
                ("ru,us", "RU / EN"),
                ("us", "EN"),
                ("us,ua", "EN / UA"),
                ("us,ru,ua", "EN / RU / UA"),
                ("us,de", "EN / DE"),
            ],
            "Win + Shift + Пробел",
        )
        self.switch(layout, "Переключение через Alt + Shift", "alt_shift")
        self.numeric(layout, "Задержка повтора", "repeat_delay", 100, 1500, " мс", 25)
        self.numeric(layout, "Скорость повтора", "repeat_rate", 1, 100, " / с")
        self.switch(layout, "Num Lock при входе", "numlock")
        test = W.QLineEdit()
        test.setPlaceholderText("Проверь набор текста после применения")
        layout.addWidget(test)

    def input_page(self, layout):
        roots = [
            Path("/usr/share/icons"),
            Path.home() / ".icons",
            e.DATA.parent / "icons",
        ]
        themes = {
            d.parent.name
            for root in roots
            for d in root.glob("*/cursors")
            if d.is_dir()
        }
        self.option(
            layout,
            "Тема курсора",
            "cursor",
            [(name, name) for name in sorted(themes | {self.profile["cursor"]})],
        )
        self.numeric(layout, "Размер курсора", "size", 12, 96, " px", 4)
        self.switch(layout, "Скрывать при наборе", "hide")
        self.numeric(layout, "Скорость указателя", "speed", -100, 100, " %", 5, 100)
        self.numeric(layout, "Скорость прокрутки", "scroll", 10, 300, " %", 10, 100)
        self.switch(layout, "Отключить ускорение", "flat")
        self.switch(layout, "Для левшей", "left_handed")
        self.switch(layout, "Естественная прокрутка", "mouse_natural")

    def touchpad(self, layout):
        self.numeric(layout, "Скорость указателя", "pad_speed", -100, 100, " %", 5, 100)
        self.switch(layout, "Касание вместо нажатия", "tap")
        self.switch(layout, "Естественная прокрутка", "natural")
        self.switch(layout, "Отключать при наборе текста", "dwt")

        self.numeric(layout, "Прокрутка тачпада", "pad_scroll", 10, 300, " %", 10, 100)
        self.switch(
            layout,
            "Перетаскивание с перехватом",
            "drag_lock",
            "Можно ненадолго оторвать палец",
        )
        self.switch(layout, "Отключать при подключении мыши", "pad_external")

    def applications(self, layout):
        from apps import inventory

        self.apps, choices = inventory()
        self.shortcuts = self.profile["shortcuts"].copy()
        self.autostart = self.profile["autostart"].copy()
        self.register(
            shortcuts=lambda: self.shortcuts.copy(),
            autostart=lambda: self.autostart.copy(),
        )
        layout.addWidget(label("Закреплённые приложения", "subtitle"))
        note = label(
            "Win + Ctrl + цифра работает на любом краю экрана. На горизонтальной панели эти же ярлыки видны рядом с Пуском.",
            "hint",
        )
        note.setWordWrap(True)
        layout.addWidget(note)
        grid = W.QGridLayout()
        self.slots = []
        for i in range(9):
            button = btn("", lambda i=i: self.pick(i), "pin")
            button.setSizePolicy(
                W.QSizePolicy.Policy.Ignored, W.QSizePolicy.Policy.Fixed
            )
            button.setIconSize(C.QSize(21, 21))
            grid.addWidget(button, i // 3, i % 3)
            self.slots.append(button)
        layout.addLayout(grid)
        bar, actions = box(True)
        actions.addWidget(label("При входе в LumenOS", "subtitle"), 1)
        self.add_startup = btn("＋  Добавить", lambda: self.pick(None))
        actions.addWidget(self.add_startup)
        layout.addWidget(bar)
        self.jobs = W.QVBoxLayout()
        layout.addLayout(self.jobs)
        self.show_launchers()

        if shutil.which("octopi"):
            row(
                layout,
                "Установка и обновление программ",
                btn(
                    "Открыть Octopi",
                    lambda: self.safe(lambda: subprocess.Popen(["octopi"])),
                ),
            )

        try:
            current = e.run("xdg-settings", "get", "default-web-browser", timeout=2)
        except (OSError, RuntimeError, subprocess.SubprocessError):
            current = ""
        local = self.profile["browser"]
        if local and local not in choices:
            choices[local] = local + " (нет в меню)"
        layout.addWidget(label("Браузер по умолчанию", "subtitle"))
        combo = self.option(
            layout,
            "Браузер в LumenOS",
            "browser",
            [("", "Как в системе")] + sorted(choices.items(), key=lambda t: t[1]),
            "Win + B",
        )
        combo.setMaximumWidth(290)
        self.default_label = label(
            "В системе   ·   " + choices.get(current, current or "не выбран"), "hint"
        )
        layout.addWidget(self.default_label)

        def set_system():
            app = combo.currentData()
            if not app:
                return
            answer = W.QMessageBox.question(
                self,
                "Браузер",
                "Изменить браузер по умолчанию для всех сеансов пользователя?",
            )
            if answer == W.QMessageBox.StandardButton.Yes:
                e.run("xdg-settings", "set", "default-web-browser", app)
                actual = e.run("xdg-settings", "get", "default-web-browser")
                if actual != app:
                    raise RuntimeError(
                        "Система не подтвердила изменение. Проверь переменную BROWSER."
                    )
                self.default_label.setText("В системе   ·   " + choices[app])

        activate = btn("Сделать системным браузером", lambda: self.safe(set_system))
        activate.setEnabled(bool(combo.currentData()))
        combo.currentIndexChanged.connect(
            lambda: activate.setEnabled(bool(combo.currentData()))
        )
        layout.addWidget(activate)
        layout.addSpacing(12)
        row(layout, "Терминал", label("Kitty    ·    Win + T", "key"))
        row(layout, "Файловый менеджер", label("Thunar    ·    Win + E", "key"))

    def pick(self, slot):
        dialog = AppPicker(
            self,
            self.apps,
            self.shortcuts[slot] if slot is not None else "",
            startup=slot is None,
        )
        if dialog.exec():
            if slot is None:
                self.autostart.append(dialog.value)
            else:
                self.shortcuts[slot] = dialog.value
            self.show_launchers()
        dialog.deleteLater()

    def show_launchers(self):
        def name(key):
            return (
                self.apps[key].name
                if key in self.apps
                else ("Недоступно" if key else "Добавить")
            )

        def forget(key):
            self.autostart.remove(key)
            self.show_launchers()

        for idx, (button, key) in enumerate(
            zip(self.slots, self.shortcuts, strict=True), 1
        ):
            title = name(key)
            short = button.fontMetrics().elidedText(
                title, Qt.TextElideMode.ElideRight, 72 if self.narrow else 110
            )
            button.setText(f"  {idx}    " + short.replace("&", "&&"))
            button.setIcon(
                G.QIcon.fromTheme(self.apps[key].icon, icon("app"))
                if key in self.apps
                else G.QIcon()
            )
            button.setToolTip(title + f"   ·   Win + Ctrl + {idx}")
            button.setAccessibleName(f"Ярлык {idx}, {title}")
        while self.jobs.count():
            self.jobs.takeAt(0).widget().deleteLater()
        if not self.autostart:
            self.jobs.addWidget(
                label(
                    "Пока ничего. Добавь программы, которые нужны сразу после входа.",
                    "hint",
                )
            )
        for key in self.autostart:
            holder, strip = box(True, "card", 8)
            title = label(name(key), "field")
            title.setSizePolicy(
                W.QSizePolicy.Policy.Ignored, W.QSizePolicy.Policy.Preferred
            )
            strip.addWidget(title, 1)
            remove = btn("Убрать", lambda k=key: forget(k))
            remove.setAccessibleName("Убрать " + name(key))
            strip.addWidget(remove)
            self.jobs.addWidget(holder)
        self.add_startup.setEnabled(len(self.autostart) < 12)

    def services(self, layout):
        self.sound_level = W.QSlider(Qt.Orientation.Horizontal)
        self.sound_level.setRange(0, 100)
        self.sound_level.setMinimumWidth(215)
        self.sound_level.setEnabled(False)
        self.sound_level.sliderReleased.connect(
            lambda: self.safe(lambda: self.set_sound(self.sound_level.value()))
        )
        self.sound_level.actionTriggered.connect(
            lambda _: (
                None
                if self.sound_level.isSliderDown()
                else self.safe(
                    lambda: self.set_sound(self.sound_level.sliderPosition())
                )
            )
        )
        self.mute = btn("Переключить", lambda: self.safe(lambda: self.set_sound(None)))
        self.mute.setEnabled(bool(shutil.which("wpctl")))
        row(layout, "Громкость", self.sound_level)
        row(layout, "Звук", self.mute)

        for title, command in [
            ("Громкость и устройства", ["pavucontrol"]),
            (
                "Микрофон вкл / выкл",
                ["wpctl", "set-mute", "@DEFAULT_AUDIO_SOURCE@", "toggle"],
            ),
            ("Быстрые настройки", [str(e.ROOT / "azure"), "quick"]),
            ("Подключить Wi-Fi", [str(e.ROOT / "azure"), "wifi"]),
            ("Профили сети и Ethernet", ["nm-connection-editor"]),
            ("Bluetooth", ["blueman-manager"]),
        ]:
            action = btn(
                "Открыть  ↗" if command[0] != "wpctl" else "Переключить",
                lambda c=command: self.safe(lambda: subprocess.Popen(c)),
            )
            missing = next(
                (tool for tool in (command[:1]) if not shutil.which(tool)),
                None,
            )
            action.setEnabled(not missing)
            row(layout, title, action, "Нужен " + missing if missing else "")

    def screens(self, layout):
        self.outputs = {}
        self.screen_list = W.QComboBox()
        self.mode = W.QComboBox()
        self.scale = W.QDoubleSpinBox()
        self.scale.setRange(0.5, 4.0)
        self.scale.setSingleStep(0.05)
        self.scale.setSuffix(" ×")
        self.rotation = W.QComboBox()
        for key, name in displays.TRANSFORMS.items():
            self.rotation.addItem(name, key)
        self.vrr = toggle(False)
        self.place = W.QComboBox()
        self.place.addItems(["Автоматически", "Вручную"])
        self.coord_x = number(-100000, 100000, 0)
        self.coord_y = number(-100000, 100000, 0)
        self.coords, xy = box(True)
        for axis, field in (("X", self.coord_x), ("Y", self.coord_y)):
            xy.addWidget(label(axis, "hint"))
            xy.addWidget(field)
        self.map = DisplayMap()
        self.map.choose.connect(
            lambda name: self.screen_list.setCurrentIndex(
                self.screen_list.findData(name)
            )
        )
        self.map.moveTo.connect(self.place_screen)
        layout.addWidget(self.map)
        picker, head = box(True)
        head.addWidget(self.screen_list, 1)
        head.addWidget(btn("Обновить список", self.scan))
        self.test_btn = btn(
            "Проверить режим", lambda: self.safe(self.test_mode), "primary"
        )
        head.addWidget(self.test_btn)
        layout.addWidget(picker)
        self.screen_note = label("", "hint")
        self.screen_note.setWordWrap(True)
        layout.addWidget(self.screen_note)
        row(layout, "Разрешение и частота", self.mode)
        row(layout, "Масштаб", self.scale)
        row(layout, "Поворот", self.rotation)
        row(
            layout, "Переменная частота", self.vrr, "VRR, если доступна на этом дисплее"
        )
        row(layout, "Расположение", self.place, "Экран можно перетащить на схеме")
        layout.addWidget(self.coords)
        self.screen_list.currentIndexChanged.connect(self.show_modes)
        for q in (self.coord_x, self.coord_y, self.scale):
            q.valueChanged.connect(self.refresh_map)
        for q in (self.mode, self.rotation, self.place):
            q.currentIndexChanged.connect(self.refresh_map)
        self.scan()
        layout.addWidget(label("Ночной свет", "subtitle"))
        self.night = self.option(
            layout,
            "Тёплые цвета",
            "night_mode",
            [("off", "Выключено"), ("on", "Всегда"), ("auto", "По расписанию")],
            "Общие для всех мониторов с поддержкой гамма-коррекции",
        )
        self.warmth = self.numeric(
            layout, "Цветовая температура", "temperature", 2200, 6000, " К", 100
        )
        self.night_times = []
        for key, title in (("sunset", "Тёплый свет с"), ("sunrise", "Дневной свет с")):
            edit = W.QTimeEdit(C.QTime.fromString(self.profile[key], "HH:mm"))
            edit.setDisplayFormat("HH:mm")
            row(layout, title, edit)
            self.register(**{key: lambda field=edit: field.time().toString("HH:mm")})
            self.night_times.append(edit)

        def enable_times():
            self.warmth.setEnabled(self.night.currentData() != "off")
            for item in self.night_times:
                item.setEnabled(self.night.currentData() == "auto")

        self.night.currentIndexChanged.connect(enable_times)
        enable_times()

    def scan(self):
        self.screen_list.clear()
        self.mode.clear()
        self.test_btn.setEnabled(False)
        self.map.load({}, None)
        self.coords.hide()
        if not e.current_session():
            self.screen_note.setText("Войди в LumenOS для настройки экранов.")
            return
        try:
            self.outputs = json.loads(e.msg("-j", "outputs"))
            for key, item in self.outputs.items():
                if item.get("current_mode") is not None and item.get("logical"):
                    self.screen_list.addItem(key, key)
            self.test_btn.setEnabled(self.screen_list.count() > 0)
            self.screen_note.setText(
                "«Проверить режим» меняет экран. «Применить» сохраняет ночной свет."
                if self.screen_list.count()
                else "Нет активных мониторов"
            )
        except (
            OSError,
            RuntimeError,
            ValueError,
            KeyError,
            subprocess.SubprocessError,
        ):
            self.screen_note.setText(
                "Нет связи с Niri. Открой настройки в сеансе Wayland."
            )

    def show_modes(self, index):
        if index < 0:
            return
        name = self.screen_list.currentData()
        output = self.outputs[name]
        state = displays.capture(name, output)
        self.map.load(self.outputs, name)
        self.mode.clear()
        for mode in output["modes"]:
            self.mode.addItem(
                f"{mode['width']} × {mode['height']}   ·   {mode['refresh_rate'] / 1000:g} Гц",
                displays.mode_string(mode),
            )
        self.mode.setCurrentIndex(output["current_mode"])
        self.scale.setValue(state["scale"])
        self.rotation.setCurrentIndex(
            max(0, self.rotation.findData(state["transform"]))
        )
        self.vrr.setChecked(bool(state["vrr"]))
        self.vrr.setEnabled(state["vrr"] is not None)
        self.coord_x.setValue(state["position"][0])
        self.coord_y.setValue(state["position"][1])
        existing = self.profile["outputs"].get(name, {})
        self.place.setCurrentIndex(
            1
            if isinstance(existing, dict) and existing.get("position") is not None
            else 0
        )
        self.refresh_map()

    def place_screen(self, x, y):
        self.place.setCurrentIndex(1)
        self.coord_x.setValue(x)
        self.coord_y.setValue(y)

    def refresh_map(self):
        name = self.screen_list.currentData()
        manual = self.place.currentIndex() == 1
        self.coords.setVisible(manual and name is not None)
        if not name or self.mode.currentIndex() < 0:
            return
        output = self.outputs[name]
        geo = output["logical"]
        mode = output["modes"][self.mode.currentIndex()]
        w, h = mode["width"], mode["height"]
        if self.rotation.currentData().endswith(("90", "270")):
            w, h = h, w
        scale = self.scale.value()
        self.map.change(
            round(w / scale),
            round(h / scale),
            self.coord_x.value() if manual else geo["x"],
            self.coord_y.value() if manual else geo["y"],
        )

    def test_mode(self):
        name = self.screen_list.currentData()
        if not e.current_session() or not e.installed():
            raise RuntimeError("Для проверки войди в текущую копию LumenOS")
        current = json.loads(e.msg("-j", "outputs")).get(name)
        if not current:
            self.scan()
            raise RuntimeError("Экран больше не подключён")
        previous = displays.capture(name, current)
        proposed = {
            "mode": self.mode.currentData(),
            "scale": self.scale.value(),
            "transform": self.rotation.currentData(),
            "position": [self.coord_x.value(), self.coord_y.value()]
            if self.place.currentIndex() == 1
            else None,
            "vrr": self.vrr.isChecked() if current.get("vrr_supported") else None,
        }
        try:
            with displays.Trial(name, previous, proposed, e.msg) as trial:
                trial.apply()
                dialog = W.QMessageBox(self)
                dialog.setWindowTitle("Экран")
                keep = dialog.addButton(
                    "Сохранить", W.QMessageBox.ButtonRole.AcceptRole
                )
                undo = dialog.addButton("Вернуть", W.QMessageBox.ButtonRole.RejectRole)
                dialog.setDefaultButton(undo)
                timer = C.QTimer(dialog)
                left = 15

                def tick():
                    nonlocal left
                    dialog.setText(f"Сохранить режим? Возврат через {left} с")
                    if left <= 0:
                        dialog.reject()
                    left -= 1

                timer.timeout.connect(tick)
                tick()
                timer.start(1000)
                dialog.exec()
                timer.stop()
                if dialog.clickedButton() == keep:
                    if (
                        not json.loads(e.msg("-j", "outputs"))
                        .get(name, {})
                        .get("logical")
                    ):
                        raise RuntimeError("Проверь подключение монитора")
                    self.commit(
                        outputs=self.profile["outputs"] | {name: trial.proposed}
                    )
                    trial.accept()
        finally:
            C.QTimer.singleShot(400, self.scan)

    def configs(self, layout):
        cpu, cards = e.hardware()
        names = [
            ("auto", "Автоматически"),
            ("standard", "Стандартный"),
            ("intel", "Intel"),
        ]
        self.profile_select = self.option(layout, "Профиль", "profile_mode", names)
        self.profile_select.model().item(2).setEnabled(bool(cards))
        self.detected = label("", "subtitle")
        self.explainer = label("", "hint")
        self.explainer.setWordWrap(True)

        def preview():
            use = e.resolve(
                self.profile | {"profile_mode": self.profile_select.currentData()}
            )["intel"]
            self.detected.setText(
                "Intel   /   Полные эффекты" if use else "Стандартный"
            )
            self.explainer.setText(
                "Сеть обновляется раз в 15 с, батарея раз в минуту. Тени, размытие и скорость анимации зависят от оформления. Для i3-1215U с одной Intel UHD при входе выбирается установленный драйвер видео iHD."
                if use
                else "Автоматический режим выбирает Intel при наличии процессора и графики Intel. Иначе используются базовые параметры."
            )

        self.profile_select.currentIndexChanged.connect(preview)
        preview()
        layout.addWidget(self.detected)
        layout.addWidget(self.explainer)
        row(layout, "Процессор", label(cpu[:47], "hint"))
        gpu = "Не обнаружена"
        if cards:
            gpu = ", ".join(cards)
            if shutil.which("lspci"):
                try:
                    info = e.run("lspci", "-mm", timeout=2)
                    line = next(
                        (
                            text
                            for text in info.splitlines()
                            if "Intel" in text
                            and any(
                                kind in text
                                for kind in (
                                    "VGA compatible controller",
                                    "Display controller",
                                    "3D controller",
                                )
                            )
                        ),
                        "",
                    )
                    if line:
                        gpu = line.split('"')[5][:52]
                except (IndexError, RuntimeError, OSError, subprocess.SubprocessError):
                    pass
        row(layout, "Графика Intel", label(gpu, "hint"))
        row(
            layout,
            "Память",
            label(
                f"{os.sysconf('SC_PHYS_PAGES') * os.sysconf('SC_PAGE_SIZE') / 2**30:.1f} ГиБ",
                "hint",
            ),
        )
        self.switch(
            layout,
            "Аппаратное декодирование",
            "hw_video",
            "В «Видео Lumen» плеер mpv сам подберёт совместимый видеодекодер.",
        )
        checks, actions = box(True)
        self.check_btn = btn("Проверить драйверы", self.probe_drivers, "primary")
        actions.addWidget(self.check_btn)
        actions.addWidget(
            btn(
                "Открыть видео",
                lambda: self.safe(
                    lambda: subprocess.Popen([str(e.ROOT / "azure"), "video"])
                ),
            )
        )
        if cards and shutil.which("powerprofilesctl"):
            actions.addWidget(btn("Баланс", lambda: self.safe(self.balance)))
        layout.addWidget(checks)
        self.probe_job = None
        self.driver_report = W.QPlainTextEdit()
        self.driver_report.setReadOnly(True)
        self.driver_report.setMinimumHeight(286)
        self.driver_report.hide()
        self.driver_report.setAccessibleName("Отчёт о графике")
        layout.addWidget(self.driver_report)

    def probe_drivers(self):
        if self.probe_job is not None:
            return
        self.check_btn.setDisabled(True)
        self.check_btn.setText("Проверяю…")
        self.driver_report.show()
        self.driver_report.setPlainText("Читаю сведения OpenGL, VA-API и Vulkan…")
        self.pages.currentWidget().ensureWidgetVisible(self.driver_report)
        proc = C.QProcess(self)
        self.probe_job = proc

        def complete(*_):
            if self.probe_job is not proc:
                return
            self.probe_job = None
            output = bytes(proc.readAllStandardOutput()).decode(errors="replace")
            self.driver_report.setPlainText(
                output.strip()
                or "Проверка не завершилась. Проверь наличие пакета mesa-utils."
            )
            self.check_btn.setText("Повторить проверку")
            self.check_btn.setEnabled(True)
            proc.deleteLater()

        proc.finished.connect(complete)
        proc.errorOccurred.connect(complete)
        proc.start(sys.executable, [str(e.ROOT / "diagnostics.py")])

    def balance(self):
        e.run("powerprofilesctl", "set", "balanced")
        self.message.setText("Питание   ·   " + e.run("powerprofilesctl", "get"))

    def keys(self, layout):
        for keys, title in [
            ("Пробел", "Меню приложений"),
            ("A", "Быстрые настройки"),
            ("N", "Нимб и виджеты"),
            ("D", "Быстрый поиск"),
            ("Shift + N", "Подключить Wi-Fi"),
            ("Shift + V", "История буфера обмена"),
            ("Shift + I", "Оформление"),
            ("Shift + S", "Снимок экрана"),
            ("1 … 9", "Рабочее пространство"),
            ("Ctrl + 1 … 9", "Закреплённое приложение"),
            ("B", "Браузер по умолчанию"),
            ("T", "Kitty"),
            ("I", "Настройки LumenOS"),
            ("W", "Переключение окон"),
            ("E", "Файлы"),
            ("L", "Блокировка"),
            ("Shift + Пробел", "Смена раскладки"),
            ("Shift + /", "Все сочетания"),
        ]:
            line, row_layout = box(True, pad=1)
            row_layout.addWidget(label(title, "field"), 1)
            row_layout.addWidget(label("Win  +  " + keys, "key"))
            layout.addWidget(line)

    def updates(self, layout):
        layout.addWidget(label("mays1r  /  azure-dots", "subtitle"))
        try:
            version = e.run("git", "-C", str(e.ROOT), "rev-parse", "--short", "HEAD")
        except (
            OSError,
            RuntimeError,
            ValueError,
            KeyError,
            subprocess.SubprocessError,
        ):
            version = "без истории Git"
        layout.addWidget(label("lumen   ·   " + version, "hint"))
        self.update_btn = btn("Обновить из GitHub", self.update_project, "primary")
        layout.addWidget(self.update_btn)
        self.log = W.QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setPlainText(
            "LumenOS проверит зависимости и сеанс SDDM. Возможно, потребуется подтверждение администратора. Личный профиль хранится отдельно."
        )
        layout.addWidget(self.log)
        self.paths(layout)

    def update_project(self):
        self.proc = C.QProcess(self)
        self.proc.setProcessChannelMode(C.QProcess.ProcessChannelMode.MergedChannels)
        self.proc.readyReadStandardOutput.connect(
            lambda: self.log.appendPlainText(
                bytes(self.proc.readAllStandardOutput()).decode(errors="replace")
            )
        )
        self.proc.finished.connect(self.end_update)
        self.proc.errorOccurred.connect(lambda _: self.end_update(1))
        self.log.clear()
        self.update_btn.setEnabled(False)
        self.theme_btn.setEnabled(False)
        self.save_btn.setEnabled(False)
        self.proc.start(str(e.ROOT / "update"), [])

    def end_update(self, code):
        self.log.appendPlainText("Обновление не завершено" if code else "Готово")
        self.update_btn.setEnabled(True)
        self.theme_btn.setEnabled(True)
        self.save_btn.setEnabled(True)

    def safe(self, action):
        try:
            action()
        except (
            OSError,
            RuntimeError,
            ValueError,
            KeyError,
            subprocess.SubprocessError,
        ) as err:
            W.QMessageBox.warning(self, "LumenOS", str(err))

    def commit(self, **changes):
        draft = self.profile | changes
        if e.read() != self.profile:
            raise RuntimeError("Профиль изменился. Переоткрой окно настроек.")
        e.apply(draft)
        self.profile = e.read()
        if "wallpaper" in changes:
            self.sample.set_photo(self.profile["wallpaper"])
            self.banner.background = G.QPixmap(str(design.wallpaper(self.profile)))
            self.banner.update()
            self.apply_style()
        self.message.setText("Настройки сохранены")

    def save(self):
        name = self.sections[self.pages.currentIndex()][0]
        changes = {key: get() for key, get in self.controls[name].items()}
        if changes.get("nimb"):
            try:
                e.run(
                    "/usr/bin/python3",
                    "-c",
                    "import gi;gi.require_version('GtkLayerShell','0.1')",
                )
            except (OSError, RuntimeError) as err:
                raise RuntimeError(
                    "Для Нимба установи python-gobject и gtk-layer-shell. Для управления музыкой нужен playerctl."
                ) from err
        self.commit(**changes)


def start(page="home"):
    app = W.QApplication(sys.argv)
    app.setDesktopFileName("azure-settings")
    G.QIcon.setThemeName("Papirus-Dark")
    app.setStyle("Fusion")
    window = Window()
    window.select(window.ids.get(page, 0))
    window.show()
    sys.exit(app.exec())
