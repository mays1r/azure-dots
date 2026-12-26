"""Use a disposable session directory and simulated package transactions."""

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import engine
from session import selection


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
        self.entry = self.root / "system/lumenos.desktop"
        self.runner = self.root / "system/lumenos-session"
        setup = (engine.ROOT / "setup").read_text()
        setup = setup.replace("/usr/local/bin/lumenos-session", str(self.runner))
        setup = setup.replace(
            "/usr/share/wayland-sessions/lumenos.desktop", str(self.entry)
        )
        self.assertNotIn("/usr/share/wayland-sessions", setup)
        self.assertNotIn("/usr/local/bin", setup)
        setup = setup.replace("/proc/cpuinfo", str(self.root / "cpuinfo"))
        setup = setup.replace("/sys/class/drm", str(self.root / "drm"))
        self.write_script("setup", setup)
        (self.root / "cpuinfo").write_text("vendor_id : GenuineIntel")
        vendor = self.root / "drm/card1/device/vendor"
        vendor.parent.mkdir(parents=True)
        vendor.write_text("0x8086")
        for command in ["install", "update", "Установить LumenOS.sh"]:
            shutil.copy2(engine.ROOT / command, self.root / command)
        shutil.copytree(engine.ROOT / "session", self.root / "session")
        self.write_script(
            "pacman",
            """#!/bin/bash
echo "$*" >> queries
case "$1" in
    -Qq) [[ ! -e packages ]] || cat packages; exit 0 ;;
    -Si) [[ "$2" == octopi ]]; exit $? ;;
    -Sp) [[ ! -f conflict ]] || exit 1; echo 'niri'; echo 'playerctl'; exit 0 ;;
esac
if [[ $1 == -T ]]; then
    [[ $2 != org.freedesktop.secrets ]] || exit 127
    [[ -f installed ]] && exit 0
    echo 'niri>=26.04'
    echo 'playerctl'
    exit 127
fi
[[ "$*" == '-S --needed niri playerctl' || "$*" == '-S --needed --noconfirm niri playerctl' ]] || exit 2
[[ -f cancel ]] && exit 1
touch installed
""",
        )
        self.write_script(
            "sudo",
            """#!/bin/bash
echo "$*" >> calls
case "$1" in
    /usr/bin/pacman) shift; exec ./pacman "$@" ;;
    /usr/bin/systemctl) shift; exec ./systemctl "$@" ;;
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
        self.write_script(
            "pkexec",
            """#!/bin/bash
[[ $1 == --disable-internal-agent ]] || exit 2
shift
exec ./sudo "$@"
""",
        )
        self.write_script(
            "zenity",
            """#!/bin/bash
echo "$*" >> dialogs
[[ ! -e decline ]]
""",
        )
        self.write_script(
            "systemctl",
            """#!/bin/bash
echo "$*" >> units
[[ $1 == --user ]] && shift
case $1 in
    is-enabled)
        [[ $2 != --quiet ]] || exit 1
        if [[ $2 == pipewire-pulse.socket ]]; then
            echo masked
        else
            echo disabled
        fi
        exit 1 ;;
    is-active)
        [[ $3 == systemd-networkd.service && -f existing ]] ;;
    enable) exit 0 ;;
    *) exit 2 ;;
