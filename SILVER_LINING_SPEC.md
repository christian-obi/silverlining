# silver-lining — Build Spec

> Every corrupted spreadsheet has a silver lining: the damage leaves fingerprints.

**For the AI agent building this:** read the whole spec before writing code. Follow the build order in §12. Make small, frequent commits with clear messages; the commit history is judged. Comment the code so a human teammate can explain every part of it.

---

## 1. Context: the hackathon

- **Event:** Code Olympics Winter Championship 2026 (72-hour build).
- **Lane:** **Precision**. "Build something where correctness matters… include your own test suite, runnable with one command… Judges run the tests from a clean checkout, then test with empty, malformed, huge, or ambiguous inputs. Name any edge cases you don't handle."
- **Deadline:** **Monday 21 December 2026, 18:00 UTC.** Commits after this are ignored.
- **Judging:** Functionality 30% (works as described, handles bad input, runs from README) · Discipline mastery 30% (for Precision: correctness of the tests) · Code quality 20% · Innovation 20%.
- **Rules that affect the build:**
  - All code must be written after kickoff (18 Dec 18:00 UTC), and the commit history must show the build.
  - The repo must be public on GitHub.
  - The README must cover: the discipline (lane), how to run it, key decisions, and **how AI tools were used**.
  - The submission needs one way to view it: a short demo video (2 min).
  - Judges will not install paid services; this project needs none.

**Test command (entered in the submission form):**
```
python3 -m unittest discover -s tests -v
```

---

## 2. The problem

When a CSV file is opened in Microsoft Excel and saved again, Excel silently changes the data. Common, documented damage:

| # | Damage | Example | Reversible? |
|---|---|---|---|
| D1 | Gene symbols turn into dates | `SEPT2` → `2-Sep`, `MARCH1` → `1-Mar` | Yes, with column context |
| D2 | Leading zeros stripped | ZIP `02134` → `2134`, code `00731` → `731` | Yes, when the column has a fixed width |
| D3 | Long numbers truncated to 15 significant digits | `359876543210123456` → `359876543210123000` | **No.** Flag only |
| D4 | Long numbers shown in scientific notation | `359876543210123` → `3.59877E+14` | Partly. Flag; repair only if no digits were lost |
| D5 | Codes read as scientific notation | part `2E5` → `200000` or `2.00E+05` | Yes, with column context |
| D6 | Mojibake from re-saving with the wrong encoding | `café` → `cafÃ©`, `’` → `â€™` | Yes, by re-decoding |
| D7 | Dates exported as serial numbers | `2024-03-01` → `45352` | Yes, with column context (1900 and 1904 date systems) |

The gene problem was so widespread in published research that the HGNC (the official gene-naming body) renamed the affected genes in 2020 (SEPT1 → SEPTIN1, MARCH1 → MARCHF1, DEC1 → DELEC1).

**silver-lining** reads a CSV, works out what each column is supposed to contain, finds cells that carry these damage fingerprints, reports them with a confidence score, and, only when asked and only when it's safe, writes a repaired copy.

---

## 3. The core idea (what makes it innovative)

One cell on its own often proves nothing: `1-Mar` might be a real date. **The column is the evidence.** If 95% of a column is gene symbols and 5% looks like dates, those 5% are damage. If a column is 90% five-digit numbers and 10% four-digit numbers, zeros were stripped.

So the pipeline is:

1. **Profile** each column from a sample and infer its *intended* type.
2. **Detect** cells that don't fit the intended type but do match a known damage fingerprint.
3. **Score** each finding (0.0–1.0) from the column evidence.
4. **Repair** only reversible findings at or above a confidence threshold. Never invent data.

**Golden rule:** a wrong repair is worse than no repair. When in doubt, flag instead of fixing.

---

## 4. Constraints

- **Language:** Python 3.9+.
- **Standard library only.** No third-party packages, so judges can run it on a fresh machine with no `pip install`.
- **Deterministic:** the same input always gives the same output (any random sampling uses a fixed seed).
- **Streaming:** must handle files larger than memory (see §9).
- **No network access** at runtime or in tests.

