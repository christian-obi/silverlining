"""Pass 1: count exactly what each column contains.

Every value is counted, not a sample, because the evidence that settles a
column can be a single cell. Memory depends on the number of columns, not rows.
"""

from __future__ import annotations

import datetime
from collections import Counter
from typing import NamedTuple

from silver_lining import dates
from silver_lining.shapes import shape_of
from silver_lining.reader import RaggedRows, Table, unquote

MIN_VALUES = 8  # with fewer values a column is not judged
MIN_TYPE_SHARE = 0.60  # share of values that decides a column's type
MAX_DISTINCT = 1000  # distinct values remembered per column
MAX_VALUE_CHARS = 64  # longer values are judged by their start

class ColumnProfile:
    """Exact counts for one column."""

    def __init__(self, name: str):
        self.name = name
        self.values = 0  # non-empty values
        self.non_ascii = 0  # values with any character outside ASCII
        self.shapes: Counter[Shape] = Counter()
        # For each date format: how many values fit it, and the dates they span.
        self.date_formats: Counter[str] = Counter()
        self.date_range: dict[str, tuple[datetime.date, datetime.date]] = {}
        self.distinct: set[str] = set()  # the first MAX_DISTINCT different values

    def add(self, value: str) -> None:
        # Spaces around a value are ignored, as Excel ignores them for numbers.
        # Only ASCII ones: a no-break space can be part of garbled text.
        value = value.strip(" \t")
        if not value:
            return
        self.values += 1
        if not value.isascii():
            self.non_ascii += 1
        value = value[:MAX_VALUE_CHARS]
        shape = shape_of(value)
        self.shapes[shape] += 1
        if shape.kind == "date":
            self._add_date(value)
        if len(self.distinct) < MAX_DISTINCT:
            self.distinct.add(value)

    def _add_date(self, value: str) -> None:
        for name, date in dates.read(value):
            self.date_formats[name] += 1
            first, last = self.date_range.get(name, (date, date))
            self.date_range[name] = (min(first, date), max(last, date))

    @property
    def judged(self) -> bool:
        """True if there are enough values to draw any conclusion."""
        return self.values >= MIN_VALUES

    def count(self, kind: str) -> int:
        return sum(n for shape, n in self.shapes.items() if shape.kind == kind)

    def share(self, kind: str) -> float:
        return self.count(kind) / self.values if self.values else 0.0

    def describe(self) -> ColumnType:
        """Name the column's main content in plain terms."""
        if not self.values:
            return ColumnType("empty", 0.0, "no values")
        if not self.judged:
            return ColumnType("insufficient_evidence", 0.0,
                              f"only {self.values} of the {MIN_VALUES} values needed to judge")
        for kind in ("integer", "scientific", "code", "date", "text"):
            if self.share(kind) >= MIN_TYPE_SHARE:
                return self._column_type(kind, self.count(kind))
        numbers = self.count("integer") + self.count("number") + self.count("scientific")
        if numbers / self.values >= MIN_TYPE_SHARE:
            return self._column_type("number", numbers)
        kind = max(sorted({shape.kind for shape in self.shapes}), key=self.count)
        return ColumnType("mixed", self.share(kind),
                          f"no kind reaches {MIN_TYPE_SHARE:.0%}; most common is {kind}")

    def _column_type(self, kind: str, count: int) -> ColumnType:
        return ColumnType(kind, count / self.values,
                          f"{count} of {self.values} values are of type {kind}")


class ColumnType(NamedTuple):
    name: str
    share: float
    evidence: str


class TableProfile:
    """Counts for every column of a table, from one full pass."""

    def __init__(self, table: Table):
        self.rows = 0
        self.columns = [ColumnProfile(name) for name in table.columns]
        ragged = RaggedRows(table.width)
        for record in table.records():
            ragged.see(record)
            if not record.row:  # the header or a blank line
                continue
            self.rows += 1
            while len(self.columns) < len(record.fields):  # an over-long row
                self.columns.append(ColumnProfile(table.column_name(len(self.columns))))
            for column, raw in zip(self.columns, record.fields):
                column.add(unquote(raw) if raw.startswith('"') else raw)
        self.warnings = [w for w in (table.encoding.warning, ragged.warning()) if w]
