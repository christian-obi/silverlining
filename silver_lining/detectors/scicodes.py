"""D5: codes read as scientific notation, such as 2E5 -> 2.00E+05."""

from __future__ import annotations

from silver_lining import excel
from silver_lining.findings import AMBIGUOUS, STRONG, Verdict, explain
from silver_lining.profiler import ColumnProfile
from silver_lining.shapes import shape_of

KIND = "sci_code"
MIN_CODE_SHARE = 0.60
DECIMALS = 2  # Excel writes a typed 2E5 as 2.00E+05
KEPT_DIGITS = DECIMALS + 1


def detect(column: ColumnProfile):
    """Return a judge for a column of codes like 2A5, or None."""
    if not column.count("scientific") or column.share("code") < MIN_CODE_SHARE:
        return None
    # (digits before the letter, digits after it, the letter's case) for every
    # form in the column: 2e5 is a number to Excel too
    forms = sorted({(shape.size, shape.detail, "e" if shape.lower else "E")
                    for shape in column.shapes if shape.kind == "code"})
    evidence = f"{column.count('code')} of {column.values} values in this column are codes"

    def judge(value: str) -> Verdict | None:
        shape = shape_of(value)
        if shape.kind != "scientific" or shape.detail != DECIMALS:
            return None
        mantissa = value[0] + value[2:2 + DECIMALS]
        exact: list[str] = []
        for before, after, letter in forms:
            exact += explain(value, _exact_codes(mantissa, shape.size, before, after, letter),
                             excel.as_scientific)
            if explain(value, _rounded_codes(mantissa, shape.size, before, after, letter),
                       excel.as_scientific):
                return Verdict(KIND, (), None, AMBIGUOUS,
                               f"{evidence}, but Excel rounded this one and many codes fit it")
        if not exact:
            return None
        candidates = tuple(exact)
        if len(candidates) > 1:
            return Verdict(KIND, candidates, None, AMBIGUOUS,
                           f"{evidence}; '{value}' could be {' or '.join(candidates)}")
        return Verdict(KIND, candidates, candidates[0], STRONG,
                       f"{evidence}; of the forms used here, only {candidates[0]} "
                       f"becomes '{value}'")

    return judge


def _code(digits: str, exponent: int, before: int, after: int, letter: str) -> list[str]:
    """Write a code in the given form, if it fits."""
    if exponent < 0 or len(digits) > before or len(str(exponent)) > after:
        return []
    return [f"{digits.zfill(before)}{letter}{exponent:0{after}d}"]


def _exact_codes(mantissa: str, power: int, before: int, after: int,
                 letter: str) -> list[str]:
    """Codes whose number is short enough for Excel to show in full.

    2.00E+05 is 2 x 10^5, 20 x 10^4 or 200 x 10^3. Callers check each result
    against the model of Excel, so wrong guesses here do no harm.
    """
    codes = []
    if mantissa.strip("0"):
        for length in range(1, KEPT_DIGITS + 1):
            codes += _code(mantissa[:length], power - length + 1, before, after, letter)
    return codes


def _rounded_codes(mantissa: str, power: int, before: int, after: int,
                   letter: str) -> list[str]:
    """One example of each way the code could have lost digits, if there is any."""
    if not mantissa.strip("0"):  # 0E1, 0E2 and so on all become 0.00E+00
        return _code("0", 1, before, after, letter)
    codes = []
    for length in range(KEPT_DIGITS + 1, before + 1):
        codes += _code(mantissa.ljust(length, "0"), power - length + 1, before, after, letter)
        codes += _code("9" * length, power - length, before, after, letter)  # rounds up to 1.00
    return codes