---

## 5. Command-line interface

Run as `python3 -m silver_lining <command> ...`.

### 5.1 `scan` (default, read-only)
```
python3 -m silver_lining scan input.csv [--report report.json] [--min-confidence 0.9] [--modern-symbols] [--quiet]
```
- Prints a human-readable summary to stdout.
- `--report` also writes the full JSON report (§7).
- Never modifies anything.

### 5.2 `fix`
```
python3 -m silver_lining fix input.csv -o repaired.csv [--report report.json] [--min-confidence 0.9] [--modern-symbols]
```
- Writes a repaired copy to `-o`. Refuses to overwrite the input file.
- Repairs only findings that are `reversible: true` and `confidence >= --min-confidence` (default 0.9).
- Everything else is left unchanged and listed in the report as flagged.
- Output CSV keeps the input's delimiter, quoting style and line endings where possible, and is written as UTF-8.
- `--modern-symbols`: repair `2-Sep` to `SEPTIN2` (current HGNC name) instead of `SEPT2`.

### 5.3 `damage` (for tests and the demo)
```
python3 -m silver_lining damage clean.csv -o damaged.csv [--seed 42]
```
- Applies a simulation of Excel's behavior (§10.4) to a clean file. Used in the property tests and in the demo video.

### 5.4 Exit codes
| Code | Meaning |
|---|---|
| 0 | Ran successfully, no damage found |
| 1 | Ran successfully, damage found (scan) or repairs made / flags left (fix) |
| 2 | Input problem: missing file, unreadable, not a CSV, empty file, encoding failure |
| 3 | Usage error: bad arguments, output path equals input path |

Errors print one clear line to stderr (e.g. `error: line 812: unclosed quote`). **Never show a Python traceback to the user.** Add `--debug` to show tracebacks for development.

---

## 6. Architecture

```
silver-lining/
├── README.md
├── FIXTURES.md                 # how the real-Excel fixtures were made
├── .github/workflows/tests.yml # runs the test command on push
├── silver_lining/
│   ├── __init__.py
│   ├── __main__.py             # entry point → cli.main()
│   ├── cli.py                  # argparse, exit codes, error handling
│   ├── reader.py               # encoding + dialect detection, streaming rows
│   ├── profile.py              # column sampling + intended-type inference
│   ├── findings.py             # Finding dataclass + confidence helpers
│   ├── detectors/
│   │   ├── __init__.py         # registry: list of detector functions
│   │   ├── genes.py            # D1
│   │   ├── zeros.py            # D2
│   │   ├── longnums.py         # D3 + D4
│   │   ├── scicodes.py         # D5
│   │   ├── mojibake.py         # D6
│   │   └── serials.py          # D7
│   ├── repair.py               # applies safe repairs while streaming
│   ├── report.py               # JSON report + human summary
│   ├── simulate.py             # Excel damage simulator (the `damage` command)
│   └── data/
│       └── genes.py            # table of date-prone gene symbols (§8.1)
├── tests/
│   ├── test_reader.py
│   ├── test_profile.py
│   ├── test_genes.py
│   ├── test_zeros.py
│   ├── test_longnums.py
│   ├── test_scicodes.py
│   ├── test_mojibake.py
│   ├── test_serials.py
│   ├── test_false_positives.py
│   ├── test_roundtrip.py       # property tests with simulate.py
│   ├── test_real_fixtures.py   # real Excel damage
│   ├── test_hostile.py         # judge-style bad inputs
│   ├── test_cli.py             # end-to-end via subprocess
│   └── test_performance.py
└── fixtures/
    ├── real/                   # pairs: *.clean.csv + *.excel.csv
    ├── synthetic/
    └── hostile/
```

