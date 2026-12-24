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

    def test_matrix(self):
        for edge in e.EDGES:
            for intel in (False, True):
                p = e.DEFAULT | {
                    "edge": edge,
                    "intel": intel,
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
                self.assertEqual(p, e.read())

    def test_reject_before_write(self):
        e.apply(e.DEFAULT, install=True)
        with self.assertRaises(RuntimeError):
            e.apply(e.DEFAULT | {"size": -200})
        self.assertEqual(e.DEFAULT, e.read())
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

    def test_match(self):
        with patch("engine.hardware", return_value=("Intel Core i3-1215U", ["card0"])):
            self.assertTrue(e.read()["intel"])
        with patch("engine.hardware", return_value=("Intel Core i3-1215U", [])):
            self.assertFalse(e.read()["intel"])


if __name__ == "__main__":
    unittest.main()
