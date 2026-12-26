"""LumenOS quick settings, on demand. All IPC with system tools is asynchronous."""

import json
import os
import re
import sys
import unicodedata
from pathlib import Path

from PyQt6 import QtCore as C
from PyQt6 import QtGui as G
from PyQt6 import QtNetwork as N
from PyQt6 import QtWidgets as W

import engine as e
from quick_widgets import Level, Tile, block, button, icon, label, marker, styles

Qt = C.Qt
AZURE = str(e.ROOT / "azure")
WIFI = [sys.executable, str(e.ROOT / "quick_wifi.py")]
LEVELS = {
    "volume": "@DEFAULT_AUDIO_SINK@",
    "mic": "@DEFAULT_AUDIO_SOURCE@",
    "sun": None,
}
PROFILES = {"balanced": "Баланс", "power-saver": "Экономия", "performance": "Скорость"}
WIFI_TEXT = {
    "off": "Выключен",
    "blocked": "Заблокирован",
    "missing": "Нет адаптера",
    "unavailable": "Нет службы",
    "failed": "Нет связи",
    "ready": "Включён",
    "cached": "Включён",
}
AUTH = {
    "wpa-psk": "WPA",
    "sae": "WPA3",
    "open": "Без пароля",
    "owe": "OWE",
    "other": "Особая защита",
}
ACTIONS = {
    "exit": (
        "Выйти из сеанса",
        ["niri", "msg", "action", "quit", "--skip-confirmation"],
    ),
    "refresh": ("Перезагрузить", ["systemctl", "reboot"]),
    "power": ("Выключить", ["systemctl", "poweroff"]),
}


def unique_networks(rows):
    """Keep the connected or best saved AP and never merge open with secured."""
    keys = set()
    for row in sorted(
        rows, key=lambda x: (x["active"], bool(x["saved"]), x["signal"]), reverse=True
    ):
        key = (row["id"], row["auth"])
        if key not in keys:
            keys.add(key)
            # SSIDs are untrusted. Do not let control characters spoof the list.
            row["name"] = "".join(
                "�" if unicodedata.category(ch) in ("Cc", "Cf") else ch
                for ch in row["name"]
            )
            yield row


def read_level(kind, output):
    if not output:
        return None, False
    if kind == "sun":
        fields = output.split(",")
        if len(fields) >= 4 and fields[3].endswith("%") and fields[3][:-1].isdigit():
            return min(100, int(fields[3][:-1])), False
    else:
        match = re.search(r"Volume:\s+(\d+(?:\.\d+)?)", output)
        if match:
            return round(100 * float(match[1])), "[MUTED]" in output
    return None, False


class Jobs(C.QObject):
    def __init__(self, parent):
        super().__init__(parent)
        self.pending = set()

    def run(self, args, done, data=None, timeout=6000):
        child = C.QProcess(self)
        self.pending.add(child)
        env = C.QProcessEnvironment.systemEnvironment()
        env.insert("LC_ALL", "C.UTF-8")
        child.setProcessEnvironment(env)
        child.setStandardErrorFile(C.QProcess.nullDevice())
        timer = C.QTimer(child, singleShot=True, interval=timeout)
        timer.timeout.connect(child.kill)

        def finish(ok):
            if child not in self.pending:
                return
            self.pending.remove(child)
            timer.stop()
            reply = (
                bytes(child.readAllStandardOutput()).decode(errors="replace").strip()
            )
            child.deleteLater()
            done(reply if ok else None)

        child.finished.connect(
            lambda code, status: finish(
                code == 0 and status == C.QProcess.ExitStatus.NormalExit
            )
        )
        child.errorOccurred.connect(
            lambda reason: (
                finish(False)
                if reason == C.QProcess.ProcessError.FailedToStart
                else None
            )
        )
        child.start(args[0], args[1:])
        if data is not None:
            child.write(json.dumps(data).encode())
        child.closeWriteChannel()
        timer.start()

    def stop(self):
        while self.pending:
            child = self.pending.pop()
            child.kill()
            child.waitForFinished(200)


