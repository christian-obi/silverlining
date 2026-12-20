# silver-lining

Excel silently changes CSV data: gene names become dates, ZIP codes lose their
zeros. silver-lining finds that damage and undoes it only where the original
value can be proven.

**Status: under construction.** `damage` can simulate Excel on a clean file.
`scan` and `fix` read and check files but do not look for damage yet.

**Discipline:** Precision (Code Olympics Winter Championship 2026).

## Run it

Needs Python 3.9 or newer. Nothing to install.

```
python3 -m silver_lining --help
```

## Run the tests

```
python3 -m unittest discover -s tests -v
```

## Exit codes

| Code | Meaning |
|---|---|
| 0 | No damage found |
| 1 | Damage found, repaired or flagged |
| 2 | A file could not be read or written |
| 3 | The command line was wrong |

## Reading files

Covered, each with a test:

- UTF-8, UTF-8 with a BOM, UTF-16 with a BOM, and Windows-1252. The whole file is
  checked, not just its start. A few broken bytes are carried through unchanged.
- Comma, semicolon, tab and pipe delimiters, or any other with `--delimiter`.
- Quoted line breaks, mixed line endings, uneven rows, blank lines, repeated or
  blank column names, a 10 MB cell, and 2,000 columns.
- Empty, binary, unreadable or missing files and unclosed quotes give one clear
  error line and exit code 2.

Not handled:

- A headerless file in which every first-row value is text: that row is taken as
  the header. Use `--no-header`. A header made of numbers, such as `name,2019`,
  is taken as data. Use `--header`.
- Text in an encoding other than those above is read as Windows-1252.
- Excel's `sep=;` first line is read as an ordinary row.
- A stray opening quote that a later quote happens to close can't be detected.
- Input from a pipe, because the file is read more than once.
- Any single record over 64 million characters.
