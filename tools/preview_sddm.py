"""Test the actual QML against inert SDDM models and optionally take screenshots."""

import argparse
import os
from pathlib import Path

os.environ.setdefault("QT_QUICK_BACKEND", "software")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt6 import QtCore as C
from PyQt6 import QtGui as G
from PyQt6 import QtQuick
from PyQt6.QtTest import QTest

ROOT = Path(__file__).resolve().parents[1]


class Accounts(G.QStandardItemModel):
    lastIndex = C.pyqtProperty(int, lambda self: 0, constant=True)

    def __init__(self, names):
        super().__init__()
        for name in names:
            self.appendRow(G.QStandardItem(name))

    def roleNames(self):
        return {0: b"name"}


class Demo(C.QObject):
    loginFailed = C.pyqtSignal()
    loginSucceeded = C.pyqtSignal()
    canPowerOff = C.pyqtProperty(bool, lambda self: True, constant=True)
    canReboot = C.pyqtProperty(bool, lambda self: True, constant=True)
    canSuspend = C.pyqtProperty(bool, lambda self: True, constant=True)
    attempts = 0

    @C.pyqtSlot(str, str, int)
    def login(self, _user, _unused, _session):
        self.attempts += 1
        C.QTimer.singleShot(50, self.loginFailed.emit)


def run(dest):
    app = G.QGuiApplication([])
    view = QtQuick.QQuickView()
    view.setResizeMode(QtQuick.QQuickView.ResizeMode.SizeRootObjectToView)
    view.resize(1600, 900)
    backend = Demo()
    models = {
        "sddm": backend,
        "userModel": Accounts(["mays1r", "guest"]),
        "sessionModel": Accounts(["LumenOS", "Niri", "Plasma (Wayland)", "Xfce"]),
        "keyboard": {
            "layouts": [{"shortName": "US"}],
            "currentLayout": 0,
            "enabled": True,
            "capsLock": False,
        },
    }
    for key, value in models.items():
        view.rootContext().setContextProperty(key, value)
    view.setSource(C.QUrl.fromLocalFile(str(ROOT / "sddm/Main.qml")))
    assert view.status() == QtQuick.QQuickView.Status.Ready, view.errors()
    view.show()
    QTest.qWait(300)
    root = view.rootObject()

    def item(name):
        result = root.findChild(QtQuick.QQuickItem, name)
        assert result is not None, name
        return result

    def click(name):
        obj = item(name)
        point = obj.mapToScene(C.QPointF(obj.width() / 2, obj.height() / 2))
        QTest.mouseClick(view, C.Qt.MouseButton.LeftButton, pos=point.toPoint())
        QTest.qWait(230)

    def key(code):
        QTest.keyClick(view, code)
        QTest.qWait(220)

    def shot(name):
        QTest.qWait(200)
        if dest:
            dest.mkdir(parents=True, exist_ok=True)
            assert view.grabWindow().save(str(dest / (name + ".jpg")), "JPG", 93)

    assert root.property("account") == "mays1r"
    assert item("secret").hasActiveFocus()
    shot("tide")
    click("sessions")
    shot("sessions")
    key(C.Qt.Key.Key_Down)
    key(C.Qt.Key.Key_Return)
    assert item("sessions").property("currentIndex") == 1
    click("sessions")
    key(C.Qt.Key.Key_Up)
    key(C.Qt.Key.Key_Return)
    assert item("sessions").property("currentIndex") == 0
    click("users")
    shot("users")
    key(C.Qt.Key.Key_Escape)
    click("swap")
    assert item("login").hasActiveFocus()
    shot("manual")
    click("swap")
    click("power")
    shot("power")
    key(C.Qt.Key.Key_Escape)
    assert item("secret").hasActiveFocus()
    QTest.keyClick(view, C.Qt.Key.Key_A)
    key(C.Qt.Key.Key_Return)
    assert backend.attempts == 1 and root.property("failure")
    assert not item("secret").property("text")
    key(C.Qt.Key.Key_Escape)
    for w, h in [(1920, 1080), (1366, 768), (1024, 600), (800, 480), (480, 800)]:
        view.resize(w, h)
        QTest.qWait(180)
        for name in ["sessions", "secret", "users", "power", "lang"]:
            obj = item(name)
            point = obj.mapToScene(C.QPointF(0, 0))
            assert (
                0 <= point.x() <= w - obj.width() + 1
                and 0 <= point.y() <= h - obj.height() + 1
            ), (name, w, h)
        if w == 1024:
            shot("compact")
        if w == 480:
            shot("portrait")
    models["userModel"].clear()
    QTest.qWait(120)
    assert item("login").isVisible()
    print("QML checks passed")
    view.close()
    view.setSource(C.QUrl())
    app.quit()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--screenshots", type=Path)
    run(parser.parse_args().screenshots)
