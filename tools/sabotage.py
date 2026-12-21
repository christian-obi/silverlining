"""Check the tests: break one rule at a time and see whether any test fails.

    python3 tools/sabotage.py

Works on temporary copies, never on your files. Takes a few minutes. Exits
with 1 if a broken rule goes unnoticed.
"""

import os
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# (file, original code, broken code)
CHANGES = [
    ("reader.py", "opened_on = number", "opened_on = 1"),
    ("reader.py", 'elif line.startswith(\'"\', quote + 1):', "elif False:"),
    ("reader.py", "if bom or good_characters > bad_bytes:", "if bom:"),
    ("reader.py", 'if b"\\x00" in start:', "if False:"),
    ("reader.py", "score > best_score", "score >= best_score"),
    ("repair.py", "os.unlink(temporary)", "pass"),
    ("repair.py", "file.write(encoding.bom)", "pass"),
    ("repair.py", "os.chmod(temporary, _file_mode(path))", "pass"),
    ("excel.py", "MAX_PLAIN_DIGITS = 11", "MAX_PLAIN_DIGITS = 12"),
    ("excel.py", "+ 5) // 10", "+ 4) // 10"),
    ("excel.py", "days += 1  # Excel", "days += 0  # Excel"),
    ("excel.py", 'or chr(b) for b', 'or "?" for b'),
    ("dates.py", "_CENTURY_PIVOT = 30", "_CENTURY_PIVOT = 31"),
    ("profiler.py", "MIN_VALUES = 8", "MIN_VALUES = 7"),
    ("profiler.py", "MIN_TYPE_SHARE = 0.60", "MIN_TYPE_SHARE = 0.61"),
    ("findings.py", "self.candidates != (self.repaired,)", "False"),
    ("findings.py", "original != damaged and ", ""),
    ("scanner.py", ">= self.min_confidence", "> self.min_confidence"),
    ("scanner.py", "if not column.judged", "if False"),
    ("scanner.py", "if not self.table.can_encode(restored):", "if False:"),
    ("report.py", "if len(self.findings) < MAX_FINDINGS", "if True"),
    ("report.py", "c if c.isprintable() else", "c if True else"),
    ("cli.py", "if path is not None and _same_file(args.input, path)", "if False"),
    ("cli.py", "except BrokenPipeError:", "except ZeroDivisionError:"),
    ("data/genes.py", '    "MARC1": "MTARC1",  # becomes 1-Mar, just like MARCH1\n', ""),
    ("detectors/genes.py", "MIN_SYMBOL_SHARE = 0.60", "MIN_SYMBOL_SHARE = 0.55"),
    ("detectors/genes.py", "MIN_SYMBOLS = 5", "MIN_SYMBOLS = 4"),
    ("detectors/genes.py", "MAX_DATE_SHARE = 0.50", "MAX_DATE_SHARE = 0.95"),
    ("detectors/genes.py", "(parts[0], parts[1], parts[2]), (parts[1], parts[0], parts[2])",
     "(parts[0], parts[1], parts[2])"),
    ("detectors/genes.py", "len(serials) < MIN_SETTLING_SERIALS", "len(serials) < 1"),
    ("detectors/genes.py", "if values == serials]", "]"),
    ("detectors/genes.py", '[0-9]{1,2}-[A-Z][a-z]{2}", value) is not None', '", "") is None'),
    ("detectors/genes.py", "STRONG if len(number) == 2 else WEAK", "STRONG"),
    ("detectors/genes.py", '_GAP = r"(?:\\.\\s?|[- /])"', '_GAP = r"(?:\\.\\s?|[- /])?"'),
    ("detectors/genes.py", "counts[name] / total < MIN_STYLE_SHARE", "False"),
    ("detectors/zeros.py", "ZIP_WIDTHS = {5: 501,", "ZIP_WIDTHS = {5: 500,"),
    ("detectors/zeros.py", "FIPS_WIDTHS = {5: 1001,", "FIPS_WIDTHS = {5: 1000,"),
    ("detectors/zeros.py", "full = min(fits)", "full = max(fits)"),
    ("detectors/zeros.py", "header_fits = header and width in allowed", "header_fits = header"),
    ("detectors/zeros.py", "MAX_SHORT_PER_WITNESS = 10", "MAX_SHORT_PER_WITNESS = 11"),
    ("detectors/zeros.py", "MIN_DIGIT_SHARE = 0.95", "MIN_DIGIT_SHARE = 0.5"),
    ("detectors/zeros.py", "or set(with_zero) - {width}", "or False"),
    ("detectors/zeros.py", "max(options)", "options[0]"),
    ("detectors/longnums.py", "MAX_CHANCE = 0.001", "MAX_CHANCE = 0.2"),
    ("detectors/longnums.py", "not shape.round", "True"),
    ("detectors/longnums.py", "if size not in widths", "if False"),
    ("detectors/longnums.py", "MIN_NUMBER_SHARE = 0.95", "MIN_NUMBER_SHARE = 0.5"),
    ("detectors/longnums.py", "elif long_integers:", "elif True:"),
    ("detectors/mojibake.py", "if not undone.sure and not examples:", "if False:"),
    ("detectors/mojibake.py", "if not _whole_and_sure(deeper):", "if deeper is None:"),
    ("detectors/mojibake.py", "UNLIKELY if set(rest) <= _AFTER_A_LETTER else SURE", "SURE"),
    ("detectors/mojibake.py", "or not text[start - 1:start].isalpha()", ""),
    ("detectors/mojibake.py", "needed = POSSIBLE if examples else SURE", "needed = POSSIBLE"),
    ("detectors/mojibake.py", "confidence = STRONG if examples else WEAK", "confidence = STRONG"),
    ("detectors/mojibake.py", "if encoding == MAC and not examples:", "if False:"),
    ("detectors/mojibake.py", 'if "\\x80" <= decoded <= "\\x9f":', "if False:"),
    ("detectors/scicodes.py", "MIN_CODE_SHARE = 0.60", "MIN_CODE_SHARE = 0.5"),
    ("detectors/scicodes.py", "or len(digits) > before", ""),
    ("detectors/serials.py", "MIN_FORMAT_SHARE = 0.95", "MIN_FORMAT_SHARE = 0.5"),
    ("detectors/serials.py", "if count == dates]", "if False]"),
    ("detectors/serials.py", "days=366", "days=400"),
    ("detectors/serials.py", "len(value) < SAFE_DIGITS", "False"),
    ("detectors/serials.py", "and int(value) not in YEARS", ""),
    ("detectors/serials.py", "use_1900 = only_1900 or not only_1904", "use_1900 = True"),
    ("detectors/serials.py", "use_1904 = only_1904 or not only_1900", "use_1904 = True"),
    ("detectors/serials.py", "and excel.as_serial(date.date(), system) == serial", ""),
    ("detectors/serials.py", "if len(found) > MAX_TIMES:", "if False:"),
    ("detectors/serials.py", "for error in (exact, ", "for error in ("),
    ("detectors/serials.py", 'column.count("integer") + column.count("number")',
     'column.count("integer")'),
    ("detectors/scicodes.py", '"e" if shape.lower else "E"', '"E"'),
    ("shapes.py", "lower=match[2].islower()", "lower=False"),
    ("reader.py", "sep_line = bool(declared) and declared[1] == delimiter",
     "sep_line = bool(declared)"),
    ("reader.py", " or (line == 1 and self.sep_line)", ""),
    ("dates.py", 'hour % 12 + (12 if match["ap"] == "PM" else 0)',
     'hour + (12 if match["ap"] == "PM" else 0)'),
]


