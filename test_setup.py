"""Use a disposable session directory and simulated package transactions."""

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import engine


class SessionSelection(unittest.TestCase):
    def test_install_selects_update_preserves(self):
        with (
            tempfile.TemporaryDirectory() as name,
            patch("pathlib.Path.home", return_value=Path(name)),
        ):
            for clone in ("one", "two spaces"):
                root = Path(name) / clone
                root.mkdir()
                (root / "start").touch()
                with patch.object(engine, "ROOT", root):
                    engine.select_session(explicit=True)
                    self.assertEqual(engine.session_link().resolve(), root / "start")
            with patch.object(engine, "ROOT", Path(name) / "one"):
                engine.select_session()
                self.assertEqual(
                    engine.session_link().resolve(), Path(name) / "two spaces/start"
                )


@unittest.skipIf(os.geteuid() == 0, "Installation is restricted to ordinary users")
class Setup(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.entry = self.root / "system/azure-dots.desktop"
        self.runner = self.root / "system/azure-dots-session"
        setup = (engine.ROOT / "setup").read_text()
        setup = setup.replace("/usr/local/bin/azure-dots-session", str(self.runner))
        setup = setup.replace(
            "/usr/share/wayland-sessions/azure-dots.desktop", str(self.entry)
        )
        self.assertNotIn("/usr/share/wayland-sessions", setup)
        self.assertNotIn("/usr/local/bin", setup)
        self.write_script("setup", setup)
        shutil.copytree(engine.ROOT / "session", self.root / "session")
        self.write_script(
            "pacman",
            """#!/bin/bash
if [[ $1 == -T ]]; then
    [[ -f installed ]] && exit 0
    echo 'niri>=26.04'
    echo 'playerctl'
    exit 127
fi
[[ "$*" == '-S --needed niri playerctl' ]] || exit 2
[[ -f cancel ]] && exit 1
touch installed
""",
        )
        self.write_script(
            "sudo",
            """#!/bin/bash
echo "$*" >> calls
case "$1" in
    pacman) exec "$@" ;;
    /usr/bin/install) [[ ${!#} == "$PWD"/system/* ]] && exec "$@" ;;
esac
exit 2
""",
        )
        self.write_script(
            "kitty",
            """#!/bin/bash
echo open >> terminals
shift 4
exec script -qec "$(printf '%q ' "$@")" /dev/null
""",
        )
        self.env = dict(os.environ, PATH=str(self.root) + ":/usr/bin:/bin")

    def write_script(self, name, text):
        file = self.root / name
        file.write_text(text)
        file.chmod(0o755)

    def invoke(self):
        return subprocess.run(
            ["./setup"],
            cwd=self.root,
            env=self.env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=8,
            text=True,
            check=False,
        )

    def test_graphical_install_and_repeat(self):
        result = self.invoke()
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertEqual(
            self.entry.read_bytes(),
            (engine.ROOT / "session/azure-dots.desktop").read_bytes(),
        )
        self.assertTrue(os.access(self.runner, os.X_OK))
        self.assertEqual(self.invoke().returncode, 0)
        self.assertEqual((self.root / "terminals").read_text(), "open\n")
        self.assertEqual(len((self.root / "calls").read_text().splitlines()), 3)

    def test_cancel_leaves_session_untouched(self):
        (self.root / "cancel").touch()
        self.assertNotEqual(self.invoke().returncode, 0)
        self.assertFalse(self.entry.exists())
        self.assertFalse(self.runner.exists())

    def test_invalid_manifest(self):
        (self.root / "session/packages.txt").write_text("--noconfirm\n")
        self.assertNotEqual(self.invoke().returncode, 0)
        self.assertFalse((self.root / "calls").exists())
