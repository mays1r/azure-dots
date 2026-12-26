"""Нимб's pure state and read-only Linux probes, independent of GTK."""

import calendar
import datetime as dt
import math
import stat
from pathlib import Path
from urllib.parse import unquote, urlsplit

MONTHS = [
    "Январь",
    "Февраль",
    "Март",
    "Апрель",
    "Май",
    "Июнь",
    "Июль",
    "Август",
    "Сентябрь",
    "Октябрь",
    "Ноябрь",
    "Декабрь",
]
SHORT_MONTHS = [
    "янв",
    "фев",
    "мар",
    "апр",
    "май",
    "июн",
    "июл",
    "авг",
    "сен",
    "окт",
    "ноя",
    "дек",
]
WEEKDAYS = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"]


def short_date(day):
    return f"{WEEKDAYS[day.weekday()]}, {day.day} {SHORT_MONTHS[day.month - 1]}"


def shift_month(day, delta):
    year, index = divmod(day.year * 12 + day.month - 1 + delta, 12)
    return dt.date(year, index + 1, 1) if 0 < year <= 9999 else day


def month_days(day):
    weeks = calendar.Calendar().monthdayscalendar(day.year, day.month)
    days = [n for week in weeks for n in week]
    return days + [0] * (42 - len(days))


class Focus:
    """Deadlines are monotonic so a late GLib callback won't extend a session."""

    def __init__(self):
        self.reset(25)

    def reset(self, minutes=None):
        if minutes:
            self.duration = 60 * minutes
        self.remaining = self.duration
        self.deadline = None

    @property
    def text(self):
        minutes, seconds = divmod(math.ceil(self.remaining), 60)
        return f"{minutes:02}:{seconds:02}"

    def toggle(self, now):
        if self.deadline is None:
            if not self.remaining:
                self.reset()
            self.deadline = now + self.remaining
        else:
            self.update(now)
            self.deadline = None

    def update(self, now):
        if self.deadline is not None:
            self.remaining = max(0, self.deadline - now)
            if not self.remaining:
                self.deadline = None
                return True
        return False


def read_text(file):
    try:
        return file.read_text().strip()
    except (OSError, UnicodeError):
        return ""


def cpu_times(root=Path("/proc")):
    # Linux guest ticks are already accounted for in user/nice.
    try:
        fields = read_text(root / "stat").splitlines()[0].split()
        ticks = list(map(int, fields[1:9]))
        return sum(ticks), sum(ticks[3:5])
    except (IndexError, ValueError):
        return None


def cpu_load(previous, current):
    if not previous or not current or current[0] <= previous[0]:
        return None
    result = 1 - (current[1] - previous[1]) / (current[0] - previous[0])
    return min(1, max(0, result))


def memory_load(root=Path("/proc")):
    try:
        values = {
            line.split()[0]: int(line.split()[1])
            for line in read_text(root / "meminfo").splitlines()
            if line.startswith(("MemTotal:", "MemAvailable:"))
        }
        return 1 - values["MemAvailable:"] / values["MemTotal:"]
    except (ValueError, KeyError, IndexError, ZeroDivisionError):
        return None


def battery(root=Path("/sys/class/power_supply")):
    for device in sorted(root.glob("*")):
        if (
            read_text(device / "type") != "Battery"
            or read_text(device / "scope") == "Device"
        ):
            continue
        capacity = read_text(device / "capacity")
        if capacity.isdecimal() and 0 <= int(capacity) <= 100:
            return int(capacity) / 100
    return None


def local_art(uri):
    """Accept regular local files only. Never fetch player-supplied remote URLs."""
    try:
        parsed = urlsplit(uri)
        if parsed.scheme != "file" or parsed.netloc not in ("", "localhost"):
            return None
        path = Path(unquote(parsed.path))
        if path.is_absolute():
            info = path.stat()
            if stat.S_ISREG(info.st_mode) and 0 < info.st_size <= 12 * 1024**2:
                return path
    except (OSError, ValueError):
        return None
    return None
