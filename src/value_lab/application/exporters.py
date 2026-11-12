"""Экспорт таблиц (CSV), аналитических отчётов (Markdown/JSON) и мультимодальных графиков (PNG) с допущениями."""

from __future__ import annotations

import csv
import json
from pathlib import Path

from value_lab.domain import Metric

from .dto import METRIC_LABELS_RU, ProjectWorkspaceState


def _fmt_num(m: Metric | float | None, decimals: int = 1, is_pct: bool = False) -> str:
    val = m.value if isinstance(m, Metric) else m
    if val is None:
        return "N/A"
    if is_pct:
        return f"{val * 100.0:.{decimals}f}%"
    return f"{val:,.{decimals}f}".replace(",", " ")


def _issues_str(m: Metric) -> str:
    if not m.issues:
        return ""
    return "; ".join(f"[{i.code}] {i.message}" for i in m.issues)


def export_diagnostics_csv(path: Path, state: ProjectWorkspaceState) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    headers = [
        "Год",
        "Выручка ($ млн)",
        "Темп роста выручки",
        "EBIT ($ млн)",
        "Операционная маржа",
        "Чистая прибыль ($ млн)",
        "Чистая маржа",
        "NOPAT ($ млн)",
        "Текущая ликвидность (Current Ratio)",
        "Денежные средства и КФВ ($ млн)",
        "Общий долг ($ млн)",
        "Чистый долг ($ млн)",
        "CFO ($ млн)",
        "CapEx ($ млн)",
        "CashFlowAfterCapEx (CFO - CapEx, $ млн)",
        "FCFF аналитический ($ млн)",
        "Операционный NWC ($ млн)",
        "IC на начало года ($ млн)",
        "IC на конец года ($ млн)",
        "ROIC",
        "Экономическая прибыль EP ($ млн)",
        "Спред (ROIC - WACC)",
        "Предупреждения и причины N/A",
    ]
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(headers)
        for r in state.diagnostics:
            notes = "; ".join(
                filter(
                    None,
                    [
                        _issues_str(r.revenue_growth),
                        _issues_str(r.nopat),
                        _issues_str(r.roic),
                        _issues_str(r.economic_profit),
                    ],
                )
            )
            writer.writerow(
                [
                    r.fiscal_year,
                    _fmt_num(r.revenue),
                    _fmt_num(r.revenue_growth, 2, is_pct=True),
                    _fmt_num(r.ebit),
                    _fmt_num(r.operating_margin, 2, is_pct=True),
                    _fmt_num(r.net_income),
                    _fmt_num(r.net_margin, 2, is_pct=True),
                    _fmt_num(r.nopat),
                    _fmt_num(r.current_ratio, 2),
                    _fmt_num(r.cash_and_st_investments),
                    _fmt_num(r.total_debt),
                    _fmt_num(r.net_debt),
                    _fmt_num(r.cfo),
                    _fmt_num(r.capex),
                    _fmt_num(r.cash_flow_after_capex),
                    _fmt_num(r.fcff_historical),
                    _fmt_num(r.net_working_capital),
                    _fmt_num(r.invested_capital_begin),
                    _fmt_num(r.invested_capital_end),
                    _fmt_num(r.roic, 2, is_pct=True),
                    _fmt_num(r.economic_profit),
                    _fmt_num(r.spread, 2, is_pct=True),
                    notes,
                ]
            )


def export_scenarios_csv(path: Path, state: ProjectWorkspaceState) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    headers = [
        "Сценарий",
        "Год прогноза",
        "Выручка ($ млн)",
        "EBIT ($ млн)",
        "Операционный налог ($ млн)",
        "NOPAT ($ млн)",
        "CapEx ($ млн)",
        "D&A ($ млн)",
        "NWC ($ млн)",
        "ΔNWC ($ млн)",
        "Net PP&E ($ млн)",
        "IC_begin ($ млн)",
        "IC_end ($ млн)",
        "FCFF ($ млн)",
        "EP ($ млн)",
        "ROIC",
        "Спред (ROIC - WACC)",
        "WACC",
    ]
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(headers)
        for b in state.scenario_bundles:
            for y in b.years:
                writer.writerow(
                    [
                        b.name,
                        y.year_index,
                        _fmt_num(y.revenue),
                        _fmt_num(y.ebit),
                        _fmt_num(y.operating_tax),
                        _fmt_num(y.nopat),
                        _fmt_num(y.capex),
                        _fmt_num(y.depreciation_amortization),
                        _fmt_num(y.nwc),
                        _fmt_num(y.delta_nwc),
                        _fmt_num(y.net_ppe),
                        _fmt_num(y.opening_invested_capital),
                        _fmt_num(y.invested_capital),
                        _fmt_num(y.fcff),
                        _fmt_num(y.economic_profit),
                        _fmt_num(y.roic, 2, is_pct=True),
                        _fmt_num(y.spread, 2, is_pct=True),
                        _fmt_num(y.wacc, 2, is_pct=True),
                    ]
                )


