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

Qt = C.Qt
ICONS = {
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
    line.addWidget(control)
    layout.addWidget(card)


def number(low, high, value, unit="", step=1):
    spin = W.QSpinBox()
    spin.setRange(low, high)
    spin.setSingleStep(step)
    spin.setValue(value)
    spin.setSuffix(unit)
    return spin


def toggle(value):
    b = W.QPushButton()
    b.setCheckable(True)
    b.setObjectName("toggle")
    b.toggled.connect(lambda checked: b.setText("Вкл" if checked else "Выкл"))
    b.setText("Выкл")
    b.setChecked(value)
    return b


def mode_string(mode):
    return f"{mode['width']}x{mode['height']}@{mode['refresh_rate'] / 1000:.3f}"


class Sample(W.QFrame):
    def __init__(self, host):
        super().__init__()
        self.host = host
        self.setFixedHeight(136)
        self.photo = G.QPixmap(str(e.ROOT / "assets/coast.png"))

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
        self.resize(860, 590)
        frame, layout = box(True, "glass", 0, 0)
        root = W.QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.addWidget(frame)
        side, menu = box(False, "rail", 16, 6)
        side.setFixedWidth(207)
        logo, brand = box(True, pad=10)
        shape = label("")
        shape.setPixmap(icon("logo", "#88d7ff").pixmap(32, 32))
        brand.addWidget(shape)
        brand.addWidget(label("Azure", "brand"), 1)
        menu.addWidget(logo)
        menu.addSpacing(22)
        self.pages = W.QStackedWidget()
        self.title = label("", "title")
        self.group = W.QButtonGroup(self)
        for i, (name, title, build) in enumerate(
            [
                ("panel", "Панель", self.panel),
                ("mouse", "Ввод", self.input_page),
                ("screen", "Экраны", self.screens),
                ("chip", "Конфиги", self.configs),
                ("keys", "Клавиши", self.keys),
                ("update", "Обновления", self.updates),
            ]
        ):
            item = btn("   " + title, lambda i=i: self.select(i), "nav")
            item.setIcon(icon(name))
            item.setIconSize(C.QSize(19, 19))
            item.setCheckable(True)
            self.group.addButton(item, i)
            menu.addWidget(item)
            page, content = box()
            build(content)
            content.addStretch()
            self.pages.addWidget(page)
        menu.addStretch()
        menu.addWidget(label("  " + os.environ.get("USER", Path.home().name), "field"))
        menu.addWidget(label("  niri   /   Wayland", "hint"))
        menu.addSpacing(6)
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
        self.select(0)
        self.setStyleSheet(
            (e.ROOT / "style.qss")
            .read_text()
            .replace("@ASSETS@", str(e.ROOT / "assets"))
        )

    def mousePressEvent(self, event):
        if event.position().y() < 82 and event.button() == Qt.MouseButton.LeftButton:
            self.windowHandle().startSystemMove()

    def select(self, index):
        self.group.button(index).setChecked(True)
        self.pages.setCurrentIndex(index)
        self.title.setText(self.group.button(index).text().strip())
        self.save_btn.setVisible(index in (0, 1, 3))
        self.message.setText(
            [
                "Изменения видны в миниатюре",
                "Настройки мыши и тачпада",
                "После теста есть 15 секунд на подтверждение",
                "Настройки хранятся локально",
                "Win — клавиша Super",
                "Обновляются только файлы Azure",
            ][index]
        )

    def panel(self, layout):
        p = self.profile
        self.edge = W.QComboBox()
        self.edge.addItems(["Сверху", "Снизу", "Слева", "Справа"])
        self.edge.setCurrentIndex(e.EDGES.index(p["edge"]))
        self.thick = number(30, 64, p["thickness"], " px", 2)
        self.alpha = number(30, 100, p["alpha"], " %", 2)
        self.blur = toggle(p["blur"])
        sample = Sample(self)
        layout.addWidget(sample)
        self.edge.currentIndexChanged.connect(sample.update)
        for spin in (self.thick, self.alpha):
            spin.valueChanged.connect(sample.update)
        row(layout, "Расположение", self.edge)
        row(layout, "Толщина", self.thick)
        row(layout, "Непрозрачность", self.alpha)
        row(layout, "Размытие фона", self.blur, "Панель, поиск, Kitty и настройки")

    def input_page(self, layout):
        p = self.profile
        self.theme = W.QComboBox()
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
        self.theme.addItems(sorted(themes | {p["cursor"]}))
        self.theme.setCurrentText(p["cursor"])
        self.size_input = number(12, 96, p["size"], " px", 4)
        self.hide_input = toggle(p["hide"])
        self.speed = number(-100, 100, round(p["speed"] * 100), " %", 5)
        self.natural = toggle(p["natural"])
        self.gaps = number(0, 36, p["gaps"], " px")
        row(layout, "Тема курсора", self.theme)
        row(layout, "Размер курсора", self.size_input)
        row(layout, "Скрывать при наборе текста", self.hide_input)
        row(layout, "Скорость указателя", self.speed)
        row(layout, "Естественная прокрутка тачпада", self.natural)
        row(layout, "Расстояние между окнами", self.gaps)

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
        if not e.active():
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
        layout.addWidget(label("Intel   /   UHD Graphics", "subtitle"))
        layout.addWidget(label("Целевая система   ·   " + e.INTEL["target"], "hint"))
        layout.addSpacing(10)
        self.intel = toggle(self.profile["intel"])
        row(
            layout,
            "Облегчённый профиль Intel",
            self.intel,
            "Два прохода размытия вместо трёх, без теней",
        )
        layout.addWidget(
            label(
                "Проверка сети каждые 15 с, батареи каждые 60 с.\nДлительность анимаций сокращается на 15 %.\nЧастоты CPU, драйверы и параметры ядра сохраняются.",
                "hint",
            )
        )
        layout.addSpacing(14)
        layout.addWidget(label("Обнаружено на этом компьютере", "field"))
        layout.addWidget(
            label(
                cpu + "\nIntel GPU   ·   " + (", ".join(cards) or "не обнаружен"),
                "hint",
            )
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
        if not cards and not self.profile["intel"]:
            self.intel.setEnabled(False)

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
            "Обновление остановится, если в репозитории есть несохранённые правки. Личный профиль хранится отдельно."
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
        self.save_btn.setEnabled(False)
        self.proc.start(str(e.ROOT / "update"), [])

    def end_update(self, code):
        self.log.appendPlainText("Обновление не завершено" if code else "Готово")
        self.update_btn.setEnabled(True)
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
        self.message.setText("Настройки сохранены")

    def save(self):
        i = self.pages.currentIndex()
        if i == 0:
            self.commit(
                edge=e.EDGES[self.edge.currentIndex()],
                thickness=self.thick.value(),
                alpha=self.alpha.value(),
                blur=self.blur.isChecked(),
            )
        elif i == 1:
            self.commit(
                cursor=self.theme.currentText(),
                size=self.size_input.value(),
                hide=self.hide_input.isChecked(),
                speed=self.speed.value() / 100,
                natural=self.natural.isChecked(),
                gaps=self.gaps.value(),
            )
        elif i == 3:
            self.commit(intel=self.intel.isChecked())


def start():
    app = W.QApplication(sys.argv)
    app.setDesktopFileName("azure-settings")
    app.setStyle("Fusion")
    window = Window()
    window.show()
    sys.exit(app.exec())
