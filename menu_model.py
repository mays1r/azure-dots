"""The launcher's data model. Command lines only come from fixed shortcuts or GIO."""

import json
import shutil
from dataclasses import dataclass
from pathlib import Path

import engine as e

LUMEN = str(e.ROOT / "azure")


@dataclass(frozen=True)
class App:
    key: str
    name: str
    icon: str
    terms: str
    command: tuple = ()


SHORTCUTS = (
    App(
        ":files", "Файлы", "system-file-manager", "папка документы thunar", ("thunar",)
    ),
    App(
        ":browser", "Браузер", "web-browser", "интернет firefox web", (LUMEN, "browser")
    ),
    App(
        ":terminal",
        "Терминал",
        "utilities-terminal",
        "fish shell kitty",
        (LUMEN, "terminal"),
    ),
    App(
        ":settings",
        "Настройки",
        "preferences-system",
        "параметры lumenos мышь экраны",
        (LUMEN, "settings"),
    ),
    App(
        ":notes",
        "Редактор",
        "accessories-text-editor",
        "заметки mousepad текст",
        ("mousepad",),
    ),
    App(
        ":shop",
        "Программы",
        "system-software-install",
        "магазин пакеты octopi приложения обновить",
        ("octopi",),
    ),
    App(
        ":wifi",
        "Wi-Fi",
        "network-wireless",
        "вайфай сети интернет wifi",
        (LUMEN, "wifi"),
    ),
    App(
        ":audio",
        "Звук",
        "multimedia-volume-control",
        "микшер pavucontrol микрофон",
        ("pavucontrol",),
    ),
    App(
        ":wall",
        "Обои",
        "preferences-desktop-wallpaper",
        "персонализация темы оформление",
        (LUMEN, "settings", "style"),
    ),
    App(
        ":halo",
        "Виджеты",
        "preferences-desktop",
        "нимб остров часы",
        (LUMEN, "settings", "halo"),
    ),
    App(
        ":bt", "Bluetooth", "bluetooth", "блютуз наушники blueman", ("blueman-manager",)
    ),
    App(
        ":keys",
        "Клавиши",
        "input-keyboard",
        "помощь сочетания клавиатура",
        (LUMEN, "settings", "bind"),
    ),
    App(
        ":camera",
        "Снимок",
        "applets-screenshooter",
        "скриншот экрана screenshot",
        ("niri", "msg", "action", "screenshot"),
    ),
    App(
        ":system",
        "Система",
        "computer",
        "intel оборудование производительность питание",
        (LUMEN, "settings", "chip"),
    ),
    App(
        ":screens",
        "Экраны",
        "video-display",
        "монитор разрешение масштаб",
        (LUMEN, "settings", "screen"),
    ),
    App(
        ":updates",
        "Обновления",
        "system-software-update",
        "git lumenos",
        (LUMEN, "settings", "update"),
    ),
)
DEFAULT_PINS = [x.key for x in SHORTCUTS[:12]]


def builtins():
    return [app for app in SHORTCUTS if shutil.which(app.command[0])]


def load_pins(path):
    try:
        pins = json.loads(Path(path).read_text())
        if isinstance(pins, list) and all(isinstance(key, str) for key in pins):
            return list(dict.fromkeys(pins))
    except (OSError, ValueError):
        pass
    return DEFAULT_PINS.copy()


def toggle_pin(pins, key, path):
    new = [x for x in pins if x != key] if key in pins else pins + [key]
    e.atomic(path, json.dumps(new, ensure_ascii=False))
    return new


def results(apps, pins, query, pinned=False):
    words = query.strip().casefold().split()
    if not words and pinned:
        return [apps[key] for key in pins if key in apps]

    def rank(app):
        name = app.name.casefold()
        return (not name.startswith(" ".join(words)), app.key not in pins, name)

    rows = []
    for app in apps.values():
        terms = f"{app.name} {app.terms} {app.key}".casefold()
        if all(word in terms for word in words):
            rows.append(app)
    return sorted(rows, key=rank)
