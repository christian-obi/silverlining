"""Rebuild silver_lining/data/hgnc_symbols.txt from HGNC's complete set.

Not needed to run the tool. Download hgnc_complete_set.txt from
https://www.genenames.org/download/ and run:

    python3 tools/build_gene_data.py hgnc_complete_set.txt 2026-12-19

where the date is the day of the download.
"""

import csv
import os
import sys

OUTPUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                      "silver_lining", "data", "hgnc_symbols.txt")


def main(source, date):
    symbols = set()
    with open(source, encoding="utf-8", newline="") as file:
        for row in csv.DictReader(file, delimiter="\t"):
            symbols.add(row["symbol"].upper())
            # Aliases are left out: they are unofficial and include ordinary words.
            symbols.update(s.strip().upper() for s in row["prev_symbol"].split("|") if s.strip())
    with open(OUTPUT, "w", encoding="ascii", newline="\n") as file:
        file.write(f"# Approved and previous human gene symbols from HGNC (genenames.org),\n"
                   f"# downloaded {date}. Public domain (CC0). Upper case, sorted.\n")
        file.writelines(f"{symbol}\n" for symbol in sorted(symbols))
    print(f"wrote {len(symbols)} symbols")


if __name__ == "__main__":
    main(*sys.argv[1:])
