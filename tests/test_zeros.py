"""D2: leading zeros stripped from codes."""

import unittest

from silver_lining.detectors import zeros
from silver_lining.profiler import ColumnProfile


def judge(value, values, header="c"):
    column = ColumnProfile(header)
    for item in [*values, value]:
        column.add(item)
    detector = zeros.detect(column)
    return detector(value) if detector else None


def result(*args, **options):
    verdict = judge(*args, **options)
    return (verdict.repaired, verdict.confidence) if verdict else None


FULL = ["10001", "90210", "60601", "73301", "33101", "98101", "30301", "80202", "75201"]


class SurvivingZeroTests(unittest.TestCase):
    """Evidence: some codes in the column kept their zeros."""

    def test_repair(self):
        self.assertEqual(result("2134", FULL + ["07030"]), ("02134", 0.95))
        self.assertEqual(result("501", FULL + ["07030"]), ("00501", 0.95))

    def test_other_widths(self):
        codes = [f"{n:08d}" for n in range(12345678, 12345688)]
        self.assertEqual(result("1234567", codes + ["01234568"]), ("01234567", 0.95))

    def test_losing_three_zeros_is_only_flagged(self):
        self.assertEqual(result("12", FULL + ["07030"]), (None, 0.70))

    def test_one_zero_cannot_vouch_for_many_short_codes(self):
        many = FULL * 3 + ["07030"]
        self.assertEqual(result("2134", many + ["2139"] * 9)[1], 0.95)
        self.assertEqual(result("2134", many + ["2139"] * 10)[1], 0.70)

    def test_share_of_full_width_codes(self):
        self.assertIsNotNone(result("2134", ["10001", "90210", "07030"] * 2 + ["2139"] * 3))
        self.assertIsNone(result("2134", ["10001", "90210", "07030"] * 2 + ["2139"] * 4))

    def test_codes_of_different_widths_are_not_judged(self):
        self.assertIsNone(result("2134", FULL + ["07030", "007"]))


class HeaderTests(unittest.TestCase):
    """Evidence: the header, because Excel strips every zero in a column."""

    def test_headers_that_allow_a_repair(self):
        for header in ("zip", "ZIP", "Zip Code", "zipcode", "billing_zip", "shipZipCode",
                       "zip#2", "zip5", "county_fips", "FIPS code"):
            with self.subTest(header):
                self.assertEqual(result("2134", FULL, header=header), ("02134", 0.90))

    def test_headers_that_only_allow_a_flag(self):
        for header in ("postcode", "Postal Code", "plz"):
            with self.subTest(header):
                self.assertEqual(result("2134", FULL, header=header), ("02134", 0.70))

    def test_headers_that_prove_nothing(self):
        for header in ("id", "code", "account", "zip_size", "unzipped", "zip_file_count", ""):
            with self.subTest(header):
                self.assertIsNone(result("2134", FULL, header=header))

    def test_share_of_full_width_codes(self):
        # 3 of 12 are full width, then 3 of 13.
        self.assertEqual(result("2134", FULL[:3] + ["2139"] * 8, header="zip")[1], 0.90)
        self.assertEqual(result("2134", FULL[:3] + ["2139"] * 9, header="zip")[1], 0.70)

    def test_codes_that_do_not_exist_are_only_flagged(self):
        self.assertEqual(result("501", FULL, header="zip"), ("00501", 0.90))
        self.assertEqual(result("500", FULL, header="zip"), (None, 0.70))
        self.assertEqual(result("1001", FULL, header="fips"), ("01001", 0.90))
        self.assertEqual(result("1000", FULL, header="fips"), (None, 0.70))

    def test_a_weak_zero_does_not_weaken_the_header(self):
        values = FULL * 3 + ["07030"] + ["2139"] * 11
        self.assertEqual(result("2134", values, header="zip"), ("02134", 0.90))

    def test_a_few_other_values_are_allowed(self):
        self.assertEqual(result("2134", FULL * 2 + ["N/A"], header="zip")[0], "02134")
        self.assertIsNone(result("2134", FULL * 2 + ["N/A", "?"], header="zip"))

    def test_longer_numbers_rule_out_five_digit_codes(self):
        self.assertIsNone(result("2134", FULL + ["123456"], header="zip"))


if __name__ == "__main__":
    unittest.main()


class OtherCodeWidthTests(unittest.TestCase):
    """ZIP+4 saved without its hyphen, and two-digit state FIPS codes."""

    PLUS4 = ["100011234", "902105678", "606019999", "733010001", "331011111",
             "981012222", "303013333", "802024444", "752015555"]

    def test_zip_plus_4(self):
        self.assertEqual(result("21341234", self.PLUS4, header="zip"), ("021341234", 0.90))
        self.assertEqual(result("5011234", self.PLUS4, header="zip"), ("005011234", 0.90))

    def test_zips_mixed_with_zip_plus_4(self):
        mixed = self.PLUS4 + FULL
        self.assertEqual(result("2134", mixed, header="zip"), ("02134", 0.90))
        self.assertEqual(result("21341234", mixed, header="zip"), ("021341234", 0.90))
        self.assertIsNone(result("90210", mixed, header="zip"))

    def test_nine_digits_need_a_zip_header(self):
        self.assertIsNone(result("21341234", self.PLUS4, header="postcode"))

    def test_state_fips(self):
        states = ["12", "36", "48", "06", "53", "17", "13", "39", "26"]
        self.assertEqual(result("6", states, header="state_fips"), ("06", 0.90))
        self.assertIsNone(result("6", states, header="state"))

    def test_state_codes_in_a_county_column_are_left_alone(self):
        self.assertIsNone(result("12", FULL, header="fips"))
