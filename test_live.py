"""Offline checks for installer integration and the signed package manifest."""

import base64
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from urllib.parse import urlsplit

from live import boot, fetch, guard, online

try:
    from live import configure
except ModuleNotFoundError as error:
    if error.name != "yaml":
        raise
    configure = None

ROOT = Path(__file__).resolve().parent


def profile():
    return {
        "instances": [
            {
                "id": "desktop",
                "module": "packagechooser",
                "config": "packagechooser_desktop.conf",
            },
            {"id": "online", "module": "welcome", "config": "welcome_online.conf"},
        ],
        "sequence": [
            {
                "show": [
                    "welcome@online",
                    "packagechooser@desktop",
                    "netinstall",
                    "users",
                    "summary",
                ]
            },
            {
                "exec": [
                    "mount",
                    "pacstrap",
                    "packages@online",
                    "users",
                    "displaymanager",
                    "gucc@btrfs_snapshot",
                    "shellprocess@cleanup_calamares",
                    "umount",
                ]
            },
        ],
    }


@unittest.skipIf(configure is None, "Install python-yaml for Calamares profiles")
class Installer(unittest.TestCase):
    def compose(self, settings, cpu=True, gpu=True):
        return configure.compose(
            settings,
            {"method": "netinstall-select", "items": [{"id": "KDE"}, {"id": "Niri"}]},
            {},
            [
                {"name": "Base"},
                {"name": "Niri", "packages": ["cachyos-niri-noctalia"]},
                {"name": "KDE"},
            ],
            (ROOT / "session/packages.txt").read_text().splitlines(),
            cpu,
            gpu,
            {
                "requirements": {"required": ["ram", "internet"]},
                "geoip": {"style": "xml"},
            },
        )

    def test_supported_ordering(self):
        for early_users in (True, False):
            source = profile()
            steps = source["sequence"][1]["exec"]
            if early_users:
                steps[2:4] = ["users", "packages@online"]
            out = self.compose(source)
            self.assertLess(
                steps.index("displaymanager"), steps.index("shellprocess@lumen")
            )
            self.assertLess(
                steps.index("shellprocess@lumen"), steps.index("gucc@btrfs_snapshot")
            )
            self.assertTrue(out["settings.conf"]["prompt-install"])
            self.assertEqual(
                out["modules/lumen-deploy.conf"]["script"],
                ['/usr/local/lib/lumen-live/deploy "${ROOT}"'],
            )
            self.assertEqual(
                out["modules/lumen-net.conf"]["groupsUrl"],
                ["file:///etc/calamares/modules/lumen-packages.yaml"],
            )
            self.assertNotIn("geoip", out["modules/lumen-welcome.conf"])
            self.assertIn(
                "internet",
                out["modules/lumen-welcome.conf"]["requirements"]["required"],
            )
            self.assertEqual(
                out["modules/lumen-desktop.conf"]["items"][0]["id"], "Niri"
            )

    def test_packages(self):
        for cpu, gpu in [(True, True), (True, False), (False, True), (False, False)]:
            out = self.compose(profile(), cpu, gpu)
            group = out["modules/lumen-packages.yaml"][1]
            packages = group["packages"]
            self.assertEqual(len(packages), len(set(packages)))
            self.assertTrue(group["critical"] and group["selected"])
            for pkg in (
                "sddm",
                "niri",
                "waybar",
                "mpv",
                "networkmanager",
                "bluez",
                "pipewire",
                "git",
                "python-gobject",
            ):
                self.assertIn(pkg, packages)
            self.assertNotIn("cachyos-niri-noctalia", packages)
            self.assertEqual(cpu, "intel-ucode" in packages)
            self.assertEqual(gpu, "intel-media-driver" in packages)

    def test_refuse_ambiguous_install(self):
        for step in (
            "mount",
            "pacstrap",
            "users",
            "packages@online",
            "displaymanager",
            "umount",
        ):
            for duplicate in (True, False):
                s = profile()
                plan = s["sequence"][1]["exec"]
                if duplicate:
                    plan.append(step)
                else:
                    plan.remove(step)
                with (
                    self.subTest(step=step, duplicate=duplicate),
                    self.assertRaises(ValueError),
                ):
                    self.compose(s)
        s = profile()
        plan = s["sequence"][1]["exec"]
        plan.insert(0, plan.pop(plan.index("gucc@btrfs_snapshot")))
        with self.assertRaises(ValueError):
            self.compose(s)
        s = profile()
        self.compose(s)
        with self.assertRaises(ValueError):
            self.compose(s)


