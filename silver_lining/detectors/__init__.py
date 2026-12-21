"""The registry of damage detectors.

A detector is a function that looks at a column's evidence. It returns None if
the column doesn't qualify, or else a function that judges one value at a time.
Both are free of side effects, which keeps them easy to test.
"""

from __future__ import annotations

from functools import partial
from typing import Callable, Optional

from silver_lining.detectors import genes, longnums, mojibake, scicodes, serials, zeros
from silver_lining.findings import Verdict
from silver_lining.profiler import ColumnProfile

Judge = Callable[[str], Optional[Verdict]]
Detector = Callable[[ColumnProfile], Optional[Judge]]


def header_detectors(modern_symbols: bool = False) -> tuple[Detector, ...]:
    """Detectors that also look at the header row, which can hold gene symbols."""
    return (partial(genes.detect, modern=modern_symbols),)


def all_detectors(modern_symbols: bool = False) -> tuple[Detector, ...]:
    """Every detector, by priority: the first to recognise a cell wins."""
    return (partial(genes.detect, modern=modern_symbols), zeros.detect,
            longnums.detect_truncated, longnums.detect_scientific, scicodes.detect,
            serials.detect, mojibake.detect)
