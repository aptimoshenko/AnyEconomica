"""Генерирует 5 PNG-снимков вкладок Value Lab (offscreen, 1400x900)."""
from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from value_lab.ui.main_window import MainWindow, get_application  # noqa: E402

NAMES = (
    "tab_01_coverage_and_provenance.png",
    "tab_02_historical_diagnostics_ic.png",
    "tab_03_scenarios_valuation_sensitivity.png",
    "tab_04_forecasting_backtest.png",
    "tab_05_charts_and_report.png",
)


def main() -> int:
    exp = ROOT / "experiments" / "003_full_pipeline"
    out = exp / "screenshots"
    out.mkdir(parents=True, exist_ok=True)
    app = get_application([])
    w = MainWindow(on_open=lambda: None)
    w.resize(1400, 900)
    w.show()
    w.open_project_file(exp / "boeing_2005_2024.valuelab.json")
    w.inspect_observation("revenue", 2024)
    for i, name in enumerate(NAMES):
        w.tabs.setCurrentIndex(i)
        app.processEvents()
        if not w.grab().save(str(out / name)):
            raise RuntimeError(f"Не удалось сохранить {name}")
        print("saved", out / name)
    w.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