def is_noticed(change):
    """Run the tests on a copy with one change. True if some test fails."""
    name, original, broken = change
    with tempfile.TemporaryDirectory() as folder:
        copy = os.path.join(folder, "copy")
        shutil.copytree(ROOT, copy, ignore=shutil.ignore_patterns(".git", "__pycache__"))
        path = os.path.join(copy, "silver_lining", *name.split("/"))
        with open(path, encoding="utf-8") as file:
            code = file.read()
        if code.count(original) != 1:
            raise SystemExit(f"{name}: expected this exactly once: {original!r}")
        with open(path, "w", encoding="utf-8") as file:
            file.write(code.replace(original, broken))
        result = subprocess.run(
            [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-f"], cwd=copy,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            env={**os.environ, "SILVER_SKIP_SLOW": "1"})
        return result.returncode != 0


def main():
    missed = 0
    with ThreadPoolExecutor(os.cpu_count()) as pool:
        for (name, original, broken), noticed in zip(CHANGES, pool.map(is_noticed, CHANGES)):
            missed += not noticed
            print(f"{'noticed' if noticed else 'MISSED '}  {name}: {original.strip()!r} "
                  f"-> {broken.strip()!r}", flush=True)
    print(f"{len(CHANGES) - missed} of {len(CHANGES)} broken rules were noticed")
    return 1 if missed else 0


if __name__ == "__main__":
    sys.exit(main())
