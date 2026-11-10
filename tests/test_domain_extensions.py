"""Тесты расширенного доменного ядра: наблюдения, диагностика, терминальный год, Equity Bridge, чувствительность и SES/backtest."""

from __future__ import annotations

import unittest

from value_lab.domain import (
    DomainError,
    EquityBridgeInputs,
    InvestedCapitalPolicy,
    Observation,
    ScenarioBase,
    ScenarioDrivers,
    TerminalYearConfig,
    compute_equity_bridge,
    compute_error_metrics,
    compute_historical_diagnostics,
    compute_terminal_year,
    compute_wacc_growth_sensitivity,
    evaluate_scenario_bundle,
    project_scenario,
    run_expanding_backtest,
    select_history,
    ses_forecast,
)


def _make_obs(
    metric_id: str,
    fiscal_year: int,
    value: float | None,
    *,
    report_year: int | None = None,
    filing_date: str | None = None,
    stmt: str = "IS",
) -> Observation:
    rep_yr = report_year if report_year is not None else fiscal_year
    f_date = filing_date if filing_date is not None else f"{rep_yr + 1}-02-10"
    return Observation(
        company_id="boeing",
        metric_id=metric_id,
        fiscal_year=fiscal_year,
        value=value,
        filing_date=f_date,
        available_at=f_date,
        report_year=rep_yr,
        vintage_id=f"10K_{rep_yr}",
        restatement_status="initial" if rep_yr == fiscal_year else "comparative",
        statement_type=stmt,
        source_relative_path=f"data/raw/boeing/{rep_yr}/{rep_yr}.xls",
        source_sha256="0" * 64,
        sheet_or_table="TEST",
    )


class ObservationAndHistoryTests(unittest.TestCase):
    def test_select_history_latest_vs_as_of_and_cutoff(self) -> None:
        obs_initial = _make_obs("revenue", 2016, 94571.0, report_year=2016, filing_date="2017-02-08")
        obs_restated = _make_obs("revenue", 2016, 93496.0, report_year=2018, filing_date="2019-02-08")
        dataset = [obs_initial, obs_restated]

        latest = select_history(dataset, mode="latest")
        self.assertEqual(latest[("revenue", 2016)].value, 93496.0)

        as_of_initial = select_history(dataset, mode="as_of")
        self.assertEqual(as_of_initial[("revenue", 2016)].value, 94571.0)

        # На дату 2017-12-31 отчёт 2018 года (поданный в феврале 2019) ещё не существует
        cutoff_2017 = select_history(dataset, mode="as_of", cutoff_date="2017-12-31")
        self.assertEqual(cutoff_2017[("revenue", 2016)].value, 94571.0)

        # На дату 2016-12-31 даже первоначальный отчёт за 2016 год (поданный 2017-02-08) ещё не опубликован
        cutoff_2016 = select_history(dataset, mode="as_of", cutoff_date="2016-12-31")
        self.assertNotIn(("revenue", 2016), cutoff_2016)

    def test_observation_round_trip_dict(self) -> None:
        obs = _make_obs("ebit", 2024, -10707.0, report_year=2024, filing_date="2025-02-03")
        restored = Observation.from_dict(obs.to_dict())
        self.assertEqual(obs, restored)


