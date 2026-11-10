import unittest

from value_lab.domain.forecasting import drift_forecast, naive_forecast
from value_lab.domain.results import DomainError


class ForecastBaselineTests(unittest.TestCase):
    def test_f_naive_and_drift(self):
        history = [10, 12, 14]
        self.assertEqual(naive_forecast(history), (14,))
        self.assertEqual(drift_forecast(history), (16,))
        self.assertEqual(naive_forecast(history, 3), (14, 14, 14))
        self.assertEqual(drift_forecast(history, 3), (16, 18, 20))

    def test_short_or_empty_history_is_rejected(self):
        with self.assertRaises(DomainError):
            naive_forecast([])
        with self.assertRaises(DomainError):
            drift_forecast([10])
        with self.assertRaises(DomainError):
            naive_forecast([10], horizon=0)


if __name__ == "__main__":
    unittest.main()