### Data model
```python
@dataclass(frozen=True)
class Finding:
    row: int            # 1-based data row (header excluded)
    column: str         # header name, or "col_<n>" if no header
    kind: str           # "gene_date" | "leading_zero" | "truncated_15" | "sci_notation" | "sci_code" | "mojibake" | "date_serial"
    original: str       # cell as found
    repaired: str|None  # proposed value, None if not reversible
    reversible: bool
    confidence: float   # 0.0–1.0, rounded to 2 decimals
    reason: str         # one human sentence, e.g. "column is 96% gene symbols; '2-Sep' matches SEPT2"
```

A detector has this signature:
```python
def detect(column_profile: ColumnProfile, value: str) -> Finding | None
```
Detectors are pure functions: no I/O, no global state. That makes them easy to test.

---

## 7. Report format (JSON)

```json
{
  "tool": "silver-lining",
  "version": "1.0.0",
  "input": "genes.csv",
  "rows_scanned": 20431,
  "encoding": "utf-8",
  "delimiter": ",",
  "columns": [
    {
      "name": "symbol",
      "intended_type": "gene_symbol",
      "type_confidence": 0.97,
      "non_empty": 20431,
      "evidence": "19817 of 20431 sampled values match the gene-symbol pattern"
    }
  ],
  "summary": {"gene_date": 41, "leading_zero": 0, "truncated_15": 0},
  "findings": [
    {"row": 812, "column": "symbol", "kind": "gene_date", "original": "2-Sep",
     "repaired": "SEPT2", "reversible": true, "confidence": 0.96,
     "reason": "column is 97% gene symbols; '2-Sep' matches SEPT2"}
  ],
  "findings_truncated": false
}
```
- Keys and finding order must be deterministic (sort by row, then column index).
- For very large files, keep at most 10,000 findings in `findings` and set `findings_truncated: true`; `summary` always holds the full counts.

### Human summary (stdout)
```
silver-lining scan: genes.csv (20,431 rows, 6 columns)

  symbol     gene symbols (97%)    41 cells turned into dates    → repairable (41)
  zip        5-digit codes (91%)   212 leading zeros lost        → repairable (212)
  imei       15+ digit IDs         37 truncated by Excel         → NOT recoverable

Run `fix -o repaired.csv` to repair 253 cells. 37 cells need the original source.
```

---

## 8. Detector rules (exact behavior)

General rules for all detectors:
- A column needs **at least 8 non-empty sampled values** to get an intended type. With fewer, its type is `insufficient_evidence` and no findings are made (state this in the report).
- Header names give a **hint**, never proof. A matching header adds up to +0.05 confidence and can never make a finding on its own.
- Every threshold below is a named constant at the top of its module so it's easy to read and tune.

### 8.1 D1: gene symbols turned into dates (`genes.py`)

**Known date-prone symbols** (in `data/genes.py`):
- `SEPT1`–`SEPT14` (modern name `SEPTIN1`–`SEPTIN14`)
- `MARCH1`–`MARCH11` (modern name `MARCHF1`–`MARCHF11`)
- `DEC1` (modern name `DELEC1`)

Keep this table as data with a comment citing the HGNC 2020 renaming. Don't invent other symbols.

**Damaged forms to recognize** (case-insensitive month abbreviation):
- `D-Mon` and `DD-Mon`: `2-Sep`, `02-Sep`, `11-Mar`
- `Mon-D`: `Sep-2`
- Full dates Excel may write: `2026-09-02`, `9/2/2026`, `2/9/2026`, `02/09/2026` (the year is whatever year the file was saved, so ignore the year and use day and month only, trying both D/M and M/D)
- A date serial number in a gene column (handled together with D7)

**Column test:** the column's intended type is `gene_symbol` when at least 60% of sampled non-empty values match `^[A-Za-z][A-Za-z0-9.\-]{1,14}$` and contain at least one letter, **and** fewer than 30% look like dates.

