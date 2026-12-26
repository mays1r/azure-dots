"""Regression coverage for profiles, graphics, per-session applications and Niri."""

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import apps
import diagnostics
import displays
import engine as e
import lifecycle

ADL = "12th Gen Intel(R) Core(TM) i3-1215U"


class Profiles(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="LumenOS проверка ")
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.enterContext(
            patch.multiple(
                e,
                HOME=root / "profile",
                CONF=root / "conf",
                DATA=root / "data/lumenos",
                NIRI=root / "conf/niri/config.kdl",
            )
        )
        self.enterContext(
            patch.dict(os.environ, {"NIRI_SOCKET": "", "LUMEN_LIVE": "0"})
        )

    def test_recover_corrupt_file(self):
        e.apply({"theme": "tide", "edge": "left"}, isolated=True)
        before = (e.HOME / "desktop.kdl").read_bytes()
        for malformed in (
            b'{"hello"',
            b"false",
            b"\xff\x00\x80",
            b'{"night_mode": null}',
            b'{"gaps":"20; }"}',
            b'{"speed":NaN}',
        ):
            with self.subTest(malformed=malformed):
                (e.HOME / "profile.json").write_bytes(malformed)
                e.prepare_login()
                self.assertEqual(e.read()["theme"], "tide")
                self.assertEqual(before, (e.HOME / "desktop.kdl").read_bytes())
                backup = e.HOME / (e.HOME / "recovered").read_text()
                self.assertEqual(backup.read_bytes(), malformed)
                self.assertEqual(backup.stat().st_mode & 0o777, 0o600)

    def test_recover_without_previous_settings(self):
        e.apply({"theme": "tide"}, isolated=True)
        (e.HOME / "last-good.json").write_text("bad")
        (e.HOME / "profile.json").write_text('{"size":null}')
        e.prepare_login()
        self.assertEqual(e.read(), e.resolve({}))

    def test_missing_dependency_keeps_profile(self):
        e.apply({"edge": "top"}, isolated=True)
        with (
            patch("engine.run", side_effect=FileNotFoundError("niri")),
            self.assertRaises(FileNotFoundError),
        ):
            e.prepare_login()
        self.assertEqual(e.read()["edge"], "top")
        self.assertFalse((e.HOME / "recovered").exists())

    def test_no_unintended_overwrites(self):
        e.apply({}, isolated=True)
        files = (
            "waybar.css",
            "waybar.json",
            "profile.json",
            "last-good.json",
            "desktop.kdl",
        )

        def snapshot():
            return tuple((e.HOME / name).stat().st_ino for name in files)

        before = snapshot()
        e.prepare_login()
        self.assertEqual(before, snapshot())
        e.apply(e.read() | {"speed": 0.3})
        self.assertEqual(before[:2], snapshot()[:2])
        self.assertNotEqual(before[-1], snapshot()[-1])

    def test_types_and_untrusted_data(self):
        for key, value in [
            ("repeat_delay", "1\n}"),
            ("radius", True),
            ("alpha", -1),
            ("speed", False),
            ("scroll", float("nan")),
            ("pad_scroll", float("inf")),
            ("gaps", "1; spawn-at-startup"),
            ("temp", "untouched"),
            ("layout", "us\nru"),
            ("autostart", [":camera"]),
            ("autostart", ["a.desktop"] * 2),
            ("shortcuts", [""] * 8),
            ("shortcuts", [""] * 8 + ["/a.desktop"]),
            ("outputs", {"bad": ["invalid", 2]}),
            ("cursor", "a/b"),
            ("edge", "around"),
            ("nimb", 1),
            ("browser", "-evil.desktop"),
            ("sunrise", "24:00"),
            ("sunset", "00:60"),
            ("wallpaper", "../file"),
        ]:
            with self.subTest(key=key, value=value):
                if key == "temp":
                    self.assertEqual(e.resolve({key: value})[key], value)
                else:
                    with self.assertRaises(ValueError):
                        e.resolve({key: value})

    def test_dock_layout_and_keys(self):
        for edge in e.EDGES:
            p = e.resolve({"edge": edge})
            panel = e.waybar(p)
            self.assertEqual(e.kdl(p).count("Mod+Ctrl+"), 10)
            self.assertEqual(p["nimb_edge"], "bottom" if edge == "top" else "top")
            vertical = edge in ("left", "right")
            self.assertEqual(
                panel["niri/workspaces"]["workspace-taskbar"]["enable"], not vertical
            )
            self.assertEqual("custom/pin1" in panel["modules-left"], not vertical)
            self.assertEqual("niri/window" in panel["modules-left"], vertical)
        p = e.resolve({"show_pins": False, "show_tasks": False, "show_tray": False})
        panel = e.waybar(p)
        self.assertNotIn("tray", panel["modules-right"])
        self.assertNotIn("custom/pin1", panel)
        self.assertIn("niri/workspaces", panel["modules-left"])

    @patch("engine.hardware", return_value=(ADL, ["card1"]))
    def test_driver_picks_only_single_gpu(self, _hardware):
        p = e.resolve({})
        self.assertTrue(p["intel"])
        single = Path(self.enterContext(tempfile.TemporaryDirectory())) / "card1"
        other = single.parent / "card2"
        for item in (single, other):
            (item / "device").mkdir(parents=True)
            (item / "device/vendor").write_text("0x8086")
        with patch.object(Path, "glob", return_value=[single]):
            self.assertEqual(e.media_driver(p), "iHD")
            self.assertEqual(
                e.media_driver(e.resolve({"profile_mode": "standard"})), ""
            )
        with patch.object(Path, "glob", return_value=[single, other]):
            self.assertEqual(e.media_driver(p), "")
        self.assertEqual(e.waybar(p)["network"]["interval"], 15)
        self.assertEqual(e.waybar(p)["battery"]["interval"], 60)
        self.assertIn("custom-shader", e.kdl(p))
        self.assertIn("background-effect { blur true;", e.kdl(p))

    def test_live_lock(self):
        p = e.resolve({})
        self.assertIn("idle", lifecycle.managed(p))
        self.assertNotIn("clipboard", lifecycle.managed(p))
        self.assertIn("before-sleep", lifecycle.idle_args(p))
        self.assertIn("600", lifecycle.idle_args(p))
        self.assertIn("660", lifecycle.idle_args(p))
        with patch.dict(os.environ, {"LUMEN_LIVE": "1"}):
            self.assertNotIn("idle", lifecycle.managed(p))
            self.assertIn("open-maximized true", e.kdl(p))

    def test_night(self):
        p = e.resolve({})
        self.assertNotIn("night", lifecycle.managed(p))
        with self.assertRaises(ValueError):
            e.resolve({"night_mode": "auto", "sunrise": "21:00"})
        job = lifecycle.managed(
            p | {"night_mode": "auto", "sunset": "23:59", "sunrise": "00:00"}
        )["night"]
        self.assertEqual(job[-1], "30")
        always = lifecycle.managed(p | {"night_mode": "on"})["night"]
        self.assertEqual(int(always[4]), int(always[2]) + 1)

    def test_launchers(self):
        directory = e.DATA.parent / "applications"
        directory.mkdir(parents=True)
        self.enterContext(patch.dict(os.environ, {"XDG_DATA_DIRS": str(e.DATA.parent)}))
        entry = "[Desktop Entry]\nType=Application\nName=Name\nName[ru]=Имя\nIcon=foo\nExec=false\n"
        (directory / "safe.desktop").write_text(entry)
        (directory / "other.desktop").write_text(entry + "NotShowIn=niri;\n")
        (directory / "hide.desktop").write_text(entry + "Hidden=true\n")
        with patch("apps.subprocess.Popen") as run:
            apps.launch_at_login(
                [
                    "safe.desktop",
                    "other.desktop",
                    "hide.desktop",
                    ":camera",
                    "missing.desktop",
                ]
            )
            run.assert_called_once_with(("gtk-launch", "safe.desktop"), cwd=Path.home())
        panel, css = apps.pin_modules(["safe.desktop"], "azure")
        self.assertIn("Имя", panel["custom/pin1"]["tooltip-format"])
        self.assertIn('-gtk-icontheme("foo")', css)
        self.assertEqual(panel["custom/pin1"]["on-click"], "azure shortcut 1")
        self.assertEqual(apps.command(":files"), ("thunar",))
        with self.assertRaises(ValueError):
            apps.command("../a.desktop")
        (directory / "safe.desktop").write_text(
            entry.replace("Icon=foo", 'Icon=foo");}')
        )
        self.assertEqual(apps.pin_modules(["safe.desktop"], "azure")[1], "")


