"""D1: gene symbols that Excel turned into dates, such as SEPT2 -> 2-Sep.

Excel reads SEPT2 as a date in one of two ways: as 2 September, shown 2-Sep, or
as September 2002, shown Sep-02. Every damaged form is therefore read back as a
month and a number, and the official symbols that give that pair are the
candidates. Dates written in full, and serial numbers, are read the same way.
"""

from __future__ import annotations

import datetime
import re
from collections import defaultdict

from silver_lining import excel
from silver_lining.data.genes import DATE_LIKE_ALIASES, MODERN_SYMBOLS, known_symbols
from silver_lining.findings import AMBIGUOUS, HEADER, PROVEN, STRONG, WEAK, Verdict
from silver_lining.profiler import ColumnProfile
from silver_lining.shapes import shape_of

KIND = "gene_date"
MIN_SYMBOL_SHARE = 0.60  # share of distinct non-date names that are known symbols
MIN_SYMBOLS = 5  # distinct known symbols needed
MAX_DATE_SHARE = 0.50  # a column that is mostly dates is a date column
MIN_STYLE_SHARE = 0.80  # agreement needed on SEPT2 or Sept2
MIN_SETTLING_SERIALS = 2  # serials needed to show how Excel read the others

# Lists such as "TP53;MDM2" or "TP53 /// MDM2" count as several names. Excel
# never turns a list into a date, but the names in it show what the column is.
_LIST = re.compile(r"\s*(?:///|[;|,])\s*")
_MIDNIGHT = re.compile(r"[ T]0{1,2}:00(?::00)?$")

# English month names, plus other languages' names for the months of the
# date-prone genes: March, September and December.
_MONTH_NUMBER = {name.lower(): month for month, name in enumerate(excel.MONTHS, 1)}
_MONTH_NUMBER.update({name: month for month, names in {
    3: ("mars", "mrz", "mär", "maart", "marzo", "março", "març"),
    9: ("sept", "set", "sett"),
    12: ("dez", "déc", "dic"),
}.items() for name in names})
_WORD = r"([^\W\d_]+)\.?"
_GAP = r"(?:\.\s?|[- /])"  # 2-Sep, 2 Sep, 2.Sep, 2. Sep, but never SEPT2
_DAY_FIRST = re.compile(rf"([0-9]{{1,2}}){_GAP}{_WORD}")
_MONTH_FIRST = re.compile(rf"{_WORD}{_GAP}([0-9]{{1,2}})")  # Sep-02, Sep-2
_DAY_MONTH_YEAR = re.compile(rf"([0-9]{{1,2}}){_GAP}{_WORD}{_GAP}([0-9]{{2}}|[0-9]{{4}})")
_NUMERIC = re.compile(r"([0-9]{1,4})[-/.]([0-9]{1,2})[-/.]([0-9]{1,4})")

# Excel puts the year in which the file was opened, so only recent serials count.
FIRST_YEAR = 2000
# Excel stores a gene as a day of the year the file is edited in, never a later
# year. 50649 is an Entrez ID, not 1 September 2038.
LAST_YEAR = datetime.date.today().year + 1
_EPOCHS = {1900: datetime.date(1899, 12, 30), 1904: datetime.date(1904, 1, 1)}


class Reading:
    """One way of reading a damaged value back as a month and a number."""

    def __init__(self, month: int, number: int, how: str, settles: tuple = ()):
        self.month, self.number, self.how = month, number, how
        self.settles = settles  # for serials: (date system, day or year, year)


def detect(column: ColumnProfile, modern: bool = False):
    """Return a judge for a gene column, or None for any other column."""
    dates = column.count("date")
    if dates / column.values > MAX_DATE_SHARE:
        return None
    names = {item for value in column.distinct for item in _LIST.split(value)
             if item and not _readings(item)[0]}
    symbols = [name for name in names if name.upper() in known_symbols()]
    if len(symbols) < MIN_SYMBOLS or len(symbols) / len(names) < MIN_SYMBOL_SHARE:
        return None
    evidence = f"{len(symbols)} of {len(names)} distinct names in this column are known genes"
    spell = _spelling(symbols)
    settled = _how_serials_were_made(column)

    def judge(value: str) -> Verdict | None:
        readings, confidence = _readings(value)
        serial = bool(readings) and bool(readings[0].settles)
        if serial and settled:
            readings = [r for r in readings if r.settles[:2] == settled[:2]]
            confidence = HEADER
        if not readings:
            return None
        former = []
        for symbol in MODERN_SYMBOLS:
            parts = excel.month_and_number(symbol)
            if any(parts == (r.month, r.number) for r in readings) and symbol not in former:
                former.append(symbol)
        names = [MODERN_SYMBOLS[symbol] for symbol in former] if modern else former
        if spell:
            candidates = tuple(dict.fromkeys(spell(name) for name in names))
        else:  # human and mouse spelling are both in use, so both are possible
            candidates = tuple(style(name) for name in names
                               for style in (str.upper, str.capitalize))
        if not candidates:
            if serial:
                return None  # an ordinary number, not the serial of a gene date
            aliases = [a for a in DATE_LIKE_ALIASES
                       if any(excel.month_and_number(a) == (r.month, r.number) for r in readings)]
            hint = f"; it may be the alias {' or '.join(aliases)}" if aliases else ""
            return Verdict(KIND, (), None, WEAK,
                           f"{evidence}, but no official symbol becomes '{value}'{hint}")
        if len(candidates) > 1:
            return Verdict(KIND, candidates, None, AMBIGUOUS,
                           f"{evidence}; '{value}' could be {' or '.join(candidates)}")
        how = {"day": "read as a day", "year": "read as a year"}
        detail = " and".join(sorted({how[r.how] for r in readings if r.how in how}))
        return Verdict(KIND, candidates, candidates[0], confidence,
                       f"{evidence}; only {candidates[0]} explains '{value}'"
                       + (f" (its number {detail})" if detail else ""))

    judge.column_type = "gene_symbol"
    return judge