esac
""",
        )
        self.env = {
            "PATH": str(self.root) + ":/usr/bin:/bin",
            "HOME": str(self.root),
            "LC_ALL": "C.UTF-8",
        }

    def write_script(self, name, text):
        file = self.root / name
        file.write_text(text)
        file.chmod(0o755)

    def invoke(self, *args, command="./setup", gui=False):
        return subprocess.run(
            [command, *args],
            cwd=self.root,
            env=self.env | ({"WAYLAND_DISPLAY": "test"} if gui else {}),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=8,
            text=True,
            check=False,
        )

    def test_terminal_fallback_and_repeat(self):
        result = self.invoke()
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertEqual(
            self.entry.read_bytes(),
            (engine.ROOT / "session/lumenos.desktop").read_bytes(),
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

    def test_graphical_mode(self):
        result = self.invoke(gui=True)
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertFalse((self.root / "terminals").exists())
        calls = (self.root / "calls").read_text().splitlines()
        self.assertEqual(
            calls[0], "/usr/bin/pacman -S --needed --noconfirm niri playerctl"
        )
        self.assertEqual(len(calls), 3)
        self.assertIn("--question", (self.root / "dialogs").read_text())

    def test_graphical_cancel(self):
        (self.root / "decline").touch()
        self.assertNotEqual(self.invoke(gui=True).returncode, 0)
        self.assertFalse(self.runner.exists())
        self.assertFalse((self.root / "calls").exists())

    def test_full_gui_install_and_rollback(self):
        self.write_script("fuzzel", "#!/bin/bash\nexit 0\n")
        self.write_script("start", "#!/bin/bash\nexit 0\n")
        self.write_script(
            "azure",
            """#!/bin/bash
mkdir -p "$HOME/.local/share/lumenos"
ln -sfn "$PWD/start" "$HOME/.local/share/lumenos/sddm-start"
""",
        )
        (self.root / "engine.py").write_text(
            """from pathlib import Path
HOME=Path.home()
def session_link():
    return HOME / ".local/share/lumenos/sddm-start"
def atomic(path, text):
    path.write_text(text)
"""
        )
        install = self.root / "install"
        install.write_text(
            "\n".join(
                line
                for line in install.read_text().splitlines()
                if not line.startswith("/usr/bin/python3 -I -c ")
            )
            + "\n"
        )
        link = self.root / ".local/share/lumenos/sddm-start"
        result = self.invoke(command="./Установить LumenOS.sh", gui=True)
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertEqual(link.resolve(), self.root / "start")
        self.assertIn("Готово.", (self.root / "dialogs").read_text())
        result = self.invoke("--revert", command="./install", gui=True)
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertFalse(link.is_symlink())

    def test_unavailable_packages_do_not_request_root(self):
        (self.root / "conflict").touch()
        result = self.invoke()
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse((self.root / "calls").exists())

    def test_check_includes_intel_and_cachyos_only_when_available(self):
        result = self.invoke("--check", command="./install")
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertFalse((self.root / "calls").exists())
        self.assertFalse(self.entry.exists())
        requirements = (self.root / "queries").read_text().splitlines()
        plan = next(line for line in requirements if line.startswith("-T git"))
        for package in (
            "octopi",
            "power-profiles-daemon",
            "intel-ucode",
            "sof-firmware",
            "linux-firmware-intel",
            "intel-media-driver",
            "vulkan-intel",
            "libva-utils",
            "vulkan-tools",
            "gnome-keyring",
        ):
            self.assertIn(package, plan.split())
        (self.root / "queries").write_text("")
        (self.root / "packages").write_text("tlp\n")
        (self.root / "cpuinfo").write_text("vendor_id : AuthenticAMD")
        (self.root / "drm/card1/device/vendor").write_text("0x1002")
        result = self.invoke("--check", command="./install")
        self.assertEqual(result.returncode, 0, result.stdout)
        queries = (self.root / "queries").read_text()
        for package in ("power-profiles-daemon", "intel-ucode", "vulkan-intel"):
            self.assertNotIn(package, queries)

    def test_no_conflicting_audio_switch(self):
        (self.root / "packages").write_text("pulseaudio\n")
        self.assertNotEqual(self.invoke().returncode, 0)
        self.assertFalse((self.root / "calls").exists())

    def test_existing_file_or_link_stops_before_install(self):
        self.entry.parent.mkdir()
        self.entry.write_text("custom desktop")
        self.assertNotEqual(self.invoke().returncode, 0)
        self.assertEqual(self.entry.read_text(), "custom desktop")
        self.entry.unlink()
        self.entry.symlink_to(self.root / "unmanaged")
        self.assertNotEqual(self.invoke().returncode, 0)
        self.assertTrue(self.entry.is_symlink())
        self.assertFalse((self.root / "calls").exists())

    def test_network_conflict_and_masked_socket_are_preserved(self):
        (self.root / "existing").touch()
        result = self.invoke(command="./session/services.sh", gui=True)
        self.assertEqual(result.returncode, 0, result.stdout)
        calls = (self.root / "calls").read_text()
        self.assertIn("enable --now bluetooth.service", calls)
        self.assertNotIn("NetworkManager.service", calls)
        units = (self.root / "units").read_text()
        actions = [u for u in units.splitlines() if "enable --now" in u]
        self.assertIn(
            "--user enable --now pipewire.socket wireplumber.service", actions
        )
        self.assertNotIn("pipewire-pulse.socket", " ".join(actions))
        self.assertNotIn("restart", units)

    def test_network_and_services_require_consent(self):
        (self.root / "decline").touch()
        result = self.invoke(command="./session/services.sh", gui=True)
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertNotIn("enable --now", (self.root / "units").read_text())
        self.assertFalse((self.root / "calls").exists())

    def test_update_archive_preserves_files(self):
        result = self.invoke(command="./update")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("из архива", result.stdout)
        self.assertFalse((self.root / "calls").exists())

    def test_channel_and_git_origin(self):
        (self.root / ".git").mkdir()
        self.write_script("gh", "#!/bin/bash\nexit 1\n")
        self.write_script(
            "git",
            """#!/bin/bash
