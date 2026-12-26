"""Exercise real niri validation without touching a user's profile."""

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import engine as e


class TestAzure(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="azure test ")
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        conf = self.base / "config"
        home = conf / "azure"
        patcher = patch.multiple(
            e,
            HOME=home,
            CONF=conf,
            DATA=self.base / "share/azure",
            NIRI=conf / "niri/config.kdl",
            ENTRY=f'include "{home}/desktop.kdl"\n',
        )
        patcher.start()
        self.addCleanup(patcher.stop)
        conf.mkdir()

    @patch("engine.hardware", return_value=("Intel Core i5", ["card0"]))
    def test_matrix(self, _hardware):
        for edge in e.EDGES:
            for intel in (False, True):
                p = e.DEFAULT | {
                    "edge": edge,
                    "intel": intel,
                    "profile_mode": "intel" if intel else "standard",
                    "blur": not intel,
                    "natural": False,
                    "hide": False,
                    "outputs": {"eDP-1": ["1920x1080@59.940", "1.25"]},
                }
                e.apply(p, install=True)
                e.run("niri", "validate", "-c", str(e.NIRI))
                bar = json.loads((e.HOME / "waybar.json").read_text())
                self.assertEqual(edge, bar["position"])
                self.assertIn("width" if edge in ("left", "right") else "height", bar)
                self.assertEqual(e.resolve(p), e.read())

    def test_reject_before_write(self):
        e.apply(e.DEFAULT, install=True)
        with self.assertRaises(RuntimeError):
            e.apply(e.DEFAULT | {"size": -200})
        self.assertEqual(e.resolve(e.DEFAULT), e.read())
        e.NIRI.write_text("// edited")
        with self.assertRaises(RuntimeError):
            e.restore()
        self.assertEqual(e.NIRI.read_text(), "// edited")

    def test_restore(self):
        e.NIRI.parent.mkdir()
        e.NIRI.write_text("// initial")
        e.apply(e.DEFAULT, install=True)
        e.apply(e.DEFAULT | {"edge": "bottom"}, install=True)
        e.restore()
        self.assertEqual(e.NIRI.read_text(), "// initial")

    def test_symlink(self):
        e.NIRI.parent.mkdir()
        original = self.base / "real"
        original.write_text("// my file")
        e.NIRI.symlink_to(original)
        e.apply(e.DEFAULT, install=True)
        e.restore()
        self.assertEqual(os.readlink(e.NIRI), str(original))
        self.assertEqual(original.read_text(), "// my file")

    def test_directory_symlink(self):
        original = self.base / "my-dots"
        original.mkdir()
        e.NIRI.parent.symlink_to(original)
        e.apply(e.DEFAULT, install=True)
        e.restore()
        self.assertEqual(e.NIRI.parent.resolve(), original)
        self.assertFalse(list(original.iterdir()))

    def test_isolated_install(self):
        e.NIRI.parent.mkdir()
        e.NIRI.write_text("// other")
        e.apply(e.DEFAULT, isolated=True)
        self.assertTrue(e.installed())
        e.apply(e.read() | {"size": 30})
        self.assertEqual(e.NIRI.read_text(), "// other")
        self.assertFalse(
            (e.DATA.parent / "applications/azure-settings.desktop").exists()
        )
        self.assertNotEqual(
            e.instance_dir(self.base / "clone1", e.CONF),
            e.instance_dir(self.base / "clone2", e.CONF),
        )
        with self.assertRaises(RuntimeError):
            e.restore()

    def test_legacy_instance(self):
        root = self.base / "clone"
        e.HOME.mkdir()
        (e.HOME / "desktop.kdl").write_text(
            f'spawn-at-startup "{root}/azure" "session"\n'
        )
        self.assertEqual(e.instance_dir(root, e.HOME), e.HOME)
        self.assertNotEqual(e.instance_dir(self.base / "b", e.HOME), e.HOME)

    def test_nimb(self):
        for edge in e.EDGES:
            e.apply(e.DEFAULT | {"edge": edge, "nimb": True}, isolated=True)
            self.assertTrue(e.read()["nimb"])
            expected = "bottom" if edge == "top" else "top"
            self.assertEqual(e.read()["nimb_edge"], expected)
            for nimb_side in ("top", "bottom"):
                e.apply(e.read() | {"nimb_side": nimb_side})
                self.assertEqual(e.read()["nimb_edge"], nimb_side)
            e.apply(e.read() | {"nimb": False})
            self.assertFalse(e.read()["nimb"])

    def test_input(self):
        p = e.DEFAULT | {
            "layout": "us,ru,ua",
            "alt_shift": True,
            "numlock": True,
            "focus_mouse": True,
            "flat": True,
            "left_handed": True,
            "mouse_natural": True,
            "scroll": 1.3,
            "speed": 0.1,
            "pad_speed": -0.5,
            "animations": False,
            "dwt": False,
            "repeat_delay": 380,
            "tap": False,
        }
        e.apply(p, isolated=True)
        output = (e.HOME / "desktop.kdl").read_text()
        for text in [
            'layout "us,ru,ua"',
            "accel-speed -0.5",
            "accel-speed 0.1",
            "repeat-delay 380",
            "left-handed",
        ]:
            self.assertIn(text, output)
        with self.assertRaises(ValueError):
            e.apply(p | {"layout": "!bad"})
        self.assertEqual(output, (e.HOME / "desktop.kdl").read_text())

    def test_auto_hardware_change(self):
        with patch("engine.hardware", return_value=("Intel Core Ultra", ["card1"])):
            e.apply(e.DEFAULT, isolated=True)
            self.assertTrue(e.read()["intel"])
            self.assertFalse(
                e.resolve(e.read() | {"profile_mode": "standard"})["intel"]
            )
        with patch("engine.hardware", return_value=("Other CPU", [])):
            self.assertFalse(e.read()["intel"])
            self.assertFalse(e.resolve(e.read() | {"profile_mode": "intel"})["intel"])

    def test_browser_list(self):
        import apps

        directory = e.DATA.parent / "applications"
        directory.mkdir(parents=True)
        exe = "[Desktop Entry]\nType=Application\nName=Azure test\nMimeType=x-scheme-handler/https;\n"
        (directory / "visible.desktop").write_text(exe)
        (directory / "hidden.desktop").write_text(exe + "Hidden=true\n")
        (directory / "editor.desktop").write_text(
            "[Desktop Entry]\nType=Application\nName=Editor\n"
        )
        with patch.dict(os.environ, {"XDG_DATA_DIRS": str(self.base / "system")}):
            self.assertEqual(apps.browsers(), {"visible.desktop": "Azure test"})

    def test_match(self):
        with patch("engine.hardware", return_value=("Intel Core i3-1215U", ["card0"])):
            self.assertTrue(e.read()["intel"])
        with patch("engine.hardware", return_value=("Intel Core i3-1215U", [])):
            self.assertFalse(e.read()["intel"])


if __name__ == "__main__":
    unittest.main()
