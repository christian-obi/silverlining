"""Command line: argument parsing, exit codes, and error reporting."""

from __future__ import annotations

import argparse
import os
import sys
import traceback

from silver_lining import __version__
from silver_lining.errors import SilverLiningError, UsageError
from silver_lining.reader import open_table

EXIT_CLEAN = 0  # ran, no damage found
EXIT_DAMAGE = 1  # ran, damage found (scan) or repaired/flagged (fix)
EXIT_INPUT = 2  # a file could not be read or written
EXIT_USAGE = 3  # the command line was wrong

COMMANDS = ("scan", "fix", "damage")
DEFAULT_MIN_CONFIDENCE = 0.9


class _Parser(argparse.ArgumentParser):
    """argparse exits with 2 on bad arguments, but here 2 means bad input."""

    def error(self, message):
        raise UsageError(message)


def _confidence(text: str) -> float:
    try:
        value = float(text)
    except ValueError:
        value = -1.0
    # Written as a chained comparison so that "nan" is rejected as well.
    if not 0.0 <= value <= 1.0:
        raise argparse.ArgumentTypeError(f"{text!r} is not a number from 0 to 1")
    return value


def _delimiter(text: str) -> str:
    # A real tab is awkward to type in a shell, so accept the usual spellings.
    value = "\t" if text in ("\\t", "tab") else text
    if len(value) != 1 or value in '"\r\n':
        raise argparse.ArgumentTypeError(f"{text!r} is not a single delimiter character")
    return value


def build_parser() -> argparse.ArgumentParser:
    # Options shared by every command.
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("input", help="CSV file to read (never modified)")
    common.add_argument("--delimiter", type=_delimiter, help="field separator (default: detect)")
    header = common.add_mutually_exclusive_group()
    header.add_argument("--header", dest="header", action="store_true", default=None,
                        help="the first row is a header (default: detect)")
    header.add_argument("--no-header", dest="header", action="store_false", default=None,
                        help="the first row is data")
    common.add_argument("--debug", action="store_true", help="show tracebacks on errors")

    # Options for the commands that look for damage.
    detecting = argparse.ArgumentParser(add_help=False)
    detecting.add_argument("--report", metavar="FILE", help="also write a JSON report")
    detecting.add_argument("--min-confidence", type=_confidence, metavar="N",
                           default=DEFAULT_MIN_CONFIDENCE,
                           help="lowest confidence to repair (default: %(default)s)")
    detecting.add_argument("--modern-symbols", action="store_true",
                           help="repair genes to their current names (SEPTIN2, not SEPT2)")

    parser = _Parser(prog="silver_lining", allow_abbrev=False,
                     description="Find and safely undo the damage Excel does to CSV files.")
    parser.add_argument("--version", action="version", version=f"silver-lining {__version__}")
    commands = parser.add_subparsers(dest="command", metavar="{scan,fix,damage}")

    scan = commands.add_parser("scan", parents=[common, detecting], allow_abbrev=False,
                               help="report damage without changing anything (default)")
    scan.add_argument("--quiet", action="store_true", help="do not print the summary")
    scan.set_defaults(run=_run_scan)

    fix = commands.add_parser("fix", parents=[common, detecting], allow_abbrev=False,
                              help="write a copy with the provable repairs applied")
    fix.add_argument("-o", "--output", metavar="FILE", required=True, help="repaired copy")
    fix.set_defaults(run=_run_fix)

    damage = commands.add_parser("damage", parents=[common], allow_abbrev=False,
                                 help="simulate Excel's damage on a clean file")
    damage.add_argument("-o", "--output", metavar="FILE", required=True, help="damaged copy")
    damage.set_defaults(run=_run_damage)
    return parser


def _same_file(a: str, b: str) -> bool:
    """True if both paths lead to one file, including through links."""
    try:
        return os.path.samefile(a, b)
    except OSError:  # at least one does not exist yet
        return os.path.realpath(a) == os.path.realpath(b)


def _check_paths(args: argparse.Namespace) -> None:
    """Refuse any combination of paths that would overwrite the user's data."""
    output = getattr(args, "output", None)
    report = getattr(args, "report", None)
    for name, path in (("output", output), ("report", report)):
        if path is not None and _same_file(args.input, path):
            raise UsageError(f"the {name} path is the input file; choose another path")
    if output is not None and report is not None and _same_file(output, report):
        raise UsageError("the output and report paths are the same file")


# The commands are filled in by later build phases. Until then they fail
# loudly, so that an unfinished build can never report a file as clean.
def _read_everything(args: argparse.Namespace) -> None:
    for _ in open_table(args.input, args.delimiter, args.header).records():
        pass


def _run_scan(args: argparse.Namespace) -> int:
    _read_everything(args)
    raise SilverLiningError("scan is not implemented yet")


def _run_fix(args: argparse.Namespace) -> int:
    _read_everything(args)
    raise SilverLiningError("fix is not implemented yet")


def _run_damage(args: argparse.Namespace) -> int:
    _read_everything(args)
    raise SilverLiningError("damage is not implemented yet")


def main(argv: list[str] | None = None) -> int:
    """Run the tool and return its exit code."""
    argv = list(sys.argv[1:] if argv is None else argv)
    # `silver_lining data.csv` is shorthand for `silver_lining scan data.csv`.
    if argv and argv[0] not in COMMANDS and not argv[0].startswith("-"):
        argv.insert(0, "scan")
    # Read directly, because parsing may fail before args.debug exists.
    debug = "--debug" in argv
    try:
        args = build_parser().parse_args(argv)
        if args.command is None:
            raise UsageError("no command given; try --help")
        _check_paths(args)
        return args.run(args)
    except SilverLiningError as error:
        if debug:
            traceback.print_exc()
        # A file name may contain line breaks; the message must stay on one line.
        print("error: " + " ".join(str(error).splitlines()), file=sys.stderr)
        return error.exit_code