case "$1" in
    remote) echo "https://github.com/$ORIGIN.git" ;;
    branch) echo "$BRANCH" ;;
    status) exit 0 ;;
    fetch) echo "$*" > fetch; exit 1 ;;
    *) exit 2 ;;
esac
""",
        )
        for origin, branch, valid in [
            ("mays1r/azure-dots", "main", False),
            ("mays1r/azure-dots", "lumen", True),
            ("mays1r/LumenOS", "lumen", False),
            ("mays1r/LumenOS", "main", True),
            ("someone/LumenOS", "main", False),
        ]:
            self.env.update(ORIGIN=origin, BRANCH=branch)
            self.assertNotEqual(self.invoke(command="./update").returncode, 0)
            fetch = self.root / "fetch"
            self.assertEqual(fetch.exists(), valid)
            if valid:
                self.assertEqual(
                    fetch.read_text().strip(), f"fetch origin refs/heads/{branch}"
                )
                fetch.unlink()


class Revert(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="lumen test ")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.previous = self.root / "old/start"
        self.target = self.root / "new/start"
        for file in (self.previous, self.target):
            file.parent.mkdir()
            file.touch(mode=0o755)
        self.link = self.root / "sddm-start"
        self.link.symlink_to(self.previous)
        patches = (
            patch.object(engine, "session_link", return_value=self.link),
            patch.object(engine, "HOME", self.root / "profile"),
            patch.object(selection, "ROOT", self.target.parent),
            patch.object(engine, "ROOT", self.target.parent),
        )
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

    def test_install_twice_then_restore(self):
        with patch(
            "subprocess.run", side_effect=lambda *a, **k: engine.select_session(True)
        ):
            selection.select("install")
            selection.select("install")
        self.assertEqual(self.link.resolve(), self.target)
        selection.select("revert")
        self.assertEqual(self.link.resolve(), self.previous)
        with self.assertRaises(RuntimeError):
            selection.select("revert")

    def test_switch_failure_rolls_back(self):
        def failed(*args, **kwargs):
            engine.select_session(True)
            raise RuntimeError("failed")

        with (
            patch("subprocess.run", side_effect=failed),
            self.assertRaises(RuntimeError),
        ):
            selection.select("install")
        self.assertEqual(self.link.resolve(), self.previous)

    def test_previous_clone_missing(self):
        with patch(
            "subprocess.run", side_effect=lambda *a, **k: engine.select_session(True)
        ):
            selection.select("install")
        self.previous.unlink()
        with self.assertRaises(RuntimeError):
            selection.select("revert")
        self.assertEqual(self.link.resolve(), self.target)
