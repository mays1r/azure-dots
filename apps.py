"""Read freedesktop application IDs without evaluating desktop-file commands."""

import configparser
import os
from pathlib import Path

import engine as e


def browsers():
    paths = [e.DATA.parent] + [
        Path(x)
        for x in (os.getenv("XDG_DATA_DIRS") or "/usr/local/share:/usr/share").split(
            ":"
        )
        if x
    ]
    choices = {}
    seen = set()
    for base in paths:
        directory = base / "applications"
        for path in directory.glob("**/*.desktop"):
            key = "-".join(path.relative_to(directory).parts)
            if key in seen or key.startswith("-"):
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
                ):
                    continue
                if "WebBrowser" in entry.get("Categories", "").split(
                    ";"
                ) or "x-scheme-handler/https" in entry.get("MimeType", "").split(";"):
                    choices[key] = entry.get("Name[ru]", entry.get("Name", key))
            except (OSError, ValueError, configparser.Error, KeyError):
                continue
    return choices
