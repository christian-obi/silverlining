"""D6: text garbled by a wrong encoding, such as café -> cafÃ©.

UTF-8 read as Windows-1252 turns one accented letter into two or more odd
characters. The bytes are all still there, so decoding them again restores the
text exactly. Ordinary text almost never survives that decoding by accident.
"""

from __future__ import annotations

import re

from silver_lining import excel
from silver_lining.findings import STRONG, WEAK, Verdict
from silver_lining.profiler import ColumnProfile

KIND = "mojibake"

# The accident can happen: JOSÉ’S is also valid UTF-8 bytes, for "JOSɒS". These
# are the characters that can directly follow a letter in real text.
_AFTER_A_LETTER = set("‘’“”…–—™®©°»›\xa0")
# After Ã the rest of them are far more likely to be a garbled é, î, ð, û or à.
_AFTER_A_TILDE = set("‘’“”…–—™")

# Damaged forms of the most common accents and signs, for cells that mix
# garbled and correct text and so can't be decoded as a whole.
_COMMON_FRAGMENTS = re.compile("|".join(
    re.escape(excel.misread_utf8(c)) for c in "éèêëáâãäåçíîïñóôöõøúûüýß’‘“”–—…€"))


def detect(column: ColumnProfile):
    """Return a judge if the column has any text that could be garbled."""
    if not column.non_ascii:
        return None
    # One certain example in the column settles the uncertain ones.
    examples = any(_undo(value)[1] for value in column.distinct)

    def judge(value: str) -> Verdict | None:
        if value.isascii():
            return None
        text, sure = _undo(value)
        if text is None:
            if _COMMON_FRAGMENTS.search(value):
                return Verdict(KIND, (), None, WEAK, "part of this text looks garbled, but "
                                                     "the cell as a whole can't be decoded")
            return None
        if not sure and not examples:
            return Verdict(KIND, (text,), text, WEAK,
                           f"this may be '{text}' garbled, but it could also be real text")
        layers = 1
        while True:  # text may have been garbled twice; each step shortens it
            deeper, sure = _undo(text)
            if not sure:
                break
            text = deeper
            layers += 1
        times = "" if layers == 1 else f" {layers} times"
        return Verdict(KIND, (text,), text, STRONG,
                       f"this is UTF-8 text read as Windows-1252{times}; undoing that is exact")

    return judge


def _undo(text: str) -> tuple[str | None, bool]:
    """Undo one misreading. Returns the text and whether it was surely garbled.

    The text is None if this can't be, or probably isn't, a misreading.
    """
    data = None if text.isascii() else excel.misread_bytes(text)
    if data is None:
        return None, False
    try:
        decoded = data.decode("utf-8")
    except UnicodeDecodeError:
        return None, False
    if any("\x80" <= c <= "\x9f" for c in decoded):  # invisible control codes
        return None, False
    possible = False
    position = 0
    for character in decoded:
        size = len(character.encode("utf-8"))
        if size > 1:
            letter, rest = text[position], text[position + 1:position + size]
            if letter == "Ã":
                # Ã–l can only be a garbled Öl. But KÃ–LN is built just like
                # MANHÃ–TARDE, which is real Portuguese.
                if rest not in _AFTER_A_TILDE or not text[position - 1:position].isalpha():
                    return decoded, True
                possible = True
            elif letter in "Ââ" or letter + rest == "Å“":  # garbled ° ’ “ ” … and œ
                return decoded, True
            elif not set(rest) <= _AFTER_A_LETTER:
                return decoded, True
        position += size
    return (decoded, False) if possible else (None, False)
