"""Reading a column's meaning from its header."""

from __future__ import annotations

import re


def subject(name: str, qualifiers: tuple[str, ...]) -> str:
    """The last word of a header, ignoring qualifiers such as "number".

    The last word says what the column holds: "billing_zip" holds ZIP codes but
    "zip_size" doesn't. Digits and the #2 of a repeated header are ignored.
    """
    name = re.sub(r"([a-z])([A-Z])", r"\1 \2", name).lower()
    words = re.findall(r"[a-z]+", name)
    while len(words) > 1 and words[-1] in qualifiers:
        words.pop()
    return words[-1] if words else ""
