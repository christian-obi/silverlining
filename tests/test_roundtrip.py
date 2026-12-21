"""Damage random clean tables, fix them, and check what must always hold.

These tests are circular on purpose: the damage comes from our own model of
Excel, so they prove that the tool is consistent, not that the model is right.
Only files saved by a real Excel can show that (see FIXTURES.md).
"""

import datetime
import random
import unittest

from silver_lining import excel
from silver_lining.data.genes import MODERN_SYMBOLS
from silver_lining.dates import FORMATS
from silver_lining.detectors import all_detectors
from silver_lining.profiler import TableProfile
from silver_lining.reader import open_table
from silver_lining.repair import write_copy
from silver_lining.scanner import Scanner
from tests.helpers import TempFolderTestCase

SEEDS = range(300)
ROWS = 60

GENES = ("TP53 BRCA1 EGFR MYC KRAS PTEN AKT1 TNF IL6 GAPDH ACTB APOE CFTR INS MTOR "
         "JUN MLH1 NRAS ALK ATM").split()
WORDS = ("café naïve Ángel Íñigo don’t “quoted” straße Žižek 日本語 Москва α-synuclein cœur "
         "Øresund Łódź €5 ½ voilà crème 🎉 Ünal plain words here").split()
REAL_TEXT = ["JOSÉ’S", "SÃO PAULO", "MAÇÃ", "café…”", "Spaß“"]  # only ever left alone


class Column:
    """A clean column, the same column damaged, and whether silence is allowed."""

    def __init__(self, name, clean, damage, rng, whole, may_be_silent=False):
        self.name = name
        self.clean = clean
        self.damaged = [damage(v) if whole or rng.random() < 0.25 else v for v in clean]
        self.may_be_silent = may_be_silent


def make_columns(rng):
    def whole():
        return rng.random() < 0.5

    style = rng.choice((str.upper, str.capitalize))
    genes = [style(rng.choice(list(MODERN_SYMBOLS) if rng.random() < 0.3 else GENES))
             for _ in range(ROWS)]

    zips = [f"{rng.randrange(501, 100000):05d}" for _ in range(ROWS)]
    zip_header = rng.choice(("zip", "county_zip", "code"))

    digits = rng.choice((12, 15, 18))
    ids = [str(rng.randrange(10 ** (digits - 1), 10 ** digits)) for _ in range(ROWS)]
    id_header = rng.choice(("imei", "account_id", "value"))
    id_damage = rng.choice((excel.open_and_save, excel.as_full_integer))

    before = rng.choice((1, 2, 3, 4))
    codes = []
    for row in range(ROWS):
        letter = "E" if row % 5 == 0 else rng.choice("ABCDFGH")
        codes.append(f"{rng.randrange(10 ** before):0{before}d}{letter}{rng.randrange(10)}")

    start = datetime.date(rng.randrange(1990, 2030), 1, 1)
    write = FORMATS[rng.choice(list(FORMATS))]
    days = [start + datetime.timedelta(rng.randrange(700)) for _ in range(ROWS)]
    serials = {write(day): str(excel.as_serial(day)) for day in days}

    words = [" ".join(rng.choice(WORDS) for _ in range(rng.randrange(1, 4)))
             for _ in range(ROWS)]

    def same(value):
        return value

    return [
        Column("symbol", genes, excel.open_and_save, rng, whole()),
        # Without a ZIP header, nothing may be left to prove the width.
        Column(zip_header, zips, excel.open_and_save, rng, whole(), zip_header == "code"),
        # Without an ID header, rounded numbers look like measurements.
        Column(id_header, ids, id_damage, rng, whole(), id_header == "value"),
        Column("part", codes, excel.open_and_save, rng, whole()),
        Column("day", [write(day) for day in days], serials.get, rng, False),
        Column("text", words, excel.misread_utf8, rng, whole()),
        # Never damaged, so never to be touched.
        Column("real_text", [rng.choice(REAL_TEXT) for _ in range(ROWS)], same, rng, True),
        Column("order", [str(9990 + row) for row in range(ROWS)], same, rng, True),
        Column("reading", [f"{rng.uniform(-9, 99):.2f}" for _ in range(ROWS)], same, rng, True),
        Column("status", [rng.choice(("pending", "lost", "2-Sep")) for _ in range(ROWS)],
               same, rng, True),
    ]