class Panel(W.QWidget):
    def __init__(self, page="home"):
        super().__init__()
        self.setWindowTitle("Быстрые настройки · LumenOS")
        self.setWindowFlag(Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        prefs = e.DEFAULT | e.read()
        self.accent = prefs.get("accent", "#a8dcff")
        self.setStyleSheet(styles(self.accent))
        self.jobs = Jobs(self)
        self.wifi_state = "unavailable"
        self.wifi_busy = False
        self.bt_on = None
        self.profile = ""
        self.level_writes = set()
        self.next_level = {}
        self.tiles, self.levels = {}, {}
        self.current = None
        self.power_action = None
        geometry = self.screen().geometry()
        reserve = prefs["thickness"] + 43 if prefs["edge"] in ("top", "bottom") else 32
        if prefs["nimb"]:
            reserve += 54
        height = min(560, max(280, geometry.height() - reserve))
        self.compact = height < 510
        self.setFixedSize(min(412, geometry.width() - 24), height)
        outer = W.QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        surface, root = block(name="panel")
        outer.addWidget(surface)
        root.setContentsMargins(17, 16, 17, 14)
        root.setSpacing(12)
        header, line = block(True)
        self.back = button("Назад", self.go_back, "back", "flat")
        self.heading = label("", "title")
        self.settings = button(
            "Все настройки", lambda: self.launch([AZURE, "settings"]), "settings"
        )
        self.refresh = button("Обновить сети", lambda: self.wifi("scan"), "refresh")
        for item in (
            self.back,
            self.heading,
            self.settings,
            self.refresh,
            button("Закрыть", self.close, "close"),
        ):
            line.addWidget(item, int(item is self.heading))
        root.addWidget(header)
        self.pages = W.QStackedWidget()
        root.addWidget(self.pages, 1)
        self.message = label("", "hint")
        self.message.setWordWrap(True)
        self.message.setAlignment(Qt.AlignmentFlag.AlignCenter)
        root.addWidget(self.message)
        self.home = self.fit(self.build_home(), 418)
        self.networks = self.build_wifi()
        self.question = self.fit(self.build_question(), 287)
        self.pages.addWidget(self.home)
        self.pages.addWidget(self.networks)
        self.pages.addWidget(self.question)
        if prefs["animations"]:
            opacity = W.QGraphicsOpacityEffect(self.pages, opacity=1.0)
            self.pages.setGraphicsEffect(opacity)
            self.fade = C.QPropertyAnimation(opacity, b"opacity", self, duration=145)
            self.fade.setStartValue(0.58)
            self.fade.setEndValue(1.0)
        G.QShortcut(G.QKeySequence("Escape"), self, activated=self.go_back)
        G.QShortcut(G.QKeySequence("F5"), self, activated=self.reload)
        self.open_page(self.networks if page == "wifi" else self.home)
        # Load all controls even when starting directly on the network page.
        self.refresh_home()
        self.wifi("scan" if page == "wifi" else "list")

    def fit(self, page, height):
        if not self.compact:
            return page
        scroll = W.QScrollArea(widgetResizable=True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        page.setMinimumHeight(height)
        scroll.setWidget(page)
        return scroll

    def build_home(self):
        home, layout = block(gap=11)
        grid = W.QGridLayout()
        grid.setSpacing(9)
        layout.addLayout(grid, 1)
        for i, (name, args) in enumerate(
            {
                "wifi": (
                    "Wi-Fi",
                    "wifi",
                    self.accent,
                    self.toggle_wifi,
                    self.open_wifi,
                    "Выбрать сеть",
                ),
                "bt": (
                    "Bluetooth",
                    "bt",
                    self.accent,
                    self.toggle_bt,
                    lambda: self.launch(["blueman-manager"]),
                    "Устройства",
                ),
                "quiet": (
                    "Уведомления",
                    "moon",
                    self.accent,
                    lambda: self.change(
                        ["makoctl", "mode", "-t", "do-not-disturb"], self.probe_quiet
                    ),
                ),
                "power": ("Питание", "battery", self.accent, self.cycle_power),
            }.items()
        ):
            self.tiles[name] = Tile(*args)
            grid.addWidget(self.tiles[name], i // 2, i % 2)
        self.tiles["power"].action.setToolTip("Переключить профиль питания")
        card, controls = block(name="card", margin=9, gap=3)
        for name, title in [
            ("sun", "Яркость"),
            ("volume", "Звук"),
            ("mic", "Микрофон"),
        ]:
            level = Level(
                name,
                title,
                lambda value, k=name: self.set_level(k, value),
                (lambda k=name: self.mute(k)) if name != "sun" else None,
            )
            controls.addWidget(level)
            self.levels[name] = level
        layout.addWidget(card)
        footer, row = block(True, gap=7)
        row.addWidget(button("Микшер", lambda: self.launch(["pavucontrol"])))
        row.addStretch()
        if os.getenv("LUMEN_LIVE") == "1":
            row.addWidget(button("Установка", lambda: self.launch([AZURE, "welcome"])))
        else:
            row.addWidget(
                button("Заблокировать", lambda: self.launch([AZURE, "lock"]), "lock")
            )
        for name, (title, _) in ACTIONS.items():
            row.addWidget(button(title, lambda k=name: self.ask_power(k), name))
        layout.addWidget(footer)
        return home

    def build_wifi(self):
        page, layout = block()
        row, line = block(True)
        self.wifi_title = label("", "field")
        line.addWidget(self.wifi_title, 1)
        self.radio = button("Включить", self.toggle_wifi)
        line.addWidget(self.radio)
        layout.addWidget(row)
        self.scroll = W.QScrollArea(widgetResizable=True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        layout.addWidget(self.scroll, 1)
        layout.addWidget(
            button(
                "Сохранённые сети и другие подключения",
                lambda: self.launch(["nm-connection-editor"]),
            )
        )
        return page

    def build_question(self):
        panel, layout = block(gap=14)
        layout.addStretch()
        self.symbol = label("")
        self.symbol.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.target = label("", "title")
        self.target.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.detail = label("", "hint")
        self.detail.setWordWrap(True)
        self.detail.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.password = W.QLineEdit(placeholderText="Пароль сети")
        self.password.setAccessibleName("Пароль сети")
        self.password.setEchoMode(W.QLineEdit.EchoMode.Password)
        self.password.returnPressed.connect(self.confirm)
        self.password.setMaxLength(64)
        self.accept = button("", self.confirm, name="primary")
        for item in (
            self.symbol,
            self.target,
            self.detail,
            self.password,
            self.accept,
            button("Отмена", self.go_back),
        ):
            layout.addWidget(item)
        layout.addStretch()
        return panel

    def open_page(self, target):
        if target is not self.question:
            self.power_action = None
            self.current = None
        self.password.clear()
        self.pages.setCurrentWidget(target)
        self.heading.setText(
            "Быстрые настройки"
            if target is self.home
            else "Сеанс"
            if target is self.question and self.power_action
            else "Wi-Fi"
        )
        self.back.setVisible(target is not self.home)
        self.refresh.setVisible(target is self.networks)
        self.settings.setVisible(target is self.home)
        self.note("")
        if hasattr(self, "fade"):
            self.fade.stop()
            self.fade.start()

    def go_back(self):
        if self.pages.currentWidget() is self.home:
            self.close()
        elif self.pages.currentWidget() is self.question and not self.power_action:
            self.open_page(self.networks)
        else:
            self.open_page(self.home)

    def note(self, text, error=False):
        self.message.setText(text)
        self.message.setObjectName("error" if error else "hint")
        self.message.style().polish(self.message)
        self.message.setVisible(bool(text))

    def launch(self, args):
        ok, _ = C.QProcess.startDetached(args[0], args[1:])
        if ok:
            self.close()
        else:
            self.note("Приложение недоступно. Проверь установку пакетов.", True)

    def change(self, args, refresh):
        def done(output):
            if output is None:
                self.note(
                    "Действие не выполнено. Проверь службу и права доступа.", True
                )
            else:
                self.note("")
            refresh()

        self.jobs.run(args, done)

    def reload(self):
        if self.pages.currentWidget() is self.question:
            return
        if self.pages.currentWidget() is self.networks:
            self.wifi("scan")
        else:
            self.wifi("list")
            self.refresh_home()

    def refresh_home(self):
        self.probe_bt()
        self.probe_quiet()
        self.probe_power()
        for k in LEVELS:
            self.probe_level(k)

    def probe_bt(self):
        def done(output):
            state = re.search(r"Powered:\s*(yes|no)", output or "")
            self.bt_on = (state[1] == "yes") if state else None
            self.tiles["bt"].show_state(
                self.bt_on,
                "Нет адаптера"
                if not state
                else "Включён"
                if self.bt_on
                else "Выключен",
            )

        self.jobs.run(["bluetoothctl", "show"], done)

    def toggle_bt(self):
        self.change(
            ["bluetoothctl", "power", "off" if self.bt_on else "on"], self.probe_bt
        )

    def probe_quiet(self):
        def done(output):
            on = "do-not-disturb" in output.split() if output is not None else None
            self.tiles["quiet"].show_state(
                on,
                "Не беспокоить" if on else "Включены" if on is False else "Нет службы",
            )

        self.jobs.run(["makoctl", "mode"], done)

    def probe_power(self):
        charge = ""
        for path in Path("/sys/class/power_supply").glob("BAT*/capacity"):
            try:
                charge = f"{int(path.read_text().strip())} %  ·  "
                break
            except (OSError, ValueError):
                continue

        def done(output):
            modes = re.findall(
                r"^\s*(\*?)\s*(balanced|power-saver|performance):",
                output or "",
                re.MULTILINE,
            )
            self.profiles = [name for _, name in modes]
            self.profile = next((name for star, name in modes if star), "")
            self.tiles["power"].show_state(
                self.profile != "balanced" if self.profile and len(modes) > 1 else None,
                charge + PROFILES.get(self.profile, "Нет службы"),
            )

        self.jobs.run(["powerprofilesctl", "list"], done)

    def cycle_power(self):
        index = (self.profiles.index(self.profile) + 1) % len(self.profiles)
        self.change(["powerprofilesctl", "set", self.profiles[index]], self.probe_power)

    def probe_level(self, kind):
        target = LEVELS[kind]
        args = (
            ["wpctl", "get-volume", target]
            if target
            else ["brightnessctl", "-c", "backlight", "-m"]
        )

        def done(output):
            if kind not in self.level_writes:
                self.levels[kind].show_level(*read_level(kind, output))

        self.jobs.run(args, done)

    def mute(self, kind):
        self.change(
            ["wpctl", "set-mute", LEVELS[kind], "toggle"],
            lambda: self.probe_level(kind),
        )

    def set_level(self, kind, value):
        if kind in self.level_writes:
            self.next_level[kind] = value
            return
        self.level_writes.add(kind)
        target = LEVELS[kind]
        command = (
            ["wpctl", "set-volume", target]
            if target
            else ["brightnessctl", "-c", "backlight", "set"]
        )

        def done():
            self.level_writes.remove(kind)
            if kind in self.next_level:
                self.set_level(kind, self.next_level.pop(kind))
            else:
                self.probe_level(kind)

        self.change([*command, f"{value}%"], done)

    def ask_power(self, key):
        self.power_action = key
        self.open_page(self.question)
        self.symbol.setPixmap(icon(key, "#ffb4a9").pixmap(46, 46))
        self.target.setText(ACTIONS[key][0] + "?")
        self.detail.setText("Сохрани работу. Все открытые приложения будут закрыты.")
        self.password.hide()
        self.accept.setEnabled(True)
        self.accept.setText(ACTIONS[key][0])
        self.accept.setAccessibleName(ACTIONS[key][0])
        self.accept.setObjectName("danger")
        self.accept.style().polish(self.accept)

    def open_wifi(self):
        self.open_page(self.networks)
        self.wifi("scan")

    def toggle_wifi(self):
        if self.wifi_busy:
            return
        enabled = self.wifi_state == "off"
        self.set_busy(True)

        def done(result):
            self.set_busy(False)
            if result is None:
                self.note("Не удалось переключить Wi-Fi.", True)
            else:
                self.wifi("scan" if enabled else "list")

        self.jobs.run(["nmcli", "radio", "wifi", "on" if enabled else "off"], done)

    def set_busy(self, value):
        self.wifi_busy = value
        ready = self.wifi_state in ("ready", "cached", "off") and not value
        self.radio.setEnabled(ready)
        self.tiles["wifi"].action.setEnabled(ready)
        self.refresh.setEnabled(not value)
        self.scroll.setEnabled(not value)
        if not self.power_action:
            self.accept.setEnabled(not value)

    def wifi(self, op, **params):
        if self.wifi_busy:
            return
        self.set_busy(True)
        if op == "scan":
            self.note("")
            self.wifi_title.setText("Поиск сетей…")
        if op in ("join", "disconnect"):
            self.note("Подключение…" if op == "join" else "Отключение…")

        def done(output):
            try:
                reply = json.loads(output or "{}")
            except ValueError:
                reply = {}
            status = reply.get("status", "unavailable")
            if op in ("join", "disconnect"):
                self.set_busy(False)
                if status in ("connected", "temporary", "disconnected"):
                    self.note("")
                    if (
                        self.pages.currentWidget() is self.question
                        and not self.power_action
                    ):
                        self.open_page(self.networks)
                    if status == "temporary":
                        self.note(
                            "Сеть подключена до выхода. Сохранить профиль не удалось."
                        )
                    self.wifi("list")
                else:
                    self.note(
                        {
                            "invalid": "Проверь формат пароля сети.",
                            "stale": "Сеть изменилась. Обнови список и попробуй снова.",
                        }.get(status, "Проверь сеть, пароль или сохранённый профиль."),
                        True,
                    )
                return
            self.show_wifi(status, list(unique_networks(reply.get("networks", []))))
            self.set_busy(False)

        self.jobs.run(
            WIFI, done, {"op": op, **params}, timeout=48000 if op == "join" else 22000
        )

    def show_wifi(self, status, rows):
        self.wifi_state = status
        on = status in ("ready", "cached")
        current = next((row["name"] for row in rows if row["active"]), None)
        detail = WIFI_TEXT.get(status, "Недоступен")
        self.tiles["wifi"].show_state(
            on if on or status == "off" else None, current or detail
        )
        self.wifi_title.setText("Доступные сети" if on else detail)
        self.radio.setText("Отключить" if on else "Включить")
        content, layout = block(gap=5)
        if not rows:
            empty = label(
                {
                    "off": "Включи Wi-Fi для поиска сетей.",
                    "missing": "Проверь адаптер и службу NetworkManager.",
                    "blocked": "Проверь аппаратный переключатель и режим полёта.",
                    "unavailable": "Проверь NetworkManager и libnm.",
                    "failed": "Служба NetworkManager недоступна.",
                }.get(status, "Рядом нет видимых сетей. Обнови список."),
                "hint",
            )
            empty.setWordWrap(True)
            layout.addWidget(empty)
            if status in ("failed", "unavailable", "missing"):
                layout.addWidget(
                    button(
                        "Запустить значок сети",
                        lambda: self.launch(["nm-applet", "--indicator"]),
                    )
                )
        if status == "cached":
            layout.addWidget(label("Показаны последние найденные сети.", "hint"))
        for row in rows:
            item = button("", lambda r=row: self.ask_wifi(r), name="network")
            item.setFixedHeight(60)
            item.setSizePolicy(W.QSizePolicy.Policy.Ignored, W.QSizePolicy.Policy.Fixed)
            marker(item, "on", row["active"])
            line = W.QHBoxLayout(item)
            line.setContentsMargins(10, 4, 12, 4)
            mark = label("")
            mark.setPixmap(
                icon("check" if row["active"] else "wifi", self.accent).pixmap(20, 20)
            )
            line.addWidget(mark)
            text, info = block(gap=1)
            name = label("", "field")
            name.setText(
                name.fontMetrics().elidedText(
                    row["name"], Qt.TextElideMode.ElideRight, 238
                )
            )
            info.addWidget(name)
            prefix = (
                "Подключено" if row["active"] else "Сохранена" if row["saved"] else ""
            )
            subtitle = "  ·  ".join(filter(bool, (prefix, AUTH[row["auth"]])))
            info.addWidget(label(subtitle, "hint"))
            line.addWidget(text, 1)
            item.setAccessibleName(f"{row['name']}  {subtitle}")
            line.addWidget(label(f"{row['signal']} %", "amount"))
            layout.addWidget(item)
        layout.addStretch()
        self.scroll.setWidget(content)

    def ask_wifi(self, row):
        if not row["saved"] and row["auth"] == "other" and not row["active"]:
            self.launch(["nm-connection-editor", "--create", "--type", "wifi"])
            return
        if row["saved"] and not row["active"]:
            self.wifi("join", **row)
            return
        self.current, self.power_action = row, None
        self.open_page(self.question)
        self.symbol.setPixmap(icon("wifi", self.accent).pixmap(46, 46))
        self.target.setText(
            self.target.fontMetrics().elidedText(
                row["name"], Qt.TextElideMode.ElideRight, 350
            )
        )
        secret = not row["active"] and row["auth"] in ("wpa-psk", "sae")
        self.password.setVisible(secret)
        if secret:
            self.password.setFocus()
        self.detail.setText(
            "Соединение будет разорвано."
            if row["active"]
            else (
                "Пароль сохранит NetworkManager после подключения."
                if secret
                else "Открытая сеть. Трафик может быть виден другим."
                if row["auth"] == "open"
                else "Сеть с шифрованием OWE без пароля."
            )
        )
        self.accept.setText("Отключиться" if row["active"] else "Подключиться")
        self.accept.setAccessibleName(self.accept.text())
        self.accept.setObjectName("primary")
        self.accept.style().polish(self.accept)

    def confirm(self):
        if self.power_action:
            self.accept.setEnabled(False)

            def done(output):
                self.accept.setEnabled(True)
                if output is None:
                    self.note(
                        "Не удалось завершить сеанс. Проверь права доступа.", True
                    )
                else:
                    self.close()

            self.jobs.run(ACTIONS[self.power_action][1], done)
        elif self.current and not self.wifi_busy:
            password = self.password.text()
            self.password.clear()
            self.wifi(
                "disconnect" if self.current["active"] else "join",
                **self.current,
                password=password,
            )

    def closeEvent(self, event):
        self.password.clear()
        self.jobs.stop()
        super().closeEvent(event)


def start(page="home"):
    app = W.QApplication(sys.argv)
    app.setDesktopFileName("azure-quick")
    app.setApplicationName("azure-quick")
    runtime = os.getenv("XDG_RUNTIME_DIR")
    if runtime:
        # One panel per profile and login session. No user-provided commands.
        path = str(Path(runtime) / f"azure-quick-{e.HOME.name}.sock")
        peer = N.QLocalSocket()
        peer.connectToServer(path)
        if peer.waitForConnected(120):
            peer.write(page.encode())
            peer.waitForBytesWritten(250)
            peer.disconnectFromServer()
            return
        server = N.QLocalServer()
        server.setSocketOptions(N.QLocalServer.SocketOption.UserAccessOption)
        server.removeServer(path)
        if server.listen(path):

            def receive():
                client = server.nextPendingConnection()
                if client.bytesAvailable() or client.waitForReadyRead(150):
                    if bytes(client.readAll()) == b"wifi":
                        panel.open_wifi()
                        panel.raise_()
                        panel.activateWindow()
                    else:
                        panel.close()
                client.deleteLater()

            server.newConnection.connect(receive)
            app.aboutToQuit.connect(server.close)
    panel = Panel(page)
    panel.show()
    app.exec()
