"""Clean data that looks damaged. Every scan here must find nothing.

A wrong repair is worse than none, so these tests guard the project's main
promise. Values are repeated or extended to give each column plenty of data.
"""

import random
import unittest

from silver_lining.detectors import all_detectors
from silver_lining.profiler import TableProfile
from silver_lining.reader import open_table
from silver_lining.scanner import Scanner
from tests.helpers import TempFolderTestCase

rng = random.Random(1729)
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")

CLEAN_COLUMNS = {
    # Dates
    "date": [f"{d}-{m}" for m in MONTHS for d in range(1, 15)],
    "only_march": ["1-Mar"] * 50,
    "shipped_on": ["pending", "shipped", "delayed", "returned", "lost"] * 10 + ["2-Sep"] * 5,
    "best_before": ["see label", "unknown", "none"] * 10 + ["3-Mar", "9/2/2026"],
    "month": list(MONTHS) * 4 + ["2-Sep"],
    # Short names that overlap with a few gene symbols
    "state": "AL AK AZ AR CA CO CT DE FL GA HI ID KY OK PA SC SD TN TX".split() + ["2-Sep"],
    "ticker": "AAPL MSFT T CAT MET AMD KEY GE IBM ORCL HD TXN JPM V".split() + ["3-Mar"],
    "first_name": "Max Kit Jun Ana Ben Dan Eva Mia Pam Ron Zoe Tom".split() + ["2-Sep"],
    "city": ["Paris", "London", "Lagos", "Boston", "Mobile", "Reading"] * 5 + ["1-Dec"],
    # Whole numbers with mixed lengths
    "id": [str(n) for n in range(1, 20000, 7)],
    "order_id": [str(n) for n in range(9000, 12000)],
    "account": [str(rng.randrange(100000)) for _ in range(500)],
    "population": [str(rng.randrange(100, 99999)) for _ in range(300)],
    "year": [str(n) for n in range(1990, 2025)],
    "postcode": ["2000", "3000", "4217", "6160", "7250"] * 10,
    "zip": ["2000", "3000", "4217", "6160", "7250"] * 10,  # foreign codes, none of 5 digits
    "reading": ["2134", "47", "90210.5", "-3", "0.5"] * 10,
    "zip_bytes": [str(rng.randrange(100, 99999)) for _ in range(300)],
    # Codes that are fine as they are
    "ZIP": ["02134", "10001", "00501", "90210"] * 10,
    "plus4": ["02134-1000", "10001-2000", "00501-3000"] * 10,
    "version": ["1.10", "1.1", "2.0", "10.4"] * 10,
    # Science and text
    "luminosity": ["3.828E+26", "1.2E+31", "4.5E+30"] * 10,
    "wei": [f"{n}000000000000000000" for n in range(1, 40)] + ["1500000000000000000"],
    "card": [str(rng.randrange(10 ** 15, 10 ** 16)) for _ in range(500)],
    "snowflake_id": [str(rng.randrange(10 ** 17, 10 ** 18)) for _ in range(2000)],
    "event_date": ["1890-05-01", "1925-06-02", "1950-07-03"] * 5 + ["1950", "1925", "2024"],
    "due": ["2024-03-01", "2024-04-01"] * 10 + ["20240501", "0", "7", "999"],
    "joined": ["2024-03-01", "2024-04-01"] * 10 + ["90210"],  # a number, but no date near these
    "part": ["2A5", "3B7", "2E5", "1E1"] * 10,
    "time": ["45", "60", "120", "45352"] * 10,
    "measured": ["2E5", "6.02E+23", "1.5E-9", "3.00E+08"] * 10,
    "capitals": ["SÃO PAULO", "BELÉM", "MARANHÃO", "JOÃO"] * 10,
    "quotes": ["JOSÉ’S BAR", "un café…”", "Spaß“", "CAFÉ™", "« Â »", "日本語"] * 5,
    "gene": ["TP53", "BRCA1", "SEPT2", "SEPTIN2", "MARCH1", "DEC1", "EGFR", "MYC"] * 5,
    "entrez": ["7157", "672", "1956", "4609", "45352", "3845"] * 10,
    "mostly_empty": ["2-Sep"] + [""] * 99,
}


class FalsePositiveTests(TempFolderTestCase):
    def scan(self, header, values):
        content = f"row,{header}\n" + "".join(f"r,{v}\n" for v in values)
        table = open_table(self.write(content), header=True)
        # Even the weakest finding counts as a failure.
        scanner = Scanner(table, TableProfile(table), all_detectors(), min_confidence=0.0)
        for record in table.records():
            scanner.check(record)
        return scanner.report

    def test_clean_columns(self):
        for header, values in CLEAN_COLUMNS.items():
            with self.subTest(header):
                report = self.scan(header, values)
                self.assertEqual([f.as_dict() for f in report.findings], [])

    def test_small_columns(self):
        report = self.scan("gene", ["TP53", "BRCA1", "EGFR", "MYC", "KRAS", "PTEN", "2-Sep"])
        self.assertEqual(report.damaged_cells, 0)


if __name__ == "__main__":
    unittest.main()
