"""Exercise file installation in a private directory. Never call sudo or SDDM."""

import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import tide


class ThemeTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        themes = root / "themes"

        def local(*args):
            self.assertIn(args[0], ("/usr/bin/install", "/usr/bin/unlink"))
            for arg in args[1:]:
                if not str(arg).startswith("-"):
                    self.assertTrue(
                        Path(arg).is_relative_to(root)
                        or Path(arg).parent == tide.SOURCE
                    )
            subprocess.run(args, check=True)

        files = patch.multiple(
            tide,
            THEMES=themes,
            TARGET=themes / "azure-tide",
            MAIN=root / "sddm.conf",
            DROP=root / "sddm.conf.d/zz-azure-tide.conf",
            VENDOR=root / "vendor",
            privileged=local,
            preview=list,
        )
        files.start()
        self.addCleanup(files.stop)
        tty = patch("sys.stdin.isatty", return_value=True)
        tty.start()
        self.addCleanup(tty.stop)
        tide.DROP.parent.mkdir()
        self.existing = tide.DROP.parent / "kde_settings.conf"
        self.existing.write_text("[Theme]\nCurrent=breeze\n")

    def test_enable_sync_disable(self):
        tide.change("sync")
        self.assertFalse(tide.DROP.exists())
        tide.change("enable")
        self.assertTrue(tide.enabled())
        with patch.object(tide, "privileged") as admin:
            tide.change("sync")
            admin.assert_not_called()
        (tide.TARGET / "Main.qml").write_text("old")
        tide.change("sync")
        for name in tide.FILES:
            self.assertTrue(tide.same(tide.SOURCE / name, tide.TARGET / name))
        tide.change("disable")
        self.assertFalse(tide.DROP.exists())
        self.assertEqual(self.existing.read_text(), "[Theme]\nCurrent=breeze\n")

    def test_conflict(self):
        tide.MAIN.write_text("[Theme]\nCurrent=another-theme\n")
        with self.assertRaises(RuntimeError):
            tide.change("enable")
        self.assertFalse(tide.DROP.exists())

    def test_preserve_custom_file(self):
        tide.DROP.write_text("[Theme]\nCurrent=custom\n")
        for action in ("enable", "disable"):
            with self.assertRaises(RuntimeError):
                tide.change(action)
        self.assertEqual(tide.DROP.read_text(), "[Theme]\nCurrent=custom\n")

    def test_failed_copy(self):
        with (
            patch.object(tide, "privileged", side_effect=OSError("copy failed")),
            self.assertRaises(OSError),
        ):
            tide.change("enable")
        self.assertFalse(tide.DROP.exists())
