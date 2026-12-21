"""Every way a date can be written, and every way a written date can be read.

03/04/2024 may be 3 April or 4 March, and may or may not be padded on purpose.
Instead of guessing, read() returns every format that could have produced the
exact text. A column's format is then whatever fits all of its values.

Dates are handled as datetimes: a date without a time is at midnight.
"""

from __future__ import annotations

import datetime
import re
from functools import lru_cache

from silver_lining.excel import MONTHS

# Excel reads the years 00 to 29 as 2000 to 2029, and 30 to 99 as 1930 to 1999.
_CENTURY_PIVOT = 30
MONTH_NAMES = ("January", "February", "March", "April", "May", "June", "July",
               "August", "September", "October", "November", "December")
_MONTH_INDEX = {name: i for names in (MONTHS, MONTH_NAMES) for i, name in enumerate(names, 1)}

_TIME = re.compile(r"(?P<date>.+?)(?P<sep>[ T])(?P<h>[0-9]{1,2}):(?P<m>[0-9]{2})"
                   r"(?::(?P<s>[0-9]{2}))?(?: (?P<ap>[AP]M))?")
_ISO = re.compile(r"([0-9]{4})([-/])([0-9]{1,2})\2([0-9]{1,2})")
_SLASH = re.compile(r"([0-9]{1,2})/([0-9]{1,2})/([0-9]{4}|[0-9]{2})")
_DOTTED = re.compile(r"([0-9]{1,2})\.([0-9]{1,2})\.([0-9]{4}|[0-9]{2})")
_NAMED = re.compile(r"([0-9]{1,2})([- ])([A-Z][a-z]{2,8})\2([0-9]{4}|[0-9]{2})")
_MONTH_FIRST = re.compile(r"([A-Z][a-z]{2,8}) ([0-9]{1,2}), ([0-9]{4})")


def _mon(d):
    return MONTHS[d.month - 1]


def _month(d):
    return MONTH_NAMES[d.month - 1]


def _yy(d):
    return f"{d.year % 100:02d}"


_DATE_FORMATS = {
    "YYYY-MM-DD": lambda d: f"{d.year:04d}-{d.month:02d}-{d.day:02d}",
    "YYYY/MM/DD": lambda d: f"{d.year:04d}/{d.month:02d}/{d.day:02d}",
    "D/M/YYYY": lambda d: f"{d.day}/{d.month}/{d.year}",
    "DD/MM/YYYY": lambda d: f"{d.day:02d}/{d.month:02d}/{d.year}",
    "M/D/YYYY": lambda d: f"{d.month}/{d.day}/{d.year}",
    "MM/DD/YYYY": lambda d: f"{d.month:02d}/{d.day:02d}/{d.year}",
    "D/M/YY": lambda d: f"{d.day}/{d.month}/{_yy(d)}",
    "DD/MM/YY": lambda d: f"{d.day:02d}/{d.month:02d}/{_yy(d)}",
    "M/D/YY": lambda d: f"{d.month}/{d.day}/{_yy(d)}",
    "MM/DD/YY": lambda d: f"{d.month:02d}/{d.day:02d}/{_yy(d)}",
    "D.M.YYYY": lambda d: f"{d.day}.{d.month}.{d.year}",
    "DD.MM.YYYY": lambda d: f"{d.day:02d}.{d.month:02d}.{d.year}",
    "DD.MM.YY": lambda d: f"{d.day:02d}.{d.month:02d}.{_yy(d)}",
    "D-Mon-YY": lambda d: f"{d.day}-{_mon(d)}-{_yy(d)}",
    "DD-Mon-YY": lambda d: f"{d.day:02d}-{_mon(d)}-{_yy(d)}",
    "D-Mon-YYYY": lambda d: f"{d.day}-{_mon(d)}-{d.year}",
    "DD-Mon-YYYY": lambda d: f"{d.day:02d}-{_mon(d)}-{d.year}",
    "D Mon YYYY": lambda d: f"{d.day} {_mon(d)} {d.year}",
    "DD Mon YYYY": lambda d: f"{d.day:02d} {_mon(d)} {d.year}",
    "D Month YYYY": lambda d: f"{d.day} {_month(d)} {d.year}",
    "Mon D, YYYY": lambda d: f"{_mon(d)} {d.day}, {d.year}",
    "Month D, YYYY": lambda d: f"{_month(d)} {d.day}, {d.year}",
}


