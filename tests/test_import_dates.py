"""English EDGAR dates must not depend on LC_TIME of the desktop session."""

import locale
import unittest
from unittest.mock import patch

from value_lab.domain.results import DomainError
from value_lab.infrastructure.boeing_importer import _iso


class ImportDateTests(unittest.TestCase):
    def test_all_english_months(self):
        names = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
        for number, name in enumerate(names, 1):
            with self.subTest(month=name):
                self.assertEqual(_iso(f"{name} 1, 2005"), f"2005-{number:02d}-01")

    def test_reported_failure_and_filing_date(self):
        self.assertEqual(_iso("Dec 31, 2005"), "2005-12-31")
        self.assertEqual(_iso("Feb 03, 2025"), "2025-02-03")

    def test_whitespace_case_and_abbreviation_period(self):
        self.assertEqual(_iso("  dEc.\u00a031, 2005  "), "2005-12-31")

    def test_leap_year(self):
        self.assertEqual(_iso("Feb 29, 2024"), "2024-02-29")

    def test_invalid_dates_are_not_silently_corrected(self):
        for text in ("Feb 29, 2023", "Apr 31, 2005", "Dec 0, 2005", "Foo 1, 2005", "2005-12-31", ""):
            with self.subTest(text=text), self.assertRaises(DomainError):
                _iso(text)

    def test_no_dependency_on_locale_date_parser_or_global_locale_change(self):
        # Python's strptime delegates to _strptime; forbid both that path and
        # global locale mutation, even on machines without Russian locales.
        with patch("_strptime._strptime", side_effect=AssertionError("locale-dependent parsing")), patch.object(
            locale, "setlocale", side_effect=AssertionError("global locale mutation")
        ):
            self.assertEqual(_iso("Dec 31, 2005"), "2005-12-31")
