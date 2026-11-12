"""Regression tests for shared charts, forecast availability and project provenance."""

import dataclasses
import json
import tempfile
import unittest
from pathlib import Path

from value_lab.domain.observations import Observation
from value_lab.domain.forecasting import run_expanding_backtest
from value_lab.application.services import load_workspace_project, workspace_to_project_payload, workspace_from_project_payload
from value_lab.application.visuals import forecast_chart, scenario_chart, bridge_chart
from value_lab.application.visual_report import report_specs, export_visual_report
from value_lab.application.scenario_tools import replace_scenario

PROJECT = Path(__file__).resolve().parents[1] / "experiments/003_full_pipeline/boeing_2005_2024.valuelab.json"


def observation(year, value, filing=None):
    date = filing or f"{year + 1}-02-10"
    return Observation(company_id="test", metric_id="revenue", fiscal_year=year, value=value,
        filing_date=date, available_at=date, report_year=int(date[:4]) - 1,
        vintage_id=date, restatement_status="initial" if filing is None else "restated", statement_type="IS",
        source_relative_path="synthetic.xls", source_sha256="0" * 64, sheet_or_table="synthetic")


class AvailabilityTests(unittest.TestCase):
    def test_future_revision_does_not_change_past_predictions_in_latest_mode(self):
        rows = tuple(observation(y, 10 + 2 * (y - 2000)) for y in range(2000, 2014))
        before = run_expanding_backtest(rows, metric_id="revenue", history_mode="latest")
        after = run_expanding_backtest((*rows, observation(2007, 1e9, "2020-02-10")), metric_id="revenue", history_mode="latest")
        self.assertEqual([(f.naive_pred, f.drift_pred, f.ses_pred) for f in before.folds], [(f.naive_pred, f.drift_pred, f.ses_pred) for f in after.folds])

    def test_any_zero_training_scale_makes_mase_unavailable(self):
        rows = tuple(observation(y, 1 if y < 2008 else y - 2006) for y in range(2000, 2012))
        summary = run_expanding_backtest(rows, metric_id="revenue")
        self.assertTrue(summary.folds)
        self.assertIsNone(summary.model_metrics["naive"].mase.value)

    def test_training_gaps_are_not_silently_compressed(self):
        rows = tuple(observation(y, y) for y in range(2000, 2015) if y != 2003)
        summary = run_expanding_backtest(rows, metric_id="revenue")
        self.assertFalse(summary.folds)


class VisualContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls): cls.state = load_workspace_project(PROJECT)

    def test_specs_are_unique_and_cover_all_sections(self):
        specs = report_specs(self.state)
        self.assertEqual(len(specs), len({s.chart_id for s in specs}))
        self.assertEqual(sum(s.chart_id.startswith("history_") for s in specs), 23)
        self.assertTrue(any(s.chart_type == "waterfall" for s in specs))
        self.assertTrue(any(s.chart_type == "heatmap" for s in specs))
        self.assertTrue(any(s.chart_id.startswith("backtest_") for s in specs))

    def test_scenario_series_equal_domain_dto_exactly(self):
        spec = scenario_chart(self.state, "fcff")
        for series, bundle in zip(spec.series, self.state.scenario_bundles):
            self.assertEqual([y for _, y in series.points], [y.fcff for y in bundle.years])
        bridge = bridge_chart(self.state.scenario_bundles[0])
        values = [value for _, value in bridge.series[0].points]
        self.assertAlmostEqual(sum(values[:-1]), values[-1])

    def test_future_forecast_has_separate_history_and_models(self):
        spec = forecast_chart(self.state, "revenue", 3)
        self.assertEqual(len(spec.series), 4)
        self.assertEqual(spec.series[0].points[-1][0], 2024)
        self.assertTrue(all(s.points[-1][0] == 2027 for s in spec.series[1:]))

    def test_project_keeps_synthetic_flag_policy_and_origin_version(self):
        policy = dataclasses.replace(self.state.ic_policy, include_goodwill=False, policy_id="test_policy_v1")
        state = dataclasses.replace(self.state, synthetic=True, ic_policy=policy)
        restored = workspace_from_project_payload(workspace_to_project_payload(state))
        self.assertTrue(restored.synthetic)
        self.assertEqual(restored.ic_policy, policy)
        self.assertEqual(restored.extra_fields.get("origin_code_version"), "0.2.0")

    def test_horizon_edits_keep_comparisons_aligned(self):
        definition = dataclasses.replace(self.state.scenario_defs[0], horizon=3)
        resized = replace_scenario(self.state, 0, definition)
        self.assertTrue(all(d.horizon == 3 and len(d.wacc) == 3 for d in resized))

    def test_html_report_escapes_comment_and_has_no_ui_dependency(self):
        state = dataclasses.replace(self.state, analyst_comment='<script>alert("x")</script>')
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "report.html"
            files = export_visual_report(path, state, sections=(), render=False)
            content = path.read_text()
            self.assertNotIn("<script>", content)
            self.assertIn("&lt;script&gt;", content)
            self.assertIn("Сводная таблица", content)
            self.assertTrue(all(p.is_file() for p in files.values()))

    def test_shared_heatmap_labels_have_readable_contrast(self):
        from value_lab.application.visuals import heatmap_color
        def luminance(color):
            rgb = [int(color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
            linear = [v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4 for v in rgb]
            return sum(v * w for v, w in zip(linear, (.2126, .7152, .0722)))
        for i in range(101):
            fill, text = heatmap_color(i / 100)
            a, b = sorted((luminance(fill), luminance(text)))
            self.assertGreaterEqual((b + .05) / (a + .05), 4.5)

    def test_disabled_tv_does_not_leave_finite_cost_in_grid(self):
        payload = workspace_to_project_payload(self.state)
        payload["scenarios"][0]["terminal_enabled"] = False
        restored = workspace_from_project_payload(payload)
        self.assertTrue(all(c.value_operations.value is None for row in restored.sensitivity_grid.cells for c in row))

    def test_report_period_and_sections_are_explicit(self):
        with tempfile.TemporaryDirectory() as tmp:
            files = export_visual_report(Path(tmp) / "report.html", self.state, sections=(), render=False, period=(2020, 2024))
            metadata = json.loads(files["metadata"].read_text())
            self.assertEqual(metadata["display_period"], [2020, 2024])
            self.assertEqual(metadata["sections"], [])
            self.assertNotIn("Сценарные оценки", files["report"].read_text())

    def test_empty_dataset_does_not_fabricate_boeing_scenario_values(self):
        from value_lab.application.services import build_workspace_state
        state = build_workspace_state(observations=())
        self.assertFalse(state.scenario_bundles)
        self.assertFalse(state.diagnostics)
        self.assertIn("Нет доступного базового года", state.extra_fields["scenario_unavailable_reason"])

    def test_nonpositive_capital_is_not_replaced_by_positive_assets(self):
        from value_lab.application.services import _extract_scenario_base_and_bridge
        row = dataclasses.replace(self.state.diagnostics[-1], invested_capital_end=dataclasses.replace(self.state.diagnostics[-1].invested_capital_end, value=-100))
        base, _ = _extract_scenario_base_and_bridge((row,), self.state.selected_observations, row.fiscal_year, self.state.ic_policy)
        self.assertEqual(base.invested_capital, -100)

    def test_report_discloses_bridge_claim_simplification_and_negative_nci(self):
        with tempfile.TemporaryDirectory() as tmp:
            files = export_visual_report(Path(tmp) / "report.html", self.state, sections=("scenarios",), render=False)
            content = files["report"].read_text(encoding="utf-8")
            self.assertIn("не как фактический ноль отчётности", content)
            self.assertIn("доля меньшинства (NCI) 2024", content)
            self.assertIn("не создают автоматического актива", bridge_chart(self.state.scenario_bundles[0]).note)

    def test_policy_support_notes_only_for_deviations(self):
        from value_lab.application.visuals import policy_support_notes
        from value_lab.domain.diagnostics import InvestedCapitalPolicy
        self.assertEqual(policy_support_notes(InvestedCapitalPolicy()), ())
        flag_notes = " ".join(policy_support_notes(InvestedCapitalPolicy(capitalize_rd=True)))
        self.assertIn("capitalize_rd=True не реализован", flag_notes)
        self.assertIn("полной EVA", flag_notes)
        deviation = " ".join(policy_support_notes(InvestedCapitalPolicy(policy_id="manual_v1", include_goodwill=False)))
        self.assertIn("методическая верификация", deviation)
        self.assertIn("boeing_ic_operating_v1", deviation)

    def test_report_method_section_carries_policy_boundary(self):
        from value_lab.domain.diagnostics import InvestedCapitalPolicy
        state = dataclasses.replace(self.state, ic_policy=InvestedCapitalPolicy(policy_id="manual_rd", capitalize_rd=True))
        with tempfile.TemporaryDirectory() as tmp:
            files = export_visual_report(Path(tmp) / "report.md", state, sections=(), render=False)
            content = files["report"].read_text(encoding="utf-8")
            self.assertIn("Граница политики: capitalize_rd=True не реализован", content)
            self.assertIn("методическая верификация", content)

    def test_bridge_claim_notes_follow_real_base_year_observations(self):
        from value_lab.application.visuals import bridge_claim_notes
        notes = " ".join(bridge_claim_notes(self.state))
        self.assertIn("доля меньшинства (NCI) 2024", notes)
        self.assertIn("автоматический актив не создаётся", notes)
        self.assertNotIn("пенсионные обязательства 2024", notes)
