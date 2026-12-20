"""Shared test helpers."""

import os
import tempfile
import unittest


class TempFolderTestCase(unittest.TestCase):
    """Gives each test its own empty folder."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = folder.name

    def path(self, name):
        return os.path.join(self.folder, name)

    def write(self, content, name="input.csv"):
        """Write bytes (or text as UTF-8) and return the path."""
        path = self.path(name)
        with open(path, "wb") as file:
            file.write(content.encode("utf-8") if isinstance(content, str) else content)
        return path

    def read(self, path):
        with open(path, "rb") as file:
            return file.read()
