"""D6: text garbled by a wrong encoding."""

import unittest

from silver_lining.detectors import mojibake
from silver_lining.excel import misread_utf8
from tests.test_profiler import profile_of


def judge(value, others=()):
    detector = mojibake.detect(profile_of([value, *others]))
    return detector(value) if detector else None


class MojibakeTests(unittest.TestCase):
    def test_known_examples(self):
        # Written out by hand, so this doesn't depend on our own model.
        cases = {
            "cafÃ©": "café", "donâ€™t": "don’t", "Ã‰clair": "Éclair", "straÃŸe": "straße",
            "voilÃ\xa0": "voilà", "Â£5": "£5", "cÅ“ur": "cœur", "Ã–l": "Öl",
            "Ã\x81ngel": "Ángel", "â€œhiâ€\x9d": "“hi”",  # bytes cp1252 leaves undefined
            "æ—¥æœ¬": "日本", "ÐœÐ¾ÑÐºÐ²Ð°"[:4]: "Мо", "Î±-synuclein": "α-synuclein",
        }
        for value, expected in cases.items():
            with self.subTest(value=value):
                verdict = judge(value)
                self.assertEqual((verdict.repaired, verdict.confidence), (expected, 0.95))

    def test_every_accented_letter(self):
        for code in [*range(0xC0, 0x180), *range(0x391, 0x3CA), *range(0x410, 0x450)]:
            letter = chr(code)
            with self.subTest(letter=letter):
                verdict = judge(misread_utf8(f"{letter}bc"), ["cafÃ©"])
                if verdict is not None:  # silence is allowed, a wrong answer isn't
                    self.assertEqual(verdict.repaired, f"{letter}bc")

    def test_garbled_more_than_once(self):
        verdict = judge("cafÃƒÂ©")
        self.assertEqual(verdict.repaired, "café")
        self.assertIn("2 times", verdict.reason)
        self.assertEqual(judge(misread_utf8(misread_utf8(misread_utf8("é")))).repaired, "é")

    def test_undoing_stops_at_text_that_could_be_real(self):
        for text in ("MANHÃ–TARDE", "JOSÉ’S BAR"):
            with self.subTest(text=text):
                self.assertEqual(judge(misread_utf8(text)).repaired, text)

    def test_real_text_is_left_alone(self):
        for value in ("café", "SÃO PAULO", "MAÇÃ", "JOSÉ’S BAR", "un café…”", "„Spaß“", "Spaß“",
                      "CAFÉ™", "Å, Ä och Ö", "日本語", "Москва", "£5", "Â", "Ã", "naïve – résumé",
                      "VOILÀ…", "plain"):
            with self.subTest(value=value):
                self.assertIsNone(judge(value))
                self.assertIsNone(judge(value, ["cafÃ©"]))

    def test_uncertain_text_needs_support_from_the_column(self):
        for value, text in (("KÃ–LN", "KÖLN"), ("MALMÃ–", "MALMÖ"), ("MANHÃ–TARDE", "MANHÖTARDE")):
            with self.subTest(value=value):
                self.assertEqual((judge(value).repaired, judge(value).confidence), (text, 0.70))
        self.assertEqual(judge("KÃ–LN", ["cafÃ©"]).confidence, 0.95)

    def test_partly_garbled_cells_are_only_flagged(self):
        for value in ("日本 cafÃ©", "é and Ã©", "cafÃ© \udc81"):
            with self.subTest(value=ascii(value)):
                verdict = judge(value)
                self.assertEqual((verdict.repaired, verdict.candidates, verdict.confidence),
                                 (None, (), 0.70))

    def test_result_with_control_codes_is_refused(self):
        self.assertIsNone(judge("Â\x81"))

    def test_long_text(self):
        text = "é" * 100_000
        self.assertEqual(judge(misread_utf8(text)).repaired, text)


if __name__ == "__main__":
    unittest.main()
