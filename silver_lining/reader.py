"""Read a CSV as raw text fields, so that it can be written back byte for byte.

Python's csv module is not used because it returns values without the original
quoting, and it accepts an unclosed quote by swallowing the rest of the file.
Here every record keeps its raw fields and line ending, which means

    delimiter.join(record.fields) + record.ending

is always exactly the text that was read.
"""

from __future__ import annotations

import codecs
import io
import itertools
import os
import re
from collections import Counter
from typing import Iterator, NamedTuple, TextIO

from silver_lining.errors import InputError
from silver_lining.shapes import shape_of

# A record longer than this is an error. It stops an unclosed quote, or a file
# without line breaks, from filling the memory.
MAX_RECORD_CHARS = 64 * 1024 * 1024

DELIMITERS = (",", ";", "\t", "|")  # in order of preference when tied
SAMPLE_CHARS = 64 * 1024  # how much text is used to detect the delimiter
HEADER_SAMPLE_ROWS = 20  # rows compared with the first one to find a header
CHUNK_BYTES = 1024 * 1024
BINARY_CHECK_BYTES = 8 * 1024
MAX_CONTROL_SHARE = 0.02  # more control characters than this means binary
BOM = "\ufeff"

# Excel's own way to name the delimiter, on a line of its own before the data
_SEP_LINE = re.compile(r"sep=([^\r\n\"])(?:\r\n|\n|\r|$)")
_MONTH = "(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)"
# Numbers, dates and scientific notation: things a header cell rarely holds.
_LOOKS_LIKE_DATA = re.compile(
    rf"[-+]?[\d.,/:\- ]*\d[\d.,/:\- ]*%?|\d(?:\.\d+)?E[+-]?\d+"
    rf"|\d{{1,2}}-{_MONTH}(?:-\d+)?|{_MONTH}-\d{{1,2}}", re.IGNORECASE)
_CONTROL_BYTES = re.compile(rb"[\x00-\x08\x0e-\x1f\x7f]")
# surrogateescape turns each undecodable byte into one of these characters.
_BAD_BYTE = re.compile("[\udc80-\udcff]")
_NON_ASCII = re.compile("[^\x00-\x7f\udc80-\udcff]")


class Record(NamedTuple):
    """One CSV record. ``row`` is 0 for the header and None for a blank line."""

    line: int  # 1-based line on which the record starts
    row: int | None  # 1-based data row
    fields: list[str]  # raw text, including any quotes
    ending: str  # "\n", "\r\n", "\r", or "" at the end of the file


class Encoding(NamedTuple):
    """How to turn the file into text and back without losing a byte."""

    codec: str
    errors: str
    bom: str
    warning: str | None = None

    @property
    def name(self) -> str:
        return self.codec + (" with BOM" if self.bom else "")


def unquote(raw: str) -> str:
    """Return the value of a raw field."""
    if not raw.startswith('"'):
        return raw
    end = 1
    while True:
        end = raw.index('"', end)
        if not raw.startswith('"', end + 1):
            break
        end += 2
    # Text after the closing quote is kept, as csv and Excel both do.
    return raw[1:end].replace('""', '"') + raw[end + 1:]


def quote_like(raw: str, value: str, delimiter: str) -> str:
    """Write ``value`` in the style of the raw field it replaces."""
    if raw.startswith('"') or any(c in value for c in (delimiter, '"', "\r", "\n")):
        return '"' + value.replace('"', '""') + '"'
    return value


def split_records(file: TextIO, delimiter: str) -> Iterator[tuple[int, list[str], str]]:
    """Yield (line, raw fields, line ending) for each record.

    ``file`` must be opened with newline="" so that line endings survive.
    """
    number = 0  # lines read so far
    while True:
        line = file.readline(MAX_RECORD_CHARS + 1)
        if not line:
            return
        number += 1
        if len(line) > MAX_RECORD_CHARS:
            raise InputError(f"line {number}: record is too long (over 64 million characters)")
        if '"' not in line:  # the common case, kept fast
            body, ending = _split_ending(line)
            yield number, body.split(delimiter), ending
            continue
        start = number
        fields, ending, number = _split_quoted(file, line, number, delimiter)
        yield start, fields, ending


def _split_ending(line: str) -> tuple[str, str]:
    body = line.rstrip("\r\n")
    return body, line[len(body):]


def _split_quoted(file: TextIO, line: str, number: int,
                  delimiter: str) -> tuple[list[str], str, int]:
    """Split a record that contains quotes, reading more lines if needed."""
    fields: list[str] = []
    size = len(line)
    position = 0
    while True:
        # Each turn of this loop reads one field. A quote only has a special
        # meaning as the first character, so 5" pipe is an ordinary value.
        start = position
        earlier_lines: list[str] = []
        if line.startswith('"', position):
            opened_on = number
            position += 1
            while True:
                quote = line.find('"', position)
                if quote < 0:  # the field continues on the next line
                    earlier_lines.append(line[start:])
                    line = file.readline(MAX_RECORD_CHARS + 1)
                    size += len(line)
                    if not line or size > MAX_RECORD_CHARS:
                        raise InputError(f"line {opened_on}: unclosed quote")
                    number += 1
                    start = position = 0
                elif line.startswith('"', quote + 1):  # "" is an escaped quote
                    position = quote + 2
                else:
                    position = quote + 1
                    break
        end = line.find(delimiter, position)
        if end < 0:
            # Only strip after `position`: earlier line breaks are quoted data.
            tail, ending = _split_ending(line[position:])
            fields.append("".join(earlier_lines) + line[start:position] + tail)
            return fields, ending, number
        fields.append("".join(earlier_lines) + line[start:end])
        position = end + len(delimiter)


