import math
import unittest

from value_lab.domain.economics import (
    dcf_valuation,
    economic_profit,
    economic_profit_valuation,
    fcff,
    invested_capital_roll_forward,
    nopat,
    operating_tax,
    terminal_value,
)
from value_lab.domain.results import DomainError


class MathReferenceTests(unittest.TestCase):
    def test_a_ep_roic_spread(self):
        result = economic_profit(8, 100, 0.10)
        self.assertAlmostEqual(result.economic_profit.value, -2)
        self.assertAlmostEqual(result.roic.value, 0.08)
        self.assertAlmostEqual(result.spread.value, -0.02)

    def test_b_fcff_and_capital_roll_forward(self):
        self.assertEqual(fcff(12, 3, 5, 2), 8)
        self.assertEqual(invested_capital_roll_forward(100, 5, 3, 2), 104)
        self.assertEqual(12 - (104 - 100), 8)

    def test_c_stable_terminal_value(self):
        self.assertEqual(terminal_value(10, 0.10, 0), 100)
        result = dcf_valuation(
            [10], [0.10], terminal_next_fcff=10, terminal_wacc=0.10, terminal_growth=0
        )
        self.assertAlmostEqual(result.value_operations, 100)
        self.assertAlmostEqual(result.pv_terminal, 100 / 1.1)
        self.assertAlmostEqual(result.terminal_value_share, 100 / 110)

    def test_d_loss_does_not_create_tax_refund(self):
        self.assertEqual(operating_tax(-10, 0.25), 0)
        self.assertEqual(nopat(-10, 0.25), -10)

    def test_e_invalid_terminal_spread_rejected(self):
        for wacc, growth in ((0.02, 0.02), (0.02, 0.03)):
            with self.subTest(wacc=wacc, growth=growth):
                with self.assertRaisesRegex(DomainError, "terminal_wacc > terminal_growth"):
                    terminal_value(10, wacc, growth)

    def test_g_dcf_reconciles_with_ep_valuation(self):
        # IC=100 не меняется, NOPAT=FCFF=12, WACC=10%, g=0, EP=2.
        dcf = dcf_valuation(
            [12], [0.10], terminal_next_fcff=12, terminal_wacc=0.10, terminal_growth=0
        )
        ep_value = economic_profit_valuation(
            100, [2], [0.10], terminal_next_ep=2, terminal_wacc=0.10, terminal_growth=0
        )
        self.assertAlmostEqual(dcf.value_operations, 120)
        self.assertAlmostEqual(ep_value, dcf.value_operations)


class EconomicEdgeCaseTests(unittest.TestCase):
    def test_missing_opening_capital_is_explained_na(self):
        result = economic_profit(8, None, 0.1)
        for metric in (result.economic_profit, result.roic, result.spread):
            self.assertIsNone(metric.value)
            self.assertEqual(metric.issues[0].code, "missing_opening_invested_capital")

    def test_nonpositive_capital_keeps_ep_but_disables_ratios(self):
        for capital in (0, -100):
            with self.subTest(capital=capital):
                result = economic_profit(8, capital, 0.1)
                self.assertIsNotNone(result.economic_profit.value)
                self.assertEqual(result.economic_profit.issues[0].code, "ep_requires_capital_review")
                self.assertIsNone(result.roic.value)
                self.assertIsNone(result.spread.value)

    def test_without_terminal_value_only_explicit_pv_is_available(self):
        result = dcf_valuation([10, 11], [0.1, 0.1])
        self.assertAlmostEqual(result.pv_explicit, 10 / 1.1 + 11 / 1.1**2)
        self.assertIsNone(result.value_operations)
        self.assertIsNone(result.terminal_value_share)
        self.assertEqual(result.issues[0].code, "terminal_value_disabled")

    def test_invalid_shapes_and_nonfinite_numbers_are_rejected(self):
        with self.assertRaisesRegex(DomainError, "одинаковую длину"):
            dcf_valuation([1, 2], [0.1])
        with self.assertRaisesRegex(DomainError, "NaN"):
            fcff(math.nan, 1, 1, 0)
        with self.assertRaises(DomainError):
            fcff(1, 1, -1, 0)
        with self.assertRaises(DomainError):
            dcf_valuation([], [])

    def test_variable_wacc_uses_cumulative_discount_factors(self):
        result = dcf_valuation([100, 100], [0.10, 0.20])
        self.assertAlmostEqual(result.pv_explicit, 100 / 1.1 + 100 / (1.1 * 1.2))

    def test_negative_wacc_is_rejected_consistently(self):
        with self.assertRaises(DomainError):
            economic_profit(8, 100, -0.01)
        with self.assertRaises(DomainError):
            dcf_valuation([10], [-0.01])
        with self.assertRaises(DomainError):
            terminal_value(10, -0.01, -0.02)


if __name__ == "__main__":
    unittest.main()
