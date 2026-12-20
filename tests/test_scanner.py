"""Findings, scanning and reports, using a small stand-in detector."""

import json
import unittest
from unittest import mock

from silver_lining import excel, report
from silver_lining.findings import AMBIGUOUS, PROVEN, WEAK, Verdict, explain
from silver_lining.profiler import TableProfile
from silver_lining.reader import open_table
from silver_lining.repair import write_copy
from silver_lining.scanner import Scanner
from tests.helpers import TempFolderTestCase


def fake_detector(column):
    """Repairs "bad", doubts "weak" and can't decide on "unsure"."""
    verdicts = {
        "bad": Verdict("fake", ("good",), "good", PROVEN, "test"),
        "weak": Verdict("fake", ("good",), "good", WEAK, "test"),
        "unsure": Verdict("other", ("x", "y"), None, AMBIGUOUS, "test"),
    }
    return verdicts.get if column.name != "ignored" else None


class ProofTests(unittest.TestCase):
    def test_only_originals_that_reproduce_the_damage_survive(self):
        symbols = ["SEPT2", "SEPT3", "MARCH1", "MARC1", "TP53"]
        self.assertEqual(explain("2-Sep", symbols, excel.as_date), ("SEPT2",))
        self.assertEqual(explain("1-Mar", symbols, excel.as_date), ("MARCH1", "MARC1"))
        self.assertEqual(explain("4-Oct", symbols, excel.as_date), ())

    def test_an_undamaged_value_is_not_its_own_explanation(self):
        self.assertEqual(explain("90210", ["90210"], excel.as_integer), ())

    def test_an_ambiguous_repair_cannot_be_created(self):
        for candidates in ((), ("a", "b"), ("b",)):
            with self.subTest(candidates=candidates), self.assertRaises(ValueError):
                Verdict("k", candidates, "a", PROVEN, "r")


class ScanTestCase(TempFolderTestCase):
    ROWS = ["ok"] * 8 + ["bad", "weak", "unsure"]

    def scan(self, content, min_confidence=0.9):
        table = open_table(self.write(content))
        scanner = Scanner(table, TableProfile(table), [fake_detector], min_confidence)
        self.repairs = [scanner.check(record) for record in table.records()]
        return scanner.report

    def content(self, header="a,ignored"):
        return header + "\n" + "".join(f"{v},bad\n" for v in self.ROWS)


class ScannerTests(ScanTestCase):
    def test_threshold_decides_what_is_repaired(self):
        for threshold, repaired, flagged in ((0.0, 2, 1), (0.7, 2, 1), (0.71, 1, 2),
                                             (0.99, 1, 2), (1.0, 0, 3)):
            with self.subTest(threshold=threshold):
                result = self.scan(self.content(), threshold).as_dict()
                self.assertEqual((result["repairable"], result["flagged"]), (repaired, flagged))
                self.assertEqual(sum(map(len, self.repairs)), repaired)

    def test_small_columns_are_not_judged(self):
        result = self.scan("a\n" + "bad\n" * 7).as_dict()
        self.assertEqual(result["findings"], [])
        self.assertEqual(result["columns"][0]["type"], "insufficient_evidence")
        self.assertEqual(len(self.scan("a\n" + "bad\n" * 8).findings), 8)

    def test_report_contents(self):
        result = self.scan(self.content()).as_dict()
        self.assertEqual(result["summary"], {"fake": 2, "other": 1})
        self.assertEqual(result["findings"][0], {
            "row": 9, "column": "a", "kind": "fake", "original": "bad", "repaired": "good",
            "candidates": ["good"], "reversible": True, "confidence": 0.99, "reason": "test"})
        self.assertEqual([f["row"] for f in result["findings"]], [9, 10, 11])

    def test_long_reports_are_cut_but_counts_stay_complete(self):
        with mock.patch.object(report, "MAX_FINDINGS", 5):
            result = self.scan("a\n" + "bad\n" * 20).as_dict()
        self.assertEqual((len(result["findings"]), result["findings_truncated"],
                          result["summary"]), (5, True, {"fake": 20}))

    def test_json_is_repeatable_and_holds_undecodable_bytes(self):
        content = self.content("ééé,ignored").encode() + b"\xff,\x81\n"
        written = []
        for name in ("one.json", "two.json"):
            self.scan(content).write_json(self.path(name))
            written.append(self.read(self.path(name)))
        self.assertEqual(written[0], written[1])
        self.assertEqual(json.loads(written[0])["columns"][0]["name"], "ééé")

    def test_scanner_drives_the_writer(self):
        source = self.write(self.content())
        table = open_table(source)
        scanner = Scanner(table, TableProfile(table), [fake_detector], 0.9)
        write_copy(table, self.path("out.csv"), scanner.check)
        self.assertEqual(self.read(self.path("out.csv")),
                         self.read(source).replace(b"\nbad,bad", b"\ngood,bad"))


class SummaryTests(ScanTestCase):
    def test_summary(self):
        text = self.scan(self.content()).summary("scan")
        self.assertEqual(text, "\n".join([
            "silver-lining scan: input.csv (11 rows, 2 columns)", "",
            "  a        text (100%)  1 fake (repairable); 1 fake (flagged); "
            "1 other (flagged)",
            "  ignored  text (100%)", "",
            "3 damaged cells: 1 repairable, 2 flagged for you to check.",
            "To write a repaired copy, run `fix` with `-o repaired.csv`."]))

    def test_clean_and_empty_files(self):
        self.assertIn("No damage found.", self.scan("a\n" + "ok\n" * 9).summary("scan"))
        self.assertIn("no data rows", self.scan("a,b\n").summary("scan"))

    def test_wide_files_stay_readable(self):
        text = self.scan(",".join(f"c{i}" for i in range(2000)) + "\n"
                         + ("x," * 1999 + "bad\n") * 8).summary("scan")
        self.assertLess(len(text.splitlines()), 30)
        self.assertIn("c1999", text)  # the damaged column is always shown
        self.assertIn("and 1,979 more undamaged columns", text)

    def test_control_codes_in_names_are_not_printed(self):
        text = self.scan('"\x1b[2Jevil\nname",b\n' + "ok,ok\n" * 8).summary("scan")
        self.assertNotIn("\x1b", text)
        self.assertIn("\\x1b[2Jevil\\nname", text)


if __name__ == "__main__":
    unittest.main()
