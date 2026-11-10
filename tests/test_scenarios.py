import unittest

from value_lab.domain.results import DomainError
from value_lab.domain.scenarios import ScenarioBase, ScenarioDrivers, project_scenario


class ScenarioTests(unittest.TestCase):
    def setUp(self):
        self.base = ScenarioBase(revenue=1000, invested_capital=500, net_ppe=400, nwc=100)

    def test_linked_operating_scenario(self):
        drivers = ScenarioDrivers.constant(
            1,
            sales_growth=0,
            operating_margin=0.10,
            capex_ratio=0.05,
            da_ratio=0.03,
            nwc_ratio=0.10,
            wacc=0.10,
        )
        year = project_scenario(self.base, drivers, tax_rate=0.25)[0]
        self.assertAlmostEqual(year.revenue, 1000)
        self.assertAlmostEqual(year.ebit, 100)
        self.assertAlmostEqual(year.operating_tax, 25)
        self.assertAlmostEqual(year.nopat, 75)
        self.assertAlmostEqual(year.net_ppe, 420)
        self.assertAlmostEqual(year.invested_capital, 520)
        self.assertAlmostEqual(year.fcff, 55)
        self.assertAlmostEqual(year.nopat - (year.invested_capital - year.opening_invested_capital), year.fcff)
        self.assertAlmostEqual(year.economic_profit, 25)
        self.assertAlmostEqual(year.roic, 0.15)
        self.assertAlmostEqual(year.spread, 0.05)

    def test_loss_has_no_immediate_tax_refund(self):
        drivers = ScenarioDrivers.constant(
            1,
            sales_growth=0,
            operating_margin=-0.10,
            capex_ratio=0,
            da_ratio=0,
            nwc_ratio=0.10,
            wacc=0.10,
        )
        year = project_scenario(self.base, drivers, tax_rate=0.25)[0]
        self.assertEqual(year.ebit, -100)
        self.assertEqual(year.operating_tax, 0)
        self.assertEqual(year.nopat, -100)

    def test_negative_nwc_is_allowed(self):
        drivers = ScenarioDrivers.constant(
            1,
            sales_growth=0,
            operating_margin=0.1,
            capex_ratio=0,
            da_ratio=0,
            nwc_ratio=-0.1,
            wacc=0.1,
        )
        year = project_scenario(self.base, drivers, tax_rate=0.25)[0]
        self.assertEqual(year.nwc, -100)
        self.assertEqual(year.delta_nwc, -200)

    def test_negative_ppe_is_not_silently_clamped(self):
        base = ScenarioBase(revenue=100, invested_capital=101, net_ppe=1, nwc=100)
        drivers = ScenarioDrivers.constant(
            1,
            sales_growth=0,
            operating_margin=0.1,
            capex_ratio=0,
            da_ratio=0.02,
            nwc_ratio=1,
            wacc=0.1,
        )
        with self.assertRaisesRegex(DomainError, "NetPPE"):
            project_scenario(base, drivers, tax_rate=0.25)

    def test_driver_horizons_must_match(self):
        with self.assertRaisesRegex(DomainError, "длина"):
            ScenarioDrivers(
                sales_growth=(0.1, 0.1),
                operating_margin=(0.1,),
                capex_ratio=(0.1, 0.1),
                da_ratio=(0.1, 0.1),
                nwc_ratio=(0.1, 0.1),
                wacc=(0.1, 0.1),
            )


if __name__ == "__main__":
    unittest.main()
