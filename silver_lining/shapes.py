"""The form of a single value: integer, date, code and so on."""

from __future__ import annotations

import re
from functools import lru_cache
from typing import NamedTuple

_MONTH = "(?i:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)"
_MONTH_NAME = "(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]{0,6}"
_DAY = "(?:0?[1-9]|[12][0-9]|3[01])"
_NUM_MONTH = "(?:0?[1-9]|1[0-2])"
_YEAR = "(?:[0-9]{2}|[0-9]{4})"
_TIME = "(?:[ T][0-9]{1,2}:[0-9]{2}(?::[0-9]{2})?(?: [AP]M)?)?"
_DATE_STYLES = {
    "iso": re.compile(rf"[0-9]{{4}}-(?:0[1-9]|1[0-2])-(?:0[1-9]|[12][0-9]|3[01]){_TIME}"),
    "year-slash": re.compile(rf"[0-9]{{4}}/(?:0[1-9]|1[0-2])/(?:0[1-9]|[12][0-9]|3[01]){_TIME}"),
    "slash": re.compile(rf"{_DAY}/{_DAY}/[0-9]{{4}}{_TIME}"),
    "slash-short": re.compile(rf"{_DAY}/{_DAY}/[0-9]{{2}}{_TIME}"),
    "dotted": re.compile(rf"{_DAY}\.{_NUM_MONTH}\.{_YEAR}{_TIME}"),
    "day-month": re.compile(rf"{_DAY}-{_MONTH}"),
    "month-day": re.compile(rf"{_MONTH}-{_DAY}"),
    "day-month-year": re.compile(rf"{_DAY}-{_MONTH}-{_YEAR}{_TIME}"),
    "day-name-year": re.compile(rf"{_DAY} {_MONTH_NAME} [0-9]{{4}}{_TIME}"),
    "name-day-year": re.compile(rf"{_MONTH_NAME} {_DAY}, [0-9]{{4}}{_TIME}"),
}
_SCIENTIFIC = re.compile(r"-?[0-9](?:\.([0-9]+))?[Ee]\+([0-9]{2,3})")
_CODE = re.compile(r"([0-9]+)([A-Za-z])([0-9]+)")
_NUMBER = re.compile(r"[-+]?(?:[0-9][0-9,]*\.?[0-9]*|\.[0-9]+)(?:[Ee]-?[0-9]+)?")


class Shape(NamedTuple):
    """The form of a value, precise enough for the detectors' evidence rules."""

    kind: str  # integer, number, scientific, code, date or text
    size: int = 0  # integer: digits. scientific: exponent. code: digits before the letter
    detail: int | str = 0  # scientific: decimals. code: digits after the letter. date: style
    leading_zero: bool = False  # integers only
    zero_tail: bool = False  # integers over 15 digits whose extra digits are all 0
    round: bool = False  # the same, but with at least three more zeros before that
    lower: bool = False  # codes whose letter is lower case


TEXT = Shape("text")


@lru_cache(maxsize=1 << 16)
def shape_of(value: str) -> Shape:
    """Classify a value of at most MAX_VALUE_CHARS characters."""
    if value.isascii() and value.isdigit():
        zero_tail = len(value) > 15 and not value[15:].strip("0")
        return Shape("integer", len(value), 0, value[0] == "0" and len(value) > 1,
                     zero_tail, zero_tail and value[12:15] == "000")
    if not any(character in "0123456789" for character in value):
        return TEXT
    match = _SCIENTIFIC.fullmatch(value)
    if match:
        return Shape("scientific", int(match[2]), len(match[1] or ""))
    match = _CODE.fullmatch(value)
    if match:
        return Shape("code", len(match[1]), len(match[3]), lower=match[2].islower())
    for style, pattern in _DATE_STYLES.items():
        if pattern.fullmatch(value):
            return Shape("date", 0, style)
    return Shape("number") if _NUMBER.fullmatch(value) else TEXT