**Repair:** month `Sep` → `SEPT`, `Mar` → `MARCH`, `Dec` → `DEC`; append the day number with no leading zero. Repair only if the result is in the known table (`15-Sep` → `SEPT15` doesn't exist, so flag it with `repaired: null`). With `--modern-symbols`, output the modern name.

**Ambiguous date forms:** for `9/2/2026`, reading it as M/D gives SEPT2 and as D/M gives FEB9 (not a gene). If exactly one reading is in the known table, use it. If both are, flag with confidence ≤ 0.6.

**Confidence:** start at the column's gene-symbol share (e.g. 0.97), subtract 0.1 for the full-date forms and 0.2 for serials, and cap at 0.99.

### 8.2 D2: leading zeros stripped (`zeros.py`)

**Column test:** the intended type is `fixed_width_code` with width **W** when at least 70% of sampled non-empty values are all-digit strings of exactly length W (W ≥ 3), and at least one value of length W starts with `0`, **or** the header contains one of `zip, postal, postcode, code, id, sku, phone, account, fips, isbn`.

**Detect:** an all-digit value with length < W.

**Repair:** left-pad with zeros to width W.

**Confidence:** the share of width-W values. Subtract 0.2 if no width-W value in the sample starts with `0` (padding is less certain). Subtract 0.3 if the value is shorter than W−2 (losing 3+ zeros is unusual).

**Don't fire on:** numeric measurement columns (values with decimals, negatives, or a wide spread of lengths).

### 8.3 D3 + D4: long numbers (`longnums.py`)

- **D4, scientific notation:** a value matching `^-?\d(\.\d+)?E\+\d+$` (case-insensitive) in a column whose other values are long integers (≥ 12 digits) or IDs. Expand it to a full integer. If the mantissa has fewer significant digits than the expanded number (e.g. `3.59877E+14`), digits were lost: `reversible: false`, report the known prefix. If no digits were lost, repair it.
- **D3, 15-digit truncation:** an integer with **more than 15 significant digits** where every digit after the 15th is `0`, in a column of long IDs where other values have non-zero digits in those positions. `reversible: false`. The reason must say the last digits can't be recovered without the source.
- **Never** guess missing digits. Don't attempt Luhn or check-digit recovery (out of scope).

### 8.4 D5: codes read as scientific notation (`scicodes.py`)

**Column test:** at least 60% of values match an alphanumeric code pattern like `^\d+[A-Z]\d+$` (e.g. `2A5`, `3B7`, `12C4`), and the column contains such codes with the letter `E`, or values that are now plain numbers or `x.xxE+yy`.

**Detect:** a value like `200000` or `2.00E+05` that could be produced from `<a>E<b>`.

**Repair:** only for scientific notation forms where the mantissa is a whole number: `2.00E+05` → `2E5`. A plain `200000` is ambiguous (`2E5`, `20E4`, `200E3`) → flag, `repaired: null`, unless only one candidate matches the column's dominant code length.

### 8.5 D6: mojibake (`mojibake.py`)

**Detect:** values containing typical UTF-8-read-as-cp1252 sequences: `Ã` followed by a character in `\u0080-\u00BF`, `â€`, `Â ` / `Â` before punctuation, `Ã©`, `Ã¨`, `Ã¶`, `Ã¼`, `Ã±`, etc.

**Repair:** `value.encode("cp1252").decode("utf-8")`. Accept it only if: (a) it succeeds with no errors, (b) the result has fewer suspicious sequences, and (c) the result contains no control characters. Apply it repeatedly up to 2 times for double-encoded text.

**Confidence:** 0.95 for the common sequences (`Ã©`, `â€™`); 0.8 otherwise.

This detector works per cell and doesn't need column agreement, but it does report how many cells in the column were affected.

### 8.6 D7: date serial numbers (`serials.py`)

**Column test:** at least 60% of values are real dates (ISO, D/M/Y, M/D/Y or `D-Mon-YY`), **or** the header contains `date, dob, created, updated, time, day`.

**Detect:** an integer (or decimal for date-times) between 1 and 2,958,465 in such a column.

**Repair:** convert using the 1900 date system: serial 1 = 1900-01-01, and **serial 60 is Excel's fake 1900-02-29**, so for serial > 60 subtract one day. Output in the column's dominant date format (default ISO `YYYY-MM-DD`).

**1904 system check:** if converting with the 1900 system puts the date outside the column's other date range by about 4 years, and the 1904 system (serial 0 = 1904-01-01; difference 1,462 days) puts it inside the range, use 1904 with confidence ≤ 0.8 and say so in the reason.

**Serial 60 exactly:** flag, `repaired: null`, reason: "Excel's nonexistent 1900-02-29".

---

## 9. Reading files and handling large ones (`reader.py`)

**Encoding detection order:**
1. BOM: UTF-8 BOM → `utf-8-sig`; UTF-16 LE/BE BOM → `utf-16`.
2. Try strict `utf-8` on the first 1 MB.
3. Fall back to `cp1252`, and record it in the report.
4. Binary check: if the first 8 KB contain NUL bytes and no UTF-16 BOM → exit 2 with `error: not a text CSV`.

**Dialect:** use `csv.Sniffer` on the first 64 KB with delimiters `,;\t|`. If it fails, fall back to `,`. Detect the header with `Sniffer.has_header`, but if the first row is all non-numeric text, treat it as a header.

**Two passes, flat memory:**
1. **Pass 1 (profile):** stream all rows and keep a **reservoir sample of 5,000 values per column** (fixed seed 1729), plus counts. Infer intended types from the sample.
2. **Pass 2 (detect/repair):** stream again, run detectors per cell, and write output rows immediately.

Memory must stay roughly constant regardless of file size. Never load the full file into a list.

**Malformed input:**
- Ragged rows (more or fewer fields than the header): process them, pad short rows with empty values internally (don't change them in the output), and record a warning with the row number. Don't crash.
- Unclosed quote: `csv.Error` → exit 2 with the line number.
- Raise `csv.field_size_limit` to allow large fields, but cap it at 64 MB.
- Mixed `\r\n` / `\n`: open with `newline=""` and let `csv` handle it.

---

## 10. Testing (the most important section)

The test suite is 30% of the grade. Every test must be deterministic, offline and fast (whole suite < 60 s; mark the performance test so it can be skipped with an environment variable `SILVER_SKIP_SLOW=1`, but run it by default).

### 10.1 Unit tests per detector
For each detector: positive cases, negative cases, boundary cases (exactly at thresholds), and the confidence value. Examples:
- `2-Sep` in a 95% gene column → `SEPT2`, reversible, confidence ≥ 0.9
- `2-Sep` with `--modern-symbols` → `SEPTIN2`
- `15-Sep` in a gene column → flagged, `repaired is None`
- `9/2/2026` → SEPT2; `2/9/2026` → SEPT2 (via the D/M reading)
- `2134` in a 5-digit ZIP column with some `0xxxx` values → `02134`
- `3.59877E+14` → not reversible, known prefix `359877`
- `359876543210123000` (18 digits) in a column of 18-digit IDs → `truncated_15`, not reversible
- `cafÃ©` → `café`; `donâ€™t` → `don’t`
- `45352` in a date column → `2024-03-01`; `60` → flagged

### 10.2 False-positive tests (`test_false_positives.py`)
Clean files that **look** damaged. The scan must report **zero findings**:
- A real date column: `1-Mar`, `2-Sep`, `15-Jun`, …
- Real 4-digit postcodes (all values 4 digits, none starting with 0)
- A numeric measurement column with values like `2134`, `47`, `90210.5`
- A science column with real values like `2E5`, `6.02E+23`
- Valid UTF-8 text containing `Ã` legitimately (e.g. `SÃO PAULO` in uppercase Portuguese)
- A small column (< 8 values) that has damage-looking cells → `insufficient_evidence`, no findings

### 10.3 Real Excel fixtures (`test_real_fixtures.py`)
`fixtures/real/` holds pairs: `X.clean.csv` (original) and `X.excel.csv` (after a real open/save in Excel or Google Sheets). **These are made by the human teammate, not generated by code** (the agent should write `FIXTURES.md` with the exact steps, and leave the test skipped with a clear message if the files are missing). The test runs `fix` on `X.excel.csv` and checks that:
- every reversible cell matches `X.clean.csv`, and
- every irreversible cell is flagged, not changed.

Planned pairs: `genes`, `zips`, `imei`, `accents`, `parts`, `dates`.

### 10.4 Round-trip property tests (`test_roundtrip.py`)
`simulate.py` implements Excel's behavior: gene symbols in the known table → `D-Mon`; all-digit strings → int (drops leading zeros); integers > 15 significant digits → truncated, and ≥ 12 digits → `x.xxxxxE+yy`; `<a>E<b>` codes → float; UTF-8 text → cp1252 mojibake (optional flag); ISO dates → serials (optional flag).

For seeds 0–299: generate a random clean table (gene column, ZIP column, ID column, code column, free-text column), damage it, run `fix`, then check:
- all reversible damage is fully restored,
- all irreversible damage is flagged,
- **no clean cell was ever changed**.

Add a comment in the test explaining that these tests are circular (they check the tool against our own model of Excel), which is why §10.3 also exists. Put the same note in the README.

### 10.5 Hostile inputs (`test_hostile.py`, files in `fixtures/hostile/`)
| File | Expected |
|---|---|
| `empty.csv` (0 bytes) | exit 2, `error: file is empty` |
| `header_only.csv` | exit 0, "no data rows" |
| `blank_lines.csv` (only newlines) | exit 2, `error: no CSV content` |
| `ragged.csv` | exit 0/1, warnings with row numbers, no crash |
| `unclosed_quote.csv` | exit 2, error names the line |
| `binary.csv` (random bytes, e.g. a PNG renamed) | exit 2, `error: not a text CSV` |
| `bom_utf8.csv` | header read without the BOM character |
| `utf16.csv` | read correctly |
| `crlf_mixed.csv` | read correctly |
| `semicolon.csv` (European Excel) | delimiter detected as `;` |
| `tabs.tsv` | delimiter detected as tab |
| `single_column.csv` | works |
| `no_header.csv` | columns named `col_1`, `col_2`, … |
| `duplicate_headers.csv` | works; columns referred to as `name#2` |
| `huge_field.csv` (one 10 MB cell) | works |
| `wide.csv` (2,000 columns) | works |
| `unicode_headers.csv` (emoji, CJK) | works |
| `only_damage.csv` (column 100% `1-Mar`) | treated as a date column; no gene repairs; reason explains why |
| `tiny_column.csv` (3 rows) | `insufficient_evidence` |
| Path is a directory / file missing / no read permission | exit 2 with a clear message |
| `fix` with `-o` equal to the input path | exit 3 |

Generate the large hostile files in `setUpClass` into a temp directory instead of committing them.

### 10.6 CLI end-to-end (`test_cli.py`)
Run `python3 -m silver_lining …` with `subprocess` using `sys.executable`. Check exit codes, stdout summary lines, that the JSON report parses and matches the schema, that `scan` never writes files, and that two runs on the same input give byte-identical reports.

### 10.7 Performance (`test_performance.py`)
Generate a 1,000,000-row × 6-column file in a temp folder. `scan` must finish in under 90 s on a normal laptop, and peak memory (via `tracemalloc` or `resource.getrusage`) must stay under 300 MB. Skip if `SILVER_SKIP_SLOW=1`.

### 10.8 CI
`.github/workflows/tests.yml`: on push, run the test command on Python 3.9 and 3.12 (Ubuntu). No dependency installation step.

---

## 11. README.md (required sections)

1. **One-line pitch** + a 3-line before/after example.
2. **Discipline:** Precision lane, and why correctness is the whole point (wrong repairs are worse than none).
3. **Quick start:** requirements (Python 3.9+, nothing to install), `scan`, `fix`, `damage` examples.
4. **Running the tests:** exactly `python3 -m unittest discover -s tests -v`.
5. **How it works:** profile → detect → score → repair, with the column-evidence idea.
6. **What it detects:** the D1–D7 table.
7. **Key decisions:** standard library only; report-only by default; 0.9 confidence threshold; two-pass streaming; never invent digits; why simulated tests plus real fixtures.
8. **Edge cases we don't handle** (be honest; judges reward this):
   - Digits lost to 15-digit truncation can't be recovered without the source.
   - Columns with fewer than 8 values have too little evidence.
   - A column that is entirely damaged (100% `1-Mar`) looks like a real date column and is left alone.
   - Real 4-digit codes can look like stripped 5-digit codes if the column mixes both lengths.
   - Version numbers losing trailing zeros (`1.10` → `1.1`) aren't detected (no way to tell from the data).
   - `.xlsx` files aren't read; only CSV/TSV.
   - Locale-specific Excel date formats beyond those listed in §8.1 may be missed.
   - Damage from other spreadsheet apps (LibreOffice, Numbers) is only covered where it matches Excel's.
9. **How AI tools were used:** the human fills this in honestly (which agent, what it wrote, what was reviewed and changed).
10. **Demo:** link to the video.

---

## 12. Build order and checkpoints

Commit after each step. Each step ends with tests passing.

1. **Skeleton:** package layout, `__main__`, argparse with the 3 commands, exit codes, CI workflow, README stub. One trivial test passing.
2. **Reader:** encoding, dialect, header detection, streaming, error messages. All of §10.5 that concerns reading.
3. **Profiler:** reservoir sampling, intended-type inference, `insufficient_evidence`. Tests in `test_profile.py`.
4. **Findings + report:** dataclass, JSON report, human summary, deterministic ordering.
5. **D1 genes** with full tests + false-positive tests.
6. **D2 zeros** with tests.
7. **D3/D4 long numbers** with tests.
8. **Repair engine + `fix` command:** streaming write, threshold, refuses to overwrite input.
9. **Simulator + round-trip tests.**
10. **D6 mojibake, D7 serials, D5 codes** (in that priority order) with tests.
11. **Hostile suite complete, CLI tests, performance test.**
12. **FIXTURES.md** and the skipped real-fixture test ready for the human's files.
13. **README** complete, code comments reviewed, final clean-checkout check.

**Priority if time runs short:** steps 1–9 and 11 are the core product. In step 10, D6 comes before D7, and D7 before D5. Four finished detectors beat seven half-built ones. Cut a detector and list it under "not handled" rather than ship it untested.

---

## 13. Definition of done

- [ ] `git clone` into an empty folder → `python3 -m unittest discover -s tests -v` passes with no installs.
- [ ] Every row of the §10.5 table has a test and passes.
- [ ] No traceback for any bad input (without `--debug`).
- [ ] `scan` on any clean file in §10.2 reports zero findings.
- [ ] Round-trip tests: zero clean cells changed across all seeds.
- [ ] 1M-row file scans within the time and memory limits.
- [ ] Reports are byte-identical across repeated runs.
- [ ] README has every section in §11, including "not handled" and "how AI tools were used".
- [ ] CI is green on GitHub.

---

## 14. Demo video script (2 minutes, recorded by the human)

1. (0:00) The problem: show a gene list opened in Excel turning `SEPT2` into `2-Sep`, and a ZIP column losing its zeros. Mention the 2020 gene renaming.
2. (0:30) `python3 -m silver_lining scan damaged.csv`: show the summary, including the "NOT recoverable" line.
3. (1:00) `fix -o repaired.csv`, then `diff` against the clean original: only the flagged irreversible cells differ.
4. (1:20) The false-positive case: a real date column is left untouched.
5. (1:40) Run the test suite; show the hostile tests passing. End on the README "not handled" section.