def export_backtest_csv(path: Path, state: ProjectWorkspaceState) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    headers = [
        "Показатель",
        "Горизонт h (лет)",
        "Режим истории",
        "Модель",
        "Число проверок (folds)",
        "Неудачных fit",
        "MAE ($ млн)",
        "RMSE ($ млн)",
        "MASE",
        "Примечания",
    ]
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(headers)
        for bt_map in (state.backtest_h1, state.backtest_h3):
            for m_id, summary in bt_map.items():
                lbl = METRIC_LABELS_RU.get(m_id, m_id)
                for model_key, model_ru in (("naive", "Наивная (Naive)"), ("drift", "Линейный дрейф (Drift)"), ("ses", "Экспоненциальное сглаживание (SES)")):
                    mm = summary.model_metrics[model_key]
                    notes = "; ".join(i.message for i in (*summary.issues, *mm.mase.issues))
                    writer.writerow(
                        [
                            lbl,
                            summary.horizon,
                            summary.history_mode,
                            model_ru,
                            mm.n_evaluated,
                            mm.n_failed,
                            _fmt_num(mm.mae),
                            _fmt_num(mm.rmse),
                            _fmt_num(mm.mase, 3),
                            notes,
                        ]
                    )


def export_markdown_report(path: Path, state: ProjectWorkspaceState) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    lines: list[str] = [
        f"# Аналитический отчёт Any Economica: {state.name}",
        "",
        "## 1. Паспорт расчёта и методологические оговорки",
        "",
        f"- **Компания**: {state.company_name} (`{state.company_id}`)",
        f"- **Режим отбора истории**: `{state.history_mode}` (дата отсечения: `{state.cutoff_date or 'не задана'}`)",
        f"- **Базовая ставка дисконтирования (WACC, допущение аналитика)**: `{state.wacc * 100:.2f}%`",
        f"- **Расчётная ставка налога на прибыль**: `{state.tax_rate * 100:.2f}%` (текущий операционный налог при `EBIT <= 0` равен `0`)",
        f"- **Политика инвестированного капитала**: `{state.ic_policy.policy_id}` — {state.ic_policy.description}",
        f"- **Версия сопоставления отчётности**: `{state.mapping_version}` | **Версия кода**: `{state.code_version}`",
        "- **Важное предупреждение**: все расчёты стоимости (DCF и экономическая прибыль) являются условными детерминированными модельными оценками при заданных аналитиком допущениях, а не рыночными котировками или инвестиционными рекомендациями. Сценарный диапазон не является статистическим доверительным интервалом.",
        "",
        "## 2. Историческая диагностика и экономическая прибыль (USD млн)",
        "",
        "| Год | Выручка | Рост | EBIT | Маржа EBIT | NOPAT | CFO | CapEx | CFO−CapEx | IC (нач.) | IC (кон.) | ROIC | EP | Спред |",
        "|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for r in state.diagnostics:
        lines.append(
            f"| {r.fiscal_year} | {_fmt_num(r.revenue, 0)} | {_fmt_num(r.revenue_growth, 1, True)} | "
            f"{_fmt_num(r.ebit, 0)} | {_fmt_num(r.operating_margin, 1, True)} | {_fmt_num(r.nopat, 0)} | "
            f"{_fmt_num(r.cfo, 0)} | {_fmt_num(r.capex, 0)} | {_fmt_num(r.cash_flow_after_capex, 0)} | "
            f"{_fmt_num(r.invested_capital_begin, 0)} | {_fmt_num(r.invested_capital_end, 0)} | "
            f"{_fmt_num(r.roic, 1, True)} | {_fmt_num(r.economic_profit, 0)} | {_fmt_num(r.spread, 1, True)} |"
        )

    lines.extend(
        [
            "",
            "## 3. Сравнение сценариев (DCF, сверка с IC₀ + PV(EP) и мост к собственному капиталу)",
            "",
            "| Сценарий | Горизонт | Терм. g | Терм. WACC | PV явных FCFF | PV(TV) | Доля TV | V_operations (DCF) | V_operations (IC₀+PV(EP)) | Разница DCF−EP | Денежные ср-ва (+) | Долг (−) | Пенсионные и пр. (−) | Модельная оценка Equity |",
            "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for b in state.scenario_bundles:
        eb = b.equity_bridge
        lines.append(
            f"| {b.name} | { len(b.years) } лет | {_fmt_num(b.terminal_config.terminal_growth, 2, True)} | "
            f"{_fmt_num(b.terminal_config.terminal_wacc, 2, True)} | {_fmt_num(b.dcf.pv_explicit, 0)} | "
            f"{_fmt_num(b.dcf.pv_terminal, 0)} | {_fmt_num(b.dcf.terminal_value_share, 1, True)} | "
            f"{_fmt_num(b.dcf.value_operations, 0)} | {_fmt_num(b.ep_valuation, 0)} | "
            f"{_fmt_num(b.dcf_ep_reconciliation_diff, 4)} | {_fmt_num(eb.non_operating_assets_added, 0)} | "
            f"{_fmt_num(eb.total_debt_deducted, 0)} | {_fmt_num(eb.other_claims_deducted, 0)} | "
            f"{_fmt_num(eb.equity_value, 0)} |"
        )

    lines.extend(
        [
            "",
            "## 4. Сетка чувствительности V_operations (WACC × g, USD млн, базовый сценарий)",
            "",
        ]
    )
    sg = state.sensitivity_grid
    g_hdr = " | ".join(f"g = {g * 100:.1f}%" for g in sg.growth_values)
    lines.append(f"| WACC \\ g | {g_hdr} |")
    lines.append("|---:|" + "---:|" * len(sg.growth_values))
    for w_idx, w in enumerate(sg.wacc_values):
        row_str = " | ".join(
            f"{_fmt_num(c.value_operations, 0)} (TV {_fmt_num(c.terminal_value_share, 0, True)})"
            if c.value_operations.value is not None
            else "N/A"
            for c in sg.cells[w_idx]
        )
        lines.append(f"| **{w * 100:.1f}%** | {row_str} |")

    lines.extend(
        [
            "",
            "## 5. Ретроспективная проверка прогнозов (Expanding-Window Backtest, min_train = 8 лет)",
            "",
            "| Показатель | Горизонт | Модель | Folds | MAE ($ млн) | RMSE ($ млн) | MASE |",
            "|---|---:|---|---:|---:|---:|---:|",
        ]
    )
    for bt_map in (state.backtest_h1, state.backtest_h3):
        for m_id, summary in bt_map.items():
            lbl = METRIC_LABELS_RU.get(m_id, m_id)
            for m_key, m_ru in (("naive", "Naive"), ("drift", "Drift"), ("ses", "SES")):
                mm = summary.model_metrics[m_key]
                lines.append(
                    f"| {lbl} | h={summary.horizon} | {m_ru} | {mm.n_evaluated} | "
                    f"{_fmt_num(mm.mae, 1)} | {_fmt_num(mm.rmse, 1)} | {_fmt_num(mm.mase, 3)} |"
                )

    if state.analyst_comment:
        lines.extend(["", "## 6. Комментарий аналитика", "", state.analyst_comment])

    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def export_charts_png(output_dir: Path, state: ProjectWorkspaceState) -> dict[str, Path]:
    """Строит и сохраняет 4 аналитических графика matplotlib без зависимости от интерактивного дисплея."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np

    output_dir.mkdir(parents=True, exist_ok=True)
    saved: dict[str, Path] = {}

    years = [r.fiscal_year for r in state.diagnostics]
    revs = [r.revenue.value or 0.0 for r in state.diagnostics]
    ebits = [r.ebit.value or 0.0 for r in state.diagnostics]
    eps = [r.economic_profit.value if r.economic_profit.value is not None else np.nan for r in state.diagnostics]

    # 1. Динамика выручки, EBIT и Экономической прибыли (EP)
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(11, 7), sharex=True)
    ax1.plot(years, revs, marker="o", linewidth=2, color="#1f4e78", label="Выручка ($ млн)")
    ax1.bar(years, ebits, alpha=0.45, color="#2e75b6", label="Операционная прибыль EBIT ($ млн)")
    ax1.axhline(0, color="#555555", linewidth=0.8)
    ax1.set_title(f"{state.company_name}: Выручка, EBIT и Экономическая прибыль (2005–2024, реж. {state.history_mode})")
    ax1.set_ylabel("USD млн")
    ax1.set_xticks(years[::2])
    ax1.legend(loc="upper left")
    ax1.grid(True, linestyle="--", alpha=0.4)

    bar_colors = ["#2ca02c" if (not np.isnan(v) and v >= 0) else "#d62728" for v in eps]
    ax2.bar(years, [0.0 if np.isnan(v) else v for v in eps], color=bar_colors, alpha=0.8, label=f"Экономическая прибыль EP (WACC={state.wacc*100:.1f}%)")
    ax2.axhline(0, color="#333333", linewidth=1.0)
    ax2.set_ylabel("EP ($ млн)")
    ax2.set_xlabel("Финансовый год")
    ax2.set_xticks(years[::2])
    ax2.legend(loc="upper left")
    ax2.grid(True, linestyle="--", alpha=0.4)
    fig.tight_layout()
    p1 = output_dir / "01_history_revenue_ebit_ep.png"
    fig.savefig(p1, dpi=150)
    plt.close(fig)
    saved["history_ep"] = p1

    # 2. Сравнение трёх сценариев (FCFF и EP по годам прогноза)
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))
    palette = ["#1f77b4", "#2ca02c", "#d62728"]
    scen_xticks: list[int] = []
    for idx, b in enumerate(state.scenario_bundles):
        color = palette[idx % len(palette)]
        x_yrs = [state.scenario_defs[idx].base_year + y.year_index for y in b.years]
        if not scen_xticks:
            scen_xticks = x_yrs
        ax1.plot(x_yrs, [y.fcff for y in b.years], marker="o", linewidth=2, color=color, label=b.name)
        ax2.plot(x_yrs, [y.economic_profit or 0.0 for y in b.years], marker="s", linewidth=2, color=color, label=b.name)
    ax1.axhline(0, color="#444444", linewidth=0.8)
    ax1.set_title("Сценарный профиль FCFF ($ млн)")
    ax1.set_xlabel("Прогнозный год")
    ax1.set_ylabel("FCFF ($ млн)")
    if scen_xticks:
        ax1.set_xticks(scen_xticks)
    ax1.grid(True, linestyle="--", alpha=0.4)
    ax1.legend(fontsize=8)

    ax2.axhline(0, color="#444444", linewidth=0.8)
    ax2.set_title("Сценарный профиль Экономической прибыли EP ($ млн)")
    ax2.set_xlabel("Прогнозный год")
    ax2.set_ylabel("EP ($ млн)")
    if scen_xticks:
        ax2.set_xticks(scen_xticks)
    ax2.grid(True, linestyle="--", alpha=0.4)
    ax2.legend(fontsize=8)
    fig.tight_layout()
    p2 = output_dir / "02_scenarios_fcff_ep.png"
    fig.savefig(p2, dpi=150)
    plt.close(fig)
    saved["scenarios"] = p2

    # 3. Тепловая карта чувствительности WACC x g
    sg = state.sensitivity_grid
    mat = np.full((len(sg.wacc_values), len(sg.growth_values)), np.nan)
    for i, row in enumerate(sg.cells):
        for j, cell in enumerate(row):
            if cell.value_operations.value is not None:
                mat[i, j] = cell.value_operations.value
    fig, ax = plt.subplots(figsize=(8.5, 5.5))
    im = ax.imshow(mat, cmap="YlGnBu", aspect="auto")
    ax.set_xticks(range(len(sg.growth_values)))
    ax.set_xticklabels([f"g={g*100:.1f}%" for g in sg.growth_values])
    ax.set_yticks(range(len(sg.wacc_values)))
    ax.set_yticklabels([f"WACC={w*100:.1f}%" for w in sg.wacc_values])
    ax.set_title("Чувствительность V_operations ($ млн) к WACC и терминальному росту g")
    finite_vals = mat[~np.isnan(mat)]
    v_min = float(np.min(finite_vals)) if finite_vals.size else 0.0
    v_max = float(np.max(finite_vals)) if finite_vals.size else 1.0
    v_thresh = v_min + 0.55 * (v_max - v_min)
    for i in range(len(sg.wacc_values)):
        for j in range(len(sg.growth_values)):
            val = mat[i, j]
            txt = f"{val:,.0f}\n(TV {(sg.cells[i][j].terminal_value_share.value or 0)*100:.0f}%)" if not np.isnan(val) else "N/A"
            text_color = "white" if (not np.isnan(val) and val > v_thresh) else "black"
            ax.text(j, i, txt, ha="center", va="center", fontsize=8.5, fontweight="bold" if text_color == "white" else "normal", color=text_color)
    fig.colorbar(im, ax=ax, label="V_operations ($ млн)")
    fig.tight_layout()
    p3 = output_dir / "03_sensitivity_wacc_g.png"
    fig.savefig(p3, dpi=150)
    plt.close(fig)
    saved["sensitivity"] = p3

    # 4. Матрица создания стоимости Ивашковской (Рост выручки × Спред ROIC − WACC)
    fig, ax = plt.subplots(figsize=(9.5, 6.0))
    gx, sy, sy_raw, lbls = [], [], [], []
    clipped_years = []
    SPREAD_CAP = 80.0
    for r in state.diagnostics:
        if r.revenue_growth.value is not None and r.spread.value is not None:
            g_pct = r.revenue_growth.value * 100.0
            s_pct = r.spread.value * 100.0
            gx.append(g_pct)
            sy_raw.append(s_pct)
            if abs(s_pct) > SPREAD_CAP:
                sy.append(SPREAD_CAP if s_pct > 0 else -SPREAD_CAP)
                clipped_years.append(f"{r.fiscal_year} ({s_pct:+.0f}%)")
                lbls.append(f"{r.fiscal_year}*")
            else:
                sy.append(s_pct)
                lbls.append(str(r.fiscal_year))
    ax.axhline(0, color="#222222", linewidth=1.2)
    ax.axvline(0, color="#222222", linewidth=1.2)
    if gx:
        colors = ["#2ca02c" if s >= 0 else "#d62728" for s in sy_raw]
        ax.scatter(gx, sy, c=colors, s=80, alpha=0.88, edgecolors="black", zorder=3)
        offsets = [
            (7, 5), (-32, 7), (7, -11), (-34, -11), (8, 3), (-32, 10), (7, -6), (-32, -4)
        ]
        for idx_pt, (x_v, y_v, l_txt) in enumerate(zip(gx, sy, lbls)):
            if l_txt == "2017":
                dx, dy = (-32, 5)
            elif l_txt == "2014":
                dx, dy = (-32, -10)
            else:
                dx, dy = offsets[idx_pt % len(offsets)]
            ax.annotate(l_txt, (x_v, y_v), textcoords="offset points", xytext=(dx, dy), fontsize=8.5, zorder=4)
    ax.set_ylim(-SPREAD_CAP - 12, SPREAD_CAP + 15)
    subtitle = "\n(* спред усечён до ±80 п.п.: " + ", ".join(clipped_years) + ")" if clipped_years else ""
    ax.set_title("Матрица качества роста (Темп роста выручки × Спред ROIC − WACC)" + subtitle, fontsize=10.5)
    ax.set_xlabel("Темп роста выручки (%)")
    ax.set_ylabel("Спред доходности ROIC − WACC (п.п., усечено до ±80)")
    ax.grid(True, linestyle="--", alpha=0.4)
    fig.tight_layout()
    p4 = output_dir / "04_growth_spread_matrix.png"
    fig.savefig(p4, dpi=150)
    plt.close(fig)
    saved["growth_spread"] = p4

    return saved


def export_full_bundle(output_dir: Path, state: ProjectWorkspaceState) -> dict[str, Path]:
    """Экспортирует полный комплект таблиц, графиков, отчёта и метаданных эксперимента."""
    output_dir.mkdir(parents=True, exist_ok=True)
    p_diag = output_dir / "diagnostics_2005_2024.csv"
    p_scen = output_dir / "scenarios_comparison.csv"
    p_bt = output_dir / "backtest_summary.csv"
    p_rep = output_dir / "analytical_report.md"
    p_meta = output_dir / "experiment_metadata.json"

    export_diagnostics_csv(p_diag, state)
    export_scenarios_csv(p_scen, state)
    export_backtest_csv(p_bt, state)
    from .visual_report import export_visual_report
    charts = export_visual_report(p_rep, state)

    meta = {
        "project_id": state.project_id,
        "company_id": state.company_id,
        "history_mode": state.history_mode,
        "backtest_history_mode": "as_of",
        "cutoff_date": state.cutoff_date,
        "wacc": state.wacc,
        "tax_rate": state.tax_rate,
        "ic_policy_id": state.ic_policy.policy_id,
        "mapping_version": state.mapping_version,
        "code_version": state.code_version,
        "n_observations": len(state.observations),
        "n_coverage_years": len(state.coverage),
        "scenarios": [s.scenario_id for s in state.scenario_defs],
    }
    p_meta.write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    return {
        "diagnostics_csv": p_diag,
        "scenarios_csv": p_scen,
        "backtest_csv": p_bt,
        "markdown_report": p_rep,
        "metadata_json": p_meta,
        **charts,
    }
