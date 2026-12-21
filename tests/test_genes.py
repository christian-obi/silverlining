"""D1: gene symbols turned into dates."""

import datetime
import unittest

from silver_lining import excel
from silver_lining.data.genes import DATE_LIKE_ALIASES, MODERN_SYMBOLS, known_symbols
from silver_lining.detectors import genes
from tests.test_profiler import profile_of

HUMAN = ["TP53", "BRCA1", "EGFR", "MYC", "KRAS", "PTEN", "AKT1", "TNF", "IL6", "GAPDH"]
MOUSE = [symbol.capitalize() for symbol in HUMAN]


def judge(value, names=HUMAN, modern=False):
    detector = genes.detect(profile_of([*names, value]), modern)
    return detector(value) if detector else None


class RepairTests(unittest.TestCase):
    def check(self, cases, **options):
        for value, (repaired, confidence) in cases.items():
            with self.subTest(value=value):
                verdict = judge(value, **options)
                self.assertEqual((verdict.repaired, verdict.confidence), (repaired, confidence))

    def test_one_possible_gene(self):
        self.check({
            "2-Sep": ("SEPT2", 0.99), "02-Sep": ("SEPT2", 0.99),
            "11-Mar": ("MARCH11", 0.99), "3-Mar": ("MARCH3", 0.99), "1-Dec": ("DEC1", 0.99),
            # How some versions of Excel show SEPT2: as September 2002.
            "Sep-02": ("SEPT2", 0.95), "Sep-09": ("SEPT9", 0.95), "Mar-11": ("MARCH11", 0.95),
            # Other languages' versions of Excel, or later edits.
            "2-SEP": ("SEPT2", 0.90), "2. Sep": ("SEPT2", 0.90), "2-sept.": ("SEPT2", 0.90),
            "03.Mrz": ("MARCH3", 0.90), "1-déc": ("DEC1", 0.90), "2 set": ("SEPT2", 0.90),
            # Dates with a year: the year is when the file was opened, so ignore it.
            "2-Sep-26": ("SEPT2", 0.90), "2026-09-02": ("SEPT2", 0.90),
            "2026-09-02 00:00:00": ("SEPT2", 0.90),
            "9/2/2026": ("SEPT2", 0.90), "2/9/2026": ("SEPT2", 0.90),
            # Forms Excel would not normally write: below the default threshold.
            "02.09.2026": ("SEPT2", 0.90), "2026/09/02": ("SEPT2", 0.90),
            # September 2002 written in full: SEPT1 read as a day, or SEPT2 as a year.
            "2002-09-01": (None, 0.50),
            # A form Excel would not write: below the default threshold.
            "Sep-2": ("SEPT2", 0.70),
        })

    def test_several_possible_genes_are_never_repaired(self):
        cases = {
            "1-Mar": ("MARCH1", "MARC1"), "2-Mar": ("MARCH2", "MARC2"),
            "9/3/2026": ("SEPT3", "MARCH9"), "3/9/2026": ("SEPT3", "MARCH9"),
        }
        for value, candidates in cases.items():
            with self.subTest(value=value):
                verdict = judge(value)
                self.assertIsNone(verdict.repaired)
                self.assertEqual(verdict.confidence, 0.50)
                self.assertEqual(sorted(verdict.candidates), sorted(candidates))

    def test_dates_that_match_no_official_symbol_are_flagged(self):
        for value, hint in (("4-Oct", "OCT4"), ("2-Dec", "DEC2"), ("15-Jun", "no official")):
            with self.subTest(value=value):
                verdict = judge(value)
                self.assertEqual((verdict.repaired, verdict.candidates), (None, ()))
                self.assertIn(hint, verdict.reason)

    def test_sep15(self):
        """Only ever one gene, SELENOF. Real files show it as September 2015."""
        for value in ("Sep-15", "15-Sep"):
            with self.subTest(value):
                self.assertEqual(judge(value).repaired, "SEP15")

    def test_ordinary_values_are_left_alone(self):
        for value in ("TP53", "SEPT2", "Sept2", "SEPTIN2", "unknown", "7157", "90210",
                      "12.5", "2026-09-02 14:30", "2-Sepp", "Sept", "2-", "13/13/2026"):
            with self.subTest(value=value):
                self.assertIsNone(judge(value))

    def test_serials_only_count_for_recent_years(self):
        # Each serial is also read in the 1904 system, four years and a day later.
        this_year = datetime.date.today().year
        for year, found in ((1990, False), (2000, True), (this_year, True),
                            (this_year + 2, False), (2038, False)):
            with self.subTest(year=year):
                serial = str(excel.as_serial(datetime.date(year, 9, 2)))
                self.assertEqual(judge(serial) is not None, found)

    def test_a_single_serial_is_ambiguous(self):
        # 41519 is 2013-09-02 in the usual date system and 2017-09-03 in the 1904 one.
        verdict = judge("41519")
        self.assertEqual((verdict.repaired, verdict.candidates), (None, ("SEPT2", "SEPT3")))

    def test_one_serial_does_not_settle_itself(self):
        # 36861 is 2000-12-01, so DEC1, and in the 1904 system DEC2, which is no gene.
        verdict = judge("36861")
        self.assertEqual((verdict.candidates, verdict.confidence), (("DEC1",), 0.70))

    def test_serials_that_agree_settle_each_other(self):
        """Excel converts every gene in a file the same way, in the same year."""
        def serial(year, month, day, system=1900):
            return str(excel.as_serial(datetime.date(year, month, day), system))

        # These two fit genes in both date systems (SEPT8 or SEPT9, and so on),
        # as in a real published file, so they settle nothing on their own.
        others = HUMAN + [serial(2013, 3, 7), serial(2013, 9, 8)]
        self.assertIsNone(judge(serial(2013, 9, 2), others).repaired)
        # 11 March fits only the usual system: in the 1904 one it is 12 March.
        others += [serial(2013, 3, 11)]
        verdict = judge(serial(2013, 9, 2), others)
        self.assertEqual((verdict.repaired, verdict.confidence), ("SEPT2", 0.90))
        # Days from different years do not agree, so nothing is settled.
        others = HUMAN + [serial(2013, 3, 11), serial(2016, 9, 8)]
        self.assertIsNone(judge(serial(2013, 9, 2), others).repaired)
        # In a 1904 workbook that showed months and years: all on the 1st.
        others = HUMAN + [serial(2007, 3, 1, 1904), serial(2011, 3, 1, 1904)]
        verdict = judge(serial(2002, 9, 1, 1904), others)
        self.assertEqual((verdict.repaired, verdict.confidence), ("SEPT2", 0.90))

    def test_lists_of_genes_show_what_the_column_is(self):
        lists = [";".join(HUMAN[i:i + 3]) for i in range(8)] + ["TP53 /// MDM2", "ATM|ATR"]
        self.assertEqual(judge("1-Dec", lists).repaired, "DEC1")
        self.assertIsNone(judge("1-Dec", ["Paris; London", "red, green"] * 5))

    def test_modern_symbols(self):
        self.check({"2-Sep": ("SEPTIN2", 0.99), "13-Sep": ("SEPTIN7P2", 0.99),
                    "3-Mar": ("MARCHF3", 0.99), "1-Dec": ("DELEC1", 0.99)}, modern=True)
        self.assertEqual(judge("1-Mar", modern=True).candidates, ("MARCHF1", "MTARC1"))

    def test_spelling_follows_the_column(self):
        self.check({"2-Sep": ("Sept2", 0.99)}, names=MOUSE)
        self.check({"2-Sep": ("sept2", 0.99)}, names=[s.lower() for s in HUMAN])

    def test_mixed_spelling_is_ambiguous(self):
        verdict = judge("2-Sep", names=HUMAN + MOUSE)
        self.assertIsNone(verdict.repaired)
        self.assertEqual(verdict.candidates, ("SEPT2", "Sept2"))


