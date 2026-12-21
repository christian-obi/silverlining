"""A model of what Excel does to a CSV when it opens and saves it.

Detectors use these functions to prove a repair: the proposed original must turn
back into exactly the damaged text. The `damage` command uses them to simulate
Excel. Only the damage this tool looks for is modelled; Excel does more.

The rules are the expected behaviour of Excel with English (US) settings. The
real files described in FIXTURES.md are the authority on whether they are right.
"""

from __future__ import annotations

import datetime
import re

MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
_FULL_NAMES = ("january", "february", "march", "april", "may", "june", "july", "august",
               "september", "october", "november", "december")
# Spellings read as a month. "MARC" is here because HGNC renamed MARC1 and MARC2
# along with the other date-like genes (FIXTURES.md, question 1).
_MONTH_NUMBERS = {name.lower(): i for i, name in enumerate(MONTHS, 1)}
_MONTH_NUMBERS.update({name: i for i, name in enumerate(_FULL_NAMES, 1)})
_MONTH_NUMBERS.update({"sept": 9, "marc": 3})
# February 29 exists only in some years, so it is left out.
_DAYS_IN_MONTH = (31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)

MAX_DIGITS = 15  # Excel keeps 15 significant digits
MAX_PLAIN_DIGITS = 11  # longer integers are shown in scientific notation
MAX_EXPONENT = 307  # anything larger is not a number to Excel, so it stays text

_MONTH_DAY = re.compile(r"([A-Za-z]+)[- ]?([0-9]{1,2})")
_CODE = re.compile(r"([0-9]+)[Ee]([0-9]{1,4})")
_INTEGER = re.compile(r"[0-9]+")


def month_and_number(text: str) -> tuple[int, int] | None:
    """SEPT2 -> (9, 2): the month Excel sees in the text, and the number after it."""
    match = _MONTH_DAY.fullmatch(text)
    month = _MONTH_NUMBERS.get(match[1].lower()) if match else None
    return (month, int(match[2])) if month else None


def as_date(text: str) -> str | None:
    """SEPT2 -> 2-Sep. None if Excel would not read the text as a day."""
    parts = month_and_number(text)
    if parts is None or not 1 <= parts[1] <= _DAYS_IN_MONTH[parts[0] - 1]:
        return None
    return f"{parts[1]}-{MONTHS[parts[0] - 1]}"


def as_month_year(text: str) -> str | None:
    """SEPT2 -> Sep-02: some versions of Excel read the number as a year.

    Seen in a published workbook: SEPT2 stored as September 2002 and shown as
    Sep-02. Which versions do this is not known, so both readings are kept.
    """
    parts = month_and_number(text)
    return f"{MONTHS[parts[0] - 1]}-{parts[1]:02d}" if parts else None


def as_integer(text: str) -> str | None:
    """02134 -> 2134, and 359876543210123 -> 3.59877E+14."""
    if not _INTEGER.fullmatch(text):
        return None
    digits = text.lstrip("0") or "0"
    if len(digits) <= MAX_PLAIN_DIGITS:
        return digits
    mantissa, exponent = _scientific(digits[:MAX_DIGITS], 5)
    if exponent + len(digits[MAX_DIGITS:]) > MAX_EXPONENT:
        return None
    # The General format drops zeros at the end of the decimals.
    mantissa = mantissa.rstrip("0").rstrip(".")
    return f"{mantissa}E+{exponent + len(digits[MAX_DIGITS:]):02d}"


def as_full_integer(text: str) -> str | None:
    """A long number in a cell formatted as Number: digits after the 15th are 0."""
    if not _INTEGER.fullmatch(text):
        return None
    digits = text.lstrip("0") or "0"
    return digits[:MAX_DIGITS] + "0" * len(digits[MAX_DIGITS:])


def as_scientific(text: str) -> str | None:
    """2E5 -> 2.00E+05. None if the text isn't digits, E, digits."""
    match = _CODE.fullmatch(text)
    if not match:
        return None
    digits = match[1].lstrip("0")
    if not digits:
        return "0.00E+00"
    mantissa, exponent = _scientific(digits[:MAX_DIGITS], 2)
    exponent += len(digits[MAX_DIGITS:]) + int(match[2])
    return f"{mantissa}E+{exponent:02d}" if exponent <= MAX_EXPONENT else None


def _scientific(digits: str, decimals: int) -> tuple[str, int]:
    """Round digits to a mantissa like '3.59877' and its exponent, half up."""
    exponent = len(digits) - 1
    keep = decimals + 1
    if len(digits) > keep:
        rounded = str((int(digits[:keep + 1]) + 5) // 10)
        exponent += len(rounded) - keep  # 9.999 rounds up to 10.00
        digits = rounded
    digits = digits[:keep].ljust(keep, "0")
    return f"{digits[0]}.{digits[1:]}", exponent


def as_serial(date: datetime.date, system: int = 1900) -> int | None:
    """The number Excel stores for a date, in its 1900 or 1904 date system."""
    if system == 1904:
        days = (date - datetime.date(1904, 1, 1)).days
        return days if days >= 0 else None
    days = (date - datetime.date(1899, 12, 31)).days
    if date >= datetime.date(1900, 3, 1):
        days += 1  # Excel believes that 1900-02-29 existed, and gives it serial 60
    return days if days >= 1 else None


# What each byte becomes when UTF-8 is misread as Windows-1252. Windows passes
# the five bytes that cp1252 leaves undefined through unchanged; Python rejects them.
_MISREAD = tuple(bytes([b]).decode("cp1252", "ignore") or chr(b) for b in range(256))
# The same for Mac Roman, the default of older Macs, which defines every byte.
_MISREAD_MAC = tuple(bytes([b]).decode("mac_roman") for b in range(256))
MISREAD_TABLES = {"Windows-1252": _MISREAD, "Mac Roman": _MISREAD_MAC}
_MISREAD_BYTES = {name: {character: b for b, character in enumerate(table)}
                  for name, table in MISREAD_TABLES.items()}


def misread_utf8(text: str, encoding: str = "Windows-1252") -> str:
    """café -> cafÃ©: what UTF-8 text looks like when read as Windows-1252."""
    table = MISREAD_TABLES[encoding]
    return "".join(table[b] for b in text.encode("utf-8"))


def misread_bytes(text: str, encoding: str = "Windows-1252") -> bytes | None:
    """The bytes behind misread text, or None if it can't have been misread."""
    try:
        return bytes(_MISREAD_BYTES[encoding][character] for character in text)
    except KeyError:
        return None


def misread_byte(character: str, encoding: str = "Windows-1252") -> int | None:
    """The byte one misread character stands for."""
    return _MISREAD_BYTES[encoding].get(character)


def open_and_save(text: str) -> str:
    """What a cell holds after a plain open and save as CSV."""
    for convert in (as_date, as_integer, as_scientific):
        result = convert(text)
        if result is not None:
            return result
    return text
