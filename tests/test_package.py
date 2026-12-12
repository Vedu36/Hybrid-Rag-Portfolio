"""Smoke tests for the legacy compatibility package."""

import unittest
from importlib.metadata import version

import openmcp


class PackageSmokeTest(unittest.TestCase):
    """Verify the package is importable and its version matches metadata."""

    def test_version_matches_installed_metadata(self) -> None:
        self.assertEqual(openmcp.__version__, version("openmcp"))


if __name__ == "__main__":
    unittest.main()
