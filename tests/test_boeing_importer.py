import hashlib
import unittest
from pathlib import Path

from value_lab.infrastructure.boeing_importer import CORE_METRICS, import_boeing_corpus

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data/raw/boeing/Отчеты Боинг Метт"


class BoeingImporterTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bundle = import_boeing_corpus(RAW)
        cls.idx = {(o.metric_id, o.fiscal_year, o.report_year): o for o in cls.bundle.observations}

    def v(self, metric, fy, ry=None):
        return self.idx[(metric, fy, fy if ry is None else ry)].value

    def test_exact_values_2005(self):
        exp = {"revenue": 54845, "ebit": 2812, "net_income": 2572, "total_assets": 60058,
               "total_liabilities_and_equity": 60058, "shareholders_equity": 11059, "cfo": 7000,
               "capex": -1547, "cfi": -98, "cff": -4657, "cash_ending": 5412, "gross_profit": 8637}
        for m, val in exp.items():
            self.assertEqual(self.v(m, 2005), val, m)
        self.assertEqual(self.v("depreciation_amortization", 2005), 1503)
        self.assertEqual(self.idx[("depreciation_amortization", 2005, 2005)].status, "derived")
        tl = self.idx[("total_liabilities", 2005, 2005)]
        self.assertEqual((tl.status, tl.value, tl.transformation), ("derived", 48999, "total_assets - total_equity"))
        self.assertEqual(self.idx[("total_equity", 2005, 2005)].transformation, "equals_shareholders_equity_pre_2009")

    def test_exact_values_2014(self):
        exp = {"revenue": 90762, "net_income": 5446, "total_assets": 99198, "total_equity": 8790,
               "shareholders_equity": 8665, "noncontrolling_interest": 125, "cfo": 8858, "capex": -2236,
               "cfi": 2467, "cff": -8593, "cash_ending": 11733}
        for m, val in exp.items():
            self.assertEqual(self.v(m, 2014), val, m)
        self.assertEqual(self.idx[("capex", 2014, 2014)].transformation, "reported_cash_outflow_negative")

    def test_exact_values_2024(self):
        exp = {"revenue": 66517, "net_income": -11829, "ebit": -10707, "total_assets": 156363,
               "total_liabilities": 160277, "total_equity": -3914, "cfo": -12080, "capex": -2230,
               "cfi": -11973, "cff": 25209, "cash_ending": 13822, "depreciation_amortization": 1836}
        for m, val in exp.items():
            self.assertEqual(self.v(m, 2024), val, m)

    def test_no_missing_core_metrics_and_checks(self):
        self.assertEqual([c.report_year for c in self.bundle.coverage], list(range(2005, 2025)))
        for c in self.bundle.coverage:
            self.assertEqual(c.missing_core_metrics, (), c.report_year)
            self.assertTrue(c.balance_sheet_ok, c.report_year)
            self.assertTrue(c.cash_bridge_ok, c.report_year)
        for m in CORE_METRICS:
            for y in range(2005, 2025):
                self.assertIn((m, y, y), self.idx)

    def test_hash_and_availability(self):
        o = self.idx[("revenue", 2005, 2005)]
        self.assertEqual(o.filing_date, "2006-02-28")
        self.assertEqual(o.available_at, "2006-02-28")
        self.assertEqual(o.period_end, "2005-12-31")
        self.assertEqual(o.source_sha256, hashlib.sha256((RAW / "2005/2005.xls").read_bytes()).hexdigest())
        o24 = self.idx[("cfo", 2024, 2024)]
        self.assertTrue(o24.source_relative_path.endswith("2024/2024.html"))
        self.assertEqual(o24.source_sha256, hashlib.sha256((RAW / "2024/2024.html").read_bytes()).hexdigest())
        self.assertTrue(all(x.available_at == x.filing_date and x.available_at for x in self.bundle.observations))

    def test_revenue_restatement_asc606(self):
        self.assertEqual(self.v("revenue", 2016, 2016), 94571)
        self.assertEqual(self.v("revenue", 2016, 2018), 93496)
        self.assertEqual(self.idx[("revenue", 2016, 2018)].restatement_status, "restated")
        self.assertEqual(self.v("revenue", 2017, 2017), 93392)
        self.assertEqual(self.v("revenue", 2017, 2018), 94005)
        self.assertEqual(self.idx[("revenue", 2017, 2018)].restatement_status, "restated")
        self.assertEqual(self.idx[("revenue", 2016, 2017)].restatement_status, "comparative")


if __name__ == "__main__":
    unittest.main()
