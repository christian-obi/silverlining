# silver-lining

Excel silently changes CSV data: gene names become dates, ZIP codes lose their
zeros. silver-lining finds that damage and undoes it only where the original
value can be proven.

**Status: under construction.** The command line exists; `scan`, `fix` and
`damage` do not process files yet.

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
| 2 | The input could not be used |
| 3 | The command line was wrong |
