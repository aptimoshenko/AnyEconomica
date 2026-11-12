"""Offline HTML/Markdown reports rendered from shared desktop chart specs."""

from __future__ import annotations

import csv
import html
import json
from dataclasses import asdict, replace
from pathlib import Path

from .metric_catalog import METRICS, format_value, metric_at
from .methodology import METHODS
from .visuals import (history_chart, scenario_chart, bridge_chart, sensitivity_chart,
                      growth_chart, forecast_chart, backtest_chart, model_error_chart, heatmap_color,
                      OPTIONAL_CLAIM_SIMPLIFICATION, bridge_claim_notes, policy_support_notes)


def report_specs(state, sections=None):
    sections = ("history", "scenarios", "forecast") if sections is None else tuple(sections)
    specs = []
    if "history" in sections:
        specs.extend(history_chart(state, key) for key in METRICS)
        specs.append(growth_chart(state))
    if "scenarios" in sections:
        specs.extend(scenario_chart(state, key) for key in ("revenue", "nopat", "fcff", "economic_profit", "invested_capital"))
        from .scenario_tools import scenario_sensitivity
        for i, bundle in enumerate(state.scenario_bundles):
            specs.append(bridge_chart(bundle))
            if bundle.terminal_config.enabled:
                specs.append(replace(sensitivity_chart(scenario_sensitivity(state, i)), chart_id=f"sensitivity_{bundle.scenario_id}", title=f"Чувствительность · {bundle.name}"))
    if "forecast" in sections:
        for metric_id in state.backtest_h1:
            specs.append(forecast_chart(state, metric_id, 3))
            for horizon in (1, 3):
                specs.extend((backtest_chart(state, metric_id, horizon), backtest_chart(state, metric_id, horizon, "errors"), model_error_chart(state, metric_id, horizon)))
    return tuple(specs)


def render_spec_png(spec, path):
    """Agg, no pyplot and no Qt dependency; suitable for a serialized export job."""
    import numpy as np
    from matplotlib.figure import Figure
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.ticker import MaxNLocator, FuncFormatter
    from matplotlib.colors import ListedColormap

    figure = Figure(figsize=(10, 4.8), dpi=130, facecolor="white", layout="constrained")
    FigureCanvasAgg(figure)
    ax = figure.add_subplot(111)
    ax.set_title(spec.title, loc="left", color="#172B4D", fontsize=13, pad=16)
    ax.set_ylabel(spec.unit, color="#52647A")
    ax.tick_params(colors="#52647A", labelsize=9)
    for side in ("top", "right"): ax.spines[side].set_visible(False)
    for side in ("left", "bottom"): ax.spines[side].set_color("#DCE3ED")
    ax.grid(axis="y", color="#E8EDF4", linewidth=.8); ax.set_axisbelow(True)
    patterns = {"solid": "-", "dash": "--", "dot": ":", "dashdot": "-."}
    if spec.chart_type == "heatmap":
        matrix = np.array([[np.nan if v is None else v for v in row] for row in spec.matrix], dtype=float)
        if matrix.size:
            values = matrix[np.isfinite(matrix)]
            low, high = (min(values), max(values)) if values.size else (0, 1)
            cmap = ListedColormap([heatmap_color(i / 255)[0] for i in range(256)]).with_extremes(bad=heatmap_color(0, True)[0])
            image = ax.imshow(np.ma.masked_invalid(matrix), cmap=cmap, aspect="auto", vmin=low, vmax=high if high > low else low + 1)
            ax.set_xticks(range(len(spec.labels)), spec.labels); ax.set_yticks(range(len(spec.row_labels)), spec.row_labels)
            for row in range(len(spec.matrix)):
                for col, value in enumerate(spec.matrix[row]):
                    ratio = (value - low) / (high - low or 1) if value is not None else 0
                    ax.text(col, row, format_value(value), ha="center", va="center", color=heatmap_color(ratio, value is None)[1], fontsize=9)
            figure.colorbar(image, ax=ax, label=spec.unit)
    elif spec.chart_type in ("bar", "waterfall"):
        values = [v for _, v in spec.series[0].points] if spec.series else []
        if spec.chart_type == "waterfall" and (not values or values[0] is None or values[-1] is None):
            ax.text(.5, .5, "Оценка недоступна: терминальная модель неприменима", transform=ax.transAxes, ha="center")
            values = []
        running = 0
        for i, value in enumerate(values):
            if value is None:
                ax.text(i, 0, "N/A", ha="center"); continue
            bottom = running if spec.chart_type == "waterfall" and i not in (0, len(values) - 1) else 0
            running = bottom + value
            color = "#2563EB" if spec.chart_type == "bar" or i in (0, len(values) - 1) else ("#147D64" if value >= 0 else "#C2414B")
            ax.bar(i, value, bottom=bottom, color=color, width=.55)
            ax.annotate(format_value(value, spec.kind), (i, running), xytext=(0, 7), textcoords="offset points", ha="center", fontsize=9)
        ax.set_xticks(range(len(spec.labels)), spec.labels)
        ax.margins(y=.25)
    elif spec.chart_type == "scatter":
        points = spec.series[0].points if spec.series else ()
        if points:
            ax.scatter([x for x, _ in points], [y for _, y in points], color="#2563EB", s=32)
            for (x, y), label in zip(points, spec.labels): ax.annotate(label, (x, y), xytext=(4, 5), textcoords="offset points", fontsize=7)
        ax.set_xlabel("Рост выручки, %"); ax.set_ylabel("Спред ROIC − WACC, п.п."); ax.axvline(0, color="#A9B8CC", linestyle="--")
    else:
        for series in spec.series:
            ax.plot([x for x, _ in series.points], [np.nan if y is None else y for _, y in series.points], color=series.color, linestyle=patterns.get(series.style, "-"), linewidth=2, marker="o", markersize=3, label=series.name)
        ax.xaxis.set_major_locator(MaxNLocator(integer=True))
        if spec.series: ax.legend(fontsize=8, frameon=False)
        if spec.kind == "percent": ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v * 100:.1f}%"))
    if spec.chart_type != "heatmap": ax.axhline(0, color="#A9B8CC", linewidth=.8, linestyle="--")
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    figure.savefig(path, facecolor="white")
    figure.clear()


