"""Every way a date can be written, and every way a written date can be read.

03/04/2024 may be 3 April or 4 March, and may or may not be padded on purpose.
Instead of guessing, read() returns every format that could have produced the
exact text. A column's format is then whatever fits all of its values.
"""

from __future__ import annotations

import datetime
import re
from functools import lru_cache

from silver_lining.excel import MONTHS

# Excel reads the years 00 to 29 as 2000 to 2029, and 30 to 99 as 1930 to 1999.
_CENTURY_PIVOT = 30

_ISO = re.compile(r"([0-9]{4})-([0-9]{2})-([0-9]{2})")
_SLASH = re.compile(r"([0-9]{1,2})/([0-9]{1,2})/([0-9]{4})")
_NAMED = re.compile(r"([0-9]{1,2})-([A-Z][a-z]{2})-([0-9]{4}|[0-9]{2})")

FORMATS = {
    "YYYY-MM-DD": lambda d: d.isoformat(),
    "D/M/YYYY": lambda d: f"{d.day}/{d.month}/{d.year}",
    "DD/MM/YYYY": lambda d: f"{d.day:02d}/{d.month:02d}/{d.year}",
    "M/D/YYYY": lambda d: f"{d.month}/{d.day}/{d.year}",
    "MM/DD/YYYY": lambda d: f"{d.month:02d}/{d.day:02d}/{d.year}",
    "D-Mon-YY": lambda d: f"{d.day}-{MONTHS[d.month - 1]}-{d.year % 100:02d}",
    "DD-Mon-YY": lambda d: f"{d.day:02d}-{MONTHS[d.month - 1]}-{d.year % 100:02d}",
    "D-Mon-YYYY": lambda d: f"{d.day}-{MONTHS[d.month - 1]}-{d.year}",
    "DD-Mon-YYYY": lambda d: f"{d.day:02d}-{MONTHS[d.month - 1]}-{d.year}",
}


@lru_cache(maxsize=1 << 16)
def read(text: str) -> tuple[tuple[str, datetime.date], ...]:
    """Return every (format, date) that would be written as exactly this text."""
    dates = set()
    match = _ISO.fullmatch(text)
    if match:
        dates.add(_date(match[1], match[2], match[3]))
    match = _SLASH.fullmatch(text)
    if match:
        dates.add(_date(match[3], match[2], match[1]))
        dates.add(_date(match[3], match[1], match[2]))
    match = _NAMED.fullmatch(text)
    if match and match[2] in MONTHS:
        year = int(match[3])
        if len(match[3]) == 2:
            year += 2000 if year < _CENTURY_PIVOT else 1900
        dates.add(_date(year, MONTHS.index(match[2]) + 1, match[1]))
    return tuple((name, date) for name, write in FORMATS.items()
                 for date in sorted(dates - {None}) if write(date) == text)


def _date(year, month, day) -> datetime.date | None:
    try:
        return datetime.date(int(year), int(month), int(day))
    except ValueError:  # for example, 30 February
        return None
