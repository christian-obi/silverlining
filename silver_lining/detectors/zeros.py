"""D2: codes that lost their leading zeros, such as 02134 -> 2134.

Excel strips every zero in a column, and the result looks exactly like a list
of ordinary whole numbers. So this needs evidence from outside the damaged
values: a code in the column that kept its zero, or a header that says what the
column is.
"""

from __future__ import annotations

import re

from silver_lining import excel
from silver_lining.findings import HEADER, STRONG, WEAK, Verdict, explain
from silver_lining.profiler import ColumnProfile

KIND = "leading_zero"
MIN_DIGIT_SHARE = 0.95  # leaves room for N/A and similar
MIN_WIDTH = 3
MIN_FULL_WIDTH_SHARE = 0.60  # full-width codes, when a surviving zero is the evidence
MAX_SHORT_PER_WITNESS = 10  # about 1 code in 10 starts with 0, so expect no more
MIN_HEADER_SHARE = 0.25  # full-width codes, when the header is the evidence
MAX_MISSING_ZEROS = 2

CODE_WIDTH = 5  # ZIP and county FIPS codes
# The smallest real code. Anything lower can't be a damaged one.
ZIP_MINIMUM, FIPS_MINIMUM = 501, 1001
_POSTAL_WORDS = {"postcode", "postal", "plz"}  # five digits in some countries only


def detect(column: ColumnProfile):
    """Return a judge for a column of fixed-width codes, or None."""
    widths: dict[int, int] = {}
    with_zero: dict[int, int] = {}
    for shape, count in column.shapes.items():
        if shape.kind == "integer":
            widths[shape.size] = widths.get(shape.size, 0) + count
            if shape.leading_zero:
                with_zero[shape.size] = with_zero.get(shape.size, 0) + count
    digits = sum(widths.values())
    if not digits or digits / column.values < MIN_DIGIT_SHARE:
        return None
    width = max(widths)
    share = widths[width] / digits
    short = digits - widths[width]
    if not short or width < MIN_WIDTH or set(with_zero) - {width}:
        return None  # nothing is short, or codes of different widths are mixed

    witnesses = with_zero.get(width, 0)
    header, minimum = _header_evidence(column.name)
    options = []
    if witnesses and share >= MIN_FULL_WIDTH_SHARE:
        options.append((STRONG if short <= MAX_SHORT_PER_WITNESS * witnesses else WEAK,
                        f"{witnesses} of the {width}-digit codes in this column start with 0"))
    if header and width == CODE_WIDTH:
        options.append((header if share >= MIN_HEADER_SHARE else WEAK,
                        f"the header suggests {width}-digit codes, and {share:.0%} have that length"))
    if not options:
        return None
    confidence, evidence = max(options)

    def judge(value: str) -> Verdict | None:
        if not (value.isascii() and value.isdigit()) or len(value) >= width:
            return None
        candidates = explain(value, [value.zfill(width)], excel.as_integer)
        if not candidates:
            return None
        missing = width - len(value)
        if missing > MAX_MISSING_ZEROS:
            doubt = f", but losing {missing} zeros is unusual"
        elif int(value) < minimum:
            doubt = f", but {candidates[0]} is not a real code"
        else:
            doubt = ""
        if doubt:
            return Verdict(KIND, candidates, None, WEAK, evidence + doubt)
        return Verdict(KIND, candidates, candidates[0], confidence,
                       f"{evidence}; '{value}' is missing {missing}")

    return judge


def _header_evidence(name: str) -> tuple[float, int]:
    """Confidence given by a header, and the smallest code it allows.

    Only the last word counts: "billing_zip" holds ZIP codes, "zip_size" doesn't.
    """
    name = re.sub(r"#\d+$", "", name)  # the suffix given to repeated headers
    name = re.sub(r"([a-z])([A-Z])", r"\1 \2", name).lower()
    words = re.findall(r"[a-z]+", name)
    if len(words) > 1 and words[-1] in ("code", "codes"):
        words.pop()
    last = words[-1] if words else ""
    if last in ("zip", "zips", "zipcode", "zipcodes"):
        return HEADER, ZIP_MINIMUM
    if last == "fips":
        return HEADER, FIPS_MINIMUM
    return (WEAK, 0) if last in _POSTAL_WORDS else (0.0, 0)
