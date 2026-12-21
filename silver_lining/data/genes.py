"""Gene symbols that Excel reads as dates, and their current names.

The HGNC, the official gene-naming body, has renamed these genes, most of them
in 2020 because Excel kept damaging them. Checked against the HGNC complete set, 19 Dec 2026.
"""

from __future__ import annotations

import os
from functools import lru_cache

# Former official symbol -> current official symbol.
MODERN_SYMBOLS = {
    **{f"SEPT{n}": f"SEPTIN{n}" for n in (*range(1, 13), 14)},
    "SEPT13": "SEPTIN7P2",  # a pseudogene; there is no SEPTIN13
    **{f"MARCH{n}": f"MARCHF{n}" for n in range(1, 12)},
    "MARC1": "MTARC1",  # becomes 1-Mar, just like MARCH1
    "MARC2": "MTARC2",
    "DEC1": "DELEC1",
    # Renamed in 2016, and only ever this one gene. Excel stores it as
    # September 2015, shown as Sep-15.
    "SEP15": "SELENOF",
}

# Unofficial names that also become dates. Several genes share some of them, so
# they are mentioned in reports but never used for a repair.
DATE_LIKE_ALIASES = ("DEC2", "OCT1", "OCT2", "OCT3", "OCT4", "OCT6", "OCT7", "OCT11",
                     "APR1", "APR2", "APR3", "APR5", "FEB3", "FEB4", "NOV1")


@lru_cache(maxsize=None)
def known_symbols() -> frozenset[str]:
    """Every approved and previous human symbol, in upper case."""
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "hgnc_symbols.txt")
    with open(path, encoding="ascii") as file:
        return frozenset(line.strip() for line in file if not line.startswith("#"))
