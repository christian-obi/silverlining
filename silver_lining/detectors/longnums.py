"""D3 and D4: long numbers that lost digits for good.

Excel keeps 15 significant digits and shows numbers of 12 or more digits in
scientific notation, rounded to 6. The missing digits are not in the file, so
these cells are only ever flagged.
"""

from __future__ import annotations

import math

from silver_lining import excel
from silver_lining.detectors.headers import subject
from silver_lining.findings import WEAK, Verdict
from silver_lining.profiler import MAX_VALUE_CHARS, ColumnProfile
from silver_lining.shapes import Shape, shape_of

TRUNCATED = "truncated_15"
SCIENTIFIC = "sci_notation"

MAX_CHANCE = 0.001  # accepted probability that a clean column looks truncated
MIN_NUMBER_SHARE = 0.95  # an ID column holds little else; leaves room for N/A
MIN_EXPONENT = excel.MAX_PLAIN_DIGITS  # 12 digits, the first to be shown as E+11
MAX_DECIMALS = 5
ID_WORDS = {"id", "ids", "imei", "ean", "upc", "gtin", "isbn", "barcode", "tracking", "account",
            "card", "serial", "phone"}
ID_QUALIFIERS = ("number", "numbers", "num", "no", "code", "codes")


def detect_truncated(column: ColumnProfile):
    """Find IDs of 16 or more digits in which every digit after the 15th is 0."""
    total: dict[int, int] = {}
    zeroed: dict[int, int] = {}
    for shape, count in column.shapes.items():
        if shape.kind == "integer" and shape.size > excel.MAX_DIGITS:
            total[shape.size] = total.get(shape.size, 0) + count
            # Amounts like 1500000000000000000 end in zeros for another reason.
            if shape.zero_tail and not shape.round:
                zeroed[shape.size] = zeroed.get(shape.size, 0) + count
    # Each width is judged alone: a 16-digit ID ends in one 0 quite often by
    # chance, but an 18-digit ID rarely ends in three.
    widths = {size for size, count in zeroed.items()
              if _chance(count, total[size] * 10.0 ** (excel.MAX_DIGITS - size)) <= MAX_CHANCE}
    if not widths:
        return None

    def judge(value: str) -> Verdict | None:
        if not (value.isascii() and value.isdigit()) or value[excel.MAX_DIGITS:].strip("0"):
            return None
        size = min(len(value), MAX_VALUE_CHARS)
        if size not in widths:
            return None
        return Verdict(TRUNCATED, (), None, WEAK,
                       f"{zeroed[size]} of {total[size]} numbers of this length have only zeros "
                       f"after digit 15, where Excel stops; the real digits are lost")

    return judge


def _chance(seen: int, expected: float) -> float:
    """Upper limit on the probability of `seen` or more where `expected` is usual.

    This is the Chernoff bound for rare events. It needs no large sums and can
    only overstate the probability, which errs towards finding nothing.
    """
    if seen <= expected:
        return 1.0
    return math.exp(seen - expected - seen * math.log(seen / expected))


def detect_scientific(column: ColumnProfile):
    """Find IDs shown like 3.59877E+14."""
    shortened = long_integers = integers = 0
    for shape, count in column.shapes.items():
        if _is_shortened(shape):
            shortened += count
        elif shape.kind == "integer":
            integers += count
            if shape.size > excel.MAX_PLAIN_DIGITS:
                long_integers += count
    if not shortened or (shortened + integers) / column.values < MIN_NUMBER_SHARE:
        return None  # measurements usually mix in decimals or small exponents
    if subject(column.name, ID_QUALIFIERS) in ID_WORDS:
        evidence = "the header says these are IDs"
    elif long_integers:
        evidence = f"{long_integers} other values are whole numbers of 12 or more digits"
    else:
        return None

    def judge(value: str) -> Verdict | None:
        shape = shape_of(value[:MAX_VALUE_CHARS])
        if not _is_shortened(shape):
            return None
        return Verdict(SCIENTIFIC, (), None, WEAK,
                       f"{evidence}; Excel rounded this one, of about {shape.size + 1} digits, "
                       f"and the real digits are lost")

    return judge


def _is_shortened(shape: Shape) -> bool:
    return (shape.kind == "scientific" and shape.size >= MIN_EXPONENT
            and shape.detail <= MAX_DECIMALS)
