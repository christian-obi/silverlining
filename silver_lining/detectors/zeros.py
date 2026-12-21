"""D2: codes that lost their leading zeros, such as 02134 -> 2134.

Excel strips every zero in a column, and the result looks exactly like a list
of ordinary whole numbers. So this needs evidence from outside the damaged
values: a code in the column that kept its zero, or a header that says what the
column is.
"""

from __future__ import annotations

from silver_lining import excel
from silver_lining.detectors.headers import subject
from silver_lining.findings import HEADER, STRONG, WEAK, Verdict, explain
from silver_lining.profiler import ColumnProfile

KIND = "leading_zero"
MIN_DIGIT_SHARE = 0.95  # leaves room for N/A and similar
MIN_WIDTH = 3
MIN_FULL_WIDTH_SHARE = 0.60  # full-width codes, when a surviving zero is the evidence
MAX_SHORT_PER_WITNESS = 10  # about 1 code in 10 starts with 0, so expect no more
MIN_HEADER_SHARE = 0.25  # full-width codes, when the header is the evidence
MAX_MISSING_ZEROS = 2

# What a header allows: code width -> the smallest real code of that width.
# Anything lower can't be a damaged one.
ZIP_WIDTHS = {5: 501, 9: 501_0000}  # ZIP, and ZIP+4 saved without its hyphen
FIPS_WIDTHS = {5: 1001, 2: 1}  # county, and state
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
    if not short or set(with_zero) - {width}:
        return None  # nothing is short, or codes of different widths are mixed

    witnesses = with_zero.get(width, 0)
    header, allowed = _header_evidence(column.name)
    if width < MIN_WIDTH and width not in allowed:
        return None
    header_fits = header and width in allowed
    if not header_fits:
        allowed = {width: 0}
    options = []
    if witnesses and share >= MIN_FULL_WIDTH_SHARE and width >= MIN_WIDTH:
        options.append((STRONG if short <= MAX_SHORT_PER_WITNESS * witnesses else WEAK,
                        f"{witnesses} of the {width}-digit codes in this column start with 0"))
    if header_fits:
        options.append((header if share >= MIN_HEADER_SHARE else WEAK,
                        f"the header suggests {width}-digit codes, and {share:.0%} have that length"))
    if not options:
        return None
    confidence, evidence = max(options)

    def judge(value: str) -> Verdict | None:
        if not (value.isascii() and value.isdigit()) or len(value) in allowed:
            return None  # a full code of some width the column holds
        fits = [w for w in allowed if len(value) < w <= width]
        if not fits:
            return None
        full = min(fits)  # 2134 in a ZIP+4 column is a ZIP, not a ZIP+4
        minimum = allowed[full]
        candidates = explain(value, [value.zfill(full)], excel.as_integer)
        if not candidates:
            return None
        missing = full - len(value)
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


def _header_evidence(name: str) -> tuple[float, dict[int, int]]:
    """Confidence given by a header, and the code widths it allows."""
    word = subject(name, ("code", "codes"))
    if word in ("zip", "zips", "zipcode", "zipcodes"):
        return HEADER, ZIP_WIDTHS
    if word == "fips":
        return HEADER, FIPS_WIDTHS
    return (WEAK, {5: 0}) if word in _POSTAL_WORDS else (0.0, {})
