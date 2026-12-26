"""A small, non-blocking introduction for the temporary Live session."""

import os
import subprocess
import sys
from pathlib import Path

from PyQt6 import QtCore as C
from PyQt6 import QtGui as G
from PyQt6 import QtWidgets as W

import engine as e
from settings import Qt, box, btn, icon, label


class Horizon(W.QWidget):
    def __init__(self):
        super().__init__()
        self.photo = G.QPixmap(str(e.ROOT / "assets/lumen.png"))
        self.small = W.QApplication.primaryScreen().geometry().height() < 680
        self.setFixedHeight(82 if self.small else 169)

    def paintEvent(self, _event):
        p = G.QPainter(self)
        p.setRenderHints(
            G.QPainter.RenderHint.Antialiasing
            | G.QPainter.RenderHint.SmoothPixmapTransform
        )
        clip = G.QPainterPath()
        clip.addRoundedRect(C.QRectF(0, 0, self.width(), self.height() + 17), 16, 16)
        p.setClipPath(clip)
        cover = self.photo.scaled(
            self.size(),
            Qt.AspectRatioMode.KeepAspectRatioByExpanding,
            Qt.TransformationMode.SmoothTransformation,
        )
        p.drawPixmap(
            (self.width() - cover.width()) // 2,
            (self.height() - cover.height()) // 2,
            cover,
        )
        shade = G.QLinearGradient(0, 0, self.width(), 0)
        shade.setColorAt(0, G.QColor(9, 17, 36, 219))
        shade.setColorAt(1, G.QColor(12, 29, 50, 25))
        p.fillRect(self.rect(), shade)
        icon("logo", "#bfeaff").paint(
            p, 17 if self.small else 29, 11 if self.small else 30, 25, 25
        )
        p.setPen(G.QColor("#c6e6ff"))
        font = G.QFont("Inter")
        font.setWeight(G.QFont.Weight.DemiBold)
        font.setPixelSize(12)
        font.setLetterSpacing(G.QFont.SpacingType.AbsoluteSpacing, 2.0)
        p.setFont(font)
        p.drawText(
            52 if self.small else 65,
            28 if self.small else 47,
            "LIVE   /   CACHYOS + NIRI",
        )
        font.setPixelSize(30 if self.small else 51)
        font.setLetterSpacing(G.QFont.SpacingType.AbsoluteSpacing, -2)
        p.setFont(font)
        p.setPen(Qt.GlobalColor.white)
        p.drawText(17 if self.small else 29, 66 if self.small else 122, "LumenOS")
        p.end()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.window().windowHandle().startSystemMove()


