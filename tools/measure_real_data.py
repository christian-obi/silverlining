"""Measure precision on real files: tables in published papers that Excel damaged.

    python3 tools/measure_real_data.py            # all 87 workbooks, about 10 minutes
    python3 tools/measure_real_data.py --limit 10 # a quick sample

What it does:

1. Downloads the supplementary workbooks listed in
   fixtures/published/workbooks.txt from PLOS (CC BY 4.0). The survey
   github.com/markziemann/GeneNameErrors2020 lists every one of them as having
   gene names turned into dates by Excel. It also
   downloads the official gene tables of HGNC (human) and MGI (mouse). That is
   about 200 MB, kept in .real-data/ for the next run.
2. Turns every sheet into CSV as Excel displays it, and runs silver-lining on it.
3. Checks each repair against independent evidence in the same row: a gene ID
   (Ensembl, UniProt, RefSeq or Entrez) looked up in the gene tables, or a gene
   description such as "septin 6". Repairs with no such evidence are counted
   separately, never as right.
4. Prints the results. Exits with 1 if any checked repair is wrong.

Standard library only. The tool itself never touches the network; only this
script does.
"""

from __future__ import annotations

import argparse
import collections
import csv
import datetime
import math
import os
import re
import sys
import time
import urllib.request
import zipfile
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from silver_lining.data.genes import MODERN_SYMBOLS  # noqa: E402
from silver_lining.detectors import all_detectors  # noqa: E402
from silver_lining.errors import SilverLiningError  # noqa: E402
from silver_lining.profiler import TableProfile  # noqa: E402
from silver_lining.reader import open_table, unquote  # noqa: E402
from silver_lining.scanner import Scanner  # noqa: E402

CACHE = os.path.join(ROOT, ".real-data")
WORKBOOKS = os.path.join(ROOT, "fixtures", "published", "workbooks.txt")
HGNC_URL = ("https://storage.googleapis.com/public-download-files/hgnc/tsv/tsv/"
            "hgnc_complete_set.txt")
MGI_URL = "https://www.informatics.jax.org/downloads/reports/"
PLOS_URL = "https://journals.plos.org/plosone/article/file?type=supplementary&id="
MAX_DOWNLOAD = 100 * 2 ** 20
MAX_UNPACKED = 1 * 2 ** 30  # refuse a workbook that unpacks to more than this
MIN_CONFIDENCE = 0.9  # the tool's default: below it, a cell is only flagged


# 1. Downloads

def download(url: str, path: str) -> str:
    if os.path.exists(path):
        return path
    os.makedirs(os.path.dirname(path), exist_ok=True)
    request = urllib.request.Request(url, headers={"User-Agent": "silver-lining-measure"})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(request, timeout=120) as response:
                data = response.read(MAX_DOWNLOAD + 1)
            break
        except OSError as error:
            if attempt == 2:
                raise SystemExit(f"cannot download {url}: {error}")
            time.sleep(5)
    if len(data) > MAX_DOWNLOAD:
        raise SystemExit(f"{url} is larger than expected; stopping")
    with open(path + ".part", "wb") as file:
        file.write(data)
    os.replace(path + ".part", path)
    time.sleep(1)  # be polite to the servers
    return path


# 2. Workbooks as Excel displays them

_NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
       "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships"}
_M = "{%s}" % _NS["m"]
_BUILTIN_FORMATS = {14: "m/d/yyyy", 15: "d-mmm-yy", 16: "d-mmm", 17: "mmm-yy",
                    22: "m/d/yyyy h:mm"}
_MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()


def _show_date(serial: float, code: str, date1904: bool) -> str:
    base = datetime.datetime(1904, 1, 1) if date1904 else datetime.datetime(1899, 12, 30)
    day = base + datetime.timedelta(days=serial)
    code = re.sub(r"\[[^\]]*\]|\"[^\"]*\"|\\.|;.*", "", code).lower()
    parts = {"yyyy": f"{day.year}", "yy": f"{day.year % 100:02d}", "mmmm": day.strftime("%B"),
             "mmm": _MONTHS[day.month - 1], "mm": f"{day.month:02d}", "m": f"{day.month}",
             "dd": f"{day.day:02d}", "d": f"{day.day}"}
    tokens = re.findall(r"yyyy|yy|mmmm|mmm|mm|m|dddd|ddd|dd|d|h+|s+|.", code)
    return "".join(parts.get(t, "" if t[0] in "hs" or t in ("dddd", "ddd") else t)
                   for t in tokens).strip(" :")


