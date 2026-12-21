"""Published supplementary tables that Excel really damaged.

Small extracts of three PLOS articles' files (CC BY 4.0; see FIXTURES.md). The
workbooks were turned into CSV as Excel displays them, so the damage is
Excel's own, not a copy made by our model of Excel.
"""

import collections
import os
import unittest

from silver_lining.detectors import all_detectors
from silver_lining.profiler import TableProfile
from silver_lining.reader import open_table
from silver_lining.scanner import Scanner

FOLDER = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                      "fixtures", "published")


def findings(name):
    table = open_table(os.path.join(FOLDER, name))
    scanner = Scanner(table, TableProfile(table), all_detectors(), min_confidence=0.9)
    for record in table.records():
        scanner.check(record)
    return collections.Counter((f.verdict.kind, f.original, f.verdict.repaired,
                                f.verdict.candidates) for f in scanner.report.findings)


class PublishedTests(unittest.TestCase):
    def test_month_and_year_in_a_1904_workbook(self):
        # The protein IDs show the truth: Q15019 is SEPTIN2 and Q9UHD8 is SEPTIN9.
        self.assertEqual(findings("pgen.1006739.s010.csv"), {
            ("gene_date", "Sep-02", "SEPT2", ("SEPT2",)): 1,
            ("gene_date", "Sep-09", "SEPT9", ("SEPT9",)): 1,
        })

    def test_lists_of_genes(self):
        expected = {f"{n}-Mar": count for n, count in
                    ((3, 10), (11, 6), (4, 6), (6, 5), (7, 3), (10, 2), (5, 2), (9, 1))}
        found = findings("pone.0194938.s002.csv")
        self.assertEqual(found.pop(("gene_date", "1-Mar", None, ("MARCH1", "MARC1"))), 12)
        self.assertEqual(found, {("gene_date", value, "MARCH" + value.split("-")[0],
                                  ("MARCH" + value.split("-")[0],)): count
                                 for value, count in expected.items()})

    def test_serials_that_fit_two_genes_are_only_flagged(self):
        self.assertEqual(findings("pone.0085599.s003.csv"), {
            ("gene_date", "41519", None, ("SEPT2", "SEPT3")): 2,
            ("gene_date", "41340", None, ("MARCH7", "MARCH8")): 1,
            ("gene_date", "41525", None, ("SEPT8", "SEPT9")): 1,
        })


if __name__ == "__main__":
    unittest.main()