class Table:
    """A CSV file on disk whose format is known. Create it with open_table()."""

    def __init__(self, path: str, encoding: Encoding, delimiter: str, has_header: bool,
                 first_fields: list[str], sep_line: bool = False):
        self.path = path
        self.sep_line = sep_line  # the file starts with Excel's "sep=;" line
        self.encoding = encoding
        self.delimiter = delimiter
        self.has_header = has_header
        self.width = len(first_fields)
        self.columns = _column_names(first_fields if has_header else [""] * self.width)

    def column_name(self, index: int) -> str:
        """Name of a column, including those only found in over-long rows."""
        return self.columns[index] if index < self.width else f"col_{index + 1}"

    def can_encode(self, value: str) -> bool:
        """True if the file's own encoding is able to hold ``value``."""
        try:
            value.encode(self.encoding.codec, self.encoding.errors)
        except UnicodeEncodeError:
            return False
        return True

    def records(self) -> Iterator[Record]:
        """Stream every record, including the header and blank lines."""
        row = 0 if self.has_header else 1
        with _open_text(self.path, self.encoding) as file:
            for line, fields, ending in _checked(split_records(file, self.delimiter)):
                if fields == [""] or (line == 1 and self.sep_line):
                    yield Record(line, None, fields, ending)
                else:
                    yield Record(line, row, fields, ending)
                    row += 1


class RaggedRows:
    """Counts rows whose width differs from the first row, and describes them."""

    EXAMPLES = 5

    def __init__(self, width: int):
        self.width = width
        self.count = 0
        self.examples: list[str] = []

    def see(self, record: Record) -> None:
        if record.row is None or len(record.fields) == self.width:
            return
        self.count += 1
        if len(self.examples) < self.EXAMPLES:
            self.examples.append(f"row {record.row} has {len(record.fields)}")

    def warning(self) -> str | None:
        if not self.count:
            return None
        more = ", ..." if self.count > len(self.examples) else ""
        rows = "row does" if self.count == 1 else "rows do"
        return (f"{self.count} {rows} not have {self.width} fields: "
                f"{', '.join(self.examples)}{more}")


def open_table(path: str, delimiter: str | None = None, header: bool | None = None) -> Table:
    """Work out the format of a CSV file. ``None`` means detect."""
    _check_file(path)
    try:
        encoding = detect_encoding(path)
    except OSError as error:
        raise InputError(f"cannot read {path}: {error.strerror}") from error
    with _open_text(path, encoding) as file:
        sample = next(_checked(iter([file.read(SAMPLE_CHARS)])))
    declared = _SEP_LINE.match(sample)
    if delimiter is None:
        delimiter = declared[1] if declared else detect_delimiter(sample)
    sep_line = bool(declared) and declared[1] == delimiter
    with _open_text(path, encoding) as file:
        records = (fields for line, fields, _ in _checked(split_records(file, delimiter))
                   if fields != [""] and not (line == 1 and sep_line))
        start = list(itertools.islice(records, HEADER_SAMPLE_ROWS + 1)) or [[""]]
    first = start[0]
    if header is None:
        header = looks_like_header(first, start[1:])
    return Table(path, encoding, delimiter, header, first, sep_line)


def _check_file(path: str) -> None:
    if not os.path.exists(path):
        raise InputError(f"file not found: {path}")
    if os.path.isdir(path):
        raise InputError(f"this is a folder, not a file: {path}")
    if not os.path.isfile(path):  # a pipe can't be read twice
        raise InputError(f"not a regular file: {path}")
    if os.path.getsize(path) == 0:
        raise InputError("file is empty")


def _open_text(path: str, encoding: Encoding) -> TextIO:
    """Open the file as text, positioned after the BOM if there is one."""
    try:
        file = open(path, encoding=encoding.codec, errors=encoding.errors, newline="")
        if encoding.bom:
            file.read(1)
    except OSError as error:
        raise InputError(f"cannot read {path}: {error.strerror}") from error
    return file


def _checked(items: Iterator) -> Iterator:
    """Turn low-level failures while reading into a one-line error."""
    try:
        yield from items
    except OSError as error:
        raise InputError(f"cannot read the file: {error.strerror}") from error
    except UnicodeDecodeError as error:
        raise InputError(f"not valid {error.encoding} text") from error


