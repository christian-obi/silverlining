"""D3 and D4: long numbers that lost digits. They must never be repaired."""

import random
import unittest

from silver_lining.detectors import longnums
from silver_lining.profiler import ColumnProfile


def column_of(values, header="c"):
    column = ColumnProfile(header)
    for value in values:
        column.add(value)
    return column


def ids(count, digits, seed=1729):
    rng = random.Random(seed)
    return [str(rng.randrange(10 ** (digits - 1), 10 ** digits)) for _ in range(count)]


def cut(value):
    return value[:15] + "0" * len(value[15:])


class LongNumberTestCase(unittest.TestCase):
    def assert_flagged(self, detector, value):
        verdict = detector(value)
        self.assertEqual((verdict.repaired, verdict.candidates), (None, ()))
        self.assertIn("lost", verdict.reason)


class TruncatedTests(LongNumberTestCase):
    def detect(self, values):
        return longnums.detect_truncated(column_of(values))

    def test_whole_column_damaged(self):
        for digits in (16, 17, 18, 20, 30):
            with self.subTest(digits=digits):
                values = [cut(value) for value in ids(20, digits)]
                detector = self.detect(values)
                for value in values:
                    self.assert_flagged(detector, value)

    def test_a_few_damaged_among_intact_ids(self):
        intact = ids(20, 18)
        damaged = "359876543210123000"
        detector = self.detect(intact + [damaged, "359876543299123000"])
        self.assert_flagged(detector, damaged)
        self.assertIsNone(detector(intact[0]))

    def test_zeros_that_chance_explains(self):
        # One 16-digit ID in ten ends in 0, and one 18-digit ID in a thousand in 000.
        for digits in (16, 17, 18):
            for seed in range(20):
                with self.subTest(digits=digits, seed=seed):
                    self.assertIsNone(self.detect(ids(3000, digits, seed)))

    def test_round_amounts_are_not_damage(self):
        self.assertIsNone(self.detect([f"{n}000000000000000000" for n in range(1, 50)]))

    def test_up_to_15_digits_are_safe(self):
        self.assertIsNone(self.detect(["359876543210000"] * 20))

    def test_each_length_is_judged_alone(self):
        short = ids(50, 16)
        detector = self.detect(short + [cut(value) for value in ids(20, 18)])
        self.assertIsNone(detector("3598765432101230"))

    def test_chance_is_an_upper_limit(self):
        self.assertEqual(longnums._chance(3, 5), 1.0)
        # Exact Poisson values: P(X>=2 | 0.01) = 0.0000497, P(X>=10 | 3) = 0.0011
        self.assertTrue(0.0000497 < longnums._chance(2, 0.01) < 0.001)
        self.assertTrue(0.0011 < longnums._chance(10, 3) < 0.01)


class ScientificTests(LongNumberTestCase):
    DAMAGED = ["3.59877E+14", "3.6E+14", "4E+14", "1.23457E+11"]

    def detect(self, values, header="c"):
        return longnums.detect_scientific(column_of(values, header))

    def test_headers_that_mean_ids(self):
        for header in ("imei", "ID", "userId", "Account Number", "card_no", "imei_15",
                       "barcode", "tracking code"):
            with self.subTest(header):
                detector = self.detect(self.DAMAGED * 3, header)
                for value in self.DAMAGED:
                    self.assert_flagged(detector, value)

    def test_intact_ids_in_the_column_are_evidence(self):
        self.assert_flagged(self.detect(ids(10, 15) + self.DAMAGED), "3.59877E+14")

    def test_science_is_left_alone(self):
        self.assertIsNone(self.detect(self.DAMAGED * 3, "luminosity"))
        self.assertIsNone(self.detect(self.DAMAGED * 3, "id_count"))
        # Decimals, negative exponents or small numbers don't belong in an ID column.
        self.assertIsNone(self.detect(self.DAMAGED * 3 + ["0.5", "1.2E-5"], "id"))

    def test_only_forms_that_excel_writes_for_long_numbers(self):
        detector = self.detect(self.DAMAGED * 10 + ["3.5E+10"], "id")
        for value in ("3.5E+10", "3.598765E+14", "359876543210123", "2.00E+05", "x"):
            with self.subTest(value=value):
                self.assertIsNone(detector(value))


if __name__ == "__main__":
    unittest.main()