class Welcome(W.QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Знакомство с LumenOS")
        self.setWindowFlag(Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setFixedWidth(
            min(620, W.QApplication.primaryScreen().availableGeometry().width() - 24)
        )
        root = W.QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        glass, content = box(name="glass", gap=0)
        root.addWidget(glass)
        hero = Horizon()
        content.addWidget(hero)
        body, line = box(pad=15 if hero.small else 24, gap=8 if hero.small else 13)
        content.addWidget(body)
        self.head = label("Добро пожаловать", "subtitle")
        if not hero.small:
            line.addWidget(self.head)
        desc = label(
            "Ты в пробном сеансе. Здесь можно проверить Wi-Fi, звук и графику. Изменения в этом сеансе исчезнут после перезагрузки.",
            "hint",
        )
        desc.setWordWrap(True)
        line.addWidget(desc)
        shortcuts, items = box(True, "card", 13, 6)
        for key, title in (
            ("Win + Пробел", "Пуск"),
            ("Win + A", "Управление"),
            ("Win + N", "Нимб"),
        ):
            section, labels = box(gap=4)
            labels.addWidget(label(key, "field"))
            labels.addWidget(label(title, "hint"))
            items.addWidget(section)
        if not hero.small:
            line.addWidget(shortcuts)
        else:
            line.addWidget(
                label(
                    "Win + Пробел    Пуск          Win + A    Управление          Win + N    Нимб",
                    "hint",
                )
            )
        links, buttons = box(True)
        for title, action in (
            ("Wi-Fi", ["wifi"]),
            ("Экраны", ["settings", "screen"]),
            ("Оформление", ["settings", "style"]),
        ):
            buttons.addWidget(
                btn(
                    title,
                    lambda args=action: subprocess.Popen(
                        [str(e.ROOT / "azure"), *args]
                    ),
                )
            )
        line.addWidget(links)
        self.info = label(
            "Для установки LumenOS понадобится интернет. Перед разметкой сохрани резервную копию важных файлов.",
            "hint",
        )
        self.info.setWordWrap(True)
        line.addWidget(self.info)
        footer, controls = box(True)
        controls.addWidget(btn("Попробовать", self.close))
        controls.addStretch()
        self.go = btn("Установить LumenOS…", self.install, "primary")
        controls.addWidget(self.go)
        line.addWidget(footer)
        self.proc = C.QProcess(self)
        self.proc.setProcessChannelMode(C.QProcess.ProcessChannelMode.ForwardedChannels)
        self.proc.finished.connect(self.finished)
        self.proc.errorOccurred.connect(self.failed)
        G.QShortcut(G.QKeySequence("Esc"), self, activated=self.close)

    def install(self):
        path = "/usr/local/bin/lumen-install-online"
        if (
            os.getenv("LUMEN_LIVE") != "1"
            or not Path("/etc/lumen-live").exists()
            or not os.access(path, os.X_OK)
        ):
            self.info.setText(
                "Установщик доступен при загрузке с носителя LumenOS Live."
            )
            return
        prompt = W.QMessageBox(self)
        prompt.setWindowTitle("Перед установкой")
        prompt.setText("Открыть установщик LumenOS?")
        prompt.setInformativeText(
            "В Calamares уже выбран рабочий стол LumenOS на Niri. Проверь целевой диск и разметку в итоговом окне Calamares. Форматирование удаляет файлы на выбранных разделах."
        )
        launch = prompt.addButton("Открыть", W.QMessageBox.ButtonRole.AcceptRole)
        cancel = prompt.addButton("Отмена", W.QMessageBox.ButtonRole.RejectRole)
        prompt.setDefaultButton(cancel)
        prompt.exec()
        if prompt.clickedButton() is launch:
            self.go.setDisabled(True)
            self.info.setText(
                "CachyOS готовит установщик. Загрузка ключей и пакетов может занять несколько минут."
            )
            self.proc.start(path, [])

    def failed(self, *_):
        self.info.setText("Установщик не запустился. Проверь сеть и повтори попытку.")
        self.go.setEnabled(True)

    def finished(self, code, *_):
        self.go.setEnabled(True)
        self.info.setText(
            {
                0: "Установщик закрылся.",
                65: "Изменилась структура Calamares. Диск не затронут. Для обычной установки CachyOS доступен запасной сеанс Plasma.",
                66: "В образе нет локальной копии системы. Проверь контрольную сумму ISO.",
                67: "Установщик уже запущен.",
                68: "Не удалось открыть окно Wayland. Вернись в пробный сеанс LumenOS.",
                69: "Не удалось обновить ключи или пакеты CachyOS. Проверь Wi-Fi, дату и доступность зеркал.",
            }.get(
                code,
                "Установщик сообщил об ошибке. Проверь подключение и файл ~/cachy-install.log.",
            )
        )

    def closeEvent(self, event):
        if self.proc.state() != C.QProcess.ProcessState.NotRunning:
            event.ignore()
            self.info.setText("Сначала заверши или отмени установку в Calamares.")
        else:
            super().closeEvent(event)


def start():
    app = W.QApplication(sys.argv)
    app.setApplicationName("LumenOS")
    app.setDesktopFileName("lumen-welcome")
    app.setStyleSheet(
        (e.ROOT / "style.qss")
        .read_text()
        .replace("@ACCENT@", "#a8dcff")
        .replace("@ASSETS@", str(e.ROOT / "assets"))
    )
    window = Welcome()
    window.show()
    app.exec()
