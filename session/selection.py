"""Atomically remember the previous login choice for this user and clone."""

import fcntl
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import engine


def switch(link, new):
    if new is None:
        link.unlink()
        return
    with tempfile.TemporaryDirectory(dir=link.parent) as tmp:
        candidate = Path(tmp) / "start"
        candidate.symlink_to(new)
        os.replace(candidate, link)


def select(action):
    link = engine.session_link()
    saved = engine.HOME / "previous-session"
    target = ROOT / "start"
    link.parent.mkdir(parents=True, exist_ok=True)
    with (link.parent / ".selection.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if link.exists() and not link.is_symlink():
            raise RuntimeError(f"Занято обычным файлом — {link}")
        current = link.resolve() if link.is_symlink() else None
        if action == "revert":
            if current != target:
                raise RuntimeError("Сейчас выбран другой сеанс. Ничего не изменено.")
            previous = saved.read_text() if saved.is_file() else ""
            path = Path(previous) if previous else None
            if path and (
                not path.is_absolute()
                or path.name != "start"
                or not path.is_file()
                or not os.access(path, os.X_OK)
                or path.stat().st_uid != os.getuid()
            ):
                raise RuntimeError(
                    "Предыдущая копия недоступна. Запусти установщик нужной копии."
                )
            switch(link, path)
            print(
                f"Возвращён сеанс {path.parent}"
                if path
                else "Привязка снята. Пункт LumenOS теперь запускает обычный niri."
            )
            return
        if action not in ("install", "activate"):
            raise ValueError("Неизвестное действие")
        if current != target:
            previous = str(current) if current and current.is_file() else ""
            engine.atomic(saved, previous)
        try:
            subprocess.run([str(ROOT / "azure"), action], check=True)
        except BaseException:
            # For example, an optional login theme sync can fail after selection.
            if current != target and link.is_symlink() and link.resolve() == target:
                switch(link, current)
            raise


if __name__ == "__main__":
    try:
        select(sys.argv[1])
    except (RuntimeError, ValueError, OSError, subprocess.SubprocessError) as exc:
        sys.exit(str(exc))
