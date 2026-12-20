"""D1: gene symbols that Excel turned into dates, such as SEPT2 -> 2-Sep."""

from __future__ import annotations

import datetime
import re

from silver_lining import excel
from silver_lining.data.genes import DATE_LIKE_ALIASES, MODERN_SYMBOLS, known_symbols
from silver_lining.findings import AMBIGUOUS, HEADER, PROVEN, WEAK, Verdict, explain
from silver_lining.profiler import ColumnProfile, shape_of

KIND = "gene_date"
MIN_SYMBOL_SHARE = 0.60  # share of distinct non-date values that are known symbols
MIN_SYMBOLS = 5  # distinct known symbols needed
MAX_DATE_SHARE = 0.50  # a column that is mostly dates is a date column
MIN_STYLE_SHARE = 0.80  # agreement needed on SEPT2 or Sept2

# Excel uses the year in which the file was opened, so only recent serials count.
FIRST_SERIAL = excel.as_serial(datetime.date(2000, 1, 1))
LAST_SERIAL = excel.as_serial(datetime.date(2040, 12, 31))

_STYLES = {"upper": str.upper, "title": str.capitalize, "lower": str.lower}
_MIDNIGHT = re.compile(r"[ T]0{1,2}:00(?::00)?$")


def detect(column: ColumnProfile, modern: bool = False):
    """Return a judge for a gene column, or None for any other column."""
    dates = column.count("date")
    if dates / column.values > MAX_DATE_SHARE or not (dates or column.count("integer")):
        return None
    others = [value for value in column.distinct if shape_of(value).kind != "date"]
    symbols = [value for value in others if value.upper() in known_symbols()]
    if len(symbols) < MIN_SYMBOLS or len(symbols) / len(others) < MIN_SYMBOL_SHARE:
        return None
    evidence = f"{len(symbols)} of {len(others)} distinct names in this column are known genes"
    spell = _spelling(symbols)

    def judge(value: str) -> Verdict | None:
        readings, confidence = _read_date(value)
        if not readings:
            return None
        former = [s for day in readings for s in explain(day, MODERN_SYMBOLS, excel.as_date)]
        names = [MODERN_SYMBOLS[symbol] for symbol in former] if modern else former
        if spell:
            candidates = tuple(spell(name) for name in names)
        else:  # human and mouse spelling are both in use, so both are possible
            candidates = tuple(style(name) for name in names
                               for style in (str.upper, str.capitalize))
        if not candidates:
            if shape_of(value).kind == "integer":
                return None  # an ordinary number, not the serial of a gene date
            aliases = [alias for day in readings
                       for alias in explain(day, DATE_LIKE_ALIASES, excel.as_date)]
            hint = f"; it may be the alias {' or '.join(aliases)}" if aliases else ""
            return Verdict(KIND, (), None, WEAK,
                           f"{evidence}, but no official symbol becomes '{value}'{hint}")
        if len(candidates) > 1:
            return Verdict(KIND, candidates, None, AMBIGUOUS,
                           f"{evidence}; '{value}' could be {' or '.join(candidates)}")
        return Verdict(KIND, candidates, candidates[0], confidence,
                       f"{evidence}; only {candidates[0]} explains '{value}'")

    return judge


def _spelling(symbols: list[str]):
    """How this column writes symbols: SEPT2 (human), Sept2 (mouse) or sept2."""
    # A one-letter symbol looks the same in human and mouse spelling.
    symbols = [s for s in symbols if sum(c.isalpha() for c in s) > 1]
    counts = {name: sum(s == style(s) for s in symbols) for name, style in _STYLES.items()}
    total = sum(counts.values())
    name = max(counts, key=lambda key: counts[key])
    if not total or counts[name] / total < MIN_STYLE_SHARE:
        return None
    return _STYLES[name]


def _read_date(value: str) -> tuple[list[str], float]:
    """Every day a value could mean, written like '2-Sep', and how usual the form is."""
    shape = shape_of(value)
    if shape.kind == "integer":
        serial = int(value) if shape.size == 5 else 0
        if not FIRST_SERIAL <= serial <= LAST_SERIAL:
            return [], WEAK
        date = datetime.date(1899, 12, 30) + datetime.timedelta(serial)
        return [_day(date.day, date.month)], WEAK
    if shape.kind != "date":
        return [], WEAK
    if shape.detail in ("day-month", "day-month-year"):
        day, month = value.split("-")[:2]
        # Only the plain form is what Excel itself writes for a gene.
        return ([f"{int(day)}-{month.capitalize()}"],
                PROVEN if shape.detail == "day-month" else HEADER)
    if shape.detail == "month-day":
        month, day = value.split("-")
        return [f"{int(day)}-{month.capitalize()}"], WEAK
    value = _MIDNIGHT.sub("", value)
    if ":" in value:  # a real time of day never comes from a gene
        return [], WEAK
    if shape.detail == "iso":
        return [_day(int(value[8:10]), int(value[5:7]))], HEADER
    first, second = (int(part) for part in value.split("/")[:2])
    # 9/2/2026 is 2 September in the US and 9 February elsewhere. Try both.
    pairs = {(second, first), (first, second)}
    return [_day(day, month) for day, month in sorted(pairs) if month <= 12], HEADER


def _day(day: int, month: int) -> str:
    return f"{day}-{excel.MONTHS[month - 1]}"
