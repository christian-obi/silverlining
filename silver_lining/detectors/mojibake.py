"""D6: text garbled by a wrong encoding, such as café -> cafÃ©.

UTF-8 read as Windows-1252 turns one accented letter into two or more odd
characters. The bytes are all still there, so decoding them again restores the
text exactly. Ordinary text almost never survives that decoding by accident.

Each garbled letter is a short run of characters, one UTF-8 sequence, and each
run is judged on its own. That also repairs cells that mix garbled and correct
text, and text read as Mac Roman (café -> caf√©) by older Macs.
"""

from __future__ import annotations

import re
from typing import NamedTuple

from silver_lining import excel
from silver_lining.findings import STRONG, WEAK, Verdict
from silver_lining.profiler import ColumnProfile

KIND = "mojibake"
WINDOWS, MAC = "Windows-1252", "Mac Roman"

# The accident can happen: JOSÉ’S is also valid UTF-8 bytes, for "JOSɒS". These
# are the characters that can directly follow a letter in real text.
_AFTER_A_LETTER = set("‘’“”…–—™®©°»›\xa0")
# After Ã the rest of them are far more likely to be a garbled é, î, ð, û or à.
_AFTER_A_TILDE = set("‘’“”…–—™")
# In Mac Roman, √ and ¬ start every garbled Latin letter and ‚Ä or ‚Ç every
# garbled ’ “ ” – … €. Nothing else is safe to read as Mac Roman: real text has
# Œ, Ø, Ê and the rest.
_MAC_SURE = ("√", "¬", "‚Ä", "‚Ç")

SURE, POSSIBLE, UNLIKELY = 2, 1, 0
_NON_ASCII = re.compile(r"[^\x00-\x7f]+")


class Undone(NamedTuple):
    """The result of undoing one misreading of a cell."""

    text: str  # with every garbled run decoded, or as much as is safe
    sure: bool  # a run that can only be garbled text was found
    whole: bool  # the whole cell was misread, not just some runs in it


def detect(column: ColumnProfile):
    """Return a judge if the column has any text that could be garbled."""
    if not column.non_ascii:
        return None
    # One certain example in the column settles the uncertain ones.
    examples = {encoding for encoding in (WINDOWS, MAC) for value in column.distinct
                if _whole_and_sure(_undo(value, encoding))}

    def judge(value: str) -> Verdict | None:
        if value.isascii():
            return None
        # ‚Ç¨5 is partly Windows-1252 but wholly Mac Roman: prefer a whole reading.
        found = []
        for encoding in (WINDOWS, MAC):
            result = _judge(value, encoding, encoding in examples)
            if result and result[0] and result[1].confidence == STRONG:
                return result[1]  # nothing beats a whole, sure reading
            if result:
                found.append(result)
        if not found:
            return None
        return max(found, key=lambda result: result[1].confidence)[1]

    return judge


def _judge(value: str, encoding: str, examples: bool) -> tuple[bool, Verdict] | None:
    """(whether the whole cell was misread, the verdict), or None."""
    undone = _undo(value, encoding, examples)
    if undone is None:
        return None
    text = undone.text
    read_as = f"UTF-8 text read as {encoding}"
    if not undone.whole:
        confidence = STRONG if examples else WEAK
        return False, Verdict(KIND, (text,), text, confidence,
                              f"some of this is {read_as}; each garbled part is undone "
                              f"exactly, and the rest is left as it is"
                              + ("" if examples else
                                 ", but nothing else in the column is garbled"))
    if not undone.sure and not examples:
        return True, Verdict(KIND, (text,), text, WEAK,
                             f"this may be '{text}' garbled, but it could also be real text")
    layers = 1
    while True:  # text may have been garbled twice; each step shortens it
        deeper = _undo(text, encoding)
        if not _whole_and_sure(deeper):
            break
        text = deeper.text
        layers += 1
    times = "" if layers == 1 else f" {layers} times"
    return True, Verdict(KIND, (text,), text, STRONG,
                         f"this is {read_as}{times}; undoing that is exact")


def _whole_and_sure(undone: Undone | None) -> bool:
    return bool(undone and undone.whole and undone.sure)


def _undo(text: str, encoding: str, examples: bool = False) -> Undone | None:
    """Undo one misreading, or None if this probably isn't one.

    Every run of characters that stands for a valid UTF-8 sequence is judged.
    If they cover all of the text, the whole cell was misread, and any run
    that is surely garbled settles the rest. Otherwise only the runs that are
    surely garbled are decoded (or, with examples in the column, likely ones).
    """
    if text.isascii():
        return None
    runs = []  # (start, end, decoded, how likely it is garbled)
    leftover = False
    for found in _NON_ASCII.finditer(text):  # a garbled letter never includes ASCII
        position, end = found.span()
        while position < end:
            run = _run_at(text, position, encoding)
            if run is None or run[1] > end:
                leftover = True
                position += 1
            else:
                runs.append(run)
                position = run[1]
    if encoding == MAC and not examples:
        # “Élan” is valid UTF-8 read as Mac Roman too, so only √ ¬ ‚Ä ‚Ç count.
        runs = [run[:3] + (UNLIKELY,) if run[3] == POSSIBLE else run for run in runs]
    if not runs:
        return None
    best = max(run[3] for run in runs)
    if not leftover:
        if best == UNLIKELY:
            return None
        return Undone(_rebuild(text, runs), best == SURE, True)
    needed = POSSIBLE if examples else SURE
    chosen = [run for run in runs if run[3] >= needed]
    if not chosen:
        return None
    return Undone(_rebuild(text, chosen), best == SURE, False)


def _run_at(text: str, start: int, encoding: str):
    """The UTF-8 sequence that the characters at start stand for, if any."""
    lead = excel.misread_byte(text[start], encoding)
    if lead is None:
        return None
    size = 2 if 0xC2 <= lead <= 0xDF else 3 if 0xE0 <= lead <= 0xEF else \
        4 if 0xF0 <= lead <= 0xF4 else 0
    if not size or start + size > len(text):
        return None
    data = bytearray([lead])
    for character in text[start + 1:start + size]:
        byte = excel.misread_byte(character, encoding)
        if byte is None or not 0x80 <= byte <= 0xBF:
            return None
        data.append(byte)
    try:
        decoded = data.decode("utf-8")  # also refuses overlong forms and surrogates
    except UnicodeDecodeError:
        return None
    if "\x80" <= decoded <= "\x9f":  # an invisible control code
        return None
    piece = text[start:start + size]
    if encoding == MAC:
        likely = SURE if piece.startswith(_MAC_SURE) else POSSIBLE
    else:
        likely = _windows_likelihood(text, start, piece)
    return start, start + size, decoded, likely


def _windows_likelihood(text: str, start: int, piece: str) -> int:
    letter, rest = piece[0], piece[1:]
    if letter == "Ã":
        # Ã–l can only be a garbled Öl. But KÃ–LN is built just like
        # MANHÃ–TARDE, which is real Portuguese.
        if rest not in _AFTER_A_TILDE or not text[start - 1:start].isalpha():
            return SURE
        return POSSIBLE
    if letter in "Ââ" or piece == "Å“":  # garbled ° ’ “ ” … and œ
        return SURE
    return UNLIKELY if set(rest) <= _AFTER_A_LETTER else SURE


def _rebuild(text: str, runs) -> str:
    parts, position = [], 0
    for start, end, decoded, _ in runs:
        parts += [text[position:start], decoded]
        position = end
    parts.append(text[position:])
    return "".join(parts)
