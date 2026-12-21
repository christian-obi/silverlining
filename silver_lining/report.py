"""The JSON report and the summary printed for people."""

from __future__ import annotations

import json
import os
from collections import Counter

from silver_lining import __version__
from silver_lining.findings import Finding
from silver_lining.profiler import MIN_VALUES, TableProfile
from silver_lining.reader import Table
from silver_lining.repair import atomic_writer

MAX_FINDINGS = 10_000  # findings listed in the JSON; the counts are always complete
MAX_COLUMNS_SHOWN = 20  # undamaged columns listed in the printed summary
MAX_NAME_CHARS = 30

TYPE_LABELS = {"gene_symbol": "gene symbols"}

KIND_LABELS = {  # (one, more than one)
    "gene_date": ("gene turned into a date", "genes turned into dates"),
    "leading_zero": ("code missing leading zeros", "codes missing leading zeros"),
    "truncated_15": ("long number cut to 15 digits", "long numbers cut to 15 digits"),
    "sci_notation": ("long number rounded to 6 digits", "long numbers rounded to 6 digits"),
    "sci_code": ("code turned into scientific notation", "codes turned into scientific notation"),
    "date_serial": ("date turned into a serial number", "dates turned into serial numbers"),
    "mojibake": ("garbled text", "garbled texts"),
}


class Report:
    """Collects findings in file order, so the result is always the same."""

    def __init__(self, table: Table, profile: TableProfile):
        self.table = table
        self.profile = profile
        self.findings: list[Finding] = []
        self.kinds: Counter[str] = Counter()
        self.repairable: Counter[tuple[int, str]] = Counter()  # by (column, kind)
        self.flagged: Counter[tuple[int, str]] = Counter()
        self.column_types: dict[int, str | None] = {}  # set by the detectors that accepted it

    def add(self, column: int, finding: Finding, repairable: bool) -> None:
        kind = finding.verdict.kind
        self.kinds[kind] += 1
        (self.repairable if repairable else self.flagged)[column, kind] += 1
        if len(self.findings) < MAX_FINDINGS:
            self.findings.append(finding)

    @property
    def damaged_cells(self) -> int:
        return sum(self.kinds.values())

    def as_dict(self) -> dict:
        columns = []
        for index, column in enumerate(self.profile.columns):
            kind = column.describe()
            columns.append({
                "name": column.name,
                "type": self.column_types.get(index) or kind.name,
                "type_share": round(kind.share, 4),
                "non_empty": column.values,
                "evidence": kind.evidence,
            })
        return {
            "tool": "silver-lining",
            "version": __version__,
            "input": os.path.basename(self.table.path),
            "rows_scanned": self.profile.rows,
            "encoding": self.table.encoding.name,
            "delimiter": self.table.delimiter,
            "has_header": self.table.has_header,
            "warnings": self.profile.warnings,
            "columns": columns,
            "summary": dict(sorted(self.kinds.items())),
            "repairable": sum(self.repairable.values()),
            "flagged": sum(self.flagged.values()),
            "findings": [finding.as_dict() for finding in self.findings],
            "findings_truncated": self.damaged_cells > len(self.findings),
        }

    def write_json(self, path: str) -> None:
        # ASCII output can carry any cell, including bytes that aren't valid text.
        with atomic_writer(path, "ascii") as file:
            json.dump(self.as_dict(), file, indent=2, ensure_ascii=True)
            file.write("\n")

    def summary(self, command: str) -> str:
        """The text printed after a run."""
        profile = self.profile
        lines = [f"silver-lining {command}: {printable(os.path.basename(self.table.path))} "
                 f"({_count(profile.rows, 'row')}, {_count(len(profile.columns), 'column')})"]
        lines += [f"warning: {warning}" for warning in profile.warnings]
        if not profile.rows:
            return "\n".join(lines + ["", "The file has no data rows."])
        lines += [""] + self._column_lines(command) + [""]
        unjudged = sum(not column.judged for column in profile.columns)
        if unjudged:
            lines.append(f"{_count(unjudged, 'column')} had fewer than {MIN_VALUES} values, "
                         f"too few to judge, so {'it was' if unjudged == 1 else 'they were'} "
                         f"not checked.")
        if not self.damaged_cells:
            return "\n".join(lines + ["No damage found in the columns that were checked."
                                       if unjudged else "No damage found."])
        repairable, flagged = sum(self.repairable.values()), sum(self.flagged.values())
        done = "repaired" if command == "fix" else "repairable"
        lines.append(f"{_count(self.damaged_cells, 'damaged cell')}: {repairable:,} {done}, "
                     f"{flagged:,} flagged for you to check.")
        if command == "scan" and repairable:
            lines.append("To write a repaired copy, run `fix` with `-o repaired.csv`.")
        return "\n".join(lines)

    def _column_lines(self, command: str) -> list[str]:
        damage: dict[int, list[str]] = {}
        for counts, label in ((self.repairable, "repaired" if command == "fix" else "repairable"),
                              (self.flagged, "flagged")):
            for (index, kind), number in sorted(counts.items()):
                one, many = KIND_LABELS.get(kind, (kind, kind))
                damage.setdefault(index, []).append(
                    f"{number:,} {one if number == 1 else many} ({label})")
        shown = []
        clean = 0
        for index, column in enumerate(self.profile.columns):
            if index not in damage:
                clean += 1
                if clean > MAX_COLUMNS_SHOWN:
                    continue
            kind = column.describe()
            share = f" ({kind.share:.0%})" if kind.share else ""
            label = self.column_types.get(index)
            label = TYPE_LABELS.get(label, label) if label else kind.name.replace("_", " ") + share
            shown.append((printable(column.name), label,
                          "; ".join(damage.get(index, []))))
        widths = [max((len(row[i]) for row in shown), default=0) for i in (0, 1)]
        lines = [f"  {name:<{widths[0]}}  {kind:<{widths[1]}}  {found}".rstrip()
                 for name, kind, found in shown]
        if clean > MAX_COLUMNS_SHOWN:
            lines.append(f"  ... and {_count(clean - MAX_COLUMNS_SHOWN, 'more undamaged column')}")
        return lines


def printable(text: str) -> str:
    """Make text from a file safe to print: no control codes, limited length."""
    text = "".join(c if c.isprintable() else c.encode("unicode_escape").decode() for c in text)
    return text if len(text) <= MAX_NAME_CHARS else text[:MAX_NAME_CHARS - 3] + "..."


def _count(number: int, noun: str) -> str:
    return f"{number:,} {noun}{'' if number == 1 else 's'}"