def _twelve(d):
    return f"{(d.hour - 1) % 12 + 1}", "AM" if d.hour < 12 else "PM"


_TIME_FORMATS = {
    " HH:MM": lambda d: f" {d.hour:02d}:{d.minute:02d}",
    " H:MM": lambda d: f" {d.hour}:{d.minute:02d}",
    " HH:MM:SS": lambda d: f" {d.hour:02d}:{d.minute:02d}:{d.second:02d}",
    " H:MM:SS": lambda d: f" {d.hour}:{d.minute:02d}:{d.second:02d}",
    " H:MM AM/PM": lambda d: " {0}:{2:02d} {1}".format(*_twelve(d), d.minute),
    " H:MM:SS AM/PM": lambda d: " {0}:{2:02d}:{3:02d} {1}".format(*_twelve(d), d.minute,
                                                                 d.second),
    "THH:MM:SS": lambda d: f"T{d.hour:02d}:{d.minute:02d}:{d.second:02d}",
}
# The smallest step of time each format can show, in seconds.
TIME_STEPS = {name: 1 if "SS" in name else 60 for name in _TIME_FORMATS}


def _with_time(write_date, write_time):
    def write(d):
        if not isinstance(d, datetime.datetime):
            d = datetime.datetime.combine(d, datetime.time())
        return write_date(d) + write_time(d)
    return write


_DATE_TIME_FORMATS = {}
for _date_name, _write_date in _DATE_FORMATS.items():
    for _time_name, _write_time in _TIME_FORMATS.items():
        if _time_name.startswith("T") and _date_name != "YYYY-MM-DD":
            continue  # 2024-03-01T12:00:00 is the only common form with a T
        _DATE_TIME_FORMATS[_date_name + _time_name] = _with_time(_write_date, _write_time)
FORMATS = {**_DATE_FORMATS, **_DATE_TIME_FORMATS}


def time_step(name: str) -> int | None:
    """Seconds between the times a format can show; None for a date alone."""
    for time_name, step in TIME_STEPS.items():
        if name.endswith(time_name):
            return step
    return None


@lru_cache(maxsize=1 << 16)
def read(text: str) -> tuple[tuple[str, datetime.datetime], ...]:
    """Return every (format, datetime) that would be written as exactly this text."""
    when, formats = datetime.time(), _DATE_FORMATS
    match = _TIME.fullmatch(text)
    if match:
        formats = _DATE_TIME_FORMATS
        when = _time(match)
        if when is None:
            return ()
        text_date = match["date"]
    else:
        text_date = text
    days = {_date(*fields) for fields in _readings(text_date)} - {None}
    found = []
    for date in sorted(days):
        moment = datetime.datetime.combine(date, when)
        found += [(name, moment) for name, write in formats.items() if write(moment) == text]
    return tuple(found)


def _readings(text: str) -> list[tuple]:
    """(year, month, day) for every way the text may be read."""
    found = []
    match = _ISO.fullmatch(text)
    if match:
        found.append((match[1], match[3], match[4]))
    for pattern in (_SLASH, _DOTTED):
        match = pattern.fullmatch(text)
        if match:
            year = _full_year(match[3])
            found += [(year, match[2], match[1]), (year, match[1], match[2])]
    match = _NAMED.fullmatch(text)
    if match and match[3] in _MONTH_INDEX:
        found.append((_full_year(match[4]), _MONTH_INDEX[match[3]], match[1]))
    match = _MONTH_FIRST.fullmatch(text)
    if match and match[1] in _MONTH_INDEX:
        found.append((match[3], _MONTH_INDEX[match[1]], match[2]))
    return found


def _full_year(year: str) -> int:
    if len(year) == 2:
        return int(year) + (2000 if int(year) < _CENTURY_PIVOT else 1900)
    return int(year)


def _time(match) -> datetime.time | None:
    hour, minute, second = int(match["h"]), int(match["m"]), int(match["s"] or 0)
    if match["ap"]:
        if not 1 <= hour <= 12:
            return None
        hour = hour % 12 + (12 if match["ap"] == "PM" else 0)
    try:
        return datetime.time(hour, minute, second)
    except ValueError:
        return None


def _date(year, month, day) -> datetime.date | None:
    try:
        return datetime.date(int(year), int(month), int(day))
    except ValueError:  # for example, 30 February
        return None
