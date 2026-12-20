"""Errors that are reported to the user as one line, never as a traceback."""


class SilverLiningError(Exception):
    """Base class. ``exit_code`` is what the process returns."""

    exit_code = 2


class InputError(SilverLiningError):
    """The input file is missing, unreadable, or not a usable CSV."""


class UsageError(SilverLiningError):
    """The command line itself is wrong."""

    exit_code = 3