class RoundTripTests(TempFolderTestCase):
    def render(self, names, cells):
        """Write a table in this seed's format. Quoting is fixed for each position."""
        quoting = random.Random(self.format_seed)
        delimiter = quoting.choice(",;\t|")
        ending = quoting.choice(("\n", "\r\n"))
        encoding = quoting.choice(("utf-8", "utf-8-sig", "utf-16-le"))
        lines = [delimiter.join(names)]
        for row in cells:
            lines.append(delimiter.join(f'"{v}"' if quoting.random() < 0.3 or delimiter in v
                                        else v for v in row))
        content = (ending.join(lines) + ending).encode(encoding)
        return b"\xff\xfe" + content if encoding == "utf-16-le" else content

    def fix(self, content):
        table = open_table(self.write(content))
        scanner = Scanner(table, TableProfile(table), all_detectors(), min_confidence=0.9)
        write_copy(table, self.path("out.csv"), scanner.check)
        return self.read(self.path("out.csv")), scanner.report

    def test_properties(self):
        repaired = flagged = silent = lookalikes = 0
        for seed in SEEDS:
            with self.subTest(seed=seed):
                self.format_seed = seed
                columns = make_columns(random.Random(seed))
                names = [column.name for column in columns]
                clean = list(zip(*(column.clean for column in columns)))
                damaged = list(zip(*(column.damaged for column in columns)))

                # A clean file has no findings and is copied byte for byte.
                content = self.render(names, clean)
                output, report = self.fix(content)
                self.assertEqual([f.as_dict() for f in report.findings], [])
                self.assertEqual(output, content)

                output, report = self.fix(self.render(names, damaged))
                findings = {(f.row - 1, f.column): f.verdict for f in report.findings}
                expected = []
                for r, (clean_row, damaged_row) in enumerate(zip(clean, damaged)):
                    expected.append(list(damaged_row))
                    for c, (original, value) in enumerate(zip(clean_row, damaged_row)):
                        verdict = findings.get((r, names[c]))
                        place = f"row {r + 1}, {names[c]}: {original!r} became {value!r}"
                        if value == original:  # 1. no undamaged cell is repaired...
                            if verdict is not None:
                                # ...or even flagged, except a real ID that happens to
                                # end in 000 among IDs that were cut to end that way.
                                self.assertEqual((verdict.kind, verdict.repaired),
                                                 ("truncated_15", None), place)
                                self.assertEqual(excel.as_full_integer(value), value)
                                lookalikes += 1
                        elif verdict is None:  # 2. damage is only missed within known limits
                            self.assertTrue(columns[c].may_be_silent, place)
                            silent += 1
                        elif verdict.repaired is not None and verdict.confidence >= 0.9:
                            self.assertEqual(verdict.repaired, original, place)
                            expected[r][c] = original
                            repaired += 1
                        else:  # any candidates offered must include the truth
                            self.assertIn(original, verdict.candidates or (original,), place)
                            flagged += 1

                # 3. Every byte outside the repaired cells is unchanged.
                self.assertEqual(output, self.render(names, expected))
                # 4. Fixing the result again changes nothing.
                self.assertEqual(self.fix(output)[0], output)

        # The checks above mean little unless each outcome happened often.
        self.assertGreater(repaired, 10000)
        self.assertGreater(flagged, 5000)
        self.assertGreater(silent, 1000)
        self.assertLess(lookalikes, 10)


if __name__ == "__main__":
    unittest.main()