class Live(unittest.TestCase):
    def test_preflight(self):
        src = """main() {
    sudo rm -rf /etc/pacman.d/gnupg
    sudo pacman -Sy archlinux-keyring
    sudo cp "/usr/share/calamares/settings_${mode}.conf" /etc/calamares/settings.conf
    exec pkexec-wrapper calamares -D6 >> "$log"
}"""
        out = online.launcher(src)
        self.assertNotIn("sudo rm", out)
        self.assertIn("archlinux-keyring || exit 69", out)
        self.assertIn("QT_QPA_PLATFORM=wayland", out)
        self.assertLess(
            out.index("/lumen-live/configure"), out.index("/usr/bin/calamares")
        )
        with self.assertRaises(ValueError):
            online.launcher(src + src)
        with self.assertRaises(ValueError):
            online.launcher("exec pkexec-wrapper calamares")

    def test_boot(self):
        source = """# Welcome Text
Original title
# Menu entries
menuentry "CachyOS" --id 'cachyos' {
 linux /kernel copytoram=auto
}
menuentry "CachyOS LTS Kernel" {
 linux /lts copytoram=auto
}
menuentry "Legacy" {
 linux /kernel nomodeset nvme_load=yes
}"""
        menu = boot.menu(source, True)
        self.assertEqual(menu.count("lumen.plasma=1"), 2)
        self.assertEqual(menu.count("Запустить LumenOS"), 1)
        self.assertNotIn("copytoram=auto", menu)
        self.assertIn("ядро LTS", menu)

    def test_wait_for_graphics(self):
        delayed = Mock(
            side_effect=[
                "{}",
                '{"output":{"logical":null}}',
                json.dumps({"output": {"logical": {"width": 1920}}}),
            ]
        )
        snooze = Mock()
        self.assertTrue(guard.check(delayed, snooze))
        self.assertEqual(snooze.call_count, 2)
        self.assertFalse(guard.check(Mock(return_value="{}"), Mock()))
        self.assertTrue(guard.check(Mock(side_effect=OSError()), Mock()))

    def test_lock_file(self):
        seen = set()
        for line in (ROOT / "live/packages.lock").read_text().splitlines():
            name, version, digest, url, length, sig = line.split()
            self.assertNotIn(name, seen)
            seen.add(name)
            self.assertTrue(version)
            self.assertRegex(digest, r"^[0-9a-f]{64}$")
            source = urlsplit(url)
            self.assertEqual(source.scheme, "https")
            self.assertIn(source.hostname, fetch.VALID_HOSTS)
            self.assertGreater(int(length), 0)
            self.assertGreater(len(base64.b64decode(sig, validate=True)), 32)
        self.assertTrue({"niri", "waybar", "kitty", "mpv"}.issubset(seen))

    def test_corrupt_cache(self):
        with tempfile.TemporaryDirectory() as directory:
            f = Path(directory) / "sample.pkg.tar.zst"
            sha = hashlib.sha256(b"correct").hexdigest()
            f.write_bytes(b"corrupt")
            self.assertFalse(fetch.checked(f, sha, 7))
            f.write_bytes(b"correct")
            self.assertTrue(fetch.checked(f, sha, 7))
            with (
                patch("live.fetch.subprocess.run") as run,
                self.assertRaises(RuntimeError),
            ):
                fetch.package(
                    "p 1 "
                    + sha
                    + " https://archive.archlinux.org/p-1.pkg.tar.zst 7 c2ln",
                    Path(directory),
                    Path(directory),
                    True,
                )
            run.assert_not_called()
