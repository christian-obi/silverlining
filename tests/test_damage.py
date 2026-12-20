"""The damage command, run as a user would."""

import os
import unittest

from silver_lining.profiler import TableProfile
from silver_lining.reader import open_table
from tests.helpers import TempFolderTestCase
from tests.test_cli import ROOT, run_cli


class DamageTests(TempFolderTestCase):
    def damage(self, content, *options):
        out = self.path("out.csv")
        result = run_cli("damage", self.write(content), "-o", out, *options)
        self.assertEqual((result.returncode, result.stderr), (0, ""))
        return self.read(out).decode("utf-8")

    def test_default_damage(self):
        self.assertEqual(
            self.damage('SEPT1,zip,id,code,date,text\r\n'
                        'SEPT2,"02134",359876543210123,2E5,2024-03-01,café\r\n'),
            'SEPT1,zip,id,code,date,text\r\n'
            '2-Sep,"2134",3.59877E+14,2.00E+05,2024-03-01,café\r\n')

    def test_optional_damage(self):
        content = "d,t\n2024-03-01,café\n2023-02-30,x\n2024-03-01 10:00,x\n"
        self.assertEqual(self.damage(content, "--serials", "--mojibake"),
                         "d,t\n45352,cafÃ©\n2023-02-30,x\n2024-03-01 10:00,x\n")


class CleanFixtureProfileTests(unittest.TestCase):
    """Phase 3 goal: correct column types on the clean fixtures."""

    def test_types(self):
        expected = {
            "genes": ["integer", "text", "text"],
            "zips": ["integer"] * 5 + ["text"],
            "imei": ["integer"] * 7,
            "accents": ["integer", "text"],
            "parts": ["integer", "code", "code", "code", "number"],
            "dates": ["integer"] + ["date"] * 4,
        }
        for name, types in expected.items():
            with self.subTest(name):
                path = os.path.join(ROOT, "fixtures", "real", f"{name}.clean.csv")
                profile = TableProfile(open_table(path))
                self.assertEqual([c.describe().name for c in profile.columns], types)
                self.assertEqual(profile.warnings, [])


if __name__ == "__main__":
    unittest.main()
