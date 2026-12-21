"""D7: dates that became Excel's serial numbers, such as 2024-03-01 -> 45352."""

from __future__ import annotations

import datetime
import re
from fractions import Fraction

from silver_lining import excel
from silver_lining.dates import FORMATS, time_step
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
MAX_TIMES = 3  # list at most this many times for a serial with a fraction
SIGNIFICANT_DIGITS = 15  # what Excel keeps of a number
# A date and time saved in General format, such as 45352.5 for 2024-03-01 12:00
_WITH_FRACTION = re.compile(r"([1-9][0-9]{0,6})\.([0-9]{1,15})")
_SECONDS_A_DAY = 86400

# Day 0 of each date system. In the 1900 system this is right from 1 March 1900,
# and every candidate is checked against the model of Excel anyway.
_EPOCHS = {1900: datetime.datetime(1899, 12, 30), 1904: datetime.datetime(1904, 1, 1)}


def detect(column: ColumnProfile):
    """Return a judge for a column of dates whose format is known, or None."""
    dates = column.count("date")
    numbers = column.count("integer") + column.count("number")  # 45352, or 45352.5
    if not numbers or dates / column.values < MIN_DATE_SHARE:
        return None
    formats = [name for name, count in column.date_formats.items() if count == dates]
    if not formats:
        formats = [name for name, count in column.date_formats.items()
                   if count / dates >= MIN_FORMAT_SHARE]
    if not formats:
        return None
    formats.sort(key=list(FORMATS).index)
    evidence = f"{dates} of {column.values} values in this column are dates"

    def days(serial: int, system: int, names: list[str]) -> list[tuple[str, datetime.datetime]]:
        """(format, midnight) for each date this serial may be, near the column's dates."""
        found = []
        for name in names:
            first, last = column.date_range[name]
            for epoch in {_EPOCHS[system], _EPOCHS[system] + datetime.timedelta(1)}:
                try:
                    date = epoch + datetime.timedelta(serial)
                    in_range = first - MARGIN <= date <= last + MARGIN
                except OverflowError:
                    continue
                if in_range and excel.as_serial(date.date(), system) == serial:
                    found.append((name, date))
        return found

    def originals(serial: int, system: int) -> list[str]:
        """The dates this serial can stand for, in each format the column may use."""
        found: list[str] = []
        for name, date in days(serial, system, formats):
            text = FORMATS[name](date)
            if text not in found:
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

    timed = [name for name in formats if time_step(name)]

    def with_time(value: str) -> Verdict | None:
        """45352.5. Excel may have rounded the time, so this is never repaired."""
        match = _WITH_FRACTION.fullmatch(value) if timed else None
        if not match:
            return None
        whole, fraction = int(match[1]), Fraction(int(match[2]), 10 ** len(match[2]))
        # Read it first as all of Excel's digits, then as rounded to those shown.
        # Digits past the 15th are noise, as in 45352.520833333336.
        exact = Fraction(1, 2 * 10 ** max(0, SIGNIFICANT_DIGITS - len(match[1])))
        if len(match[1]) + len(match[2]) > SIGNIFICANT_DIGITS:
            exact *= 2
        for error in (exact, Fraction(1, 2 * 10 ** len(match[2]))):
            found: list[str] = []
            for system in [1900] * use_1900 + [1904] * use_1904:
                for name, date in days(whole, system, timed):
                    for moment in _times(date, fraction, error, time_step(name)):
                        text = FORMATS[name](moment)
                        if text not in found:
                            found.append(text)
            if found:
                break
        if not found:
            return None
        if len(found) > MAX_TIMES:
            return Verdict(KIND, (), None, AMBIGUOUS,
                           f"{evidence}; {value} is a date and time, but too few of its "
                           f"decimals are left to say which time")
        return Verdict(KIND, tuple(found), None, WEAK,
                       f"{evidence}; {value} looks like {' or '.join(found)}, but Excel may "
                       f"have rounded the time, so it is not repaired")

    def judge(value: str) -> Verdict | None:
        if not _is_serial(value):
            return with_time(value)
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


def _times(day: datetime.datetime, fraction: Fraction, error: Fraction,
           step: int) -> list[datetime.datetime]:
    """Times on a day, in whole steps, whose fraction of the day is within error."""
    low = max(Fraction(0), (fraction - error) * _SECONDS_A_DAY)
    high = min(Fraction(_SECONDS_A_DAY - 1), (fraction + error) * _SECONDS_A_DAY)
    first = -(-low // step) * step
    return [day + datetime.timedelta(seconds=int(second))
            for second in range(int(first), int(high) + 1, step)][:MAX_TIMES + 1]
