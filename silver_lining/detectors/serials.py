"""D7: dates that became Excel's serial numbers, such as 2024-03-01 -> 45352."""

from __future__ import annotations

import datetime

from silver_lining import excel
from silver_lining.dates import FORMATS
from silver_lining.findings import AMBIGUOUS, STRONG, WEAK, Verdict
from silver_lining.profiler import ColumnProfile

KIND = "date_serial"
MIN_DATE_SHARE = 0.60
MIN_FORMAT_SHARE = 0.95  # for a format that has exceptions
MARGIN = datetime.timedelta(days=366)  # how far outside the column's dates to look
SAFE_DIGITS = 5  # shorter numbers are serials for dates before May 1927
FAKE_LEAP_DAY = 60  # Excel's 1900-02-29, which never existed
MAX_DIGITS = 7  # the last serial, for 9999-12-31, is 2958465
YEARS = range(1500, 2101)  # 1950 in a date column is more likely a year

# Day 0 of each date system. In the 1900 system this is right from 1 March 1900,
# and every candidate is checked against the model of Excel anyway.
_EPOCHS = {1900: datetime.date(1899, 12, 30), 1904: datetime.date(1904, 1, 1)}


def detect(column: ColumnProfile):
    """Return a judge for a column of dates whose format is known, or None."""
    dates = column.count("date")
    if not column.count("integer") or dates / column.values < MIN_DATE_SHARE:
        return None
    formats = [name for name, count in column.date_formats.items() if count == dates]
    if not formats:
        formats = [name for name, count in column.date_formats.items()
                   if count / dates >= MIN_FORMAT_SHARE]
    if not formats:
        return None
    formats.sort(key=list(FORMATS).index)
    evidence = f"{dates} of {column.values} values in this column are dates"

    def originals(serial: int, system: int) -> list[str]:
        """The dates this serial can stand for, in each format the column may use."""
        found = []
        for name in formats:
            first, last = column.date_range[name]
            for epoch in {_EPOCHS[system], _EPOCHS[system] + datetime.timedelta(1)}:
                try:
                    date = epoch + datetime.timedelta(serial)
                    in_range = first - MARGIN <= date <= last + MARGIN
                except OverflowError:
                    continue
                text = FORMATS[name](date)
                if in_range and excel.as_serial(date, system) == serial and text not in found:
                    found.append(text)
        return found

    # A file uses one date system throughout, so a serial that fits only one of
    # them settles the rest. Both stay possible if there is no such serial.
    fits = {system: {value for value in column.distinct
                     if len(value) == SAFE_DIGITS and _is_serial(value)
                     and originals(int(value), system)} for system in _EPOCHS}
    only_1900, only_1904 = bool(fits[1900] - fits[1904]), bool(fits[1904] - fits[1900])
    use_1900 = only_1900 or not only_1904
    use_1904 = only_1904 or not only_1900

    def judge(value: str) -> Verdict | None:
        if not _is_serial(value):
            return None
        serial = int(value)
        if serial == FAKE_LEAP_DAY and any(
                column.date_range[name][0].year <= 1900 for name in formats):
            return Verdict(KIND, (), None, WEAK,
                           f"{evidence}; {serial} is Excel's 1900-02-29, a day that never existed")
        usual = originals(serial, 1900) if use_1900 else []
        other = originals(serial, 1904) if use_1904 else []
        candidates = tuple(usual + [text for text in other if text not in usual])
        if not candidates:
            return None
        if len(candidates) > 1:
            return Verdict(KIND, candidates, None, AMBIGUOUS,
                           f"{evidence}; {value} could be {' or '.join(candidates)}")
        text = candidates[0]
        if len(value) < SAFE_DIGITS:
            return Verdict(KIND, candidates, None, WEAK,
                           f"{evidence}; {value} may be {text}, but may also be just a number")
        if other:
            return Verdict(KIND, candidates, text, WEAK,
                           f"{evidence}; {value} is {text} in the 1904 date system of older "
                           f"Mac files, and fits no date in the usual one")
        return Verdict(KIND, candidates, text, STRONG,
                       f"{evidence}; {value} is Excel's number for {text}")

    return judge


def _is_serial(value: str) -> bool:
    """True for a whole number that could be a serial and isn't likely a year."""
    return (value.isascii() and value.isdigit() and value[0] != "0"
            and len(value) <= MAX_DIGITS and int(value) not in YEARS)
