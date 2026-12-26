"""Optional libnm integration checks. Run python quick_wifi_check.py with
python-dbusmock, python-dbus and dbus-daemon. This uses a private test bus.
"""

import json
import subprocess
import sys
import unittest
from pathlib import Path

import dbus
import dbusmock
from dbusmock.templates.networkmanager import (
    CSETTINGS_IFACE,
    DEVICE_IFACE,
    MANAGER_IFACE,
    MANAGER_OBJ,
    WIRELESS_DEVICE_IFACE,
)

HELPER = Path(__file__).with_name("quick_wifi.py")


def request(op, **args):
    return json.loads(
        subprocess.check_output(
            [sys.executable, str(HELPER)],
            input=json.dumps({"op": op, **args}),
            text=True,
            timeout=15,
        )
    )


class Wifi(dbusmock.DBusTestCase):
    @classmethod
    def setUpClass(cls):
        cls.start_system_bus()
        cls.bus = cls.get_dbus(True)

    def setUp(self):
        server, instance = self.spawn_server_template(
            "networkmanager", {"Version": "1.58.1"}, stdout=subprocess.DEVNULL
        )
        self.addCleanup(server.wait)
        self.addCleanup(server.terminate)
        model = dbus.Interface(instance, dbusmock.MOCK_IFACE)
        manager = self.mock(MANAGER_OBJ)
        device = model.AddWiFiDevice("MockWiFi", "wlp1s0", 30)
        self.adapter = self.mock(device)
        model.AddAccessPoint(
            device, "MockAP", "Lumen", "00:14:21:A0:B2:C3", 2, 2425, 5400, 89, 256
        )
        model.AddAccessPoint(
            device, "MockOpen", "Cafe", "00:14:21:A0:B2:C4", 2, 2460, 5400, 45, 0
        )
        model.AddAccessPoint(
            device,
            "MockUnicode",
            "Дом : квартира",
            "00:14:21:A0:B2:C5",
            2,
            2460,
            5400,
            78,
            256,
        )
        # Extend python-dbusmock's legacy add method with the v2 contract.
        manager.AddMethod(
            MANAGER_IFACE,
            "AddAndActivateConnection2",
            "a{sa{sv}}ooa{sv}",
            "ooa{sv}",
            f"""assert args[3]["persist"] == "volatile"
assert args[0]["connection"]["permissions"]
assert args[0]["802-11-wireless-security"]["psk"] == "testphrase"
con, active = self.add_and_activate_connection(self, args[0], args[1], args[2])
objects[con].AddMethod("{CSETTINGS_IFACE}", "Save", "", "", "")
objects[args[1]].AddProperty("{WIRELESS_DEVICE_IFACE}", "ActiveAccessPoint", args[2])
ret = (con, active, {{}})""",
        )
        self.adapter.AddMethod(DEVICE_IFACE, "Disconnect", "", "", "")

    def mock(self, path):
        return dbus.Interface(
            self.bus.get_object(MANAGER_IFACE, path), dbusmock.MOCK_IFACE
        )

    def test_wifi(self):
        rows = {row["name"]: row for row in request("list")["networks"]}
        self.assertEqual(rows["Cafe"]["auth"], "open")
        self.assertEqual(rows["Дом : квартира"]["auth"], "wpa-psk")
        row = rows["Lumen"]
        self.assertEqual(
            request("join", **(row | {"id": "00"}), password="testphrase")["status"],
            "stale",
        )
        self.assertEqual(request("join", **row, password="bad")["status"], "invalid")
        self.assertEqual(
            request("join", **row, password="testphrase")["status"], "connected"
        )
        saved = next(r for r in request("list")["networks"] if r["name"] == "Lumen")
        self.assertTrue(saved["saved"])
        self.assertTrue(saved["active"])
        self.assertEqual(request("disconnect", **saved)["status"], "disconnected")
        self.assertEqual(request("join", **saved)["status"], "connected")

    def test_scan_timeout_uses_cache(self):
        self.assertEqual(request("scan")["status"], "cached")


if __name__ == "__main__":
    unittest.main()
