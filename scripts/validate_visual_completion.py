"""Capture final visual workflows and optionally export a reproducible report bundle."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))


def empty_smoke(out, app):
    """0-data project: every route must render an explained empty state, never invented numbers."""
    from value_lab.ui.main_window import MainWindow
    from value_lab.application.services import build_workspace_state
    from value_lab.application.visual_report import export_visual_report
    state = build_workspace_state(observations=())
    assert not state.scenario_bundles and state.extra_fields.get("scenario_unavailable_reason"), "empty base must not fabricate scenarios"
    window = MainWindow(on_open=lambda: None)
    window.load_workspace(state)
    window.resize(1400, 900); window.show()
    pictures = out / "screenshots"
    for route in ("overview", "scenarios", "valuation", "growth", "forecast_view", "backtest"):
        window.navigate(route); app.processEvents(); app.processEvents()
        if window.grab().isNull(): raise RuntimeError(f"empty route {route} produced a null frame")
    window.navigate("scenarios"); app.processEvents()
    if not window.grab().save(str(pictures / "empty_scenarios_1400.png")): raise RuntimeError("empty screenshot")
    files = export_visual_report(out / "empty" / "report.html", state, render=False)
    assert "Нет доступного базового года" in files["report"].read_text(encoding="utf-8")
    window.close()
    return {"routes": 6, "report_contains_reason": True}


def notes_sources(window):
    """Provenance of the numbers behind the explicit bridge simplification notes."""
    from value_lab.application.visuals import OPTIONAL_CLAIM_SIMPLIFICATION, bridge_claim_notes, policy_support_notes
    state = window.state
    base_year = state.scenario_defs[0].base_year if state.scenario_defs else None
    claims = {}
    for metric_id in ("noncontrolling_interest", "pension_liability", "retiree_health_care"):
        observation = state.selected_observations.get((metric_id, base_year)) if base_year else None
        claims[metric_id] = None if observation is None else {
            "value": observation.value, "unit": observation.unit, "scale": observation.scale,
            "source_relative_path": observation.source_relative_path, "source_sha256": observation.source_sha256,
            "row_index": observation.row_index, "col_index": observation.col_index,
            "original_label": observation.original_label, "filing_date": observation.filing_date,
            "available_at": observation.available_at, "vintage_id": observation.vintage_id,
        }
    return {
        "base_year": base_year,
        "simplification": OPTIONAL_CLAIM_SIMPLIFICATION,
        "note": "presentation-only; services._extract_scenario_base_and_bridge max(0) не изменялся",
        "observations_for_base_year": claims,
        "dynamic_notes": list(bridge_claim_notes(state)),
        "policy_notes": list(policy_support_notes(state.ic_policy)),
    }


def main():
    from value_lab.ui.main_window import MainWindow, get_application
    from value_lab.application.visual_report import export_visual_report
    from value_lab.application.services import save_workspace_project
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=ROOT / "experiments/007_visual_completion")
    parser.add_argument("--report", action="store_true")
    parser.add_argument("--empty-smoke", action="store_true", dest="empty_smoke")
    args = parser.parse_args()
    out = args.output; pictures = out / "screenshots"; pictures.mkdir(parents=True, exist_ok=True)
    source = ROOT / "experiments/003_full_pipeline/boeing_2005_2024.valuelab.json"
    app = get_application([]); window = MainWindow(on_open=lambda: None)
    window.open_project_file(source); window.resize(1400, 900); window.show()
    for route in ("overview", "performance", "scenarios", "scenario_charts", "valuation", "sensitivity", "growth", "forecast_view", "backtest"):
        window.navigate(route); app.processEvents(); app.processEvents()
        if not window.grab().save(str(pictures / f"{route}_1400.png")): raise RuntimeError(route)
    page = window.forecast_page
    page.view_combo.setCurrentIndex(page.view_combo.findData("mae")); app.processEvents()
    window.grab().save(str(pictures / "model_errors_1400.png"))
    for route in ("scenarios", "valuation", "forecast_view", "backtest", "performance"):
        window.navigate(route); window.resize(1024, 768); app.processEvents(); app.processEvents()
        if window.width() > 1024 or window.height() > 768:
            raise AssertionError(f"{route}: actual size {window.width()}x{window.height()}")
        if not window.grab().save(str(pictures / f"{route}_1024.png")): raise RuntimeError(route)
    save_workspace_project(out / "boeing_visual_v030.valuelab.json", window.state)
    (out / "notes_sources.json").write_text(json.dumps(notes_sources(window), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if args.report:
        files = export_visual_report(out / "report.html", window.state)
        print("HTML report files:", len(files))
        bundle = window.export_bundle(out / "bundle")
        print("Bundle files:", len(bundle))
    if args.empty_smoke:
        result = empty_smoke(out, app)
        print("Empty smoke:", result)
    inputs = {"source_project": str(source.relative_to(ROOT)), "source_sha256": hashlib.sha256(source.read_bytes()).hexdigest(), "code_sha256": {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted((ROOT / "src/value_lab").rglob("*.py"))}, "runtime_version": window.state.code_version, "original_version": window.state.extra_fields.get("origin_code_version"), "backtest_modes": sorted({s.history_mode for s in window.state.backtest_h1.values()})}
    (out / "input_versions.json").write_text(json.dumps(inputs, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    window.close()
    print("Saved screenshots and recomputed project:", out)


if __name__ == "__main__": main()
