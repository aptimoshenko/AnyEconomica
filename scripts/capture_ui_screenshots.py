"""Capture the redesigned workspace without overwriting previous UI evidence."""
from __future__ import annotations

import os
import csv
import hashlib
import json
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from value_lab.ui.main_window import MainWindow, get_application  # noqa: E402
from value_lab.ui.analysis_model import METRICS, metric_at  # noqa: E402

NAMES = (
    ("overview", "01_company_overview.png"),
    ("performance", "02_revenue_profit.png"),
    ("cashflow", "03_cash_flows.png"),
    ("value", "04_value_creation.png"),
    ("scenarios", "05_scenario_details.png"),
)


def main() -> int:
    exp = ROOT / "experiments" / "003_full_pipeline"
    out = ROOT / "experiments/006_visual_workspace/screenshots"
    out.mkdir(parents=True, exist_ok=True)
    app = get_application([])
    w = MainWindow(on_open=lambda: None)
    w.resize(1400, 900)
    w.show()
    w.open_project_file(exp / "boeing_2005_2024.valuelab.json")
    with (out.parent / "chart_values.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["fiscal_year", "metric_id", "value", "unit", "issues"])
        for row in w.state.diagnostics:
            for key, spec in METRICS.items():
                metric = metric_at(row, key)
                writer.writerow([row.fiscal_year, key, metric.value, spec.unit, "; ".join(i.message for i in metric.issues)])
    source = exp / "boeing_2005_2024.valuelab.json"
    (out.parent / "input_versions.json").write_text(json.dumps({
        "project_path": str(source.relative_to(ROOT)),
        "project_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
        "history_mode": w.state.history_mode,
        "wacc": w.state.wacc,
        "tax_rate": w.state.tax_rate,
        "ui_sha256": {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest()
                      for p in sorted((ROOT / "src/value_lab/ui").glob("*.py"))},
        "note": "chart_values uses raw ratio values; percent display multiplies by 100",
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for route, name in NAMES:
        w.navigate(route)
        app.processEvents()
        if not w.grab().save(str(out / name)):
            raise RuntimeError(f"Не удалось сохранить {name}")
        print("saved", out / name)
    w.navigate("performance")
    w.analysis_page.cards[0].save_png(out.parent / "revenue_export.png")
    w.resize(1024, 768)
    app.processEvents()
    if not w.grab().save(str(out / "06_revenue_profit_1024.png")):
        raise RuntimeError("Не удалось сохранить компактный экран")
    w._inspect_chart_metric("revenue", 2024)
    app.processEvents()
    if not w.source_dock.grab().save(str(out / "07_context_source.png")):
        raise RuntimeError("Не удалось сохранить контекстный источник")
    w.source_dock.hide()
    w.resize(1400, 900)
    w._inspect_chart_metric("revenue", 2024)
    app.processEvents()
    if not w.grab().save(str(out / "08_docked_source.png")):
        raise RuntimeError("Не удалось сохранить закреплённый источник")
    w.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
