"""The registry of damage detectors.

A detector is a function that looks at a column's evidence. It returns None if
the column doesn't qualify, or else a function that judges one value at a time.
Both are free of side effects, which keeps them easy to test.
"""

from __future__ import annotations

from typing import Callable, Optional

from silver_lining.findings import Verdict
from silver_lining.profiler import ColumnProfile

Judge = Callable[[str], Optional[Verdict]]
Detector = Callable[[ColumnProfile], Optional[Judge]]

# In order of priority: the first detector to recognise a cell wins.
DETECTORS: tuple[Detector, ...] = ()