class Probe(unittest.TestCase):
    def test_va_decode(self):
        report = """vainfo: Driver version: Intel iHD driver
           VAProfileH264Main             : VAEntrypointVLD
           VAProfileHEVCMain10           : VAEntrypointVLD
           VAProfileVP9Profile0          : VAEntrypointEncSlice
           VAProfileAV1Profile0          : VAEntrypointVLD"""
        self.assertIn("Intel iHD driver", diagnostics.va_summary(report)[0])
        self.assertIn("H.264, HEVC, AV1", diagnostics.va_summary(report)[1])
        self.assertIn("установи", diagnostics.va_summary(None)[0])
        self.assertIn("не ответил", diagnostics.va_summary("")[0])

    def test_gl_vk(self):
        self.assertIn(
            "программный",
            diagnostics.graphics_summary(
                "OpenGL core profile renderer: virgl (LLVMPIPE)"
            )[0],
        )
        self.assertIn(
            "UHD",
            diagnostics.graphics_summary(
                "OpenGL ES profile renderer: Mesa Intel(R) UHD Graphics"
            )[0],
        )
        devices = diagnostics.vulkan_summary(
            "deviceName = Intel UHD\n   deviceName = llvmpipe"
        )
        self.assertEqual(len(devices), 2)
        self.assertNotIn("программный", devices[0])
        self.assertIn("программный", devices[1])

    def test_mpv(self):
        for enabled, mode in ((True, "auto-safe"), (False, "no")):
            cmd = e.video_args({"hw_video": enabled}, ["--fullscreen", "a b.mp4"])
            self.assertIn("--hwdec=" + mode, cmd)
            self.assertEqual(cmd[-3:], ["--", "--fullscreen", "a b.mp4"])