def export_visual_report(path, state, sections=None, *, render=True, period=None):
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    sections = ("history", "scenarios", "forecast") if sections is None else tuple(sections)
    if period is not None:
        if period[0] > period[1]: raise ValueError("Начало периода позже окончания")
        state = replace(state, diagnostics=tuple(r for r in state.diagnostics if period[0] <= r.fiscal_year <= period[1]))
    assets = path.parent / f"{path.stem}_assets"; assets.mkdir(exist_ok=True)
    specs = report_specs(state, sections)
    for spec in specs:
        if render: render_spec_png(spec, assets / f"{spec.chart_id}.png")
    (assets / "charts.json").write_text(json.dumps([asdict(s) for s in specs], ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    with (assets / "chart_values.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream); writer.writerow(["chart_id", "series", "x", "value", "unit"])
        for spec in specs:
            for series in spec.series:
                writer.writerows((spec.chart_id, series.name, x, value, spec.unit) for x, value in series.points)
            for i, row in enumerate(spec.matrix):
                writer.writerows((spec.chart_id, spec.row_labels[i], spec.labels[j], value, spec.unit) for j, value in enumerate(row))
    metadata = {"project_id": state.project_id, "company": state.company_name, "synthetic": state.synthetic, "history_mode": state.history_mode, "cutoff_date": state.cutoff_date, "backtest_history_mode": "as_of", "wacc": state.wacc, "tax_rate": state.tax_rate, "ic_policy": asdict(state.ic_policy), "mapping_version": state.mapping_version, "code_version": state.code_version, "origin_code_version": state.extra_fields.get("origin_code_version"), "scenarios": [d.to_dict() for d in state.scenario_defs], "assumptions": [a.to_dict() for a in state.assumptions], "random_seed": None}
    metadata["display_period"] = period
    metadata["sections"] = sections
    import platform
    from importlib.metadata import version, PackageNotFoundError
    metadata["python_version"] = platform.python_version()
    metadata["dependencies"] = {}
    for package in ("matplotlib", "numpy", "xlrd", "PySide6-Essentials"):
        try: metadata["dependencies"][package] = version(package)
        except PackageNotFoundError: metadata["dependencies"][package] = None
    (assets / "metadata.json").write_text(json.dumps(metadata, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    (assets / "observations.json").write_text(json.dumps([asdict(o) for o in state.observations], ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    folds = {"h1": {key: asdict(summary) for key, summary in state.backtest_h1.items()}, "h3": {key: asdict(summary) for key, summary in state.backtest_h3.items()}}
    (assets / "backtest_folds.json").write_text(json.dumps(folds, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    headers = ["Показатель", *[str(r.fiscal_year) for r in state.diagnostics]]
    rows = [[f"{s.label} ({s.unit})", *[format_value(metric_at(r, key).value, s.kind) for r in state.diagnostics]] for key, s in METRICS.items()]
    context = f"{'СИНТЕТИЧЕСКИЕ ДАННЫЕ. ' if state.synthetic else ''}История: {state.history_mode}; отсечение: {state.cutoff_date or 'не задано'}. WACC {state.wacc:.1%}, налог {state.tax_rate:.1%} — допущения. Backtest: as-of на дату каждого окна."
    if period is not None: context += f" Отображаемая история: {period[0]}–{period[1]}; прогноз обучается на полной доступной истории, а не на визуальном срезе."
    limitation = "Условные оценки, не рыночные котировки и не инвестиционные рекомендации. Сценарии и разброс моделей — не доверительные интервалы. N/A не равно нулю."
    # Full reasons remain alongside both table and chart data, not hidden by blanks.
    warnings = [f"{r.fiscal_year} · {METRICS[key].label}: " + "; ".join(i.message for i in metric_at(r, key).issues) for r in state.diagnostics for key in METRICS if metric_at(r, key).issues]
    scenario_headers = ["Сценарий", "Бизнес", "PV явных FCFF", "PV(TV)", "Доля TV", "IC₀ + PV(EP)", "Сверка DCF−EP", "Капитал"]
    scenario_rows = [[b.name, format_value(b.dcf.value_operations), format_value(b.dcf.pv_explicit), format_value(b.dcf.pv_terminal), format_value(b.dcf.terminal_value_share, "percent"), format_value(b.ep_valuation), "N/A" if b.dcf_ep_reconciliation_diff is None else f"{b.dcf_ep_reconciliation_diff:.6f}", format_value(b.equity_bridge.equity_value.value)] for b in state.scenario_bundles]
    model_headers = ["Показатель", "Горизонт", "Модель", "MAE", "RMSE", "MASE", "Проверок", "Пропусков/сбоев"]
    model_rows = [[key, str(summary.horizon), model, format_value(m.mae.value), format_value(m.rmse.value), format_value(m.mase.value, "ratio"), str(m.n_evaluated), str(m.n_failed)] for summaries in (state.backtest_h1, state.backtest_h3) for key, summary in summaries.items() for model, m in summary.model_metrics.items()]
    table_blocks = []
    if "scenarios" in sections: table_blocks.append(("Сценарные оценки · USD млн", scenario_headers, scenario_rows))
    if "forecast" in sections: table_blocks.append(("Ретроспективная проверка · as-of", model_headers, model_rows))
    if "scenarios" in sections:
        for definition in state.scenario_defs:
            driver_rows = [[name, *[format_value(v, "money" if key == "other_investment" else "percent") for v in getattr(definition, key)]] for key, name in (("sales_growth", "Рост выручки"), ("operating_margin", "Маржа EBIT"), ("capex_ratio", "CapEx / выручка"), ("da_ratio", "D&A / выручка"), ("nwc_ratio", "NWC / выручка"), ("wacc", "WACC"), ("other_investment", "Прочие инвестиции, USD млн"))]
            table_blocks.append((f"Допущения · {definition.name} · база {definition.base_year}", ["Драйвер", *[str(definition.base_year + i + 1) for i in range(definition.horizon)]], driver_rows))
            warnings.append(f"{definition.name}: налог {definition.tax_rate:.1%}; TV {'включена' if definition.terminal_enabled else 'отключена'}; g {definition.terminal_growth:.1%}; WACC terminal {definition.terminal_wacc:.1%}; ROIC terminal {format_value(definition.terminal_roic, 'percent') if definition.terminal_roic is not None else 'из последнего прогнозного года'}.")
    assumption_rows = [[a.name_ru, str(a.value), a.unit, a.as_of_date, a.source, "синтетическое" if a.synthetic else "допущение"] for a in state.assumptions]
    table_blocks.append(("Паспорт допущений", ["Параметр", "Значение", "Единица", "Дата", "Источник", "Статус"], assumption_rows))
    for b in state.scenario_bundles:
        warnings.extend(f"{b.name}: {i.message}" for i in (*b.terminal_result.issues, *b.equity_bridge.issues))
        warnings.extend(f"{b.name}: {message}" for message in dict.fromkeys(i.message for year in b.years for i in year.issues))
    if state.scenario_bundles:
        warnings.append("Мост в собственный капитал · " + OPTIONAL_CLAIM_SIMPLIFICATION)
        warnings.extend("Мост в собственный капитал · " + note for note in bridge_claim_notes(state))
    warnings.extend(policy_support_notes(state.ic_policy))
    if state.extra_fields.get("scenario_unavailable_reason"):
        warnings.append(state.extra_fields["scenario_unavailable_reason"])
    for summaries in (state.backtest_h1, state.backtest_h3):
        for key, summary in summaries.items():
            warnings.extend(f"{key}, h={summary.horizon}: {i.message}" for i in summary.issues)
            warnings.extend(f"{key}/{model}, h={summary.horizon}: {i.message}" for model, metrics in summary.model_metrics.items() for i in metrics.mase.issues)
    if path.suffix.lower() == ".html":
        esc = html.escape
        table = "<table><thead><tr>" + "".join(f"<th>{esc(x)}</th>" for x in headers) + "</tr></thead><tbody>" + "".join("<tr>" + "".join(f"<td>{esc(x)}</td>" for x in row) + "</tr>" for row in rows) + "</tbody></table>"
        for title, cols, items in table_blocks:
            table += f"<h2>{esc(title)}</h2><table><tr>" + "".join(f"<th>{esc(x)}</th>" for x in cols) + "</tr>" + "".join("<tr>" + "".join(f"<td>{esc(x)}</td>" for x in row) + "</tr>" for row in items) + "</table>"
        charts = "".join(f'<figure><h2>{esc(s.title)}</h2><img src="{esc(assets.name)}/{esc(s.chart_id)}.png" alt="{esc(s.title)}"><figcaption>{esc(s.note)}</figcaption></figure>' for s in specs) if render else ""
        text = f'''<!doctype html><html lang="ru"><meta charset="utf-8"><title>Анализ {esc(state.company_name)}</title><style>body{{font:15px system-ui,sans-serif;color:#172B4D;max-width:1400px;margin:32px auto;padding:0 24px}}h1{{font-size:28px}}h2{{font-size:20px}}.table{{overflow:auto}}table{{border-collapse:collapse;font-size:11px}}td,th{{border:1px solid #DCE3ED;padding:6px;text-align:right}}td:first-child,th:first-child{{text-align:left}}img{{width:100%;max-width:1100px}}figure{{margin:32px 0;break-inside:avoid}}figcaption{{color:#52647A}}pre{{white-space:pre-wrap}}@media print{{.table{{overflow:visible}}body{{margin:0}}}}</style><h1>{esc(state.company_name)} · аналитический отчёт</h1><p>{esc(context)}</p><p>{esc(limitation)}</p><h2>Сводная таблица</h2><div class="table">{table}</div>{charts}<h2>Допущения и комментарий</h2><pre>{esc(state.analyst_comment)}</pre><h2>Ограничения показателей</h2><pre>{esc(chr(10).join(warnings))}</pre><p>Происхождение чисел и версии расчёта: <a href="{esc(assets.name)}/metadata.json">metadata.json</a>, <a href="{esc(assets.name)}/observations.json">observations.json</a>, <a href="{esc(assets.name)}/chart_values.csv">chart_values.csv</a>.</p></html>'''
    else:
        lines = [f"# {state.company_name} · аналитический отчёт", "", context, "", limitation, "", "## Сводная таблица", "", "| " + " | ".join(headers) + " |", "| " + " | ".join("---" for _ in headers) + " |"]
        lines += ["| " + " | ".join(row) + " |" for row in rows]
        for title, cols, items in table_blocks:
            lines += ["", f"## {title}", "| " + " | ".join(cols) + " |", "| " + " | ".join("---" for _ in cols) + " |"]
            lines += ["| " + " | ".join(row) + " |" for row in items]
        if render:
            for spec in specs: lines += ["", f"## {spec.title}", f"![{spec.title}]({assets.name}/{spec.chart_id}.png)", "", spec.note]
        lines += ["", "## Комментарий аналитика", state.analyst_comment, "", "## Ограничения показателей", *warnings, "", f"Числовые входы и provenance: `{assets.name}/chart_values.csv`, `metadata.json`, `observations.json`."]
        text = "\n".join(lines) + "\n"
    # A visible method appendix, not just opaque metadata.
    method_text = METHODS + "\nПолитика IC: " + state.ic_policy.description
    for note in policy_support_notes(state.ic_policy):
        method_text += "\nГраница политики: " + note
    if path.suffix.lower() == ".html":
        text = text.replace("</html>", f"<h2>Методика, источники и ограничения</h2><pre>{html.escape(method_text)}</pre></html>")
    else:
        text += "\n## Методика, источники и ограничения\n\n" + method_text
    path.write_text(text, encoding="utf-8")
    return {"report": path, **{s.chart_id: assets / f"{s.chart_id}.png" for s in specs if render}, "chart_specs": assets / "charts.json", "chart_values": assets / "chart_values.csv", "metadata": assets / "metadata.json", "observations": assets / "observations.json", "backtest_folds": assets / "backtest_folds.json"}
