"""Read-only acceleration checks. No telemetry, network probes or sudo."""

import os
import re
import shutil
import subprocess as sp
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import engine as e


def command(*args):
    if not shutil.which(args[0]):
        return None
    try:
        result = sp.run(
            args,
            check=False,
            text=True,
            errors="replace",
            capture_output=True,
            timeout=7,
            env=os.environ | {"LC_ALL": "C.UTF-8"},
        )
    except (OSError, sp.SubprocessError):
        return ""
    return result.stdout.strip() if not result.returncode else ""


def va_summary(text):
    if text is None:
        return ["Для проверки VA-API установи libva-utils"]
    if not text:
        return [
            "VA-API не ответил. Проверь драйвер и доступ к графическому устройству."
        ]
    driver = re.search(r"Driver version:\s*(.+)", text)
    codecs = []
    for name, label in (
        ("H264", "H.264"),
        ("HEVC", "HEVC"),
        ("VP9", "VP9"),
        ("AV1", "AV1"),
        ("MPEG2", "MPEG-2"),
    ):
        if re.search(r"VAProfile" + name + r"\S*\s*:\s*VAEntrypointVLD\b", text):
            codecs.append(label)
    lines = ["VA-API   ·   " + (driver[1].strip() if driver else "есть ответ")]
    lines.append(
        "Декодирование   ·   "
        + (", ".join(codecs) if codecs else "профили не обнаружены")
    )
    return lines


def vulkan_summary(text):
    if text is None:
        return ["Для проверки Vulkan установи vulkan-tools"]
    names = re.findall(r"^\s*deviceName\s*=\s*(.+)$", text, re.MULTILINE)
    if not names:
        return ["Vulkan   ·   устройство не определено"]
    result = []
    for name in names:
        software = any(
            s in name.lower() for s in ("llvmpipe", "lavapipe", "swiftshader")
        )
        result.append(
            f"Vulkan   ·   {name.strip()}" + ("   (программный)" if software else "")
        )
    return result


def graphics_summary(text):
    if not text:
        return ["OpenGL   ·   нет ответа от дисплея"]
    match = re.search(
        r"(?:OpenGL(?: core profile| compatibility profile)? renderer(?: string)?|OpenGL ES(?: profile)? renderer(?: string)?)\s*:\s*(.+)",
        text,
        re.IGNORECASE,
    )
    if not match:
        return ["OpenGL   ·   название рендерера недоступно"]
    name = match[1].strip()
    soft = any(key in name.lower() for key in ("llvmpipe", "softpipe", "swrast"))
    return ["OpenGL   ·   " + name + ("   (программный)" if soft else "")]


def packages():
    names = ["mesa", "wireplumber", "pipewire", "sof-firmware"]
    cpu, cards = e.hardware()
    if "intel" in cpu.lower():
        names.extend(["intel-ucode", "linux-firmware-intel"])
    if cards:
        names.extend(["intel-media-driver", "vulkan-intel"])
    if not shutil.which("pacman"):
        return ["Сведения pacman недоступны"]
    versions = {}
    try:
        status = sp.run(
            ["pacman", "-Q", *names],
            capture_output=True,
            timeout=5,
            check=False,
            text=True,
        )
        for line in status.stdout.splitlines():
            key, _, value = line.partition(" ")
            versions[key] = value
    except (OSError, sp.SubprocessError):
        return ["Не удалось прочитать список пакетов"]
    return [name + "   ·   " + versions.get(name, "нет пакета") for name in names]


def system():
    cpu, cards = e.hardware()
    result = [cpu]
    for device in cards:
        node = Path("/sys/class/drm") / device / "device/driver"
        if node.is_symlink():
            result.append(device + "   ·   " + node.resolve().name)
    path = Path("/sys/devices/system/cpu/cpu0/cpufreq/scaling_driver")
    try:
        result.append("Масштабирование CPU   ·   " + path.read_text().strip())
    except OSError:
        pass
    power = command("powerprofilesctl", "get")
    if power:
        result.append("Питание   ·   " + power)
    driver = os.getenv("LIBVA_DRIVER_NAME")
    result.append("libva   ·   " + (driver or "выбор драйвера системой"))
    return result


def report():
    with ThreadPoolExecutor(max_workers=5) as pool:
        va = pool.submit(command, "vainfo", "--display", "wayland")
        vk = pool.submit(command, "vulkaninfo", "--summary")
        gl = pool.submit(command, "eglinfo", "-B", "-p", "wayland")
        packages_result = pool.submit(packages)
        devices = pool.submit(system)
        result = [
            "ОБОРУДОВАНИЕ",
            *devices.result(),
            "",
            "ГРАФИКА И ВИДЕО",
            *graphics_summary(gl.result()),
            *vulkan_summary(vk.result()),
            *va_summary(va.result()),
            "",
            "УСТАНОВЛЕННЫЕ ПАКЕТЫ",
            *packages_result.result(),
        ]
    return "\n".join(result)


if __name__ == "__main__":
    print(report())
