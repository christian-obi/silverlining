"""Hand-written examples for the model of Excel.

The expected values were worked out by hand, not copied from the code. They
still describe what we believe Excel does; only files saved by a real Excel can
confirm that (see FIXTURES.md).
"""

import datetime
import unittest

from silver_lining import excel


class ModelTests(unittest.TestCase):
    def check(self, function, cases):
        for text, expected in cases.items():
            with self.subTest(text=text):
                self.assertEqual(function(text), expected)

    def test_names_that_become_dates(self):
        self.check(excel.as_date, {
            "SEPT2": "2-Sep", "Sept2": "2-Sep", "SEP15": "15-Sep", "MARCH11": "11-Mar",
            "MARC1": "1-Mar", "DEC1": "1-Dec", "OCT4": "4-Oct", "OCT-4": "4-Oct",
            "APR-2": "2-Apr", "FEB28": "28-Feb", "2-Sep": None,
            "FEB30": None, "SEPT0": None, "SEPT31": None, "SEPT100": None,
            "SEPTIN2": None, "MARCHF1": None, "TP53": None, "SEPT": None, "": None,
        })

    def test_integers(self):
        self.check(excel.as_integer, {
            "02134": "2134", "00501": "501", "000": "0", "0": "0", "90210": "90210",
            "35987654123": "35987654123",  # 11 digits: shown in full
            "359876543123": "3.59877E+11",  # 12 digits: not
            "359876543210123": "3.59877E+14",
            "359876543210123456": "3.59877E+17",
            "0359876543123": "3.59877E+11",
            "120000000000": "1.2E+11", "100000000000": "1E+11",
            "999999500000": "1E+12",  # rounding carries into a new digit
            "999999400000": "9.99999E+11",
            "12a": None, "": None, "-5": None, "1.5": None, "٣٤": None,
        })
        self.assertEqual(excel.as_integer("9" * 400), None)  # too large for Excel

    def test_digits_after_the_fifteenth_become_zero(self):
        self.check(excel.as_full_integer, {
            "359876543210123456": "359876543210123000",  # truncated
            "359876543210123999": "359876543210123000",  # never rounded up
            "359876543210123": "359876543210123",
            "0012": "12", "x": None,
        })

    def test_codes_read_as_scientific_notation(self):
        self.check(excel.as_scientific, {
            "2E5": "2.00E+05", "2e5": "2.00E+05", "20E4": "2.00E+05", "200E3": "2.00E+05",
            "02E5": "2.00E+05", "12E7": "1.20E+08", "1234E5": "1.23E+08",
            "1235E5": "1.24E+08", "9999E9": "1.00E+13", "1E1": "1.00E+01",
            "5E0": "5.00E+00", "0E5": "0.00E+00",
            "1E307": "1.00E+307", "1E308": None, "2A5": None, "E5": None, "2E": None,
        })

    def test_serials(self):
        cases = {
            (1900, 1, 1): 1, (1900, 2, 28): 59, (1900, 3, 1): 61,  # 60 is the fake leap day
            (2024, 2, 29): 45351, (2024, 3, 1): 45352, (9999, 12, 31): 2958465,
            (1899, 12, 31): None,
        }
        for date, expected in cases.items():
            with self.subTest(date=date):
                self.assertEqual(excel.as_serial(datetime.date(*date)), expected)
        self.assertEqual(excel.as_serial(datetime.date(1904, 1, 1), 1904), 0)
        self.assertEqual(excel.as_serial(datetime.date(2024, 3, 1), 1904), 45352 - 1462)
        self.assertIsNone(excel.as_serial(datetime.date(1903, 12, 31), 1904))

    def test_misread_utf8(self):
        self.check(excel.misread_utf8, {
            "café": "cafÃ©", "É": "Ã‰", "don’t": "donâ€™t", "ß": "ÃŸ",
            "Á": "Ã\x81", "”": "â€\x9d",  # bytes cp1252 leaves undefined
            "plain": "plain",
        })

    def test_misreading_can_be_undone_for_every_byte(self):
        text = "".join(chr(code) for code in range(0x20, 0x3000)) + "🎉"
        self.assertEqual(excel.misread_bytes(excel.misread_utf8(text)).decode("utf-8"), text)
        self.assertIsNone(excel.misread_bytes("日本"))

    def test_saving_twice_does_no_more_damage(self):
        for text in ("SEPT2", "02134", "359876543210123", "2E5", "hello", "2024-03-01", ""):
            with self.subTest(text=text):
                once = excel.open_and_save(text)
                self.assertEqual(excel.open_and_save(once), once)


if __name__ == "__main__":
    unittest.main()