class EvidenceTests(unittest.TestCase):
    def accepted(self, values):
        return genes.detect(profile_of(values)) is not None

    def test_share_of_known_symbols(self):
        unknown = [f"thing{i}" for i in range(5)]
        self.assertTrue(self.accepted(HUMAN[:6] + unknown[:4] + ["2-Sep"]))  # 6 of 10
        self.assertFalse(self.accepted(HUMAN[:5] + unknown[:4] + ["2-Sep"]))  # 5 of 9

    def test_number_of_known_symbols(self):
        self.assertTrue(self.accepted(HUMAN[:5] * 2 + ["2-Sep"]))
        self.assertFalse(self.accepted(HUMAN[:4] * 5 + ["2-Sep"]))

    def test_share_of_dates(self):
        self.assertTrue(self.accepted(HUMAN + ["2-Sep"] * 10))
        self.assertFalse(self.accepted(HUMAN + ["2-Sep"] * 11))


class DataTests(unittest.TestCase):
    def test_every_symbol_in_the_table_is_official_and_becomes_a_date(self):
        for former, modern in MODERN_SYMBOLS.items():
            with self.subTest(former):
                if former != "SEP15":  # HGNC lists it as an alias, of SELENOF only
                    self.assertIn(former, known_symbols())
                self.assertIn(modern, known_symbols())
                self.assertIsNotNone(excel.as_date(former))
                self.assertIsNone(excel.as_date(modern))

    def test_the_table_is_complete(self):
        found = {symbol for symbol in known_symbols() if excel.as_date(symbol)}
        # SEP3 and FEB3 are older names that HGNC also lists: SEP3 is the same
        # gene as SEPT3, and FEB3 is handled with the aliases.
        self.assertEqual(found - set(MODERN_SYMBOLS), {"SEP3", "FEB3"})

    def test_aliases_become_dates(self):
        for alias in DATE_LIKE_ALIASES:
            self.assertIsNotNone(excel.as_date(alias), alias)


if __name__ == "__main__":
    unittest.main()
