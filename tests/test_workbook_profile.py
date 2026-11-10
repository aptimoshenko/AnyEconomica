import importlib.util
import unittest
from pathlib import Path

_p = Path(__file__).resolve().parents[1] / "scripts/profile_boeing_workbooks.py"
_spec = importlib.util.spec_from_file_location("profile_boeing_workbooks", _p)
mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(mod)


class ProfileGridTest(unittest.TestCase):
    def test_coordinates_and_candidates(self):
        grid = [["", "Consolidated Statements of Cash Flows"], [12.0, "(Dollars in millions)", "2005"]]
        p = mod.profile_grid("CASH_FLOW", grid)
        self.assertEqual((p["rows"], p["cols"]), (2, 3))
        self.assertEqual(p["header_texts"][0], {"row": 0, "col": 1, "text": "Consolidated Statements of Cash Flows"})
        self.assertNotIn("2005", [h["text"] for h in p["header_texts"]])
        self.assertIn("cash", p["candidate_keywords"])
        self.assertIn("consolidated", p["candidate_keywords"])

    def test_duplicates(self):
        g = mod.duplicate_groups(["TABLE1", "TABLE2", "BALANCE_SHEET", "NAME_AND_TITLE"])
        self.assertEqual(g, [["TABLE1", "TABLE2"]])


if __name__ == "__main__":
    unittest.main()