def _how_serials_were_made(column: ColumnProfile):
    """Use the column's serials to settle how Excel read them, if they agree.

    Excel converts all the genes in a file in the same way and in the same year.
    So if every serial that matches a gene does so in one date system, as a day
    of one year, or as a year, that is how the rest were made too.
    """
    matches = defaultdict(set)
    for value in column.distinct:
        readings, _ = _readings(value)
        for reading in readings:
            if reading.settles and any(excel.month_and_number(symbol)
                                       == (reading.month, reading.number)
                                       for symbol in MODERN_SYMBOLS):
                matches[reading.settles if reading.how == "day" else reading.settles[:2]].add(value)
    serials = set().union(*matches.values()) if matches else set()
    if len(serials) < MIN_SETTLING_SERIALS:
        return None
    full = [key for key, values in matches.items() if values == serials]
    return full[0] if len(full) == 1 else None


def _spelling(symbols: list[str]):
    """How this column writes symbols: SEPT2 (human), Sept2 (mouse) or sept2."""
    # A one-letter symbol looks the same in human and mouse spelling.
    symbols = [s for s in symbols if sum(c.isalpha() for c in s) > 1]
    styles = {"upper": str.upper, "title": str.capitalize, "lower": str.lower}
    counts = {name: sum(s == style(s) for s in symbols) for name, style in styles.items()}
    total = sum(counts.values())
    name = max(counts, key=lambda key: counts[key])
    if not total or counts[name] / total < MIN_STYLE_SHARE:
        return None
    return styles[name]


def _month(word: str) -> int | None:
    return _MONTH_NUMBER.get(word.lower())


def _readings(value: str) -> tuple[list[Reading], float]:
    """Every (month, number) a value could stand for, and how usual its form is."""
    value = value.strip()
    if value.isascii() and value.isdigit():
        return _serial_readings(int(value)) if len(value) == 5 else [], WEAK
    match = _DAY_FIRST.fullmatch(value)
    if match and _month(match[2]):
        # 2-Sep is exactly what English Excel writes; other spellings are other
        # languages' versions of Excel, or later edits.
        usual = re.fullmatch(r"[0-9]{1,2}-[A-Z][a-z]{2}", value) is not None
        return [Reading(_month(match[2]), int(match[1]), "day")], PROVEN if usual else HEADER
    match = _MONTH_FIRST.fullmatch(value)
    if match and _month(match[1]):
        # Sep-02 is how Excel shows September 2002; Sep-2 is not an Excel form.
        number = match[2]
        return ([Reading(_month(match[1]), int(number), "year")],
                STRONG if len(number) == 2 else WEAK)
    match = _DAY_MONTH_YEAR.fullmatch(value)
    if match and _month(match[2]):
        return [Reading(_month(match[2]), int(match[1]), "day")], HEADER
    value = _MIDNIGHT.sub("", value)
    match = _NUMERIC.fullmatch(value)
    if not match:
        return [], WEAK
    parts = [int(part) for part in match.groups()]
    if len(match[1]) == 4:  # 2026-09-02, or 2002-09-01 for September 2002
        orders = [(parts[1], parts[2], parts[0])]
    elif len(match[3]) == 4:  # 9/2/2026 is 2 September in the US, 9 February elsewhere
        orders = [(parts[0], parts[1], parts[2]), (parts[1], parts[0], parts[2])]
    else:
        return [], WEAK
    readings = []
    for month, day, year in orders:
        if 1 <= month <= 12 and 1 <= day <= 31:
            readings.append(Reading(month, day, "day"))
            if day == 1:
                readings.append(Reading(month, year % 100, "year"))
    return readings, HEADER


def _serial_readings(serial: int) -> list[Reading]:
    """A serial number in both date systems, as a day and, on the 1st, as a year."""
    readings = []
    for system, epoch in _EPOCHS.items():
        date = epoch + datetime.timedelta(serial)  # right for every year read here
        if FIRST_YEAR <= date.year <= LAST_YEAR:
            readings.append(Reading(date.month, date.day, "day", (system, "day", date.year)))
        # Read as a year, the number of a gene is from 1 to 14: 2001 to 2014.
        if date.day == 1 and FIRST_YEAR <= date.year < FIRST_YEAR + 30:
            readings.append(Reading(date.month, date.year % 100, "year",
                                    (system, "year", date.year)))
    return readings
