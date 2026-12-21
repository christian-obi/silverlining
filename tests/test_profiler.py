"""Tests for value shapes, exact counts and the evidence thresholds."""

import datetime
import unittest

from silver_lining import profiler
from silver_lining.profiler import ColumnProfile, TableProfile
from silver_lining.shapes import Shape, shape_of
from silver_lining.reader import open_table
from tests.helpers import TempFolderTestCase


def profile_of(values):
    column = ColumnProfile("c")
    for value in values:
        column.add(value)
    return column


class ShapeTests(unittest.TestCase):
    def test_shapes(self):
        cases = {
            "2134": Shape("integer", 4),
            "02134": Shape("integer", 5, 0, True),
            "0": Shape("integer", 1),
            "359876543210123": Shape("integer", 15),
            "359876543210123000": Shape("integer", 18, 0, False, True),
            "359876543210123001": Shape("integer", 18),
            "359876543210000000": Shape("integer", 18, 0, False, True, True),
            "3.59877E+14": Shape("scientific", 14, 5),
            "2.00E+05": Shape("scientific", 5, 2),
            "1E+15": Shape("scientific", 15, 0),
            "2A5": Shape("code", 1, 1),
            "12E7": Shape("code", 2, 1),
            "2024-03-01": Shape("date", 0, "iso"),
            "2024-03-01 12:30": Shape("date", 0, "iso"),
            "9/2/2026": Shape("date", 0, "slash"),
            "2-Sep": Shape("date", 0, "day-month"),
            "02-SEP": Shape("date", 0, "day-month"),
            "Sep-2": Shape("date", 0, "month-day"),
            "2-Sep-24": Shape("date", 0, "day-month-year"),
            "90210.5": Shape("number"), "-5": Shape("number"), "1,234": Shape("number"),
            "6.02E-23": Shape("number"),
        }
        for value, expected in cases.items():
            with self.subTest(value=value):
                self.assertEqual(shape_of(value), expected)

    def test_text(self):
        for value in ("TP53", "SEPT2", "shipped", "02134-1234", "2024-13-01", "32-Sep",
                      "2-Sept", "1.10.1", "٣٤", "²", "-", " 12", "N/A"):
            with self.subTest(value=value):
                self.assertEqual(shape_of(value).kind, "text")


class ColumnTests(unittest.TestCase):
    def test_minimum_number_of_values(self):
        self.assertEqual(profile_of([]).describe().name, "empty")
        self.assertEqual(profile_of(["", "  "]).describe().name, "empty")
        self.assertEqual(profile_of(["5"] * 7).describe().name, "insufficient_evidence")
        self.assertEqual(profile_of(["5"] * 7 + [""] * 9).describe().name,
                         "insufficient_evidence")
        self.assertEqual(profile_of(["5"] * 8).describe().name, "integer")

    def test_share_threshold(self):
        for integers, expected in ((59, "mixed"), (60, "integer"), (61, "integer")):
            with self.subTest(integers=integers):
                column = profile_of(["5"] * integers + ["word"] * (100 - integers))
                self.assertEqual(column.describe().name, expected)

    def test_integers_and_decimals_together_are_numbers(self):
        kind = profile_of(["5"] * 5 + ["5.5"] * 5).describe()
        self.assertEqual((kind.name, kind.share), ("number", 1.0))

    def test_evidence_is_exact(self):
        self.assertEqual(profile_of(["5"] * 9 + ["x"]).describe().evidence,
                         "9 of 10 values are of type integer")

    def test_tie_is_resolved_the_same_way_every_time(self):
        kinds = {profile_of(order).describe() for order in
                 (["2A5"] * 5 + ["2-Sep"] * 5, ["2-Sep"] * 5 + ["2A5"] * 5)}
        self.assertEqual(len(kinds), 1)

    def test_date_formats_and_range(self):
        column = profile_of(["3/4/2024", "13/4/2024", "2024-01-01 10:00", "30/2/2024"])
        self.assertEqual(column.date_formats, {"D/M/YYYY": 2, "M/D/YYYY": 1,
                                               "YYYY-MM-DD HH:MM": 1, "YYYY-MM-DD H:MM": 1})
        self.assertEqual(column.date_range["D/M/YYYY"],
                         (datetime.datetime(2024, 4, 3), datetime.datetime(2024, 4, 13)))

    def test_memory_per_column_is_bounded(self):
        column = profile_of(str(i) for i in range(5000))
        self.assertEqual(len(column.distinct), profiler.MAX_DISTINCT)
        self.assertEqual(column.values, 5000)
        column = profile_of(["x" * 1_000_000, "9" * 1_000_000])
        self.assertLessEqual(max(map(len, column.distinct)), profiler.MAX_VALUE_CHARS)


class TableTests(TempFolderTestCase):
    def test_header_and_blank_lines_are_left_out(self):
        profile = TableProfile(open_table(self.write('a,b\n\n1,"2,5"\n\n3,\n')))
        self.assertEqual(profile.rows, 2)
        self.assertEqual([c.values for c in profile.columns], [2, 1])
        self.assertEqual(profile.columns[1].distinct, {"2,5"})

    def test_uneven_rows(self):
        profile = TableProfile(open_table(self.write("a,b\n1\n1,2,3\n")))
        self.assertEqual([c.name for c in profile.columns], ["a", "b", "col_3"])
        self.assertEqual([c.values for c in profile.columns], [2, 1, 1])
        self.assertEqual(len(profile.warnings), 1)


if __name__ == "__main__":
    unittest.main()
