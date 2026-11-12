"""Integration gates for the completed visual UX and background operations."""

import dataclasses
import json
import os
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
try:
    from PySide6.QtCore import QTimer, Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication
    HAS_QT = True
except ImportError:
    HAS_QT = False

ROOT = Path(__file__).resolve().parents[1]
PROJECT = ROOT / "experiments/003_full_pipeline/boeing_2005_2024.valuelab.json"


@unittest.skipUnless(HAS_QT, "Qt runtime unavailable")
class CompletedWorkflowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from value_lab.ui.main_window import get_application
        cls.app = get_application([])

    def setUp(self):
        from value_lab.ui.main_window import MainWindow
        self.w = MainWindow(on_open=lambda: None)
        self.w.open_project_file(PROJECT); self.w.show(); self.app.processEvents()

    def tearDown(self):
        from conftest import drain_deferred_deletions

        self.wait_idle()
        self.w.close()
        self.w.deleteLater()
        drain_deferred_deletions(self.app)

    def wait_idle(self):
        deadline = time.monotonic() + 10
        while self.w.busy and time.monotonic() < deadline: QTest.qWait(20)
        self.assertFalse(self.w.busy)

    def test_all_new_routes_fit_laptop_and_render(self):
        for route in ("scenarios", "scenario_charts", "valuation", "sensitivity", "growth", "forecast_view", "backtest"):
            with self.subTest(route=route):
                self.w.navigate(route); self.w.resize(1024, 768)
                self.app.processEvents(); self.app.processEvents()
                self.assertLessEqual(self.w.width(), 1024); self.assertLessEqual(self.w.height(), 768)
                self.assertFalse(self.w.grab().isNull())

    def test_driver_apply_updates_real_domain_and_keeps_common_horizon(self):
        w = self.w; editor = w.scenario_editor
        before = w.state.scenario_bundles[0].years[0].nopat
        editor.inputs["operating_margin"].setValue(editor.inputs["operating_margin"].value() + 1)
        editor.horizon_spin.setValue(3)
        editor.apply_button.click(); self.wait_idle()
        self.assertNotEqual(w.state.scenario_bundles[0].years[0].nopat, before)
        self.assertTrue(all(d.horizon == 3 for d in w.state.scenario_defs))
        self.assertTrue(all(abs(b.dcf_ep_reconciliation_diff or 0) < 1e-6 for b in w.state.scenario_bundles))
        self.assertEqual(editor.chart_card.spec.series[0].points[-1][0], 2027)

    def test_base_year_changes_inputs_and_labels_together(self):
        editor = self.w.scenario_editor
        editor.base_year_combo.setCurrentIndex(editor.base_year_combo.findData(2018))
        editor.apply_button.click(); self.wait_idle()
        self.assertTrue(all(d.base_year == 2018 for d in self.w.state.scenario_defs))
        self.assertEqual(editor.chart_card.spec.series[0].points[0][0], 2019)
        self.assertAlmostEqual(self.w.state.scenario_bundles[0].base.revenue, next(r.revenue.value for r in self.w.state.diagnostics if r.fiscal_year == 2018))

    def test_failed_scenario_keeps_last_valid_state(self):
        before = self.w.state
        candidate = dataclasses.replace(before.scenario_defs[0], da_ratio=(100.,) * 5)
        with patch("value_lab.ui.main_window.QMessageBox.critical") as error:
            self.w._apply_definition(0, candidate); self.wait_idle()
            self.assertTrue(error.called)
        self.assertIs(self.w.state, before)

    def test_background_job_keeps_event_loop_and_returns_on_gui_thread(self):
        pulses, result, threads = [], [], []
        main_thread = threading.get_ident()
        timer = QTimer(); timer.setInterval(10); timer.timeout.connect(lambda: pulses.append(1)); timer.start()
        def work():
            threads.append(threading.get_ident()); time.sleep(.15); return 42
        self.w._run_job(work, lambda value: result.append((value, threading.get_ident())), "Test job")
        self.wait_idle(); timer.stop()
        self.assertGreater(len(pulses), 3)
        self.assertNotEqual(threads[0], main_thread)
        self.assertEqual(result, [(42, main_thread)])

    def test_sensitivity_keyboard_and_invalid_cells(self):
        w = self.w; w.navigate("sensitivity")
        page = w.valuation_page
        page.wacc_center.setValue(2); page.growth_center.setValue(3); page._refresh()
        self.assertTrue(any(c.value_operations.value is None for row in page.grid.cells for c in row))
        page.card.plot.setFocus(); QTest.keyClick(page.card.plot, Qt.Key.Key_Right)
        self.assertIn("WACC", page.cell_info.text())
        self.assertIn("N/A", page.cell_info.text())

    def test_period_filter_does_not_change_financial_state(self):
        w = self.w; original = w.state
        w.navigate("performance")
        page = w.analysis_page
        page.start_year_combo.setCurrentIndex(page.start_year_combo.findData(2020))
        self.assertEqual(page.cards[0].chart.points[0][0], 2020)
        self.assertIs(w.state, original)

    def test_render_all_chart_types_and_shared_report_spec(self):
        from value_lab.application.visuals import scenario_chart, bridge_chart, sensitivity_chart, growth_chart, model_error_chart
        from value_lab.application.visual_report import render_spec_png, export_visual_report
        specs = (scenario_chart(self.w.state), bridge_chart(self.w.state.scenario_bundles[0]), sensitivity_chart(self.w.state.sensitivity_grid), growth_chart(self.w.state), model_error_chart(self.w.state, "revenue"))
        with tempfile.TemporaryDirectory() as tmp:
            for i, spec in enumerate(specs):
                path = Path(tmp) / f"{i}.png"; render_spec_png(spec, path)
                self.assertTrue(path.read_bytes().startswith(b"\x89PNG"))
            files = export_visual_report(Path(tmp) / "report.html", self.w.state, render=False)
            encoded = json.loads(files["chart_specs"].read_text())
            self.assertEqual(next(x for x in encoded if x["chart_id"] == specs[0].chart_id)["series"][0]["points"], [list(p) for p in specs[0].series[0].points])

    def test_empty_project_survives_every_route_without_zero_fallback(self):
        from value_lab.application.services import build_workspace_state
        from value_lab.application.visual_report import export_visual_report
        self.w.load_workspace(build_workspace_state(observations=()))
        self.app.processEvents()
        routes = ("overview", "performance", "cashflow", "capital", "liquidity", "value", "diagnostics",
                  "scenarios", "scenario_charts", "valuation", "sensitivity", "growth",
                  "forecast_view", "backtest", "backtest_details", "scenario_details", "sources")
        for route in routes:
            with self.subTest(route=route):
                self.w.navigate(route); self.app.processEvents(); self.app.processEvents()
        state = self.w.state
        self.assertFalse(state.scenario_bundles)
        reason = state.extra_fields["scenario_unavailable_reason"]
        self.assertIn("Нет доступного базового года", reason)
        self.w.navigate("scenarios"); self.app.processEvents()
        self.assertEqual(self.w.scenario_editor.chart_card.spec.chart_id, "scenario_unavailable")
        self.assertIn("базового года", self.w.scenario_editor.summary_label.text())
        self.assertEqual(self.w.scenarios_summary_table.columnCount(), 0)
        self.w.valuation_page.show_mode("growth"); self.app.processEvents()
        self.assertEqual(self.w.valuation_page.card.spec.chart_id, "growth_spread")
        self.assertFalse(self.w.valuation_page.card.spec.series[0].points)
        self.w.valuation_page.show_mode("sensitivity"); self.app.processEvents()
        self.assertEqual(self.w.valuation_page.card.spec.chart_id, "valuation_unavailable")
        with tempfile.TemporaryDirectory() as tmp:
            files = export_visual_report(Path(tmp) / "report.html", state, render=False)
            self.assertIn("Нет доступного базового года", files["report"].read_text(encoding="utf-8"))

    def test_partial_dataset_explains_missing_scenario_inputs_instead_of_zeros(self):
        from value_lab.application.services import build_workspace_state
        from value_lab.domain.observations import Observation

        def row(year):
            date = f"{year + 1}-02-10"
            return Observation(company_id="test", metric_id="revenue", fiscal_year=year, value=100.0 + year,
                filing_date=date, available_at=date, report_year=year, vintage_id=date, restatement_status="initial",
                statement_type="IS", source_relative_path="synthetic.xls", source_sha256="0" * 64, sheet_or_table="synthetic")

        self.w.load_workspace(build_workspace_state(observations=tuple(row(y) for y in range(2005, 2025))))
        self.app.processEvents()
        self.assertFalse(self.w.state.scenario_bundles)
        reason = self.w.state.extra_fields["scenario_unavailable_reason"]
        self.assertIn("Недостаточно данных базового года", reason)
        for name in ("Net PPE", "NWC", "IC"):
            self.assertIn(name, reason)
        self.assertNotIn("66517", reason)
        self.w.navigate("scenarios"); self.app.processEvents()
        self.assertEqual(self.w.scenario_editor.chart_card.spec.chart_id, "scenario_unavailable")
        self.assertIn("Недостаточно данных", self.w.scenario_editor.summary_label.text())

    def test_editor_no_horizontal_overflow_on_required_screens(self):
        from PySide6.QtWidgets import QScrollArea
        for size in ((1400, 900), (1024, 768)):
            with self.subTest(size=size):
                self.w.resize(*size); self.app.processEvents(); self.app.processEvents()
                self.w.navigate("scenarios"); self.app.processEvents(); self.app.processEvents()
                inner = self.w.scenario_editor.findChildren(QScrollArea)
                self.assertTrue(inner)
                for scroll in inner + [self.w.scenario_scroll, self.w.forecast_scroll]:
                    self.assertEqual(scroll.horizontalScrollBar().maximum(), 0)
                self.assertLessEqual(self.w.width(), size[0]); self.assertLessEqual(self.w.height(), size[1])
                self.assertGreaterEqual(self.w.scenario_editor.chart_card.minimumHeight(), 410)
                self.assertGreaterEqual(self.w.scenario_editor.chart_card.plot.minimumHeight(), 250)

    def test_scenario_editor_edit_survives_save_and_reopen(self):
        from value_lab.ui.main_window import MainWindow
        editor = self.w.scenario_editor
        editor.inputs["sales_growth"].setValue(editor.inputs["sales_growth"].value() + 2.0)
        editor.apply_button.click(); self.wait_idle()
        applied = self.w.state.scenario_defs[0].sales_growth
        self.assertAlmostEqual(applied[0], editor.draft.sales_growth[0])
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "edited.valuelab.json"
            self.w.save_project_file(path)
            w2 = MainWindow(on_open=lambda: None); self.addCleanup(w2.close)
            w2.open_project_file(path)
            self.assertEqual(w2.state.scenario_defs[0].sales_growth, applied)
            w2.navigate("scenarios"); self.app.processEvents()
            self.assertAlmostEqual(w2.scenario_editor.inputs["sales_growth"].value(), applied[0] * 100)

    def test_unsupported_capitalize_rd_flag_is_disclosed_not_silent(self):
        from value_lab.domain.diagnostics import InvestedCapitalPolicy
        self.w.load_workspace(dataclasses.replace(self.w.state, ic_policy=InvestedCapitalPolicy(policy_id="manual_rd_policy", capitalize_rd=True)))
        self.app.processEvents()
        text = self.w.ic_policy_label.text()
        self.assertIn("capitalize_rd=True не реализован", text)
        self.assertIn("полной EVA", text)
        self.assertIn("методическая верификация", text)
        self.w.load_workspace(dataclasses.replace(self.w.state, ic_policy=InvestedCapitalPolicy()))
        self.app.processEvents()
        self.assertNotIn("capitalize_rd", self.w.ic_policy_label.text())

    def test_bridge_claim_simplification_visible_in_valuation_ui(self):
        self.w.navigate("valuation"); self.app.processEvents()
        summary = self.w.valuation_page.summary.text()
        self.assertIn("не как фактический ноль отчётности", summary)
        self.assertIn("доля меньшинства (NCI) 2024", summary)
        self.assertIn("не создают автоматического актива", self.w.valuation_page.card.note.text())
        header = self.w.scenarios_summary_table.verticalHeaderItem(8)
        self.assertIsNotNone(header)
        self.assertIn("не как фактический ноль", header.toolTip())
