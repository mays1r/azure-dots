"""Exercise the actual Qt controls without touching any system services."""

import json
import os
import sys
import unittest
from unittest.mock import patch

from PyQt6.QtTest import QTest

import quick as q

NETWORK = {
    "name": "Квартира",
    "id": "00fe",
    "path": "/mock-ap",
    "auth": "wpa-psk",
    "signal": 81,
    "saved": "",
    "active": False,
}


class QuickTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with patch.dict(os.environ, QT_QPA_PLATFORM="offscreen"):
            cls.app = q.W.QApplication.instance() or q.W.QApplication([])

    def setUp(self):
        self.calls = []
        self.response = "connected"

        def simulate(args, done, data=None, **kwargs):
            self.calls.append((args, data))
            if args == q.WIFI:
                if data["op"] in ("join", "disconnect"):
                    done(json.dumps({"status": self.response}))
                else:
                    done(json.dumps({"status": "ready", "networks": [NETWORK]}))
                return
            done(
                {
                    "bluetoothctl": " Powered: no",
                    "wpctl": "Volume: 0.70 [MUTED]",
                    "makoctl": "default",
                    "brightnessctl": "intel_backlight,backlight,50,25%,200",
                    "powerprofilesctl": "  performance:\n* balanced:\n  power-saver:",
                }.get(args[0], "")
            )

        jobs = patch.object(q.Jobs, "run", side_effect=simulate)
        jobs.start()
        self.addCleanup(jobs.stop)
        with patch.object(q.e, "read", return_value={"animations": False}):
            self.panel = q.Panel("wifi")
        self.panel.show()
        self.addCleanup(self.panel.close)
        self.app.processEvents()
        self.calls.clear()

    def test_wifi_secret_pipe_and_failed_auth(self):
        self.response = "failed"
        self.panel.scroll.findChild(q.W.QPushButton, "network").click()
        self.assertEqual(
            self.panel.password.echoMode(), q.W.QLineEdit.EchoMode.Password
        )
        secret = "проверка пробелов ; $(test)"
        self.panel.password.setText(secret)
        self.panel.accept.click()
        args, data = self.calls[0]
        self.assertEqual(args, q.WIFI)
        self.assertEqual(data["password"], secret)
        self.assertFalse(self.panel.password.text())
        self.assertNotIn(secret, self.panel.message.text())
        self.assertTrue(self.panel.accept.isEnabled())
        self.assertEqual(self.panel.pages.currentWidget(), self.panel.question)
        self.panel.password.setText("не отправлять")
        QTest.keyClick(self.panel, q.Qt.Key.Key_Escape)
        self.assertFalse(self.panel.password.text())
        self.assertEqual(self.panel.pages.currentWidget(), self.panel.networks)

    def test_saved_and_open(self):
        self.panel.ask_wifi(NETWORK | {"saved": "id"})
        self.assertEqual(self.calls[0][1]["saved"], "id")
        self.assertNotIn("password", self.calls[0][1])
        self.calls.clear()
        self.panel.ask_wifi(NETWORK | {"auth": "open"})
        self.assertFalse(self.panel.password.isVisible())
        self.assertEqual(self.calls, [])
        self.panel.accept.click()
        self.assertEqual(self.calls[0][1]["op"], "join")
        self.assertEqual(self.panel.pages.currentWidget(), self.panel.networks)

    def test_unsupported_security_uses_editor(self):
        with patch.object(self.panel, "launch") as launch:
            self.panel.ask_wifi(NETWORK | {"auth": "other"})
        self.assertEqual(launch.call_args.args[0][0], "nm-connection-editor")

    def test_tiles_levels_and_unavailable(self):
        p = self.panel
        p.go_back()
        self.assertEqual(p.levels["sun"].slider.value(), 25)
        self.assertEqual(p.levels["mic"].slider.value(), 70)
        self.assertFalse(p.bt_on)
        p.tiles["bt"].action.click()
        p.tiles["power"].action.click()
        p.tiles["quiet"].action.click()
        p.levels["mic"].symbol.click()
        p.levels["volume"].slider.setValue(43)
        QTest.qWait(150)
        args = [cmd for cmd, _ in self.calls]
        self.assertIn(["bluetoothctl", "power", "on"], args)
        self.assertIn(["powerprofilesctl", "set", "power-saver"], args)
        self.assertIn(["makoctl", "mode", "-t", "do-not-disturb"], args)
        self.assertIn(["wpctl", "set-mute", "@DEFAULT_AUDIO_SOURCE@", "toggle"], args)
        self.assertIn(["wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", "43%"], args)
        p.show_wifi("unavailable", [])
        p.set_busy(False)
        self.assertFalse(p.radio.isEnabled())
        self.assertFalse(p.tiles["wifi"].action.isEnabled())

    def test_power_actions_need_confirmation(self):
        self.panel.go_back()
        for action in q.ACTIONS:
            self.panel.ask_power(action)
            self.assertEqual(self.calls, [])
            self.panel.go_back()
            self.assertEqual(self.calls, [])
        self.panel.ask_power("power")
        self.panel.accept.click()
        self.assertEqual(self.calls, [(["systemctl", "poweroff"], None)])

    def test_async_job_timeout_and_pipe(self):
        jobs = q.Jobs(self.panel)
        values = []
        # Real harmless subprocesses for the Qt signal paths.
        with patch.object(q.Jobs, "run", self.real_run):
            jobs.run(
                [sys.executable, "-c", "import sys; print(sys.stdin.read())"],
                values.append,
                {"a": 1},
            )
            jobs.run(
                [sys.executable, "-c", "import time; time.sleep(8)"],
                values.append,
                timeout=80,
            )
            jobs.run(["/does-not-exist/lumen"], values.append)
            for _ in range(100):
                if len(values) == 3:
                    break
                QTest.qWait(20)
        self.assertCountEqual(values, [json.dumps({"a": 1}), None, None])

    real_run = staticmethod(q.Jobs.run)

    def test_merge_by_ssid_and_security(self):
        candidates = [
            NETWORK.copy(),
            NETWORK | {"auth": "open", "signal": 100},
            NETWORK | {"signal": 10, "active": True, "name": "Строка\n\u202e"},
        ]
        rows = list(q.unique_networks(candidates))
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["name"], "Строка��")
        self.assertTrue(rows[0]["active"])
        self.assertEqual(rows[1]["auth"], "open")
