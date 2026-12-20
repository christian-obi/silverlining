"""Pass 2: judge every cell in the columns that some detector accepted."""

from __future__ import annotations

from dataclasses import replace
from typing import Iterable

from silver_lining.detectors import Detector, Judge
from silver_lining.findings import Finding
from silver_lining.profiler import TableProfile
from silver_lining.reader import Record, Table, unquote
from silver_lining.report import Report


class Scanner:
    """Finds damage record by record, and decides which cells to repair."""

    def __init__(self, table: Table, profile: TableProfile, detectors: Iterable[Detector],
                 min_confidence: float):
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

    def check(self, record: Record) -> dict[int, str]:
        """Add the record's damage to the report and return the cells to repair."""
        repairs: dict[int, str] = {}
        if not record.row:  # the header or a blank line
            return repairs
        for index, name, judges in self.judges:
            if index >= len(record.fields):  # a short row
                break
            value = unquote(record.fields[index])
            for judge in judges:
                verdict = judge(value)
                if verdict is None:
                    continue
                if verdict.repaired is not None and not self.table.can_encode(verdict.repaired):
                    verdict = replace(verdict, repaired=None, reason=verdict.reason
                                      + "; but this file's encoding can't store the result")
                repairable = (verdict.repaired is not None
                              and verdict.confidence >= self.min_confidence)
                if repairable:
                    repairs[index] = verdict.repaired
                self.report.add(index, Finding(record.row, name, value, verdict), repairable)
                break
        return repairs
