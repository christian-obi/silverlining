"""Write a copy of a table in which only the chosen cells differ."""

from __future__ import annotations

import os
import tempfile
from contextlib import contextmanager
from typing import Callable, Iterator, Mapping, TextIO

from silver_lining.errors import OutputError
from silver_lining.reader import Record, Table, quote_like

# Given a record, returns the new value for each column index to change.
Repairs = Callable[[Record], Mapping[int, str]]


def write_copy(table: Table, output: str, repairs: Repairs) -> None:
    """Copy ``table`` to ``output``, replacing only the cells ``repairs`` names.

    Every other byte is preserved: encoding, BOM, quoting and line endings.
    """
    encoding = table.encoding
    with atomic_writer(output, encoding.codec, encoding.errors) as file:
        file.write(encoding.bom)
        for record in table.records():
            fields = record.fields
            for index, value in repairs(record).items():
                fields[index] = quote_like(fields[index], value, table.delimiter)
            file.write(table.delimiter.join(fields) + record.ending)


@contextmanager
def atomic_writer(path: str, encoding: str, errors: str = "strict") -> Iterator[TextIO]:
    """Open a file that only appears at ``path`` once it is complete.

    The text goes to a temporary file in the same folder, which then replaces
    ``path``. After any failure, whatever was at ``path`` is still there.
    """
    path = os.path.realpath(path)  # replace a link's target, not the link
    if os.path.exists(path) and not os.path.isfile(path):
        raise OutputError(f"cannot write {path}: not a regular file")
    temporary = None
    try:
        handle, temporary = tempfile.mkstemp(prefix=".silver-lining-", dir=os.path.dirname(path))
        with open(handle, "w", encoding=encoding, errors=errors, newline="") as file:
            yield file
        os.chmod(temporary, _file_mode(path))
        os.replace(temporary, path)
        temporary = None
    except OSError as error:
        raise OutputError(f"cannot write {path}: {error.strerror}") from error
    finally:
        if temporary is not None:
            os.unlink(temporary)


def _file_mode(path: str) -> int:
    """Permissions for the result; mkstemp makes files private by default."""
    if os.path.exists(path):
        return os.stat(path).st_mode & 0o777
    umask = os.umask(0)  # the only way to read it is to set it
    os.umask(umask)
    return 0o666 & ~umask
