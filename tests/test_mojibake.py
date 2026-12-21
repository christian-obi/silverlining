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

    def test_partly_garbled_cells(self):
        """Only the garbled parts are undone, and only with support from the column."""
        for value, text in (("日本 cafÃ©", "日本 café"), ("é and Ã©", "é and é"),
                            ("cafÃ© \udc81", "café \udc81"),
                            ("“quoted” donâ€™t", "“quoted” don’t")):
            with self.subTest(value=ascii(value)):
                verdict = judge(value)
                self.assertEqual((verdict.repaired, verdict.candidates, verdict.confidence),
                                 (text, (text,), 0.70))
                verdict = judge(value, ["naÃ¯ve"])
                self.assertEqual((verdict.repaired, verdict.confidence), (text, 0.95))

    def test_parts_that_could_be_real_are_left_in_partly_garbled_cells(self):
        self.assertIsNone(judge("日本 KÃ–LN"))
        self.assertEqual(judge("日本 KÃ–LN cafÃ©").repaired, "日本 KÃ–LN café")
        self.assertEqual(judge("日本 KÃ–LN", ["naÃ¯ve"]).repaired, "日本 KÖLN")
        self.assertEqual(judge("日本 JOSÉ’S cafÃ©", ["naÃ¯ve"]).repaired, "日本 JOSÉ’S café")


class MacRomanTests(unittest.TestCase):
    """UTF-8 read as Mac Roman: café -> caf√©."""

    def test_other_letters_need_examples_in_the_column(self):
        self.assertIsNone(judge("Œ±-synuclein"))
        verdict = judge("Œ±-synuclein", ["caf√©"])
        self.assertEqual((verdict.repaired, verdict.confidence), ("α-synuclein", 0.95))

    def test_a_whole_reading_beats_a_partial_one(self):
        self.assertEqual(judge("‚Ç¨5", ["cafÃ©"]).repaired, "€5")

    def test_examples(self):
        cases = {"caf√©": "café", "don‚Äôt": "don’t", "‚Ç¨5": "€5", "¬∞C": "°C",
                 "stra√üe": "straße", "√ñl": "Öl", "‚Äúhi‚Äù": "“hi”"}
        for value, expected in cases.items():
            with self.subTest(value=value):
                verdict = judge(value)
                self.assertEqual((verdict.repaired, verdict.confidence), (expected, 0.95))

    def test_model(self):
        for text in ("café", "naïve – résumé", "Łódź", "日本"):
            with self.subTest(text=text):
                self.assertEqual(judge(misread_utf8(text, "Mac Roman"), ["caf√©"]).repaired, text)

    def test_real_text_is_left_alone(self):
        for value in ("Œuvre", "Ørsted", "Être", "√2 ≈ 1.41", "π ≈ 3.14", "x ≠ y", "¬p ∧ q",
                      "50 µm", "‚quoted‘", "“Élan”", "‘Ça va’"):
            with self.subTest(value=value):
                self.assertIsNone(judge(value))

    def test_result_with_control_codes_is_refused(self):
        self.assertIsNone(judge("Â\x81"))

    def test_long_text(self):
        text = "é" * 100_000
        self.assertEqual(judge(misread_utf8(text)).repaired, text)


if __name__ == "__main__":
    unittest.main()