class DiagnosticsAndIcBridgeTests(unittest.TestCase):
    def test_two_year_historical_diagnostics_and_ic_bridge(self) -> None:
        # Год 2020 и 2021 (синтетический пример)
        obs_list = [
            _make_obs("revenue", 2020, 1000.0),
            _make_obs("ebit", 2020, 100.0),
            _make_obs("net_income", 2020, 70.0),
            _make_obs("current_assets", 2020, 500.0, stmt="BS"),
            _make_obs("cash_and_equivalents", 2020, 100.0, stmt="BS"),
            _make_obs("short_term_investments", 2020, 50.0, stmt="BS"),
            _make_obs("current_liabilities", 2020, 300.0, stmt="BS"),
            _make_obs("short_term_debt", 2020, 50.0, stmt="BS"),
            _make_obs("long_term_debt", 2020, 200.0, stmt="BS"),
            _make_obs("ppe_net", 2020, 400.0, stmt="BS"),
            _make_obs("goodwill", 2020, 50.0, stmt="BS"),
            _make_obs("intangibles_net", 2020, 50.0, stmt="BS"),
            _make_obs("total_equity", 2020, 500.0, stmt="BS"),
            _make_obs("cfo", 2020, 120.0, stmt="CF"),
            _make_obs("capex", 2020, -40.0, stmt="CF"),
            _make_obs("depreciation_amortization", 2020, 30.0, stmt="CF"),
            # 2021
            _make_obs("revenue", 2021, 1100.0),
            _make_obs("ebit", 2021, 120.0),
            _make_obs("net_income", 2021, 85.0),
            _make_obs("current_assets", 2021, 550.0, stmt="BS"),
            _make_obs("cash_and_equivalents", 2021, 120.0, stmt="BS"),
            _make_obs("short_term_investments", 2021, 30.0, stmt="BS"),
            _make_obs("current_liabilities", 2021, 320.0, stmt="BS"),
            _make_obs("short_term_debt", 2021, 40.0, stmt="BS"),
            _make_obs("long_term_debt", 2021, 210.0, stmt="BS"),
            _make_obs("ppe_net", 2021, 430.0, stmt="BS"),
            _make_obs("goodwill", 2021, 50.0, stmt="BS"),
            _make_obs("intangibles_net", 2021, 40.0, stmt="BS"),
            _make_obs("total_equity", 2021, 540.0, stmt="BS"),
            _make_obs("cfo", 2021, 150.0, stmt="CF"),
            _make_obs("capex", 2021, -60.0, stmt="CF"),
            _make_obs("depreciation_amortization", 2021, 30.0, stmt="CF"),
        ]
        sel = select_history(obs_list, mode="latest")
        rows = compute_historical_diagnostics(sel, wacc=0.10, tax_rate=0.20, policy=InvestedCapitalPolicy())
        self.assertEqual(len(rows), 2)
        r20, r21 = rows[0], rows[1]

        # В 2020 нет начального капитала (2019 отсутствует) -> ROIC и EP = None с объяснением
        self.assertIsNone(r20.roic.value)
        self.assertIsNone(r20.economic_profit.value)
        # Операционный NWC 2020 = (500 - 150) - (300 - 50) = 350 - 250 = 100
        # IC 2020 = 100 + 400 + 100 = 600
        self.assertAlmostEqual(r20.invested_capital_end.value, 600.0)

        # В 2021 начальный капитал = 600.0, NOPAT = 120 * (1 - 0.2) = 96.0
        # ROIC = 96 / 600 = 0.16, EP = 96 - 0.10 * 600 = 36.0
        self.assertAlmostEqual(r21.revenue_growth.value, 0.10)
        self.assertAlmostEqual(r21.invested_capital_begin.value, 600.0)
        self.assertAlmostEqual(r21.nopat.value, 96.0)
        self.assertAlmostEqual(r21.roic.value, 0.16)
        self.assertAlmostEqual(r21.economic_profit.value, 36.0)
        self.assertAlmostEqual(r21.cash_flow_after_capex.value, 90.0)  # 150 - 60


