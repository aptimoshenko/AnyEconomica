"""Сборка набора Boeing 2005–2024: наблюдения, таблица покрытия, сводка (experiments/002_boeing_dataset)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from value_lab.infrastructure.boeing_importer import CORE_METRICS, import_boeing_corpus  # noqa: E402

OUT = ROOT / "experiments" / "002_boeing_dataset"
PDF_CHECK = {
    2005: ("revenue", "net_income", "total_assets", "cfo", "capex"),
    2014: ("revenue", "net_income", "total_assets", "cfo", "capex"),
    2024: ("revenue", "net_income", "total_assets", "cfo", "capex"),
}


def main() -> int:
    bundle = import_boeing_corpus(ROOT / "data/raw/boeing/Отчеты Боинг Метт")
    OUT.mkdir(parents=True, exist_ok=True)
    obs = [o.to_dict() for o in bundle.observations]
    (OUT / "boeing_observations.json").write_text(json.dumps({
        "company_id": "BA", "mapping_version": bundle.mapping_version, "count": len(obs),
        "core_metrics": list(CORE_METRICS), "observations": obs,
    }, ensure_ascii=False, indent=1), encoding="utf-8")
    cov = [c.to_dict() for c in bundle.coverage]
    (OUT / "coverage_table.json").write_text(json.dumps(cov, ensure_ascii=False, indent=1), encoding="utf-8")

    lines = ["# Покрытие отчётности Boeing 2005–2024", "",
             f"Версия сопоставления: `{bundle.mapping_version}`. Наблюдений: {len(obs)}. Единицы: USD million.", "",
             "## Таблица покрытия", "",
             "| Год | Подан | IS | BS | CF | Годы IS | Годы BS | Годы CF | Баланс Δ | Баланс | Денежный мост Δ | Мост | Пропущено |",
             "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for c in bundle.coverage:
        rng = lambda t: f"{t[0]}–{t[-1]}" if t else "—"
        lines.append(f"| {c.report_year} | {c.filing_date} | {c.is_source} | {c.bs_source} | {c.cf_source} | "
                     f"{rng(c.years_covered_is)} | {rng(c.years_covered_bs)} | {rng(c.years_covered_cf)} | "
                     f"{c.balance_sheet_diff} | {'OK' if c.balance_sheet_ok else 'FAIL'} | {c.cash_bridge_diff} | "
                     f"{'OK' if c.cash_bridge_ok else 'FAIL'} | {', '.join(c.missing_core_metrics) or '—'} |")
    lines += ["", "Допуски: баланс ≤ 1.0, денежный мост ≤ 2.0 (млн USD). Пустая строка эффекта курса принимается за 0 с пометкой в issues.", "",
              "## Ручная верификация с PDF (2005, 2014, 2024)", "",
              "Значения отчётного года, сверенные ведущим агентом с PDF форм 10-K и совпавшие с импортом из XLS/HTML.", "",
              "| Год | Показатель | Значение | Источник | Лист/таблица | Строка |", "|---|---|---|---|---|---|"]
    for y, metrics in PDF_CHECK.items():
        for m in metrics:
            o = next(o for o in bundle.observations if o.report_year == y and o.fiscal_year == y and o.metric_id == m)
            lines.append(f"| {y} | {m} | {o.value:,.0f} | {Path(o.source_relative_path).name} | {o.sheet_or_table} | {o.row_index} |")
    restated = [o for o in bundle.observations if o.restatement_status == "restated"]
    lines += ["", "## Пересмотры", "",
              f"Наблюдений со статусом `restated`: {len(restated)}. Пример: выручка 2016 и 2017 пересчитана в отчёте 2018 (ASC 606).", ""]
    for y in (2016, 2017):
        vs = [(o.report_year, o.value, o.restatement_status) for o in bundle.observations
              if o.metric_id == "revenue" and o.fiscal_year == y]
        lines.append(f"- revenue {y}: " + "; ".join(f"отчёт {r}: {v:,.0f} ({s})" for r, v, s in vs))
    issues = [(c.report_year, i.code, i.message) for c in bundle.coverage for i in c.issues]
    lines += ["", "## Замечания", ""] + ([f"- {y}: {code} — {msg}" for y, code, msg in issues] or ["- нет"])
    (OUT / "coverage_summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"observations={len(obs)} reports={len(cov)} failures="
          f"{sum(1 for c in bundle.coverage if not (c.balance_sheet_ok and c.cash_bridge_ok) or c.missing_core_metrics)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
