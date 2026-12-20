"""Entry point for ``python3 -m silver_lining``."""

import sys

from silver_lining.cli import main

if __name__ == "__main__":
    # A terminal that can't show a character gets an escape, not a crash.
    sys.stdout.reconfigure(errors="backslashreplace")
    sys.exit(main())
