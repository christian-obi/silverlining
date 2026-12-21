# silver-lining

Excel silently changes CSV data: gene names become dates, ZIP codes lose their
zeros. silver-lining finds that damage and undoes it only where the original
value can be proven.

```
Damaged   TP53, 2-Sep, ...   zip: 10001, 2134, ...
Repaired  TP53, SEPT2, ...   zip: 10001, 02134, ...
Flagged   1-Mar              could be MARCH1 or MARC1, so it is left alone
```

**Demo video:** https://youtu.be/HTGt3ws2wvc

**Discipline:** Precision (Code Olympics Winter Championship 2026).
Python 3.9 or newer, standard library only. Nothing to install.

## For judges

Three commands, run from the project folder. Each prints a result you can check
against what is written here.

| What it shows | Command | Time | Expected result |
|---|---|---|---|
| The tool working | `python3 -m silver_lining fix examples/demo.csv -o repaired.csv` | 1 s | `24 damaged cells: 23 repaired, 1 flagged`. Compare `repaired.csv` with `examples/demo.clean.csv`. Only `1-Mar` differs: it could be MARCH1 or MARC1, so it is left alone |
| Every test | `python3 -m unittest discover -s tests -v` | 25 s | `OK` for 209 tests. No network needed |
| Precision on real data | `python3 tools/measure_real_data.py` | 5 to 10 min | The table below. It downloads about 200 MB the first time. Add `--limit 10` for a 1-minute sample |

`python3 tools/sabotage.py` (a few minutes) breaks each of 74 rules one at a
time, and checks that a test fails every time.

Where to find each claim:

| Claim | Evidence |
|---|---|
| A cell is repaired only when one original value explains it | [How it decides](#how-it-decides); `silver_lining/findings.py` refuses a repair with more than one candidate |
| No checked repair on real data is wrong | `tools/measure_real_data.py`, and `tests/test_published.py` on extracts of three published files |
| Clean data is left alone | `tests/test_false_positives.py`, and 300 random tables in `tests/test_roundtrip.py` |
| Every other byte of the file stays the same | `tests/test_repair.py` and `tests/test_roundtrip.py` |
| Bad input never crashes it | `tests/test_hostile.py`, which runs 2,000 corrupted files |
| What it can't do | [Damage it can't settle](#damage-it-cant-settle) |

## Precision on real data

`python3 tools/measure_real_data.py` uses 87 supplementary workbooks from PLOS
journals (CC BY 4.0). Each one is listed as having gene names turned into dates
by Excel in [GeneNameErrors2020](https://github.com/markziemann/GeneNameErrors2020),
a survey of published papers by Mark Ziemann's lab. 79 were drawn at random from
the 579 PLOS `.xlsx` files on that list. The other 8 were used while the gene rules
were being developed. Between them they hold 248 sheets with data.

| Result | Count |
|---|---|
| Cells repaired | 1,352 |
| Repairs checked against independent evidence | 300 |
| Checked repairs that were wrong | **0** |
| Repairs with no evidence in the row to check against | 1,052 |
| Cells flagged and left unchanged | 273 |
| Checked flags that listed the true gene | 42 of 42 |
| Findings of any other kind (ZIP codes, numbers, text) | 0 |

- **Checking a repair.** A repair is checked against evidence in the same row:
  the gene's ID (Ensembl, UniProt, RefSeq or Entrez), looked up in the HGNC and
  MGI gene tables, or a gene description such as "septin 6". No checked repair
  was wrong. With no errors in 300 checks, the error rate is under 1% with 95%
  confidence.
- **Unchecked repairs.** The other repairs are in plain gene lists. Most are
  `2-Sep`-style cells that only one gene can explain. None of them creates a
  symbol that is already in its column.
- **Cells not reported.** 58 cells in gene columns that look like dates were
  not reported. All of them are Entrez gene IDs such as `30009`, and leaving
  them alone is correct.
- **Clean files.** The tool also scanned the HGNC and MGI tables themselves,
  about 250,000 rows that Excel never touched. It reported nothing.
- **What this doesn't cover.** These files hold gene damage only. The other
  kinds of damage have been tested only against our own model of Excel.

The workbooks are listed in `fixtures/published/workbooks.txt`. Extracts of three
of them are part of the tests (see [FIXTURES.md](FIXTURES.md)).


## Run it

Needs Python 3.9 or newer. Nothing to install.

```
python3 -m silver_lining scan data.csv                  # report only
python3 -m silver_lining fix data.csv -o repaired.csv   # write a repaired copy
python3 -m silver_lining damage clean.csv -o damaged.csv  # simulate Excel
```

`scan` and `fix` also accept `--report report.json`, `--min-confidence` and
`--modern-symbols` (repair to `SEPTIN2` instead of `SEPT2`). Use `--help` for the rest.

## How it decides

A cell is repaired only if all three are true:

1. **The repair reproduces the damage.** Excel would turn `SEPT2` into `2-Sep`.
2. **It is the only answer.** No other known original gives the same result.
3. **The column supports it.** The rest of the column shows what belongs there.

Otherwise the cell is left alone and reported with every possible original. Every
byte outside a repaired cell stays the same. Your input file is never changed.

| Damage | Evidence needed for a repair |
|---|---|
| `SEPT2` → `2-Sep`, `Sep-02` or `41519` | At least 60% of the column's other distinct values are official gene symbols, and at least 5 are. Lists such as `TP53;MDM2` count. A serial is repaired only if other serials in the column show which date system and year Excel used |
| `02134` → `2134` | Some codes in the column still start with 0, or the header says ZIP or FIPS. ZIP+4 codes saved without the hyphen and 2-digit state FIPS codes are covered too |
| `café` → `cafÃ©` or `caf√©` | The garbled text decodes exactly, and could not be ordinary text. Windows-1252 and Mac Roman misreadings are both recognised. In a cell mixing garbled and correct text, only the garbled parts are undone, and only if other cells in the column are certainly garbled |
| `2E5` → `2.00E+05` | At least 60% of the column is codes like `2A5` or `2a5`, and only one code in the forms used there fits |
| `2024-03-01` → `45352` | At least 60% of the column is dates, their format is clear, and the result falls within a year of them. 22 date formats are known (`3/1/24`, `01.03.2024`, `1 Mar 2024`, `March 1, 2024` and so on), each with or without a time |
| `359876543210123` → `3.59877E+14` | Never repaired: the digits are gone. Flagged if the header says ID, account, IMEI or similar, or other cells hold long whole numbers |
| `…123456` → `…123000` (over 15 digits) | Never repaired. Flagged if far more numbers end in zeros than chance allows |

Confidence is a fixed score for the kind of evidence, not a probability. Repairs
need 0.90 by default.

| Score | Meaning |
|---|---|
| 0.99 | One possible original, and the column itself proves the type |
| 0.95 | One possible original, with strong but indirect evidence |
| 0.90 | One possible original, but it relies on a header, a less usual date form, or other serials in the column |
| 0.70 | Plausible. Flagged, unless you lower `--min-confidence` |
| 0.50 | Several possible originals. Never repaired |

## Key decisions

- **A wrong repair is worse than a missed one.** A repair is written only when
  exactly one original value explains the damage. Anything less certain is
  flagged with every candidate and left as it is.
- **Nothing else changes.** silver-lining has its own CSV reader, because
  Python's `csv` module loses the original quoting. Every byte outside a repaired
  cell stays the same. The input file is never written to, and the output is
  written to a temporary file first and then moved into place.
- **Count every value, not a sample.** The cell that settles a column can be
  anywhere, so every value is counted. Memory still depends on the number of
  columns, not rows.
- **Fixed confidence scores, not probabilities.** Each score stands for a kind
  of evidence, so the same evidence always gives the same answer.
- **Standard library only, Python 3.9 or newer.** Nothing to install, and the
  tool never uses the network.
- **Test against real damage, not only our own model.** Published tables that
  Excel damaged are part of the tests and of the precision figures above.

## Damage it can't settle

- `1-Mar` and `2-Mar` may each be two genes, so they are only flagged.
- Unofficial gene names such as `OCT4` are flagged, not repaired.
- A column mixing human and mouse spelling (`SEPT2`, `Sept2`) is only flagged.
- A column with fewer than 8 values is not judged. Nor is a gene column that is
  more than half dates, because it looks like a real date column.
- If every zero was stripped and the header isn't ZIP or FIPS, the column looks
  like ordinary numbers. **Nothing is reported.**
- A `zip` column that mixes US codes with real 4-digit foreign codes would be
  repaired wrongly.
- Long numbers in scientific notation under any other header, with no intact
  long number in the column, look like measurements. **Nothing is reported.**
- One or two cut-off IDs among many intact ones can be put down to chance.
- `KÃ–LN` may be a garbled `KÖLN`, but `MANHÃ–TARDE` is real Portuguese. Such text
  is only flagged, unless another cell in the column is certainly garbled.
- A cell mixing garbled and correct accents is repaired only where the column has
  other, certainly garbled, cells. Otherwise it is flagged.
- Mac Roman text is recognised only by `√`, `¬`, `‚Ä` and `‚Ç`. Other garbled
  letters need a certain example elsewhere in the column.
- Text that shows garbled characters on purpose would be "repaired".
- `2.00E+05` in a column of codes like `12A5` may be `20E4` or `02E5`, so it is
  flagged. Codes with more than 3 digits before the E have usually been rounded.
- A column made up only of date serials looks like ordinary numbers. **Nothing is
  reported.** The same goes for serials more than a year outside the column's dates.
- Restored dates can widen a column's range, so a second `fix` may restore a few
  more serials.
- An ID that really ends in `000`, among IDs cut to end that way, is flagged too.
- `03/04/2024` may be day or month first. If no date in the column settles it, its
  serials are flagged with both answers.
- Excel has two date systems, four years apart. In a date column, a serial that
  fits the column's dates in both is flagged, and one that fits only the older 1904
  system is flagged too. A gene serial is repaired in either system once other
  serials in the column show which one Excel used.
- A gene serial for a date after next year is left alone. Excel stores the day a
  name was typed, so a future date is more likely an ID, such as Entrez 50649.
- Serials under 10000 (before May 1927) are only flagged, and numbers from 1500 to
  2100 are taken as years. Serials with a time of day (`45352.5`) are only flagged,
  with the time they most likely stood for, because Excel may have rounded it.
- Dates that Excel only rewrote in another style are not detected, nor are lost
  zeros at the end of a number (`1.10` → `1.1`).
- Only UTF-8 misread as Windows-1252 or Mac Roman is recognised, not other mix-ups.
- In the header row, only gene names are checked.

## Run the tests

```
python3 -m unittest discover -s tests -v
```

This takes about 25 seconds. Beyond examples of each kind of damage, the suite:

- damages and fixes 300 random tables, and checks that no clean cell changes, no
  damage is missed outside the limits listed here, and every other byte is intact;
- runs the tool on 2,000 corrupted files, which must never crash it;
- scans clean columns that look damaged, which must give no findings;
- checks every finding in extracts of three published tables that Excel damaged;
- fixes a 200,000-row file. Set `SILVER_FULL_PERF=1` for a million rows, or
  `SILVER_SKIP_SLOW=1` to skip it.

The random tables are damaged by our own model of Excel, so they show that the
tool is consistent, not that the model is right. Only real Excel files can show that.

`python3 tools/sabotage.py` tests the tests: it breaks 74 rules one at a time and
checks that some test fails each time.

## Speed

Fixing 1,000,000 rows by 6 columns, with damage in every row, took 31 seconds on
Python 3.9 and 21 on Python 3.14 (Apple M1). It used about 56 MB of memory, which
does not grow with the number of rows.

## Exit codes

| Code | Meaning |
|---|---|
| 0 | No damage found |
| 1 | Damage found, repaired or flagged |
| 2 | A file could not be read or written |
| 3 | The command line was wrong |
| 4 | A bug in silver-lining itself |
| 130 | Stopped with Ctrl-C |

## Reading files

Covered, each with a test:

- UTF-8, UTF-8 with a BOM, UTF-16 with a BOM, and Windows-1252. The whole file is
  checked, not just its start. A few broken bytes are carried through unchanged.
- Comma, semicolon, tab and pipe delimiters, or any other with `--delimiter`.
  Excel's `sep=;` first line sets the delimiter and is kept as it is.
- Quoted line breaks, mixed line endings, uneven rows, blank lines, repeated or
  blank column names, a 10 MB cell, and 2,000 columns.
- Empty, binary, unreadable or missing files and unclosed quotes give one clear
  error line and exit code 2.

Not handled:

- A headerless file in which every first-row value is text: that row is taken as
  the header. Use `--no-header`. A header made of numbers, such as `name,2019`,
  is taken as data. Use `--header`.
- Text in an encoding other than those above is read as Windows-1252.
- A stray opening quote that a later quote happens to close can't be detected.
- Input from a pipe, because the file is read more than once.
- Any single record over 64 million characters.

## How AI was used

I built silver-lining with one AI tool, Claude Code (Claude Opus), in VS Code.

**What was mine.** The idea and the spec (`SILVER_LINING_SPEC.md`) are mine. So
was the order of the work. I had Claude first check the spec against the Code
Olympics brief and turn it into a phased plan (`BUILD_PLAN.md`). I then had it
build one phase at a time. After the first build I asked whether it was ready to
submit, and it listed what was missing. I then had it tested on real data, and
finally asked for every edge case it could find, with accuracy put before the
deadline.

**What Claude did.** Claude wrote the code, the tests and most of the documents.
It also ran the tests, made the commits and pushed them.

**How I checked it.** I did not take the AI's own tests as proof. Its tests are
built on its model of what Excel does, so they can only show that the tool
agrees with that model. So I asked for a test on real files. Claude found eight
supplementary workbooks from PLOS articles in which Excel had already damaged
gene names. That test found real problems:

- The first version repaired only 2 of the damaged cells. Excel had also written
  SEPT2 as `Sep-02` (September 2002), in a workbook using Excel's 1904 date
  system. Our model of Excel had never shown that form. After the gene detector
  was rewritten around what the real files showed, it repaired 41 cells and
  flagged 25. None of the 41 repairs was wrong.
- Many damaged names sat in lists such as `TP53;MDM2`, which the detector had
  missed.
- A wider test on 87 workbooks found two more problems. The old symbol SEP15 was
  not known. Some Entrez gene IDs were flagged as dates from 2038. Both are
  fixed. The results are near the top of this README.

Extracts of three of those files are now part of the tests, so these results
can't quietly get worse.

**Guards against AI mistakes.** Two things make an AI error less likely to reach
your data:

- A cell is repaired only if the repair can be proven, as described under
  "How it decides". Anything less certain is flagged and left unchanged.
- `tools/sabotage.py` breaks each of 74 rules on purpose and checks that some
  test fails. It found rules that no test checked, and rules that never changed
  a result. Tests were added for the first kind, and the second kind was removed.

Other mistakes were caught along the way. CI failed because Python 3.9 was not
available on the newest Ubuntu runner. Some of the AI's own tests were wrong.
Text with a no-break space was changed when it shouldn't have been. Each of
these now has a test.

**What is still unchecked.** The gene results come from real files. The other
kinds of damage (ZIP codes, long numbers, codes, date serials and garbled text)
have only been tested against the AI's model of Excel. `FIXTURES.md` explains
how to make real Excel saves to check them.
