import unittest
from types import SimpleNamespace

from value_lab.domain.results import Issue, Metric
from value_lab.ui.analysis_model import GROUPS, METRICS, format_value, metric_at, series_for


class AnalysisModelTests(unittest.TestCase):
    def test_every_metric_is_reachable(self):
        reachable = {key for _, keys in GROUPS.values() for key in keys}
        self.assertEqual(reachable, set(METRICS))

    def test_missing_values_are_not_zero_or_interpolated(self):
        rows = [SimpleNamespace(fiscal_year=2005, revenue=Metric(10)),
                SimpleNamespace(fiscal_year=2006, revenue=Metric(None, (Issue("missing", "Нет данных"),))),
                SimpleNamespace(fiscal_year=2007, revenue=Metric(-5))]
        self.assertEqual(series_for(rows, "revenue"), ((2005, 10), (2006, None), (2007, -5)))

    def test_bridge_uses_breakdown_without_recalculation(self):
        row = SimpleNamespace(ic_breakdown=SimpleNamespace(bridge_difference=Metric(12)))
        self.assertEqual(metric_at(row, "bridge_difference").value, 12)

    def test_formatting_preserves_units_and_sign(self):
        self.assertEqual(format_value(None), "N/A")
        self.assertEqual(format_value(-0.12, "percent"), "-12.0%")
        self.assertEqual(format_value(123456), "123 456")
        self.assertEqual(format_value(1.5, "ratio"), "1.50×")
