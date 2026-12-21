"""The whole tool, run as a user would: damage a clean file, scan it, fix it."""

import csv
import json
import os
import unittest

from tests.helpers import TempFolderTestCase
from tests.test_cli import ROOT, run_cli


def rows_of(path):
    with open(path, encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))


class FixTests(TempFolderTestCase):
    SMALL = ("symbol,zip\r\n" + "TP53,10001\r\nBRCA1,90210\r\nEGFR,60601\r\nMYC,73301\r\n"
             "KRAS,33101\r\nPTEN,98101\r\nAKT1,30301\r\n" + '"2-Sep","2134"\r\n1-Mar,80202\r\n')

    def test_fix_changes_only_the_proven_cells(self):
        source, out = self.write(self.SMALL), self.path("out.csv")
        result = run_cli("fix", source, "-o", out)
        self.assertEqual((result.returncode, result.stderr), (1, ""))
        self.assertIn("3 damaged cells: 2 repaired, 1 flagged for you to check.", result.stdout)
        self.assertEqual(self.read(out).decode(),
                         self.SMALL.replace('"2-Sep","2134"', '"SEPT2","02134"'))
        self.assertEqual(self.read(source).decode(), self.SMALL)

    def test_fixing_twice_changes_nothing_more(self):
        once, twice = self.path("once.csv"), self.path("twice.csv")
        run_cli("fix", self.write(self.SMALL), "-o", once)
        self.assertEqual(run_cli("fix", once, "-o", twice).returncode, 1)  # 1-Mar is still flagged
        self.assertEqual(self.read(once), self.read(twice))

    def test_clean_file(self):
        source, out = self.write("a,b\n" + "x,1\n" * 9), self.path("out.csv")
        self.assertEqual(run_cli("scan", source).returncode, 0)
        self.assertEqual(run_cli("fix", source, "-o", out).returncode, 0)
        self.assertEqual(self.read(out), self.read(source))

    def test_scan_reports_the_same_but_writes_nothing(self):
        source = self.write(self.SMALL)
        result = run_cli("scan", source)
        self.assertEqual(result.returncode, 1)
        self.assertIn("2 repairable, 1 flagged", result.stdout)
        self.assertEqual(os.listdir(self.folder), ["input.csv"])
        self.assertEqual(run_cli("scan", source, "--quiet").stdout, "")

    def test_options(self):
        source, out = self.write(self.SMALL), self.path("out.csv")
        run_cli("fix", source, "-o", out, "--modern-symbols")
        self.assertIn(b'"SEPTIN2","02134"', self.read(out))
        run_cli("fix", source, "-o", out, "--min-confidence", "0.95")  # the zip has 0.90
        self.assertIn(b'"SEPT2","2134"', self.read(out))
        run_cli("fix", source, "-o", out, "--min-confidence", "0")
        self.assertIn(b"1-Mar,80202", self.read(out))  # ambiguous, so never repaired

    def test_json_report(self):
        source = self.write(self.SMALL)
        reports = []
        for name in ("one.json", "two.json"):
            run_cli("scan", source, "--report", self.path(name))
            reports.append(self.read(self.path(name)))
        self.assertEqual(reports[0], reports[1])
        report = json.loads(reports[0])
        self.assertEqual((report["repairable"], report["flagged"]), (2, 1))
        self.assertEqual([(f["row"], f["column"], f["repaired"]) for f in report["findings"]],
                         [(8, "symbol", "SEPT2"), (8, "zip", "02134"), (9, "symbol", None)])

    def test_genes_in_the_header_row(self):
        """Expression tables often have one gene per column."""
        header = "sample,TP53,BRCA1,EGFR,MYC,KRAS,PTEN,AKT1,2-Sep,1-Mar,TNF\r\n"
        content = header + "s1" + ",1" * 10 + "\r\n"
        source, out = self.write(content), self.path("out.csv")
        result = run_cli("fix", source, "-o", out)
        self.assertIn("1 repaired, 1 flagged", result.stdout)
        self.assertEqual(self.read(out).decode(), content.replace("2-Sep", "SEPT2"))

    def test_demo_in_the_readme(self):
        """examples/demo.csv: everything restored except 1-Mar, which is two genes."""
        out = self.path("out.csv")
        result = run_cli("fix", os.path.join(ROOT, "examples", "demo.csv"), "-o", out)
        self.assertEqual(result.returncode, 1)
        self.assertIn("24 damaged cells: 23 repaired, 1 flagged", result.stdout)
        with open(os.path.join(ROOT, "examples", "demo.clean.csv"), "rb") as file:
            clean = file.read()
        self.assertEqual(self.read(out), clean.replace(b"MARCH1,", b"1-Mar,"))

    def test_sep_line_is_kept(self):
        genes = ["TP53", "EGFR", "MYC", "KRAS", "PTEN", "AKT1", "TNF", "IL6"]
        content = "sep=;\r\nsymbol;n\r\n" + "".join(f"{g};1,5\r\n" for g in genes) + "2-Sep;2\r\n"
        source, out = self.write(content), self.path("out.csv")
        result = run_cli("fix", source, "-o", out)
        self.assertIn("1 repaired", result.stdout)
        self.assertEqual(self.read(out).decode(), content.replace("2-Sep", "SEPT2"))

    def test_spaces_around_values_are_kept(self):
        content = ("symbol,zip\n" + "".join(f"{g}, 1000{i}\n" for i, g in enumerate(
            ["TP53", "EGFR", "MYC", "KRAS", "PTEN", "AKT1", "TNF", "IL6"])) + " 2-Sep , 07030\n"
            + "ATM,\t2134\n")
        source, out = self.write(content), self.path("out.csv")
        result = run_cli("fix", source, "-o", out)
        self.assertIn("2 repaired", result.stdout)
        self.assertEqual(self.read(out).decode(),
                         content.replace(" 2-Sep ", " SEPT2 ").replace("\t2134", "\t02134"))

    def test_lost_digits_are_flagged_and_never_changed(self):
        """A clean copy of the IDs is available here, but not to the tool."""
        ids = rows_of(os.path.join(ROOT, "fixtures", "real", "imei.clean.csv"))
        plain = "id_18\n" + "".join(f"{row['id_18'][:15]}000\n" for row in ids)
        scientific = "imei\n" + "3.59877E+14\n" * 10
        for name, content in (("Number format", plain), ("General format", scientific)):
            with self.subTest(name):
                source, out = self.write(content), self.path("out.csv")
                result = run_cli("fix", source, "-o", out, "--min-confidence", "0")
                self.assertEqual(result.returncode, 1)
                self.assertIn(" 0 repaired", result.stdout)
                self.assertEqual(self.read(out), self.read(source))

    def test_dates_merged_from_a_clean_and_a_damaged_file(self):
        clean = "due\n" + "".join(f"2024-{month:02d}-15\n" for month in range(1, 13))
        damaged, source, out = self.path("damaged.csv"), self.path("merged.csv"), self.path("out.csv")
        run_cli("damage", self.write(clean), "-o", damaged, "--serials")
        merged = clean.encode() + self.read(damaged).split(b"\n", 1)[1][:24]  # 4 serials
        self.write(merged, "merged.csv")
        run_cli("fix", source, "-o", out)
        self.assertEqual(self.read(out).decode(), clean + clean.split("\n", 1)[1][:44])

    def test_accents_are_restored_exactly(self):
        clean = os.path.join(ROOT, "fixtures", "real", "accents.clean.csv")
        damaged, fixed = self.path("damaged.csv"), self.path("fixed.csv")
        run_cli("damage", clean, "-o", damaged, "--mojibake")
        self.assertNotEqual(self.read(damaged), self.read(clean))
        run_cli("fix", damaged, "-o", fixed)
        self.assertEqual(self.read(fixed), self.read(clean))

    def test_repair_that_the_encoding_cannot_store_is_only_flagged(self):
        # In this Windows-1252 file, é can be written but 日 can't.
        text = "t\n" + "caf\xe9\n" * 9 + "cafÃ©\næ—¥\n"
        source, out = self.write(text.encode("cp1252")), self.path("out.csv")
        result = run_cli("fix", source, "-o", out)
        self.assertIn("1 repaired, 1 flagged", result.stdout)
        self.assertEqual(self.read(out).decode("cp1252"), text.replace("cafÃ©", "café"))

    def test_damaged_fixtures_are_restored_except_for_known_limits(self):
        """Simulated damage only. Real Excel files are checked separately."""
        # Ambiguous symbols and unofficial aliases stay flagged.
        genes = {"MARCH1", "MARCH2", "MARC1", "MARC2", "DEC2", "OCT4", "APR3",
                 "FEB3", "NOV1"}
        limits = {
            "genes": {"human_symbol": genes, "mouse_symbol": {g.capitalize() for g in genes}},
            # Nothing in this column or its header proves a fixed width.
            "zips": {"code": {"04177", "08354", "00248"}},
            # 02E5 and 20E4 look the same afterwards, and so do 1234E5 and 123E6.
            "parts": {
                "code_2_1": {"20E4", "02E5", "10E1", "30E5", "60E6"},
                "code_4_1": {"1234E5", "1230E4", "1000E2", "9999E9", "1235E5", "1234E1",
                             "6060E6"},
            },
        }
        for name, expected in limits.items():
            clean = os.path.join(ROOT, "fixtures", "real", f"{name}.clean.csv")
            damaged, fixed = self.path("damaged.csv"), self.path("fixed.csv")
            run_cli("damage", clean, "-o", damaged)
            run_cli("fix", damaged, "-o", fixed)
            originals, results, damages = rows_of(clean), rows_of(fixed), rows_of(damaged)
            for column in originals[0]:
                with self.subTest(file=name, column=column):
                    wrong = {o[column] for o, r in zip(originals, results)
                             if o[column] != r[column]}
                    self.assertEqual(wrong, expected.get(column, set()))
                    for original, result, damage in zip(originals, results, damages):
                        self.assertIn(result[column], (original[column], damage[column]))


if __name__ == "__main__":
    unittest.main()
