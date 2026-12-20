"""What a detector can say about a cell, and how sure it is."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Iterable

# Confidence is a fixed score for the kind of evidence, not a probability.
PROVEN = 0.99  # one possible original, and the column itself proves the type
STRONG = 0.95  # one possible original, strong but indirect column evidence
HEADER = 0.90  # one possible original, evidence depends on the header name
WEAK = 0.70  # plausible, but not enough to repair by default
AMBIGUOUS = 0.50  # several possible originals


@dataclass(frozen=True)
class Verdict:
    """A detector's answer for one damaged cell."""

    kind: str
    candidates: tuple[str, ...]  # every original that explains the damage
    repaired: str | None  # the original, if it can be proven
    confidence: float
    reason: str

    def __post_init__(self):
        # Enforced here so that no detector can ever repair an ambiguous cell.
        if self.repaired is not None and self.candidates != (self.repaired,):
            raise ValueError("a repair needs exactly one candidate")


@dataclass(frozen=True)
class Finding:
    """A verdict and the place it applies to."""

    row: int  # 1-based data row, not counting the header or blank lines
    column: str
    original: str
    verdict: Verdict

    def as_dict(self) -> dict:
        verdict = self.verdict
        return {
            "row": self.row,
            "column": self.column,
            "kind": verdict.kind,
            "original": self.original,
            "repaired": verdict.repaired,
            "candidates": list(verdict.candidates),
            "reversible": verdict.repaired is not None,
            "confidence": verdict.confidence,
            "reason": verdict.reason,
        }


def explain(damaged: str, originals: Iterable[str],
            damage: Callable[[str], str | None]) -> tuple[str, ...]:
    """Keep the originals that Excel would have turned into ``damaged``.

    This is the heart of the tool: a repair is proven when exactly one
    original survives.
    """
    return tuple(original for original in originals
                 if original != damaged and damage(original) == damaged)
