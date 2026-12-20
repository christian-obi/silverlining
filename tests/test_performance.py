"""Speed and memory on large files.

The default file has 200,000 rows. Set SILVER_FULL_PERF=1 for the full million,
or SILVER_SKIP_SLOW=1 to skip. Each run has its own process, so its peak memory
isn't mixed up with that of the other tests.
"""

import os
import subprocess
import sys
import time
import unittest

from tests.helpers import TempFolderTestCase
from tests.test_cli import ROOT

FULL = os.environ.get("SILVER_FULL_PERF") == "1"
ROWS = 1_000_000 if FULL else 200_000
# Generous, so that a slow laptop passes. The README has measured figures.
MAX_SECONDS = 90
MAX_MEGABYTES = 300
MAX_GROWTH_MEGABYTES = 50

MEASURE = """
import resource, sys
from silver_lining.cli import main
code = main(sys.argv[1:])
peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
print(peak / (1e6 if sys.platform == "darwin" else 1e3), file=sys.stderr)
sys.exit(code)
"""

GENES = ("TP53", "EGFR", "MYC", "KRAS", "PTEN", "AKT1", "2-Sep")


@unittest.skipIf(os.environ.get("SILVER_SKIP_SLOW") == "1", "SILVER_SKIP_SLOW is set")
@unittest.skipIf(os.name == "nt", "Windows has no resource module")
class PerformanceTests(TempFolderTestCase):
    def fix(self, rows):
        """Fix a damaged file and return the seconds and megabytes it took."""
        source = self.path("big.csv")
        with open(source, "w", encoding="utf-8") as file:
            file.write("symbol,zip,imei,due,text,note\n")
            for i in range(rows):
                due = 45292 + i % 300 if i % 5 == 0 else f"2024-{i % 12 + 1:02d}-{i % 28 + 1:02d}"
                file.write(f"{GENES[i % 7]},{i % 99999},3.59877E+14,{due},cafÃ© {i},row {i}\n")
        start = time.monotonic()
        result = subprocess.run(
            [sys.executable, "-c", MEASURE, "fix", source, "-o", self.path("out.csv")],
            cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, encoding="utf-8")
        seconds = time.monotonic() - start
        self.assertEqual(result.returncode, 1, result.stderr)
        return seconds, float(result.stderr)

    def test_large_file(self):
        _, small = self.fix(ROWS // 4)
        seconds, megabytes = self.fix(ROWS)
        self.assertLess(seconds, MAX_SECONDS)
        self.assertLess(megabytes, MAX_MEGABYTES)
        # Four times the rows must not need noticeably more memory.
        self.assertLess(megabytes - small, MAX_GROWTH_MEGABYTES)


if __name__ == "__main__":
    unittest.main()