def _show_number(text: str) -> str:
    """A number in Excel's General format."""
    number = float(text)
    if number.is_integer() and abs(number) < 1e11:
        return str(int(number))
    if not math.isfinite(number):
        return text
    return f"{number:.10g}".replace("e+", "E+").replace("e-", "E-")


def sheets_of(path: str):
    """Yield (sheet number, rows) for every sheet, with cells as Excel shows them."""
    with zipfile.ZipFile(path) as book:
        if sum(info.file_size for info in book.infolist()) > MAX_UNPACKED:
            print(f"  skipped {os.path.basename(path)}: unpacks too large")
            return
        names = set(book.namelist())
        shared = []
        if "xl/sharedStrings.xml" in names:
            for _, element in ET.iterparse(book.open("xl/sharedStrings.xml")):
                if element.tag == _M + "si":
                    shared.append("".join(t.text or "" for t in element.iter(_M + "t")))
                    element.clear()
        formats, styles = dict(_BUILTIN_FORMATS), []
        if "xl/styles.xml" in names:
            root = ET.parse(book.open("xl/styles.xml")).getroot()
            for fmt in root.iter(_M + "numFmt"):
                formats[int(fmt.get("numFmtId"))] = fmt.get("formatCode") or ""
            cell_styles = root.find("m:cellXfs", _NS)
            styles = [int(xf.get("numFmtId", 0)) for xf in
                      (cell_styles if cell_styles is not None else [])]
        workbook = ET.parse(book.open("xl/workbook.xml")).getroot()
        properties = workbook.find("m:workbookPr", _NS)
        date1904 = properties is not None and properties.get("date1904") in ("1", "true")
        links = {r.get("Id"): r.get("Target") for r in
                 ET.parse(book.open("xl/_rels/workbook.xml.rels")).getroot()}
        for number, sheet in enumerate(workbook.iter(_M + "sheet"), 1):
            target = links[sheet.get("{%s}id" % _NS["r"])].lstrip("/")
            target = target if target.startswith("xl/") else "xl/" + target
            rows = []
            for _, row in ET.iterparse(book.open(target)):
                if row.tag != _M + "row":
                    continue
                cells, column = {}, 0
                for cell in row.iter(_M + "c"):
                    reference = re.match(r"[A-Z]+", cell.get("r", ""))
                    if reference:
                        column = 0
                        for letter in reference.group():
                            column = column * 26 + ord(letter) - 64
                    else:
                        column += 1
                    kind, value = cell.get("t"), cell.find("m:v", _NS)
                    if kind == "inlineStr":
                        text = "".join(t.text or "" for t in cell.iter(_M + "t"))
                    elif value is None or value.text is None:
                        text = ""
                    elif kind == "s":
                        text = shared[int(value.text)]
                    elif kind in ("str", "e"):
                        text = value.text
                    elif kind == "b":
                        text = "TRUE" if value.text == "1" else "FALSE"
                    else:
                        style = int(cell.get("s", 0))
                        code = formats.get(styles[style] if style < len(styles) else 0, "")
                        bare = re.sub(r"\[[^\]]*\]|\"[^\"]*\"", "", code)
                        if re.search(r"[dy]|m{3}", bare, re.I):
                            text = _show_date(float(value.text), code, date1904)
                        else:
                            text = _show_number(value.text)
                    cells[column] = text
                if any(cells.values()):
                    rows.append([cells.get(i, "") for i in range(1, max(cells) + 1)])
                row.clear()
            yield number, rows


# 3. Independent evidence

