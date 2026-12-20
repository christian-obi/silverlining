"""D7: dates that became serial numbers."""

import datetime
import unittest

from silver_lining import dates
from silver_lining.detectors import serials
from tests.test_profiler import profile_of

ISO = [f"2024-{month:02d}-15" for month in range(1, 13)]


def judge(value, others=ISO):
    detector = serials.detect(profile_of([*others, value]))
    return detector(value) if detector else None


def result(*args):
    verdict = judge(*args)
    return (verdict.repaired, verdict.confidence) if verdict else None


class ReadDateTests(unittest.TestCase):
    def test_every_possible_reading(self):
        day = datetime.date
        cases = {
            "2024-03-01": {("YYYY-MM-DD", day(2024, 3, 1))},
            "3/4/2024": {("D/M/YYYY", day(2024, 4, 3)), ("M/D/YYYY", day(2024, 3, 4))},
            "03/04/2024": {("DD/MM/YYYY", day(2024, 4, 3)), ("MM/DD/YYYY", day(2024, 3, 4))},
            "13/4/2024": {("D/M/YYYY", day(2024, 4, 13))},
            "1-Mar-24": {("D-Mon-YY", day(2024, 3, 1))},
            "1-Mar-29": {("D-Mon-YY", day(2029, 3, 1))},
            "1-Mar-30": {("D-Mon-YY", day(1930, 3, 1))},
            "2023-02-29": set(), "1/04/2024": set(), "1-Mar": set(), "x": set(),
            "2024-03-01 10:00": set(),
        }
        for text, expected in cases.items():
            with self.subTest(text=text):
                self.assertEqual(set(dates.read(text)), expected)
        self.assertEqual({name for name, _ in dates.read("12/11/2024")},
                         {"D/M/YYYY", "DD/MM/YYYY", "M/D/YYYY", "MM/DD/YYYY"})


class SerialTests(unittest.TestCase):
    def test_result_uses_the_format_of_the_column(self):
        cases = {
            "2024-03-01": ISO,
            "1/3/2024": ["13/4/2024", "5/6/2024"] * 5,
            "01/03/2024": ["13/04/2024", "05/06/2024"] * 5,
            "3/1/2024": ["4/13/2024", "6/5/2024"] * 5,
            "03/01/2024": ["04/13/2024", "06/05/2024"] * 5,
            "1-Mar-24": ["13-Apr-24", "5-Jun-24"] * 5,
            "01-Mar-2024": ["13-Apr-2024", "05-Jun-2024"] * 5,
        }
        for expected, others in cases.items():
            with self.subTest(expected):
                self.assertEqual(result("45352", others), (expected, 0.95))

    def test_unclear_format_is_only_flagged(self):
        verdict = judge("45352", ["03/04/2024", "05/06/2024"] * 5)  # day or month first?
        self.assertEqual((verdict.repaired, verdict.confidence), (None, 0.50))
        self.assertEqual(verdict.candidates, ("01/03/2024", "03/01/2024"))

    def test_unclear_padding_does_not_matter_if_the_result_is_the_same(self):
        others = ["13/12/2024", "25/11/2024"] * 5  # padded or not?
        self.assertEqual(result("45641", others), ("15/12/2024", 0.95))
        self.assertEqual(judge("45352", others).candidates, ("1/3/2024", "01/03/2024"))

    def test_one_clear_date_settles_the_format(self):
        # 13/4/2024 can't be month first, even though 20 of the 21 others could be.
        self.assertEqual(result("45352", ["3/4/2024"] * 20 + ["13/4/2024"]), ("1/3/2024", 0.95))

    def test_one_stray_format_is_tolerated(self):
        self.assertEqual(result("45352", ISO * 2 + ["3/4/2024"]), ("2024-03-01", 0.95))
        self.assertIsNone(result("45352", ISO + ["3/4/2024"] * 2))

    def test_range_of_the_column(self):
        # The column spans 2024-01-15 to 2024-12-15; a year and a day is allowed.
        for serial, found in (("44939", False), ("44940", True), ("46007", True), ("46008", False)):
            with self.subTest(serial=serial):
                verdict = judge(serial, ISO)
                self.assertEqual(verdict is not None and verdict.repaired is not None
                                 and verdict.confidence == 0.95, found)

    def test_1904_date_system(self):
        # 2024-03-01 is 43890 there. The usual system would make that 2020.
        self.assertEqual(result("43890"), ("2024-03-01", 0.70))
        self.assertIn("1904", judge("43890").reason)

    def test_both_date_systems_possible(self):
        wide = [f"{year}-06-15" for year in range(2015, 2025)]
        verdict = judge("43500", wide)
        self.assertEqual((verdict.repaired, verdict.candidates),
                         (None, ("2019-02-04", "2023-02-05")))
        # 45352 fits only the usual system, which settles the whole column.
        self.assertEqual(result("43500", wide + ["45352"]), ("2019-02-04", 0.95))

    def test_one_1904_serial_settles_the_column(self):
        wide = [f"{year}-06-15" for year in range(2015, 2025)]
        # 40500 would be 2010 in the usual system, long before this column starts.
        self.assertEqual(result("43500", wide + ["40500"]), ("2023-02-05", 0.70))

    def test_old_dates(self):
        old = [f"1900-{month:02d}-15" for month in range(1, 13)]
        self.assertEqual(judge("61", old).candidates[0], "1900-03-01")
        self.assertEqual(judge("59", old).candidates[0], "1900-02-28")
        self.assertIsNone(judge("59", old).repaired)  # too likely to be just a number
        self.assertEqual(judge("60", old).candidates, ())
        self.assertIn("never existed", judge("60", old).reason)

    def test_needs_a_column_of_dates(self):
        self.assertIsNotNone(judge("45352", ISO[:6] + ["x"] * 3))  # 6 of 10
        self.assertIsNone(judge("45352", ISO[:6] + ["x"] * 4))  # 6 of 11
        self.assertIsNone(judge("45352", ["1-Mar", "2-Apr"] * 6))  # no year to go by

    def test_other_values(self):
        for value in ("2024", "0", "045352", "45352.5", "99999999", "-45352", "x"):
            with self.subTest(value=value):
                self.assertIsNone(judge(value))


if __name__ == "__main__":
    unittest.main()
