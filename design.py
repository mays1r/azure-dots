"""Lumen's presets. Templates contain no shell code supplied by the user."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent
THEMES = {
    "lumen": ("Северное сияние", "assets/lumen.png", "#a8dcff"),
    "tide": ("Лунный прилив", "sddm/night.png", "#cbbaff"),
    "coast": ("Морской бриз", "assets/coast.png", "#8aebd1"),
}
ACCENTS = {
    "#a8dcff": "Лёд",
    "#cbbaff": "Сирень",
    "#8aebd1": "Мята",
    "#ffb8ce": "Сакура",
    "#ffd094": "Абрикос",
    "#f1f4ff": "Жемчуг",
}


def wallpaper(p):
    if p["wallpaper"] and Path(p["wallpaper"]).is_file():
        return Path(p["wallpaper"])
    return ROOT / THEMES[p["theme"]][1]


def animations(p):
    if not p["animations"]:
        return "animations { off; }"
    code = ["animations {", f"    slowdown {100 / p['animation_speed']:.3f}"]
    if p["motion"]:
        shader = (ROOT / "motion.frag").read_text()
        for kind, duration, progress in (
            ("open", 245, "niri_clamped_progress"),
            ("close", 180, "1.0 - niri_clamped_progress"),
        ):
            src = shader.replace("@KIND@", kind).replace("@PROGRESS@", progress)
            code.extend(
                [
                    f"    window-{kind} {{",
                    f"        duration-ms {duration}",
                    '        curve "ease-out-cubic"',
                    f'        custom-shader r#"{src}"#',
                    "    }",
                ]
            )
    return "\n".join(code + ["}"])


def rules(p):
    corner = {
        "bottom": "bottom-right",
        "left": "bottom-left",
        "top": "top-right",
        "right": "bottom-right",
    }
    start = {
        "bottom": "bottom-left",
        "left": "top-left",
        "top": "top-left",
        "right": "top-right",
    }
    blur = str(p["blur"]).lower()
    config = ""
    for app, pos in (
        ("azure-quick", corner[p["edge"]]),
        ("lumen-start", start[p["edge"]]),
    ):
        config += f'''
window-rule {{
    match app-id="^{app}$"
    open-floating true
    default-floating-position x=12 y=12 relative-to="{pos}"
    focus-ring {{ off; }}
    geometry-corner-radius 20
    background-effect {{ blur {blur}; }}
}}
'''
    for namespace, radius in (
        ("waybar", 16 if p["bar_float"] else 0),
        ("azure-nimb", 21),
        ("lumen-note", 20),
        ("launcher|notifications|fuzzel", 16),
    ):
        config += f"""
layer-rule {{
    match namespace="^({namespace})$"
    geometry-corner-radius {radius}
    background-effect {{ blur {blur}; }}
}}
"""
    return config


def templates(p):
    tokens = {
        "ACCENT": p["accent"],
        "HEX": p["accent"][1:],
        "KITTY_SIZE": str(p["kitty_size"]),
        "OPACITY": str(p["kitty_alpha"] / 100),
    }
    for filename in (
        "kitty.conf",
        "starship.toml",
        "fuzzel.ini",
        "mako.conf",
        "lock.conf",
    ):
        data = (ROOT / ("templates/" + filename)).read_text()
        for key, val in tokens.items():
            data = data.replace("@" + key + "@", val)
        yield filename, data


def validate(p):
    if p["night_mode"] not in ("off", "auto", "on"):
        raise ValueError("Проверь режим ночного света")
    for key in ("sunrise", "sunset"):
        if not isinstance(p[key], str) or not re.fullmatch(
            r"(?:[01]\d|2[0-3]):[0-5]\d", p[key]
        ):
            raise ValueError("Нужно время в формате ЧЧ:ММ")
    if p["night_mode"] == "auto" and p["sunrise"] == p["sunset"]:
        raise ValueError("Выбери разное время начала и конца ночного света")
    if (
        p["theme"] not in THEMES
        or p["accent"] not in ACCENTS
        or p["shell"] not in ("fish", "system")
        or p["nimb_side"] not in ("auto", "top", "bottom")
        or p["desk_side"] not in ("left", "right")
        or p["nimb_widget"] not in ("music", "system", "calendar", "focus")
    ):
        raise ValueError("Неизвестная настройка оформления")
    for key, low, high in (
        ("kitty_size", 8, 24),
        ("kitty_alpha", 40, 100),
        ("animation_speed", 50, 200),
        ("blur_passes", 1, 5),
        ("lock_minutes", 0, 180),
        ("temperature", 2200, 6000),
    ):
        if type(p[key]) is not int or not low <= p[key] <= high:
            raise ValueError(f"Проверь настройку {key}")
