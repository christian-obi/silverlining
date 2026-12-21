# silver-lining: build plan

> **This is the plan as written before any code, kept as a record.** The finished
> tool is described in [README.md](README.md), which is the reference wherever the
> two differ. The main differences:
>
> - Tests on real published files showed more forms of gene damage. Gene columns
>   now also repair `Sep-02` (month and year), dates written in other languages,
>   `SEP15`, gene lists such as `TP53;MDM2`, and serials. A serial is repaired
>   when other serials in the column show which date system and year Excel used.
>   Otherwise it is flagged.
> - Garbled text is undone one character sequence at a time. Text read as Mac Roman
>   is recognised too.
> - ZIP+4 codes, 2-digit state FIPS codes, lowercase codes such as `2e5`, 22 date
>   formats, dates with times and Excel's `sep=;` line were added.
> - Phase 1 did not happen as planned, because no copy of Excel was available.
>   Real files damaged by Excel were taken from published papers instead. See
>   "Precision on real data" in the README.

Written 19 Dec 2026, 15:45 UTC. Deadline: **21 Dec 2026, 18:00 UTC**. No code exists yet.

`SILVER_LINING_SPEC.md` stays the product description. **Where the two disagree, this plan wins.** Section 2 lists every disagreement and why.

---

## 1. What the brief requires

