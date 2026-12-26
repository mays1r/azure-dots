"""Launch a selected desktop ID or built-in action without evaluating Exec fields."""

import configparser
import html
import os
import re
import shutil
import subprocess
from pathlib import Path

import engine as e
from menu_model import SHORTCUTS, App

BUILTINS = {app.key: app for app in SHORTCUTS}
GLYPHS = {
    ":files": "󰉋",
    ":browser": "󰖟",
    ":terminal": "",
    ":settings": "󰒓",
    ":notes": "󰎞",
    ":shop": "󰏖",
    ":wifi": "",
    ":audio": "",
    ":wall": "󰋩",
    ":halo": "󰺧",
    ":bt": "",
    ":keys": "",
    ":camera": "",
    ":system": "",
    ":screens": "󰍹",
    ":updates": "󰚰",
}


def desktop_id(key):
    return (
        isinstance(key, str)
        and 8 < len(key) <= 255
        and not key.startswith(("-", ".", ":"))
        and key.isprintable()
        and "/" not in key
        and key.endswith(".desktop")
    )


def validate(shortcuts, autostart):
    if not isinstance(shortcuts, list) or len(shortcuts) != 9:
        raise ValueError("Проверь список сочетаний приложений")
    if not isinstance(autostart, list) or len(autostart) > 12:
        raise ValueError("В автозагрузке может быть до 12 приложений")
    for key in [*shortcuts, *autostart]:
        if not isinstance(key, str) or (
            key and key not in BUILTINS and not desktop_id(key)
        ):
            raise ValueError("Некорректный идентификатор приложения")
    if (
        "" in autostart
        or ":camera" in autostart
        or len(set(autostart)) != len(autostart)
    ):
        raise ValueError("Проверь приложения в автозагрузке")


def entries():
    paths = [e.DATA.parent] + [
        Path(x)
        for x in (os.getenv("XDG_DATA_DIRS") or "/usr/local/share:/usr/share").split(
            ":"
        )
        if x and Path(x).is_absolute()
    ]
    seen = set()
    for base in paths:
        directory = base / "applications"
        for path in directory.glob("**/*.desktop"):
            key = "-".join(path.relative_to(directory).parts)
            if key in seen or not desktop_id(key):
                continue
            seen.add(key)
            ini = configparser.ConfigParser(interpolation=None, strict=False)
            try:
                ini.read(path, encoding="utf-8")
                entry = ini["Desktop Entry"]
                if (
                    entry.get("Type") != "Application"
                    or entry.getboolean("Hidden", False)
                    or entry.getboolean("NoDisplay", False)
                    or (
                        "OnlyShowIn" in entry
                        and "niri" not in entry["OnlyShowIn"].split(";")
                    )
                    or "niri" in entry.get("NotShowIn", "").split(";")
                    or (entry.get("TryExec") and not shutil.which(entry["TryExec"]))
                ):
                    continue
                yield key, entry
            except (OSError, ValueError, configparser.Error, KeyError):
                continue


def inventory():
    apps = dict(BUILTINS)
    browsers = {}
    for key, entry in entries():
        name = entry.get("Name[ru]", entry.get("Name", key))
        if "WebBrowser" in entry.get("Categories", "").split(
            ";"
        ) or "x-scheme-handler/https" in entry.get("MimeType", "").split(";"):
            browsers[key] = name
        if key not in ("lumen-terminal.desktop", "azure-settings.desktop"):
            apps[key] = App(key, name, entry.get("Icon", ""), entry.get("Name", ""))
    return apps, browsers


def browsers():
    return inventory()[1]


def command(key):
    if key in BUILTINS:
        return BUILTINS[key].command
    if desktop_id(key):
        return ("gtk-launch", key)
    raise ValueError("Неверный ярлык")


def launch_at_login(keys):
    if not keys:
        return
    allowed, _ = inventory()
    for key in keys:
        if key not in allowed or key == ":camera":
            continue
        try:
            subprocess.Popen(command(key), cwd=Path.home())
        except OSError as exc:
            print(exc, flush=True)


def pin_modules(keys, executable):
    modules = {}
    css = []
    apps = inventory()[0] if any(desktop_id(key) for key in keys) else BUILTINS
    for i, key in enumerate(keys, 1):
        if not key:
            continue
        item = apps.get(key, App(key, "Приложение недоступно", "", ""))
        text = html.escape(item.name).replace("{", "{{").replace("}", "}}")
        glyph = GLYPHS.get(key, str(i))
        name = f"pin{i}"
        if key not in GLYPHS and re.fullmatch(r"[a-zA-Z0-9.+_\-]{1,160}", item.icon):
            glyph = " "
            css.append(
                f'#custom-{name} {{background-image: -gtk-icontheme("{item.icon}"); background-size: 19px; background-repeat: no-repeat; background-position: center;}}'
            )
        modules["custom/" + name] = {
            "format": glyph,
            "on-click": f"{executable} shortcut {i}",
            "on-click-right": f"{executable} settings app",
            "tooltip-format": f"{text}  ·  Win + Ctrl + {i}",
        }
    return modules, "\n".join(css)
