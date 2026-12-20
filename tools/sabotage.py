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
    ("scanner.py", "and not self.table.can_encode(verdict.repaired)", "and False"),
    ("report.py", "if len(self.findings) < MAX_FINDINGS", "if True"),
    ("report.py", "c if c.isprintable() else", "c if True else"),
    ("cli.py", "if path is not None and _same_file(args.input, path)", "if False"),
    ("cli.py", "except BrokenPipeError:", "except ZeroDivisionError:"),
    ("data/genes.py", '    "MARC1": "MTARC1",  # becomes 1-Mar, just like MARCH1\n', ""),
    ("detectors/genes.py", "MIN_SYMBOL_SHARE = 0.60", "MIN_SYMBOL_SHARE = 0.55"),
    ("detectors/genes.py", "MIN_SYMBOLS = 5", "MIN_SYMBOLS = 4"),
    ("detectors/genes.py", "MAX_DATE_SHARE = 0.50", "MAX_DATE_SHARE = 0.95"),
    ("detectors/genes.py", "{(second, first), (first, second)}", "{(second, first)}"),
    ("detectors/genes.py", "FIRST_SERIAL <= serial", "0 <= serial"),
    ("detectors/genes.py", 'if ":" in value', "if False"),
    ("detectors/genes.py", "counts[name] / total < MIN_STYLE_SHARE", "False"),
    ("detectors/zeros.py", "ZIP_MINIMUM, FIPS_MINIMUM = 501, 1001",
     "ZIP_MINIMUM, FIPS_MINIMUM = 500, 1000"),
    ("detectors/zeros.py", "MAX_SHORT_PER_WITNESS = 10", "MAX_SHORT_PER_WITNESS = 11"),
    ("detectors/zeros.py", "MIN_DIGIT_SHARE = 0.95", "MIN_DIGIT_SHARE = 0.5"),
    ("detectors/zeros.py", "or set(with_zero) - {width}", "or False"),
    ("detectors/zeros.py", "max(options)", "options[0]"),
    ("detectors/longnums.py", "MAX_CHANCE = 0.001", "MAX_CHANCE = 0.2"),
    ("detectors/longnums.py", "not shape.round", "True"),
    ("detectors/longnums.py", "if size not in widths", "if False"),
    ("detectors/longnums.py", "MIN_NUMBER_SHARE = 0.95", "MIN_NUMBER_SHARE = 0.5"),
    ("detectors/longnums.py", "elif long_integers:", "elif True:"),
    ("detectors/mojibake.py", "if not sure and not examples", "if False"),
    ("detectors/mojibake.py", "if not sure:\n                break",
     "if deeper is None:\n                break"),
    ("detectors/mojibake.py", "elif not set(rest) <= _AFTER_A_LETTER", "elif True"),
    ("detectors/mojibake.py", "or not text[position - 1:position].isalpha()", ""),
    ("detectors/scicodes.py", "MIN_CODE_SHARE = 0.60", "MIN_CODE_SHARE = 0.5"),
    ("detectors/scicodes.py", "or len(digits) > before", ""),
    ("detectors/serials.py", "MIN_FORMAT_SHARE = 0.95", "MIN_FORMAT_SHARE = 0.5"),
    ("detectors/serials.py", "if count == dates]", "if False]"),
    ("detectors/serials.py", "days=366", "days=400"),
    ("detectors/serials.py", "len(value) < SAFE_DIGITS", "False"),
    ("detectors/serials.py", "and int(value) not in YEARS", ""),
    ("detectors/serials.py", "use_1900 = only_1900 or not only_1904", "use_1900 = True"),
    ("detectors/serials.py", "use_1904 = only_1904 or not only_1900", "use_1904 = True"),
    ("detectors/serials.py", "and excel.as_serial(date, system) == serial", ""),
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