Sources: the [brief](https://codeolympics.com/winter-2026/brief/) and the [event page](https://codeolympics.com/winter-2026/).

| Requirement | What it means here |
|---|---|
| Precision lane: own test suite, one command, run from a clean checkout | `python3 -m unittest discover -s tests -v`, no installs |
| Judges read the tests, then try empty, malformed, huge and ambiguous input | Hostile and ambiguity tests matter as much as features |
| "A claim with no test behind it counts against you." | The README maps each claim to a test; untested claims are deleted |
| Name edge cases covered and not handled | Two README lists, kept current in every phase |
| Code written inside the 72 hours | Commit after every phase |
| Someone on the team can explain every part; README says how AI was used | Human review gates in phases 4 and 8 |
| Public repo until at least 8 Jan 2027 | Create it in phase 0 |
| One way to see it: live link, build or short video | Video, phase 8 |
| Every member registered; their registered emails go on the submission form | Do this in phase 0 |

**Scoring.** The event page says Functionality 30, Discipline 30, Code quality 20, Innovation 20. The organiser's [judging page](https://www.raptors.dev/judges) says Code Olympics used 40/30/20/10. The event page is more specific, so plan on 30/30/20/20. Robust behaviour comes first under either.

---

## 2. Corrections to the spec

**The main flaw: the spec assumes damaged cells are a minority in a healthy column.** That holds for genes, where only some symbols look like dates. It fails for ZIPs and long IDs, because Excel damages *every* vulnerable cell in the column. No intact example survives.

Evidence labels: **[ran]** tested in Python for this plan, **[HGNC]** checked against the full HGNC download, **[logic]** follows from the spec's own rules, **[Excel?]** must be confirmed with a real Excel file in phase 1.

### Would break the main features

| Spec | Problem | Change |
|---|---|---|
| §8.2 zeros: look for surviving `0…` values, otherwise subtract 0.2 | Excel strips them all. 10,000 random 5-digit codes after stripping: 90.1% still have 5 digits and none start with 0. Confidence never reaches 0.9, so `fix` repairs nothing. **[ran]** | Two accepted kinds of evidence, see D2 in §4 |
| §8.2 treats `id`, `code`, `account` as header hints | The integers 1 to 99,999 are 90.0% five-digit, the same as stripped codes. Shape cannot separate them. **[ran]** | Only `zip` and `fips` style headers count |
| §8.3 truncation: other values must have non-zero digits after the 15th | Excel truncates them all. **[logic]** | Compare the zero-tail rate with chance |
| §8.3 scientific notation: the other values must be long integers | A column of 15-digit IDs becomes entirely `E+14`. **[logic]** | Accept an all-scientific column that has ID evidence |
| §8.1 gene column = values matching a word-like regex | A column of `shipped`, `pending`, `2-Sep` scores 92% "gene", so a delivery date becomes `SEPT2`. **[ran]** | Match against the real HGNC symbol list |

### Would produce wrong repairs or claims

| Spec | Problem | Change |
|---|---|---|
| `1-Mar` → `MARCH1` | `MARC1` and `MARC2` were also real symbols (now `MTARC1`, `MTARC2`) **[HGNC]**. HGNChelper's documentation reportedly maps `1-Mar` to both. **[Excel?]** | Flag `1-Mar` and `2-Mar` with both candidates. Use `2-Sep` in the demo |
| `SEPT13` → `SEPTIN13` | No such symbol. `SEPT13` became `SEPTIN7P2`. **[HGNC]** | Fix the table |
| "`SEPT15` doesn't exist" | `SEP15` is an alias of `SELENOF`. **[HGNC]** | Still flag, with that candidate in the reason |
| `2.00E+05` → `2E5` is safe | `20E4` and `200E3` give the same text. **[ran]** | Repair only when one candidate fits the column's code shape |
| `3.59877E+14` has "known prefix 359877" | The spec's own original is `359876543210123`. The last digit is **rounded**. **[ran]** | Report it as a rounded value; never claim those digits |
| §8.3 "if no digits were lost, repair it" | `1.2E+14` may itself be rounded, so loss can't be ruled out. **[logic]** | Never repair long-number notation |
| §8.6 `encode("cp1252").decode("utf-8")` | Crashes on damaged `Á`, `Í` and `”`, whose bytes Python's cp1252 leaves undefined. **[ran]** | Byte map that passes those five bytes through |
| §8.6 pattern `Ã` + `\u0080-\u00BF` | Misses damaged `É`, `ß`, `Ž` and all CJK. **[ran]** | Detect by successful decoding, not by pattern |
| §8.7 a header such as `time` or `day` is enough | Ordinary numbers like 45 seconds become dates. **[logic]** | Require real dates in the column |

### Engineering problems

| Spec | Problem | Change |
|---|---|---|
| §9 unclosed quote raises `csv.Error` | By default Python accepts it and swallows the rest of the file. Strict mode names the last line, not the opening one. **[ran]** | Own record splitter that remembers the opening line |
| §9 `csv.Sniffer` | Fails on single-column files. **[ran]** | Own delimiter scoring, plus `--delimiter` |
| §9 strict UTF-8 check on the first 1 MB | Can cut a character in half and wrongly pick cp1252; also misses bad bytes later on. **[ran]** | Validate incrementally through the whole of pass 1 |
| §9 sample of 5,000 | Misses rare evidence. Exact counting took 3.4 s for 1M × 6 cells in a rough prototype. **[ran]** | Exact counts, no sampling, no seed |
| §5.2 output rewritten as UTF-8, quoting kept "where possible" | Changes bytes the user never asked to change | Byte-for-byte patching, see §3 |
| §6 `str\|None` in a dataclass | `TypeError` on Python 3.9, which is this Mac's system Python. **[ran]** | `from __future__ import annotations` everywhere |
| §10 suite under 60 s, performance test up to 90 s | Contradictory | 200k rows by default; 1M rows with `SILVER_FULL_PERF=1` |
| §12 real fixtures at step 12 | They decide whether the rules are right | Phase 1 |

**Two facts for the README.** First, opening UTF-8 as cp1252 and saving back as cp1252 should restore the same bytes; mojibake needs a save in a *different* encoding, such as "CSV UTF-8". Second, date serials normally need the cells formatted as General or Number first. Confirm both in phase 1.

---

## 3. Design

### The idea to lead with: every repair is proven

For a damaged value `d`, a repair `r` is written only if:

1. **It reproduces the damage:** `excel(r) == d`, using the tool's model of Excel.
2. **It is the only answer:** no other candidate that fits the column also produces `d`.
3. **The column supports it:** the evidence rule for that damage type is met.

If 1 and 3 hold but 2 fails, the cell is flagged and *all* candidates are listed. This one rule explains every decision the tool makes, answers the judges' "ambiguous input" test directly, and is the innovation story.

### The second promise: nothing else changes

`fix` patches the file instead of rewriting it. Removing the repaired cells from input and output leaves identical bytes: same encoding, BOM, quotes and line endings. With no repairs, the output is byte-identical to the input.

### Pipeline

1. **Split** the file into records that keep their raw text. Fast path when a line has no quotes; a small state machine otherwise.
2. **Pass 1:** exact per-column counts, then one evidence decision per column.
3. **Pass 2:** run only the detectors that column qualified for, and write patched records.

Memory does not grow with row count. Cap a single record at 64 MB so an unclosed quote cannot consume a huge file. Write to a temporary file in the output folder, then `os.replace`, so a failure never leaves half a file.

### Files

```
silver_lining/
  __main__.py  cli.py        commands, exit codes, one-line errors
  reader.py                  encoding, delimiter, header, raw record splitter
  excel.py                   the model of Excel: forward damage functions
  profiler.py                exact counts and column evidence
  findings.py                Finding, evidence levels, uniqueness check
  scanner.py                 pass 2: run the detectors a column qualified for
  detectors/                 genes, zeros, longnums, mojibake, serials, scicodes
  repair.py  report.py
  data/genes.py              date-prone symbols and every candidate
  data/hgnc_symbols.txt      approved and previous symbols (CC0, date recorded)
tests/  fixtures/real/  tools/build_gene_data.py     hostile files are built inside the tests
README.md  FIXTURES.md  .github/workflows/tests.yml
```

`excel.py` replaces `simulate.py`, because the detectors and the `damage` command share it. `Finding` gains `candidates: tuple[str, ...]`, also in the JSON.

### Confidence

A fixed score per evidence level, not a probability; the README says so. The default repair threshold is 0.90.

| Score | Meaning |
|---|---|
| 0.99 | Unique inverse, and the column itself proves the type |
| 0.95 | Unique inverse, column evidence strong but indirect |
| 0.90 | Unique inverse, evidence depends on a specific header name |
| 0.70 | Plausible but weaker evidence: flag |
| 0.50 | Several candidates: flag |

Lowering `--min-confidence` can enable a 0.70 repair that has a single candidate. It can never force an ambiguous or irreversible one.

### Command line

As in spec §5, plus `--delimiter`, `--header` and `--no-header`. Exit 3 if the output **or the report** path is the input file, including through a symlink or hard link. Exit codes are otherwise unchanged.

---

## 4. Detector rules

All need at least 8 non-empty values in the column. Otherwise: `insufficient_evidence`, no findings.

**D1 genes.** The column qualifies when at least 60% of its distinct values that aren't date-like are HGNC symbols (approved or previous, ignoring case), with at least 5 distinct matches.
- `D-Mon` with one candidate → repair, 0.99.
- Full date with exactly one gene reading → repair, 0.90. `9/2/2026` gives `SEPT2`.
- `9/3/2026` is `SEPT3` or `MARCH9` → flag, 0.50.
- `1-Mar`, `2-Mar` → flag, 0.50. `15-Sep` → flag. Serials in gene columns → flag.
- Mostly Title-case columns (mouse) restore `Sept2`, not `SEPT2`.
- HGNC also lists aliases such as `OCT4` and `DEC2`. Unknown dates like `4-Oct` are flagged with the alias, never repaired.

**D2 leading zeros.** At least 95% of values are plain digits (allowing for `N/A` and ZIP+4), and no plain-digit value is longer than width W. Then either:
- *Surviving example:* at least one width-W value starts with 0, and at least 60% have width W → repair, 0.95; or
- *Header:* `zip`, `zipcode`, `zip_code` or `fips`, with W = 5 and at least 25% at width 5 → repair, 0.90. (Lists from one region can be mostly 4-digit after damage.)
- ZIPs below 00501 and FIPS codes below 01001 do not exist → flag, 0.70.
- `postcode`, `postal` or `plz` under the same conditions → flag, 0.70.
- More than two zeros missing → flag. No evidence → no finding.

**D3 truncated long numbers.** Integers over 15 digits whose digits after the 15th are all zero. Chance alone gives a rate of 10^-(n-15). Flag when the probability of so many by chance is at most 0.001, judging each length alone. Never repaired.

**D4 scientific notation.** Values shaped like Excel's General format (up to 5 decimals, exponent 11 or more). The column must also contain plain integers of 12+ digits or have an ID header (`imei`, `ean`, `upc`, `gtin`, `barcode`, `tracking`, `account`, `id`). Never repaired.

**D5 codes such as `2E5`.** At least 60% of values share one digit-letter-digit shape, such as `2A5`. Generate every `E` code of that shape and keep those that Excel would turn into this text. One left → repair, 0.95. Several → flag. Example: in a `12A5` column, `1.20E+08` can only be `12E7`, but `2.00E+05` is `02E5` or `20E4`.

**D6 mojibake.** Map the cell to cp1252 bytes and decode as strict UTF-8. Success, with no control characters, and text that could not be real as it stands → repair, 0.95. Repeat until nothing is garbled. Some real text decodes by accident (`JOSÉ’S`), so it is left alone; `KÃ–LN` needs a certain example elsewhere in the column, else flag, 0.70. If the repair can't be written in the file's own encoding → flag. `SÃO PAULO` is rejected naturally. Text *about* mojibake is a known limit.

**D7 date serials.** At least 60% of values are real dates, and the converted serial falls within the column's date range plus or minus one year.
- Only the 1900 system fits, and the column's date format is clear → repair, 0.95.
- One serial that fits only one system settles it for the whole column.
- Only 1904 fits → flag, 0.70. Both fit → flag, 0.50. Serial 60 → flag.
- Numbers from 1500 to 2100 are taken as years. Serials under 10000 → flag.

---

## 5. Phases

Agent times are estimates for Claude Code writing and testing the code. Human steps set the real schedule. Each phase ends with a green suite on Python 3.9 and the latest version, a commit, and updated README limits.

### Phase 0: Skeleton and admin
*Agent: about 3 minutes. Human: 20 minutes.*
- Agent: git, package, the three commands as stubs, exit codes, CI on 3.9 and latest, one end-to-end test.
- Human: confirm every member is registered, create the public GitHub repo, pick a commit email you are happy to make public.
- **Done when:** CI is green and a fresh clone passes the test command.

### Phase 1: Real Excel evidence
*Agent: about 3 minutes. Human: 45 to 60 minutes. Start at once, in parallel with phase 2.*

**Excel was not found on this Mac**, so arrange access first: a teammate's PC or Excel for the web. Desktop Excel on Windows is the best reference.
- Agent: `FIXTURES.md` plus small clean files: `genes`, `zips`, `imei`, `accents`, `parts`, `dates`.
- Human: open and save each one, and record the Excel version, operating system, locale, save format and any conversion prompt. Keep automatic data conversion on. Never edit the results.
- Questions to settle:
  1. Do `MARC1` and `MARC2` become `1-Mar` and `2-Mar`? If not, those repairs can be enabled.
  2. What do 11, 12, 15, 16 and 18 digit numbers look like in the saved CSV?
  3. Which save format creates mojibake?
  4. When do serials appear, and how are ISO dates rewritten?
  5. Exact text for `2E5`, `20E4` and `1234E5`?
- **Done when:** the pairs are committed and the answers are in `FIXTURES.md`. If Excel can't be found by **20 Dec 20:00 UTC**, say so in the README, remove the "real Excel" claim, and leave no skipped test.

### Phase 2: Reader and byte-exact writer
*Agent: about 6 minutes.*
- Encoding (BOMs, UTF-8, lossless cp1252 fallback), delimiter, header, raw splitter, ragged rows, unclosed quotes.
- Tests: all reading rows of spec §10.5; splitter agrees with Python's `csv` on seeded random valid files; **no repairs means identical bytes** for every encoding and line ending.
- **Done when:** no hostile file produces a traceback.

### Phase 3: Profiler, Excel model, findings, report
*Agent: about 5 minutes.*
- Exact counts, `excel.py`, uniqueness check, JSON and human reports, capped findings.
- Tests: evidence thresholds just below, at and above; model checked against phase 1 files; identical reports on repeat runs.
- **Done when:** `scan` gives a correct column profile with zero findings on clean files.

### Phase 4: Genes and zeros, end to end
*Agent: about 7 minutes. Human review: 45 minutes.*
- Gene data script and tables, D1, D2, and `fix`.
- Write the false-positive tests **first**: real dates, shipping statuses with dates, sequential IDs, 4-digit postcodes, measurements, city names.
- **Done when:** gene and ZIP files are repaired, every false-positive file gives zero findings, and the human can explain the proof rule and both detectors. **This is the first submittable version.**

### Phase 5: Long numbers and mojibake
*Agent: about 5 minutes.*
- D3, D4, D6, with clean science columns, 16-digit IDs ending in 0, all 256 byte values, double encoding and valid Portuguese text.
- **Done when:** no test ever shows an irreversible cell being changed. **This is the target product.**

### Phase 6: Serials and codes (optional)
*Agent: about 5 minutes.*
- D7, then D5. Start only if phases 1 to 5 are green by **20 Dec 20:00 UTC**. Otherwise list them as not handled.

### Phase 7: Break it
*Agent: about 10 minutes, mostly test runs.*
- Round trip over 300 seeds. Check four properties:
  1. No clean cell changes.
  2. Each damaged cell is restored, flagged, or covered by a named limit.
  3. Running `fix` twice changes nothing more (date serials far apart are a named exception).
  4. Bytes outside repaired cells are identical.
- The generator must include whole-column damage and ambiguous values, not just easy cases.
- Remaining hostile cases, unwritable output, closed pipes, and symlinked output paths.
- Speed and memory measured separately, in a subprocess, without `tracemalloc` (it distorts timing). Target for 1M × 6: under 90 s and under 300 MB.
- Sabotage check: break each detector on purpose and confirm a test fails.
- **Done when:** the default suite finishes in under 60 s.

### Phase 8: Submit
*Agent: about 4 minutes. Human: 2 to 3 hours.*
- README: spec §11, plus the proof rule, a claim-to-test table, the confidence note, and both edge-case lists.
- Human: write the AI-use section, read all the code, record the video, submit the form.
- Final check: fresh clone, both Python versions, exact README commands, no secrets, repo opens in a private window.

---

## 6. Schedule (UTC)

| When | Checkpoint |
|---|---|
| 20 Dec, 14:00 | Phase 0 done; Excel access arranged |
| 20 Dec, 16:00 | Phases 2 and 3 done |
| 20 Dec, 20:00 | Phases 4 and 5 done; Excel files committed or fallback decided; go or no-go on phase 6 |
| 21 Dec, 08:00 | **Feature freeze.** Phase 7 done |
| 21 Dec, 13:00 | README and video done; **first submission** |
| 21 Dec, 16:00 | Final resubmission if needed, two hours spare |
| 21 Dec, 18:00 | Deadline |

You may resubmit before the deadline and the latest entry is judged, so submit early.

**If time runs short, cut in this order:** D5, D7, `--modern-symbols`, double-encoding repair, D3. Never cut the false-positive tests, byte-exact output, hostile tests or README limits.

## 7. Risks

| Risk | Response |
|---|---|
| No access to Excel | Ask today; fallback in phase 1 |
| Real Excel differs from the model | Real files win: fix `excel.py` first, then the detectors |
| Tests only prove the tool against its own model | Real fixtures, hand-written expected values, and a plain README note |
| Judge tries a file with no safe answer | Flagging with candidates is correct behaviour; show it in the video |
| Performance test is flaky on a slow laptop | Generous default limit; publish measured numbers with the machine used |

## 8. Limits to state in the README

- Digits lost to truncation or scientific notation cannot be recovered.
- Stripped codes need a surviving example or a ZIP/FIPS header. Other columns are left alone.
- A `zip` column mixing US codes with genuine 4-digit foreign codes can be repaired wrongly.
- Fully damaged gene or date columns have no evidence left and are not repaired.
- `1-Mar` and `2-Mar` are ambiguous (unless phase 1 shows otherwise).
- Columns with fewer than 8 values are not judged.
- Lost trailing zeros (`1.10` → `1.1`), `.xlsx` files and non-English month names are not handled.
- Text that quotes mojibake on purpose may be "repaired".
- In a file without headers where every value is text, the first row is taken as the header; use `--no-header`.