class Evidence:
    """Gene names that IDs and descriptions in a row stand for."""

    ENSEMBL = re.compile(r"ENS(?:MUS)?G\d{11}")
    UNIPROT = re.compile(r"\b([OPQ][0-9][A-Z0-9]{3}[0-9]|[A-NR-Z][0-9][A-Z][A-Z0-9]{2}[0-9])"
                         r"(?:-\d+)?\b")
    REFSEQ = re.compile(r"\b([NX][MR]_\d+)(?:\.\d+)?\b")
    IN_BRACKETS = re.compile(r"\(([A-Za-z][A-Za-z0-9-]{1,15})\)")

    def __init__(self, hgnc: str, mgi_ensembl: str, mgi_sequence: str):
        self.by_id = collections.defaultdict(set)
        self.by_description = collections.defaultdict(set)
        with open(hgnc, encoding="utf-8") as file:
            for record in csv.DictReader(file, delimiter="\t"):
                names = {record["symbol"].upper()} | {
                    s.upper() for field in ("prev_symbol", "alias_symbol")
                    for s in record[field].split("|") if s}
                keys = ([record["ensembl_gene_id"]] + record["uniprot_ids"].split("|")
                        + record["refseq_accession"].split("|"))
                if record["entrez_id"]:
                    keys.append("entrez:" + record["entrez_id"])
                for key in filter(None, keys):
                    self.by_id[key] |= names
                for description in [record["name"]] + record["prev_name"].split("|"):
                    if " " in description:
                        self.by_description[description.lower().strip('"')] |= names
        with open(mgi_ensembl, encoding="utf-8") as file:
            for line in file:
                parts = line.rstrip("\n").split("\t")
                if len(parts) > 5:
                    self.by_id[parts[5]].add(parts[1].upper())
                    if " " in parts[2]:
                        self.by_description[parts[2].lower()].add(parts[1].upper())
        with open(mgi_sequence, encoding="utf-8") as file:
            next(file)
            for line in file:
                parts = line.rstrip("\n").split("\t")
                if len(parts) > 13 and parts[2] == "O":
                    for key in parts[11].split("|") + parts[13].split("|"):
                        if key:
                            self.by_id[key].add(parts[1].upper())

    def names(self, cells: list[str], header: list[str]) -> set[str]:
        """Gene names the row's IDs and descriptions point to."""
        found = set()
        for index, cell in enumerate(cells):
            keys = (self.ENSEMBL.findall(cell) + self.UNIPROT.findall(cell)
                    + self.REFSEQ.findall(cell))
            title = header[index].lower() if index < len(header) else ""
            if ("entrez" in title or title in ("gene id", "geneid", "gene_id")) \
                    and cell.strip().isdigit():
                keys.append("entrez:" + cell.strip())
            for key in keys:
                found |= self.by_id.get(key, set())
            # "septin 6" or "septin 2 [Source:HGNC Symbol]", never a bare symbol,
            # which may be a neighbouring gene in a list of gene pairs
            description = cell.lower().split(" [source")[0].strip()
            found |= self.by_description.get(description, set())
            for symbol in self.IN_BRACKETS.findall(cell):
                if len(cell) > len(symbol) + 10:  # inside a description, not alone
                    found.add(symbol.upper())
        return found


def same_gene(repaired: str, names: set[str]) -> bool:
    symbol = repaired.upper()  # Sept2 is the mouse spelling of SEPT2
    return symbol in names or MODERN_SYMBOLS.get(symbol, "").upper() in names


# 4. The measurement

_DATE_LIKE = re.compile(r"\d{1,2}[- ](?:Sep|Mar|Dec|Oct|Apr|Feb|Nov)|(?:Sep|Mar|Dec)-\d\d"
                        r"|\d{1,2}/\d{1,2}/\d{4}|[34]\d{4}")


def measure(csv_path: str, evidence: Evidence, tally: collections.Counter, wrong: list,
            missed: collections.Counter) -> None:
    try:
        table = open_table(csv_path)
    except SilverLiningError:
        tally["sheets that could not be read (empty)"] += 1
        return
    tally["sheets"] += 1
    scanner = Scanner(table, TableProfile(table), all_detectors(), min_confidence=MIN_CONFIDENCE)
    for record in table.records():
        scanner.check(record)
    findings = scanner.report.findings
    for finding in findings:
        if finding.verdict.kind != "gene_date":
            tally["findings of other kinds"] += 1
    gene = {(f.row, f.column): f for f in findings if f.verdict.kind == "gene_date"}
    if not gene:
        return
    gene_columns = {column for _, column in gene}
    width_names = {table.column_name(i): i for i in range(max(table.width, 1))}
    header: list[str] = []
    reported = {(f.row, f.column) for f in findings}
    for record in table.records():
        if record.row is None:
            continue
        cells = [unquote(raw) for raw in record.fields]
        if record.row == 0:
            header = cells
            continue
        for column in gene_columns:
            index = width_names.get(column)
            if index is None and column.startswith("col_"):
                index = int(column[4:]) - 1
            if index is None or index >= len(cells):
                continue
            finding = gene.get((record.row, column))
            if finding is None:
                if _DATE_LIKE.fullmatch(cells[index].strip()) and \
                        (record.row, column) not in reported:
                    missed[cells[index].strip()] += 1
                continue
            names = evidence.names(_block(cells, header, index), _block(header, header, index))
            verdict = finding.verdict
            if verdict.repaired and verdict.confidence >= MIN_CONFIDENCE:
                tally["repairs"] += 1
                if not names:
                    tally["repairs with no evidence in the row"] += 1
                elif same_gene(verdict.repaired, names):
                    tally["repairs checked: right"] += 1
                else:
                    tally["repairs checked: WRONG"] += 1
                    wrong.append((os.path.basename(csv_path), record.row, column,
                                  finding.original, verdict.repaired, sorted(names)[:5]))
            else:
                tally["flags"] += 1
                if names:
                    tally["flags checked"] += 1
                    if any(same_gene(c, names) for c in verdict.candidates):
                        tally["flags checked: true gene listed"] += 1