def detect_encoding(path: str) -> Encoding:
    """Choose an encoding by checking the whole file, not just its start."""
    with open(path, "rb") as file:
        start = file.read(BINARY_CHECK_BYTES)
        file.seek(0)
        for bom, codec in ((codecs.BOM_UTF16_LE, "utf-16-le"), (codecs.BOM_UTF16_BE, "utf-16-be")):
            if start.startswith(bom):
                return _check_utf16(file, codec)
        if b"\x00" in start:
            raise InputError("not a text CSV")

        decoder = codecs.getincrementaldecoder("utf-8")("surrogateescape")
        bad_bytes = good_characters = 0
        has_text = False
        while True:
            chunk = file.read(CHUNK_BYTES)
            text = decoder.decode(chunk, final=not chunk)
            has_text = has_text or bool(text.strip(BOM + " \t\r\n"))
            if not text.isascii():
                bad_bytes += len(_BAD_BYTE.findall(text))
                good_characters += len(_NON_ASCII.findall(text))
            if not chunk:
                break
    if not has_text:
        raise InputError("no CSV content")

    bom = BOM if start.startswith(codecs.BOM_UTF8) else ""
    if not bad_bytes:
        return Encoding("utf-8", "strict", bom)
    if len(_CONTROL_BYTES.findall(start)) > MAX_CONTROL_SHARE * len(start):
        raise InputError("not a text CSV")
    if bom or good_characters > bad_bytes:
        # UTF-8 with a few broken bytes. Reading this as cp1252 would make every
        # accent look like mojibake, so keep UTF-8 and carry the bytes through.
        return Encoding("utf-8", "surrogateescape", bom,
                        f"{bad_bytes} bytes are not valid UTF-8 and were left unchanged")
    # surrogateescape covers the five byte values that cp1252 leaves undefined.
    return Encoding("cp1252", "surrogateescape", "", "not UTF-8; read as Windows-1252")


def _check_utf16(file, codec: str) -> Encoding:
    decoder = codecs.getincrementaldecoder(codec)("strict")
    has_text = False
    first = True
    while True:
        chunk = file.read(CHUNK_BYTES)
        try:
            text = decoder.decode(chunk, final=not chunk)
        except UnicodeDecodeError as error:
            raise InputError("not valid UTF-16 text") from error
        if first and "\x00" in text:  # UTF-32, whose BOM starts like UTF-16's
            raise InputError("not a text CSV")
        first = False
        has_text = has_text or bool(text.strip(BOM + " \t\r\n"))
        if not chunk:
            break
    if not has_text:
        raise InputError("no CSV content")
    return Encoding(codec, "strict", BOM)


def detect_delimiter(sample: str) -> str:
    """Pick the delimiter that splits the sample into the most regular table."""
    best_score, best = (0.0, 0), DELIMITERS[0]
    for delimiter in DELIMITERS:
        widths = []
        try:
            for _, fields, _ in split_records(io.StringIO(sample, newline=""), delimiter):
                if fields != [""]:
                    widths.append(len(fields))
        except InputError:
            pass  # a quote left open, perhaps only because the sample ends there
        if len(sample) >= SAMPLE_CHARS and len(widths) > 1:
            widths.pop()  # the last record was probably cut short
        if not widths:
            continue
        width, count = max(Counter(widths).items(), key=lambda item: (item[1], item[0]))
        score = (count / len(widths), width)
        if width > 1 and score > best_score:
            best_score, best = score, delimiter
    return best


def looks_like_header(first: list[str], rows: list[list[str]]) -> bool:
    """Decide whether the first row names the columns.

    A column whose first value differs in kind from the values below it, like
    "zip" above 02134, suggests a header; one that matches, like 02134 above
    10001, suggests data. This also finds a header with a damaged gene name in
    it. With no such evidence, a first row holding any number or date is data.
    """
    header_votes = data_votes = 0
    for index, raw in enumerate(first):
        below = [_kind(row[index]) for row in rows if index < len(row) and row[index].strip()]
        if not below:
            continue
        usual = Counter(below).most_common(1)[0][0]
        top = _kind(raw)
        if top == usual:
            data_votes += top != "text"  # two texts say nothing
        elif usual != "text":  # a date above text says little either
            header_votes += 1
    if header_votes or data_votes:
        return header_votes > data_votes
    return not any(_LOOKS_LIKE_DATA.fullmatch(unquote(raw).strip()) for raw in first)


def _kind(raw: str) -> str:
    value = unquote(raw).strip(" \t")
    return shape_of(value[:64]).kind if value else "empty"


def _column_names(fields: list[str]) -> list[str]:
    """Give every column a unique name: col_3 if blank, name#2 if repeated."""
    wanted = [unquote(raw).strip() or f"col_{i}" for i, raw in enumerate(fields, 1)]
    taken = set(wanted)  # so that a generated name never repeats a real one
    used: set[str] = set()
    next_number: dict[str, int] = {}
    names = []
    for name in wanted:
        unique = name
        if name in used:
            number = next_number.get(name, 2)
            while f"{name}#{number}" in taken:
                number += 1
            unique = f"{name}#{number}"
            next_number[name] = number + 1
        used.add(unique)
        names.append(unique)
    return names