class ValuationBridgeAndSensitivityTests(unittest.TestCase):
    def test_scenario_bundle_dcf_and_ep_reconcile_exactly(self) -> None:
        base = ScenarioBase(revenue=1000.0, invested_capital=500.0, net_ppe=400.0, nwc=100.0)
        drivers = ScenarioDrivers.constant(
            3,
            sales_growth=0.05,
            operating_margin=0.12,
            capex_ratio=0.04,
            da_ratio=0.03,
            nwc_ratio=0.10,
            wacc=0.10,
        )
        t_cfg = TerminalYearConfig(terminal_growth=0.02, terminal_wacc=0.10, terminal_roic=0.12, enabled=True)
        bridge = EquityBridgeInputs(
            non_operating_cash=100.0,
            total_debt=250.0,
            pension_and_postretirement_claims=50.0,
            cash_excluded_from_operating_ic=True,
        )
        bundle = evaluate_scenario_bundle(
            scenario_id="base",
            name="Базовый",
            description="Тест сверки DCF и EP",
            base=base,
            drivers=drivers,
            tax_rate=0.20,
            terminal_config=t_cfg,
            bridge_inputs=bridge,
        )
        self.assertIsNotNone(bundle.dcf.value_operations)
        self.assertIsNotNone(bundle.ep_valuation)
        self.assertAlmostEqual(bundle.dcf.value_operations, bundle.ep_valuation, places=6)
        self.assertAlmostEqual(bundle.dcf_ep_reconciliation_diff, 0.0, places=6)
        self.assertAlmostEqual(
            bundle.equity_bridge.equity_value.value,
            bundle.dcf.value_operations + 100.0 - 250.0 - 50.0,
            places=6,
        )

    def test_cash_included_in_ic_is_not_double_counted_in_equity_bridge(self) -> None:
        bridge = EquityBridgeInputs(
            non_operating_cash=100.0,
            total_debt=200.0,
            cash_excluded_from_operating_ic=False,
        )
        res = compute_equity_bridge(1000.0, bridge)
        self.assertAlmostEqual(res.equity_value.value, 800.0)
        self.assertTrue(any(i.code == "cash_omitted_to_avoid_double_counting" for i in res.issues))

    def test_sensitivity_grid_handles_wacc_le_growth_as_na(self) -> None:
        base = ScenarioBase(revenue=1000.0, invested_capital=500.0, net_ppe=400.0, nwc=100.0)
        drivers = ScenarioDrivers.constant(
            2,
            sales_growth=0.04,
            operating_margin=0.10,
            capex_ratio=0.03,
            da_ratio=0.03,
            nwc_ratio=0.10,
            wacc=0.08,
        )
        grid = compute_wacc_growth_sensitivity(
            base,
            drivers,
            tax_rate=0.20,
            wacc_grid=[0.03, 0.08],
            growth_grid=[0.02, 0.03],
            terminal_roic=0.10,
        )
        # (wacc=0.03, g=0.03) -> недопустимо (WACC <= g)
        cell_invalid = grid.cells[0][1]
        self.assertIsNone(cell_invalid.value_operations.value)
        self.assertEqual(cell_invalid.value_operations.issues[0].code, "invalid_terminal_spread")
        # (wacc=0.08, g=0.02) -> допустимо
        cell_valid = grid.cells[1][0]
        self.assertIsNotNone(cell_valid.value_operations.value)


class ForecastingAndBacktestTests(unittest.TestCase):
    def test_ses_forecast_and_zero_scale_mase(self) -> None:
        fit = ses_forecast([10.0, 12.0, 11.0, 13.0, 12.5], horizon=2)
        self.assertEqual(len(fit.forecasts), 2)
        self.assertEqual(fit.forecasts[0], fit.forecasts[1])
        self.assertTrue(0.0 < fit.alpha < 1.0)

        # При постоянном обучающем ряде масштаб наивной ошибки равен 0 -> MASE = None с причиной
        metrics = compute_error_metrics([10.0], [10.0], [0.0, 0.0, 0.0])
        self.assertEqual(metrics.mae.value, 0.0)
        self.assertIsNone(metrics.mase.value)
        self.assertEqual(metrics.mase.issues[0].code, "zero_naive_scale")

    def test_expanding_backtest_respects_cutoff_and_min_train(self) -> None:
        obs = [_make_obs("revenue", 2005 + i, 50000.0 + i * 2000.0) for i in range(12)]
        summary_h1 = run_expanding_backtest(obs, metric_id="revenue", horizon=1, min_train_size=8, history_mode="as_of")
        self.assertEqual(len(summary_h1.folds), 4)  # origins: 2012, 2013, 2014, 2015
        for m_name in ("naive", "drift", "ses"):
            self.assertEqual(summary_h1.model_metrics[m_name].n_evaluated, 4)
            self.assertIsNotNone(summary_h1.model_metrics[m_name].mae.value)


if __name__ == "__main__":
    unittest.main()