def _block(cells: list[str], header: list[str], index: int) -> list[str]:
    """The cells of the table the column belongs to, where tables sit side by side."""
    if sum(bool(h.strip()) for h in header) * 2 < len(header) or not header:
        return cells  # no header, or a title line
    low = high = index
    while low > 0 and low - 1 < len(header) and header[low - 1].strip():
        low -= 1
    while high + 1 < len(header) and header[high + 1].strip():
        high += 1
    return [""] * low + cells[low:high + 1]


def main() -> int:
    options = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    options.add_argument("--limit", type=int, help="use only the first N workbooks")
    options.add_argument("--cache", default=CACHE, help="where downloads are kept")
    args = options.parse_args()
    with open(WORKBOOKS, encoding="utf-8") as file:
        books = [line.strip().rsplit("journal.", 1)[1] for line in file if line.strip()]
    books = books[:args.limit] if args.limit else books

    print("Downloading the gene tables...")
    evidence = Evidence(
        download(HGNC_URL, os.path.join(args.cache, "hgnc_complete_set.txt")),
        download(MGI_URL + "MRK_ENSEMBL.rpt", os.path.join(args.cache, "MRK_ENSEMBL.rpt")),
        download(MGI_URL + "MRK_Sequence.rpt", os.path.join(args.cache, "MRK_Sequence.rpt")))

    tally, wrong, missed = collections.Counter(), [], collections.Counter()
    sheets_folder = os.path.join(args.cache, "sheets")
    os.makedirs(sheets_folder, exist_ok=True)
    for number, book in enumerate(books, 1):
        print(f"[{number}/{len(books)}] {book}", flush=True)
        path = download(PLOS_URL + "10.1371/journal." + book,
                        os.path.join(args.cache, "workbooks", book + ".xlsx"))
        try:
            sheets = list(sheets_of(path))
        except (zipfile.BadZipFile, ET.ParseError, KeyError) as error:
            print(f"  skipped: not a readable workbook ({error})")
            tally["workbooks that could not be read"] += 1
            continue
        tally["workbooks"] += 1
        for sheet, rows in sheets:
            out = os.path.join(sheets_folder, f"{book}.sheet{sheet}.csv")
            with open(out, "w", encoding="utf-8", newline="") as file:
                csv.writer(file, lineterminator="\r\n").writerows(rows)
            if not rows:
                tally["sheets that could not be read (empty)"] += 1
                continue
            measure(out, evidence, tally, wrong, missed)

    report(tally, wrong, missed)
    return 1 if tally["repairs checked: WRONG"] else 0


def report(tally, wrong, missed) -> None:
    checked = tally["repairs checked: right"] + tally["repairs checked: WRONG"]
    print()
    print(f"Workbooks: {tally['workbooks']}, sheets: {tally['sheets']}")
    print(f"Cells repaired:                             {tally['repairs']}")
    print(f"  checked against IDs in the same row:      {checked}")
    print(f"    right:                                  {tally['repairs checked: right']}")
    print(f"    WRONG:                                  {tally['repairs checked: WRONG']}")
    print(f"  no ID in the row to check against:        "
          f"{tally['repairs with no evidence in the row']}")
    print(f"Cells flagged, left unchanged:              {tally['flags']}")
    print(f"  checked: true gene among the candidates:  "
          f"{tally['flags checked: true gene listed']} of {tally['flags checked']}")
    print(f"Findings of any other kind:                 {tally['findings of other kinds']}")
    print(f"Date-like cells in gene columns not reported: {sum(missed.values())}"
          + (f"  (most common: {', '.join(v for v, _ in missed.most_common(5))})"
             if missed else ""))
    if checked:
        # With no errors in n checks, the error rate is below 3/n with 95% confidence.
        errors = tally["repairs checked: WRONG"]
        print(f"Precision of checked repairs: {(checked - errors) / checked:.1%}"
              + (f"  (with 95% confidence at least {1 - 3 / checked:.1%})" if not errors else ""))
    for item in wrong:
        print("  WRONG:", item)


if __name__ == "__main__":
    sys.exit(main())
