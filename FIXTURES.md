# Real Excel fixtures

These files are meant to show what Excel really does to each kind of damage. The
damaged files must come from Excel and must never be edited.

**Status: the Excel saves have not been made yet**, because no copy of Excel was
available. The clean files are ready, and the steps below make the saves. Until
then, the only real Excel damage the tool is tested against is the published
gene tables described at the end of this file.

## Make the files (about 45 minutes)

Best choice: desktop Excel on Windows. Excel for Mac is fine too. Excel for the
web is a fallback. Google Sheets, Numbers and LibreOffice behave differently, so
don't use them here.

### Before you start

1. Get the repo: `git clone https://github.com/christian-obi/silverlining.git`
   (or download the ZIP from GitHub).
2. Leave Excel's settings at their defaults. If your version has **Automatic Data
   Conversion** options (File > Options > Data), leave them all switched on.
3. Fill in the run record below.

### For each file in `fixtures/real/`

1. Open the `.clean.csv` file **directly**: double-click it or use File > Open.
   Don't use Data > From Text/CSV, which imports differently.
2. If Excel asks whether to convert data, choose **Convert** and note it below.
3. Change nothing. Use **Save As**, pick the format and name from the table, and
   accept any warning about losing features.
4. Close the file without saving again, then reopen the **clean** file for the
   next save.

| Open | Extra step before saving | Save as type | File name |
|---|---|---|---|
| `genes.clean.csv` | none | CSV (Comma delimited) | `genes.excel.csv` |
| `zips.clean.csv` | none | CSV (Comma delimited) | `zips.excel.csv` |
| `imei.clean.csv` | none | CSV (Comma delimited) | `imei.excel.csv` |
| `imei.clean.csv` | Select columns B to G, format as Number with 0 decimals | CSV (Comma delimited) | `imei.excel-number.csv` |
| `accents.clean.csv` | none | CSV (Comma delimited) | `accents.excel.csv` |
| `accents.clean.csv` | none | CSV UTF-8 (Comma delimited) | `accents.excel-utf8.csv` |
| `parts.clean.csv` | none | CSV (Comma delimited) | `parts.excel.csv` |
| `dates.clean.csv` | none | CSV (Comma delimited) | `dates.excel.csv` |
| `dates.clean.csv` | Select columns B to E, format as General | CSV (Comma delimited) | `dates.excel-general.csv` |

Put all nine new files in `fixtures/real/`.

### Three things that ruin a fixture

- Saving over a `.clean.csv` file. If that happens, run
  `git checkout fixtures/real`, which restores the clean files.
- Reopening a saved file in Excel to check it, then saving. Use a text editor.
- Fixing anything by hand, even if the result looks wrong.

## Run record

| | |
|---|---|
| Date | |
| Excel version (File > Account > About Excel) | |
| Operating system | |
| Region / date format of the computer | |
| Conversion prompt shown? Which choice? | |
| Anything unusual | |

## What the files must answer

"Expected" is what the plan assumes today. If Excel disagrees, the rules change.

| # | Question | Where to look | Expected | Answer |
|---|---|---|---|---|
| 1 | Do `MARC1` and `MARC2` become `1-Mar` and `2-Mar`? | `genes`, both columns | Yes, so both are ambiguous | |
| 2 | Which other symbols become dates (`SEP15`, `DEC2`, `OCT4`, `APR3`, `FEB3`, `NOV1`)? | `genes` | All of them | |
| 3 | At what length do numbers switch to scientific notation? | `imei.excel.csv` | 12 digits | |
| 4 | Are digits after the 15th replaced by zeros, not rounded? | `imei.excel-number.csv` | Yes | |
| 5 | Is every leading zero lost? | `zips`, `zip`, `fips`, `code` | Yes | |
| 6 | Are ZIP+4 codes and the 4-digit postcodes unchanged? | `zips` | Yes | |
| 7 | Which save format creates mojibake? | both `accents` files | Only CSV UTF-8 | |
| 8 | What text do `2E5`, `20E4` and `1234E5` become? | `parts` | `2.00E+05`, `2.00E+05`, `1.23E+08` | |
| 9 | How are dates in each style rewritten? | `dates.excel.csv` | In the computer's own short format | |
| 10 | Do dates become serials only after formatting as General? | both `dates` files | Yes | |
| 11 | What happens to `1900-02-28` and `1900-03-01`? | `dates.excel-general.csv` | 59 and 61 | |

## The clean files

Small, made-up files. Gene symbols come from [HGNC](https://www.genenames.org/)
(CC0). The long IDs are invented and belong to no device or person.

| File | Contents |
|---|---|
| `genes` | Every `SEPT`, `MARCH` and `DEC1` symbol, other date-like names, and ordinary genes, in human and mouse spelling |
| `zips` | ZIP and FIPS codes, Australian postcodes as a control, generic 5-digit codes, ZIP+4 |
| `imei` | IDs of 11, 12, 15, 16, 18 and 20 digits |
| `accents` | Accented, quoted, Cyrillic, Japanese and emoji text, plus `SÃO PAULO` as a control |
| `parts` | Part codes in three shapes, some containing `E`, and version numbers |
| `dates` | The same dates in four styles, including 1900 and leap-day edge cases |

## Published files Excel really damaged

`fixtures/published/` holds small extracts of supplementary tables from three
PLOS articles. Gene names in them were turned into dates by Excel before
publication. `tests/test_published.py` checks every finding in them.

| File | Source (CC BY 4.0) | What Excel did |
|---|---|---|
| `pgen.1006739.s010.csv` | S10 file of [doi:10.1371/journal.pgen.1006739](https://doi.org/10.1371/journal.pgen.1006739), sheet 2: the columns Majority protein IDs and Gene names | SEPT2 and SEPT9 became September 2002 and 2009, shown as `Sep-02` and `Sep-09`, in a workbook using the 1904 date system |
| `pone.0194938.s002.csv` | S2 file of [doi:10.1371/journal.pone.0194938](https://doi.org/10.1371/journal.pone.0194938), sheet 3: the columns Probe and UCSC_RefGene_Name | MARCH genes became `1-Mar` to `11-Mar`, inside `;` lists |
| `pone.0085599.s003.csv` | S3 file of [doi:10.1371/journal.pone.0085599](https://doi.org/10.1371/journal.pone.0085599), sheet 1: the columns ProbeName and GeneSymbol | Gene names were stored as date serial numbers such as `41519` |

Each extract keeps the first 120 to 150 rows that have a gene name, plus every
damaged row. Sheets were turned into CSV by reading the workbook's stored values
and number formats, which is what Excel shows and saves. The workbooks were
downloaded from the PLOS journal websites. Nothing else was changed.

The full set of 87 workbooks used for the precision figures in the README is
listed in `fixtures/published/workbooks.txt`. `python3 tools/measure_real_data.py`
downloads and checks them all.
