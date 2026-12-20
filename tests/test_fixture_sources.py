"""Guard the clean fixtures, which are the ground truth for real Excel damage.

The easiest mistake when making fixtures is to save Excel's version over the
clean file. Every later comparison would then pass while proving nothing.
"""

import csv
import os
import unittest

REAL = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                    "fixtures", "real")


def column(name, header):
    path = os.path.join(REAL, f"{name}.clean.csv")
    with open(path, encoding="utf-8", newline="") as file:
        return [row[header] for row in csv.DictReader(file)]


class CleanFixtureTests(unittest.TestCase):
    def test_values_excel_would_damage_are_intact(self):
        vulnerable = {
            ("genes", "human_symbol"): ["SEPT2", "MARCH1", "MARC1", "DEC1", "SEP15"],
            ("genes", "mouse_symbol"): ["Sept2", "March1"],
            ("zips", "zip"): ["02134", "00501"],
            ("zips", "fips"): ["01001", "06037"],
            ("imei", "imei_15"): ["359876543210123"],
            ("accents", "text"): ["É clair", "Ángel", "“quoted”", "日本語", "SÃO PAULO"],
            ("parts", "code_1_1"): ["2E5"],
            ("parts", "code_2_1"): ["20E4", "02E5", "12E7"],
            ("parts", "version"): ["1.10"],
            ("dates", "iso"): ["1900-02-28", "2024-03-01"],
        }
        for (name, header), expected in vulnerable.items():
            with self.subTest(file=name, column=header):
                self.assertLessEqual(set(expected), set(column(name, header)))

    def test_long_ids_have_their_full_length(self):
        for header, length in (("id_11", 11), ("id_12", 12), ("imei_15", 15),
                               ("id_16", 16), ("id_18", 18), ("id_20", 20)):
            with self.subTest(header):
                self.assertEqual({len(value) for value in column("imei", header)}, {length})


if __name__ == "__main__":
    unittest.main()
