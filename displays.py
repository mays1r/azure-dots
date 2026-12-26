"""Validated Niri output configuration, layout hints and a crash-safe preview."""

import json
import math
import os
import re
import select
import subprocess
import sys
from pathlib import Path


class InvalidDisplay(ValueError):
    """Invalid saved output settings, including invalid field types."""


TRANSFORMS = {
    "normal": "Обычный",
    "90": "90° влево",
    "180": "На 180°",
    "270": "90° вправо",
    "flipped": "Зеркально",
    "flipped-90": "Зеркально, 90°",
    "flipped-180": "Зеркально, 180°",
    "flipped-270": "Зеркально, 270°",
}


def mode_string(mode):
    return f"{mode['width']}x{mode['height']}@{mode['refresh_rate'] / 1000:.3f}"


def transform(value):
    result = value.lower()
    if result.startswith("flipped") and result[7:]:
        result = "flipped-" + result[7:].lstrip("-")
    if result not in TRANSFORMS:
        raise InvalidDisplay("Неизвестный поворот экрана")
    return result


def validate(name, item):
    if (
        not isinstance(name, str)
        or not name
        or name.startswith("-")
        or len(name) > 240
        or not name.isprintable()
    ):
        raise InvalidDisplay("Проверь название монитора")
    if isinstance(item, (list, tuple)) and len(item) == 2:
        item = {"mode": item[0], "scale": item[1]}
    if not isinstance(item, dict):
        raise InvalidDisplay("Проверь параметры монитора")
    mode = item.get("mode")
    if not isinstance(mode, str) or not re.fullmatch(
        r"[1-9]\d{1,4}x[1-9]\d{1,4}(?:@\d{1,4}(?:\.\d{1,5})?)?", mode
    ):
        raise InvalidDisplay("Неизвестное разрешение")
    try:
        scale = float(item["scale"])
    except (KeyError, TypeError, ValueError) as exc:
        raise InvalidDisplay("Неизвестный масштаб") from exc
    if not math.isfinite(scale) or not 0.5 <= scale <= 4:
        raise InvalidDisplay("Масштаб вне диапазона")
    position = item.get("position")
    if position is not None and (
        not isinstance(position, (list, tuple))
        or len(position) != 2
        or any(type(coord) is not int or abs(coord) > 100000 for coord in position)
    ):
        raise InvalidDisplay("Проверь координаты экрана")
    vrr = item.get("vrr")
    if vrr is not None and type(vrr) is not bool:
        raise InvalidDisplay("Некорректный параметр VRR")
    rotation = item.get("transform", "normal")
    if not isinstance(rotation, str):
        raise InvalidDisplay("Неизвестная ориентация")
    return {
        "mode": mode,
        "scale": scale,
        "position": list(position) if position is not None else None,
        "transform": transform(rotation),
        "vrr": vrr,
    }


def capture(name, output):
    current = output.get("current_mode")
    geo = output.get("logical")
    if current is None or not geo:
        raise InvalidDisplay("Экран отключён. Обнови список.")
    return validate(
        name,
        {
            "mode": mode_string(output["modes"][current]),
            "scale": geo["scale"],
            "transform": geo["transform"],
            "position": [geo["x"], geo["y"]],
            "vrr": output["vrr_enabled"] if output.get("vrr_supported") else None,
        },
    )


def kdl(outputs):
    if not isinstance(outputs, dict):
        raise InvalidDisplay("Проверь список экранов")
    text = ""
    for name, item in outputs.items():
        cfg = validate(name, item)
        lines = [
            f'mode "{cfg["mode"]}"',
            f"scale {cfg['scale']}",
            f'transform "{cfg["transform"]}"',
        ]
        if cfg["position"] is not None:
            x, y = cfg["position"]
            lines.append(f"position x={x} y={y}")
        if cfg["vrr"]:
            lines.append("variable-refresh-rate")
        text += (
            "output "
            + json.dumps(name, ensure_ascii=False)
            + " {\n    "
            + "\n    ".join(lines)
            + "\n}\n"
        )
    return text


def commands(name, values):
    cfg = validate(name, values)
    ops = [(k, str(cfg[k])) for k in ("mode", "scale", "transform")]
    pos = cfg["position"]
    ops.append(
        ("position", "auto")
        if pos is None
        else ("position", "set", "--", *map(str, pos))
    )
    if cfg["vrr"] is not None:
        ops.append(("vrr", "on" if cfg["vrr"] else "off"))
    return [("output", name, *op) for op in ops]


def apply_changes(name, proposed, previous, send, *, recover=False):
    # Continue the rollback even if one particular setting is unavailable.
    before = commands(name, previous)
    errors = []
    for old, cmd in zip(before, commands(name, proposed), strict=True):
        if old != cmd:
            try:
                send(*cmd)
            except (OSError, RuntimeError, subprocess.SubprocessError) as exc:
                if not recover:
                    raise
                errors.append(str(exc))
    if errors:
        raise RuntimeError("\n".join(errors))


class Trial:
    """The GUI owns a pipe. The watchdog rolls back on GUI crash or hang."""

    def __init__(self, name, current, proposed, send):
        self.name = name
        self.current = validate(name, current)
        self.proposed = validate(name, proposed)
        self.send = send
        self.accepted = False
        if self.current["vrr"] is None:
            self.proposed["vrr"] = None
        self.guard = None

    def __enter__(self):
        if os.environ.get("NIRI_SOCKET"):
            self.guard = subprocess.Popen(
                [
                    sys.executable,
                    str(Path(__file__).resolve()),
                    "--guard",
                    self.name,
                    json.dumps(self.current),
                    json.dumps(self.proposed),
                ],
                stdin=subprocess.PIPE,
                start_new_session=True,
            )
        return self

    def apply(self):
        apply_changes(self.name, self.proposed, self.current, self.send)

    def accept(self):
        self.accepted = True

    def __exit__(self, *_):
        if not self.accepted:
            apply_changes(
                self.name, self.current, self.proposed, self.send, recover=True
            )
        if self.guard is not None:
            try:
                self.guard.communicate(b"done", timeout=2)
            except subprocess.TimeoutExpired:
                self.guard.wait(timeout=15)


def watch(name, current, proposed):
    import engine

    if (
        select.select([sys.stdin], [], [], 35)[0]
        and sys.stdin.buffer.read(4) == b"done"
    ):
        return
    apply_changes(
        name, json.loads(current), json.loads(proposed), engine.msg, recover=True
    )


if __name__ == "__main__" and len(sys.argv) == 5 and sys.argv[1] == "--guard":
    watch(*sys.argv[2:])