class Monitors(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, {"NIRI_SOCKET": ""}))
        self.current = {
            "mode": "1920x1080@59.940",
            "scale": 1.0,
            "transform": "normal",
            "position": [0, 0],
            "vrr": False,
        }
        self.new = self.current | {"scale": 1.25, "position": [-1536, 0], "vrr": True}

    def test_changes_and_undo(self):
        send = Mock()
        with displays.Trial("DP-1", self.current, self.new, send) as trial:
            trial.apply()
        calls = [tuple(c.args[2:]) for c in send.call_args_list]
        self.assertEqual(
            calls,
            [
                ("scale", "1.25"),
                ("position", "set", "--", "-1536", "0"),
                ("vrr", "on"),
                ("scale", "1.0"),
                ("position", "set", "--", "0", "0"),
                ("vrr", "off"),
            ],
        )

    def test_keep(self):
        send = Mock()
        with displays.Trial("DP-1", self.current, self.new, send) as trial:
            trial.apply()
            trial.accept()
        self.assertEqual(send.call_count, 3)

    def test_recover_independent_errors(self):
        send = Mock(side_effect=[RuntimeError("scale"), None, None])
        with self.assertRaisesRegex(RuntimeError, "scale"):
            displays.apply_changes("eDP-1", self.new, self.current, send, recover=True)
        self.assertEqual(send.call_count, 3)

    def test_displays(self):
        cmd = displays.kdl({'Panel "A"': self.new | {"transform": "Flipped90"}})
        self.assertIn('transform "flipped-90"', cmd)
        self.assertIn("position x=-1536 y=0", cmd)
        self.assertIn("variable-refresh-rate", cmd)
        self.assertIn("scale 1.25", cmd)
        for field, val in (
            ("position", [1, "b"]),
            ("scale", float("nan")),
            ("transform", "None"),
            ("mode", "1080p"),
            ("vrr", 1),
        ):
            with self.subTest(field=field), self.assertRaises(displays.InvalidDisplay):
                displays.validate("eDP-1", self.current | {field: val})

    def test_watchdog(self):
        # A dead settings process closes its pipe before sending 'done'.
        with (
            patch("displays.select.select", return_value=([], [], [])),
            patch("engine.msg") as send,
        ):
            displays.watch("DP-1", json.dumps(self.current), json.dumps(self.new))
            self.assertEqual(send.call_count, 3)
            self.assertEqual(send.call_args.args[-1], "off")
