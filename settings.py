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

import engine as e
import tide

Qt = C.Qt
ICONS = {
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
        content.addWidget(label(note, "hint"))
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
                ("#88d4ff" if self.isChecked() else "#475f7e") if active else "#29394d"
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


class Banner(W.QFrame):
    def __init__(self):
        super().__init__()
        self.background = G.QPixmap(str(e.ROOT / "assets/coast.png"))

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


def mode_string(mode):
    return f"{mode['width']}x{mode['height']}@{mode['refresh_rate'] / 1000:.3f}"


class Sample(W.QFrame):
    def __init__(self, host):
        super().__init__()
        self.host = host
        self.setFixedHeight(136)
        self.set_photo(host.profile["wallpaper"])

    def set_photo(self, path):
        self.photo = G.QPixmap(path) if path else G.QPixmap()
        if self.photo.isNull():
            self.photo = G.QPixmap(str(e.ROOT / "assets/coast.png"))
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
        p.fillRect(
            x, y, bw, bh, G.QColor(9, 21, 43, round(self.host.alpha.value() * 2.55))
        )
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(G.QColor("#a1dfff"))
        for offset in (10, 21, 32):
            cx, cy = (offset, y + bh // 2) if edge < 2 else (x + bw // 2, offset)
            p.drawEllipse(C.QPoint(cx, cy), 3, 3)
        if edge == 1 and self.host.nimb.isChecked():
            p.setBrush(G.QColor("#07182b"))
            p.drawRoundedRect(w // 2 - 44, 6, 88, 18, 9, 9)
            p.setBrush(G.QColor("#8fdcff"))
            p.drawEllipse(C.QPoint(w // 2 - 32, 15), 3, 3)
            p.drawRoundedRect(w // 2 - 20, 14, 49, 2, 1, 1)
        p.setPen(G.QColor("#ffffff"))
        p.setFont(G.QFont("Inter", 8))
        p.drawText(
            C.QRect(w - 60, y, 54, bh) if edge < 2 else C.QRect(x, h - 38, bw, 34),
            Qt.AlignmentFlag.AlignCenter,
            "12:45" if edge < 2 else "12\n45",
        )


class Window(W.QWidget):
    def __init__(self):
        super().__init__()
        self.profile = e.read()
        self.setWindowTitle("Azure · Настройки")
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint)
        self.resize(950, 660)
        frame, layout = box(True, "glass", 0, 0)
        root = W.QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.addWidget(frame)
        side, menu = box(False, "rail", 14, 7)
        side.setFixedWidth(226)
        logo, brand = box(True, pad=6)
        shape = label("")
        shape.setPixmap(icon("logo", "#88d7ff").pixmap(29, 29))
        brand.addWidget(shape)
        brand.addWidget(label("Azure", "brand"), 1)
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
            ("panel", "Панель", self.panel, "нимб часы прозрачность размытие остров"),
            ("style", "Оформление", self.appearance, "обои фон окна анимации зазор"),
            ("screen", "Экраны", self.screens, "монитор частота разрешение масштаб"),
            ("keys", "Клавиатура", self.keyboard, "язык раскладка повтор"),
            ("mouse", "Мышь и курсор", self.input_page, "указатель прокрутка скорость"),
            ("pad", "Тачпад", self.touchpad, "касание жесты прокрутка"),
            (
                "sound",
                "Звук и сеть",
                self.services,
                "bluetooth wi-fi громкость микрофон",
            ),
            ("app", "Приложения", self.applications, "браузер по умолчанию"),
            ("chip", "Конфиги", self.configs, "железо intel драйверы питание"),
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
        G.QShortcut(G.QKeySequence("Ctrl+F"), self, activated=self.search.setFocus)
        G.QShortcut(G.QKeySequence("Escape"), self, activated=self.escape)
        menu.addWidget(label("   niri    /    Wayland", "hint"))
        layout.addWidget(side)

        body, settings = box(pad=26, gap=16)
        layout.addWidget(body, 1)
        top, header = box(True)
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
        self.setStyleSheet(
            (e.ROOT / "style.qss")
            .read_text()
            .replace("@ASSETS@", str(e.ROOT / "assets"))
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
        name, title, _, _ = self.sections[index]
        self.title.setText(title)
        self.save_btn.setVisible(name in self.controls)
        if name == "sound":
            self.refresh_state()
        if name == "home":
            self.render_status()
        self.message.setText(
            {
                "home": "Azure    /    niri · Wayland",
                "screen": "После теста есть 15 секунд на подтверждение",
                "chip": "Автовыбор проверяет оборудование при входе",
                "bind": "Win — клавиша Super",
                "update": "Обновляются только файлы Azure",
                "panel": "Нимб доступен только с нижней панелью",
                "app": "Выбор для Win + B хранится в этой копии Azure",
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
        stack.addWidget(label("РАБОЧЕЕ ПРОСТРАНСТВО", "eyebrow"))
        stack.addWidget(label(os.getenv("USER") or Path.home().name, "user"))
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
            ("panel", "style", "chip", "screen", "app", "update")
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
            "Azure в SDDM"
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
        self.thick = number(30, 64, p["thickness"], " px", 2)
        self.alpha = number(30, 100, p["alpha"], " %", 2)
        self.nimb = toggle(p["nimb"])
        self.sample = sample = Sample(self)
        layout.addWidget(sample)

        def change():
            allowed = self.edge.currentIndex() == 1
            self.nimb.setEnabled(allowed)
            self.nimb.setToolTip("Нимб" if allowed else "Сначала перемести панель вниз")
            if not allowed:
                self.nimb.setChecked(False)
            sample.update()

        self.edge.currentIndexChanged.connect(change)
        self.nimb.toggled.connect(sample.update)
        change()
        for spin in (self.thick, self.alpha):
            spin.valueChanged.connect(sample.update)
        row(layout, "Расположение", self.edge)
        row(layout, "Нимб", self.nimb, "Часы, плеер, громкость и яркость вверху экрана")
        row(layout, "Толщина", self.thick)
        row(layout, "Непрозрачность", self.alpha)
        self.switch(layout, "Размытие фона", "blur")
        self.switch(
            layout,
            "Заголовок активного окна",
            "show_title",
            "Для горизонтальной панели",
        )
        self.switch(layout, "24-часовой формат", "clock24")
        self.register(
            edge=lambda: e.EDGES[self.edge.currentIndex()],
            thickness=self.thick.value,
            alpha=self.alpha.value,
            nimb=self.nimb.isChecked,
        )

    def appearance(self, layout):
        theme_box, actions = box(True)
        actions.addWidget(btn("Просмотр", lambda: self.safe(self.show_login)))
        self.theme_btn = btn(
            "Вернуть" if tide.enabled() else "Включить",
            lambda: self.safe(self.set_login),
        )
        actions.addWidget(self.theme_btn)
        row(layout, "Вход в систему", theme_box, "Azure Tide  ·  SDDM")
        self.wall = self.profile["wallpaper"]
        self.pic = label(Path(self.wall).name or "Azure · Побережье", "hint")
        row(layout, "Обои", btn("Выбрать файл", self.choose_wall))
        pair, buttons = box(True)
        buttons.addWidget(self.pic, 1)
        buttons.addWidget(btn("Вернуть исходные", lambda: self.set_wall("")))
        layout.addWidget(pair)
        self.numeric(layout, "Между окнами", "gaps", 0, 36, " px")
        self.numeric(layout, "Радиус углов", "radius", 0, 32, " px")
        self.switch(layout, "Анимации niri", "animations")
        self.switch(layout, "Фокус вслед за мышью", "focus_mouse")
        self.register(wallpaper=lambda: self.wall)

    def show_login(self):
        subprocess.Popen(tide.preview())
        self.message.setText("Закрыть предпросмотр — Win + Q")

    def set_login(self):
        action = "disable" if tide.enabled() else "enable"
        text = (
            "Вернуть прежний экран входа"
            if action == "disable"
            else "Включить Azure Tide"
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
        self.message.setText("Подтверди изменение в терминале")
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
                self, "Azure Tide", log or self.theme_process.errorString()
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
        self.pic.setText(Path(path).name[:40] or "Azure · Побережье")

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

    def applications(self, layout):
        from apps import browsers

        choices = browsers()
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
            "Браузер в Azure",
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
            ("Wi-Fi и Ethernet", ["kitty", "-e", "nmtui"]),
            ("Bluetooth", ["blueman-manager"]),
        ]:
            action = btn(
                "Открыть  ↗" if command[0] != "wpctl" else "Переключить",
                lambda c=command: self.safe(lambda: subprocess.Popen(c)),
            )
            missing = next(
                (
                    tool
                    for tool in (
                        ["kitty", "nmtui"] if command[0] == "kitty" else command[:1]
                    )
                    if not shutil.which(tool)
                ),
                None,
            )
            action.setEnabled(not missing)
            row(layout, title, action, "Нужен " + missing if missing else "")

    def screens(self, layout):
        self.screen_list = W.QComboBox()
        self.mode = W.QComboBox()
        self.scale = W.QDoubleSpinBox()
        self.scale.setRange(0.5, 4.0)
        self.scale.setSingleStep(0.05)
        self.scale.setSuffix(" ×")
        row(layout, "Активный экран", self.screen_list)
        row(layout, "Разрешение и частота", self.mode)
        row(layout, "Масштаб", self.scale)
        self.screen_list.currentIndexChanged.connect(self.show_modes)
        self.screen_note = label("", "hint")
        layout.addWidget(self.screen_note)
        buttons, line = box(True)
        line.addWidget(btn("Обновить список", self.scan))
        self.test_btn = btn(
            "Проверить режим", lambda: self.safe(self.test_mode), "primary"
        )
        line.addWidget(self.test_btn)
        layout.addWidget(buttons)
        self.scan()

    def scan(self):
        self.screen_list.clear()
        self.mode.clear()
        self.test_btn.setEnabled(False)
        if not e.current_session():
            self.screen_note.setText(
                "Для настройки экранов войди в сеанс этой копии Azure."
            )
            return
        try:
            self.outputs = json.loads(e.msg("-j", "outputs"))
            for key, item in self.outputs.items():
                if item["current_mode"] is not None and item["logical"]:
                    self.screen_list.addItem(key, key)
            self.test_btn.setEnabled(self.screen_list.count() > 0)
            self.screen_note.setText("Режимы получены от niri")
        except (
            OSError,
            RuntimeError,
            ValueError,
            KeyError,
            subprocess.SubprocessError,
        ):
            self.screen_note.setText(
                "Нет связи с niri. Открой настройки в сеансе Wayland."
            )

    def show_modes(self, index):
        if index < 0:
            return
        output = self.outputs[self.screen_list.currentData()]
        self.mode.clear()
        for mode in output["modes"]:
            self.mode.addItem(
                f"{mode['width']} × {mode['height']}   ·   {mode['refresh_rate'] / 1000:g} Гц",
                mode_string(mode),
            )
        self.mode.setCurrentIndex(output["current_mode"])
        self.scale.setValue(output["logical"]["scale"])

    def test_mode(self):
        name = self.screen_list.currentData()
        output = json.loads(e.msg("-j", "outputs"))[name]
        previous = (
            mode_string(output["modes"][output["current_mode"]]),
            str(output["logical"]["scale"]),
        )
        proposed = (self.mode.currentData(), str(self.scale.value()))
        if not e.installed():
            raise RuntimeError("Сначала установи Azure")
        confirmed = False
        try:
            for key, val in zip(("mode", "scale"), proposed):
                e.msg("output", name, key, val)
            dialog = W.QMessageBox(self)
            dialog.setWindowTitle("Экран")
            keep = dialog.addButton("Сохранить", W.QMessageBox.ButtonRole.AcceptRole)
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
                self.commit(outputs=self.profile["outputs"] | {name: proposed})
                confirmed = True
        finally:
            if not confirmed:
                try:
                    e.msg("output", name, "mode", previous[0])
                finally:
                    e.msg("output", name, "scale", previous[1])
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
            self.detected.setText("Intel   /   Экономный" if use else "Стандартный")
            self.explainer.setText(
                "Два прохода размытия, без теней. Анимации короче на 15 %. Сеть опрашивается раз в 15 с, батарея раз в минуту."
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
        checks, actions = box(True)
        actions.addWidget(
            btn(
                "Проверить драйверы",
                lambda: self.safe(
                    lambda: W.QMessageBox.information(self, "Intel", e.intel_status())
                ),
            )
        )
        if cards and shutil.which("powerprofilesctl"):
            actions.addWidget(
                btn("Сбалансированное питание", lambda: self.safe(self.balance))
            )
        layout.addWidget(checks)

    def balance(self):
        e.run("powerprofilesctl", "set", "balanced")
        self.message.setText("Питание   ·   " + e.run("powerprofilesctl", "get"))

    def keys(self, layout):
        for keys, title in [
            ("Пробел", "Поиск приложений"),
            ("B", "Браузер по умолчанию"),
            ("T", "Kitty"),
            ("I", "Настройки Azure"),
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
        layout.addWidget(label("main   ·   " + version, "hint"))
        self.update_btn = btn("Обновить из GitHub", self.update_project, "primary")
        layout.addWidget(self.update_btn)
        self.log = W.QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setPlainText(
            "Azure проверит зависимости и сеанс SDDM. Если понадобятся пакеты или права администратора, откроется терминал. Личный профиль хранится отдельно."
        )
        layout.addWidget(self.log)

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
            W.QMessageBox.warning(self, "Azure", str(err))

    def commit(self, **changes):
        draft = self.profile | changes
        if e.read() != self.profile:
            raise RuntimeError("Профиль изменился. Переоткрой окно настроек.")
        e.apply(draft)
        self.profile = e.read()
        if "wallpaper" in changes:
            self.sample.set_photo(self.profile["wallpaper"])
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


def start():
    app = W.QApplication(sys.argv)
    app.setDesktopFileName("azure-settings")
    app.setStyle("Fusion")
    window = Window()
    window.show()
    sys.exit(app.exec())
