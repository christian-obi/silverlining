"""D5: codes read as scientific notation."""

import itertools
import unittest

from silver_lining import excel
from silver_lining.detectors import scicodes
from tests.test_profiler import profile_of

ONE_ONE = ["2A5", "3B7", "4C2", "7D3", "6F8", "1A1", "8G4", "2B2"]
TWO_ONE = ["12A5", "34B7", "45C2", "71D3", "63F8", "88G4", "25B2", "19H6"]
THREE_ONE = ["123A5", "345B7", "456C2", "712D3", "635F8", "888G4", "256B2", "197H6"]
FOUR_ONE = ["1234A5", "5678B7", "4321C2", "7712D3", "6543F8", "8080G4", "2525B2", "1919H6"]


def judge(value, codes):
    detector = scicodes.detect(profile_of([*codes, value]))
    return detector(value) if detector else None


class CodeTests(unittest.TestCase):
    def test_one_possible_code(self):
        for value, codes, expected in (
                ("2.00E+05", ONE_ONE, "2E5"), ("5.00E+00", ONE_ONE, "5E0"),
                ("1.20E+08", TWO_ONE, "12E7"), ("9.90E+10", TWO_ONE, "99E9"),
                ("1.23E+08", THREE_ONE, "123E6")):
            with self.subTest(value=value):
                verdict = judge(value, codes)
                self.assertEqual((verdict.repaired, verdict.confidence), (expected, 0.95))

    def test_several_possible_codes(self):
        self.assertEqual(judge("2.00E+05", TWO_ONE).candidates, ("02E5", "20E4"))
        self.assertEqual(judge("2.00E+05", ONE_ONE + TWO_ONE).candidates, ("2E5", "02E5", "20E4"))
        self.assertIsNone(judge("2.00E+05", TWO_ONE).repaired)

    def test_rounded_codes_list_no_candidates(self):
        for value in ("1.23E+08", "1.00E+13", "1.24E+08"):  # 1234E5, 9999E9, 1235E5
            with self.subTest(value=value):
                verdict = judge(value, FOUR_ONE)
                self.assertEqual((verdict.repaired, verdict.candidates), (None, ()))
        self.assertEqual(judge("0.00E+00", ONE_ONE).candidates, ())  # 0E1, 0E2, ...

    def test_agrees_with_trying_every_code(self):
        """Compare with the slow but obvious method: damage every possible code."""
        for before, codes in ((1, ONE_ONE), (2, TWO_ONE), (3, THREE_ONE), (4, FOUR_ONE)):
            sources = {}
            for number, exponent in itertools.product(range(10 ** before), range(10)):
                code = f"{number:0{before}d}E{exponent}"
                sources.setdefault(excel.as_scientific(code), []).append(code)
            detector = scicodes.detect(profile_of(codes + ["1.00E+01"]))
            for damaged, originals in sources.items():
                with self.subTest(before=before, damaged=damaged):
                    verdict = detector(damaged)
                    self.assertEqual(verdict.repaired,
                                     originals[0] if len(originals) == 1 else None)
                    if verdict.candidates:
                        self.assertEqual(sorted(verdict.candidates), sorted(originals))

    def test_impossible_or_unrelated_values(self):
        # 1.23E+08 needs three digits; 2.00E+15 needs a longer exponent.
        for value in ("1.23E+08", "2.00E+15", "2.0E+05", "2E+05", "-2.00E+05", "2.00e+05",
                      "200000", "2E5", "2A5", "x"):
            with self.subTest(value=value):
                self.assertIsNone(judge(value, ONE_ONE))

    def test_needs_a_column_of_codes(self):
        self.assertIsNotNone(judge("2.00E+05", ONE_ONE[:6] + ["x"] * 3))  # 6 of 10
        self.assertIsNone(judge("2.00E+05", ONE_ONE[:6] + ["x"] * 4))  # 6 of 11


if __name__ == "__main__":
    unittest.main()


class LetterCaseTests(unittest.TestCase):
    """Excel reads 2e5 as a number too, so the case comes from the column."""

    LOWER = [code.lower() for code in ONE_ONE]

    def test_lower_case_codes(self):
        verdict = judge("2.00E+05", self.LOWER)
        self.assertEqual((verdict.repaired, verdict.confidence), ("2e5", 0.95))

    def test_both_cases_in_the_column_is_ambiguous(self):
        verdict = judge("2.00E+05", ONE_ONE + self.LOWER)
        self.assertIsNone(verdict.repaired)
        self.assertEqual(set(verdict.candidates), {"2E5", "2e5"})

    def test_excel_reads_lower_case_e(self):
        self.assertEqual(excel.as_scientific("2e5"), "2.00E+05")
