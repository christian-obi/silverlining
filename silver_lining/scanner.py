"""Pass 2: judge every cell in the columns that some detector accepted."""

from __future__ import annotations

from dataclasses import replace
from typing import Iterable

from silver_lining.detectors import Detector, Judge
from silver_lining.findings import Finding
from silver_lining.profiler import ColumnProfile, TableProfile
from silver_lining.reader import Record, Table, unquote
from silver_lining.report import Report


class Scanner:
    """Finds damage record by record, and decides which cells to repair."""

    def __init__(self, table: Table, profile: TableProfile, detectors: Iterable[Detector],
                 min_confidence: float, header_detectors: Iterable[Detector] = ()):
        self.table = table
        self.report = Report(table, profile)
        self.min_confidence = min_confidence
        self.judges: list[tuple[int, str, list[Judge]]] = []
        detectors = tuple(detectors)
        for index, column in enumerate(profile.columns):
            if not column.judged:
                continue
            judges = [judge for judge in (detect(column) for detect in detectors) if judge]
            if judges:
                self.judges.append((index, column.name, judges))
                self.report.column_types[index] = getattr(judges[0], "column_type", None)
        # In a table with a gene in each column, the header holds the genes.
        self.header_judges: list[Judge] = []
        if table.has_header:
            names = ColumnProfile("header")
            for name in table.columns:
                names.add(name)
            if names.judged:
                self.header_judges = [j for j in (d(names) for d in header_detectors) if j]

    def check(self, record: Record) -> dict[int, str]:
        """Add the record's damage to the report and return the cells to repair."""
        repairs: dict[int, str] = {}
        if record.row is None:  # a blank line
            return repairs
        if record.row == 0:
            columns = [(i, self.table.column_name(i), self.header_judges)
                       for i in range(len(record.fields))] if self.header_judges else []
        else:
            columns = self.judges
        for index, name, judges in columns:
            if index >= len(record.fields):  # a short row
                break
            value = unquote(record.fields[index])
            # Judge the value without surrounding spaces, but keep them.
            core = value.strip(" \t")
            for judge in judges:
                verdict = judge(core)
                if verdict is None:
                    continue
                if verdict.repaired is not None:
                    start = value.index(core)
                    restored = value[:start] + verdict.repaired + value[start + len(core):]
                    if not self.table.can_encode(restored):
                        verdict = replace(verdict, repaired=None, reason=verdict.reason
                                          + "; but this file's encoding can't store the result")
                repairable = (verdict.repaired is not None
                              and verdict.confidence >= self.min_confidence)
                if repairable:
                    repairs[index] = restored
                self.report.add(index, Finding(record.row, name, value, verdict), repairable)
                break
        return repairs
