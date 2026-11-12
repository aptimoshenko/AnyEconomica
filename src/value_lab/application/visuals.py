"""Shared, Qt-free chart specifications for desktop and report rendering."""

from __future__ import annotations

from dataclasses import dataclass

from .metric_catalog import METRICS, series_for

PALETTE = ("#2563EB", "#147D64", "#B45309", "#7C3AED")
MODEL_NAMES = {"naive": "Наивная", "drift": "Дрейф", "ses": "Сглаживание SES"}

#: Поддерживаемая интерфейсом политика IC (совпадает с доменной политикой по умолчанию).
SUPPORTED_POLICY_ID = "boeing_ic_operating_v1"

#: Явное обозначение выбранного упрощения моста (presentation-only; формулы не меняются:
#: services._extract_scenario_base_and_bridge ограничивает необязательные требования нулём).
OPTIONAL_CLAIM_SIMPLIFICATION = (
    "Упрощение моста: отрицательные или отсутствующие прочие требования (пенсионные обязательства, "
    "доля меньшинства) не создают автоматического актива — отрицательные значения обрезаются до нуля; "
    "отсутствующие необязательные требования считаются равными 0 как приближение, а не как фактический ноль отчётности."
)

_CLAIM_SOURCES = (
    ("noncontrolling_interest", "доля меньшинства (NCI)"),
    ("pension_liability", "пенсионные обязательства"),
    ("retiree_health_care", "обязательства по медобслуживанию пенсионеров"),
)


def bridge_claim_notes(state) -> tuple[str, ...]:
    """Объяснение, какие необязательные требования моста обрезаны или приняты нулём (без изменения расчёта)."""
    definitions = getattr(state, "scenario_defs", ())
    if not definitions or not state.scenario_bundles:
        return ()
    available = {row.fiscal_year for row in state.diagnostics}
    base_year = definitions[0].base_year
    if base_year not in available and state.diagnostics:
        base_year = state.diagnostics[-1].fiscal_year
    if base_year is None:
        return ()
    notes = []
    for metric_id, label in _CLAIM_SOURCES:
        observation = state.selected_observations.get((metric_id, base_year))
        if observation is None or observation.value is None:
            notes.append(f"{label} {base_year}: наблюдение отсутствует → в мосте принято 0 как приближение (не фактический ноль отчётности).")
        elif observation.value < 0:
            notes.append(
                f"{label} {base_year}: {observation.value:g} USD млн < 0 → в мосте принято 0; автоматический актив не создаётся."
            )
    return tuple(notes)


def policy_support_notes(policy) -> tuple[str, ...]:
    """Границы поддерживаемой политики IC для честной подписи в UI и отчёте (никогда не молчат о флаге)."""
    from dataclasses import fields

    notes: list[str] = []
    if getattr(policy, "capitalize_rd", False):
        notes.append(
            "capitalize_rd=True не реализован: R&D остаётся расходом периода; результат не является полной EVA с капитализацией R&D."
        )
    defaults = {field.name: field.default for field in fields(policy)}
    deviation = policy.policy_id != SUPPORTED_POLICY_ID or any(
        getattr(policy, name) != value for name, value in defaults.items()
        if name not in ("policy_id", "description", "capitalize_rd") and value is not None
    )
    if deviation:
        notes.append(
            f"Загружена нестандартная комбинация параметров IC (policy_id «{policy.policy_id}»): методическая верификация "
            f"не выполнялась; поддерживаемая политика интерфейса — «{SUPPORTED_POLICY_ID}»."
        )
    return tuple(notes)


def heatmap_color(ratio, missing=False):
    """Shared palette and contrast-safe cell labels for desktop and report."""
    ratio = max(0, min(1, ratio))
    low, high = (239, 246, 255), (30, 64, 175)
    rgb = (232, 237, 244) if missing else tuple(round(a + (b - a) * ratio) for a, b in zip(low, high))
    linear = [v / 255 / 12.92 if v / 255 <= .04045 else ((v / 255 + .055) / 1.055) ** 2.4 for v in rgb]
    luminance = sum(v * w for v, w in zip(linear, (.2126, .7152, .0722)))
    foreground = "#000000" if (luminance + .05) / .05 >= 1.05 / (luminance + .05) else "#FFFFFF"
    return "#" + "".join(f"{v:02X}" for v in rgb), foreground


@dataclass(frozen=True)
class PlotSeries:
    name: str
    points: tuple[tuple[float, float | None], ...]
    color: str = PALETTE[0]
    style: str = "solid"


@dataclass(frozen=True)
class ChartSpec:
    chart_id: str
    title: str
    unit: str = "USD млн"
    kind: str = "money"
    chart_type: str = "line"
    series: tuple[PlotSeries, ...] = ()
    labels: tuple[str, ...] = ()
    matrix: tuple[tuple[float | None, ...], ...] = ()
    row_labels: tuple[str, ...] = ()
    note: str = ""


def history_chart(state, metric_id):
    spec = METRICS[metric_id]
    return ChartSpec(f"history_{metric_id}", spec.label, spec.unit, spec.kind, series=(PlotSeries(spec.label, series_for(state.diagnostics, metric_id)),), note=spec.explanation)


def forecast_chart(state, metric_id, horizon=3, models=None):
    from value_lab.domain.forecasting import naive_forecast, drift_forecast, ses_forecast
    selected = sorted((year, o.value) for (key, year), o in state.selected_observations.items() if key == metric_id and o.value is not None)
    name = METRICS[metric_id].label if metric_id in METRICS else metric_id
    title = f"Прогноз от исторической базы · {name}"
    if len(selected) < 2:
        return ChartSpec(f"forecast_{metric_id}", title, note="Недостаточно доступных наблюдений для прогноза.")
    # Do not compress gaps into adjacent annual observations.
    if any(b[0] != a[0] + 1 for a, b in zip(selected, selected[1:])):
        return ChartSpec(f"forecast_{metric_id}", title, note="В годовой истории есть пропуски. Прогноз отключён: интерполяция не выполнялась.")
    years, values = zip(*selected)
    base = years[-1]
    series = [PlotSeries("История", tuple(selected), "#172B4D")]
    functions = {"naive": naive_forecast, "drift": drift_forecast, "ses": lambda y, h: ses_forecast(y, h).forecasts}
    for key in (tuple(MODEL_NAMES) if models is None else models):
        prediction = functions[key](values, horizon)
        index = tuple(MODEL_NAMES).index(key)
        series.append(PlotSeries(MODEL_NAMES[key], ((base, values[-1]), *tuple((base + i, v) for i, v in enumerate(prediction, 1))), PALETTE[index], ("dash", "dot", "dashdot")[index]))
    cutoff = state.cutoff_date or max((o.available_at for (key, _), o in state.selected_observations.items() if key == metric_id), default="неизвестна")
    return ChartSpec(f"forecast_{metric_id}_h{horizon}", title, series=tuple(series), note=f"База {base}; информация на {cutoff}; режим истории {state.history_mode}. Условные точечные прогнозы, не доверительные интервалы и не прогноз актуального рынка.")


def scenario_chart(state, metric="fcff"):
    names = {"fcff": "FCFF", "economic_profit": "Экономическая прибыль", "revenue": "Выручка", "invested_capital": "Инвестированный капитал", "nopat": "NOPAT"}
    short_names = {"base_recovery": "Базовый", "investment_expansion": "Инвестиционный", "stress_prolonged": "Стресс"}
    return ChartSpec(
        f"scenarios_{metric}", f"Сценарии · {names[metric]}",
        series=tuple(PlotSeries(short_names.get(b.scenario_id, b.name), tuple((d.base_year + y.year_index, getattr(y, metric)) for y in b.years), PALETTE[i % len(PALETTE)], ("solid", "dash", "dot")[i % 3]) for i, (b, d) in enumerate(zip(state.scenario_bundles, state.scenario_defs))),
        note=state.extra_fields.get("scenario_unavailable_reason", "Условные сценарии при заданных драйверах, не причинный эффект и не доверительный интервал."),
    )


def bridge_chart(bundle):
    b = bundle.equity_bridge
    values = (b.value_operations.value, b.non_operating_assets_added, -b.total_debt_deducted, -b.other_claims_deducted, b.equity_value.value)
    return ChartSpec(f"bridge_{bundle.scenario_id}", "От бизнеса к собственному капиталу", chart_type="waterfall", series=(PlotSeries("Мост оценки", tuple(enumerate(values))),), labels=("Бизнес", "+ Активы", "− Долг", "− Прочие", "Капитал"), note="Условная модельная стоимость. Последний столбец — итог, не дополнительный поток. " + OPTIONAL_CLAIM_SIMPLIFICATION)


def sensitivity_chart(grid):
    return ChartSpec("sensitivity", "Чувствительность стоимости бизнеса", chart_type="heatmap", labels=tuple(f"g {x:.1%}" for x in grid.growth_values), row_labels=tuple(f"WACC {x:.1%}" for x in grid.wacc_values), matrix=tuple(tuple(c.value_operations.value for c in row) for row in grid.cells), note="Одинаковая шкала для всех ячеек. N/A: терминальные допущения неприменимы. Не распределение вероятностей.")


def backtest_chart(state, metric_id, horizon=1, mode="predictions"):
    summaries = state.backtest_h1 if horizon == 1 else state.backtest_h3
    summary = summaries.get(metric_id)
    folds = summary.folds if summary else ()
    if mode == "predictions":
        series = (PlotSeries("Факт", tuple((f.target_year, f.actual) for f in folds), "#172B4D"),)
        series += tuple(PlotSeries(MODEL_NAMES[key], tuple((f.target_year, getattr(f, f"{key}_pred")) for f in folds), PALETTE[i], ("dash", "dot", "dashdot")[i]) for i, key in enumerate(MODEL_NAMES))
        title = "Факт и ретроспективные прогнозы"
    elif mode == "errors":
        series = tuple(PlotSeries(MODEL_NAMES[key], tuple((f.target_year, f.actual - getattr(f, f"{key}_pred")) for f in folds), PALETTE[i], ("solid", "dash", "dot")[i]) for i, key in enumerate(MODEL_NAMES))
        title = "Ошибка прогноза · факт − прогноз"
    else:
        raise ValueError("Неизвестный вид backtest")
    name = METRICS[metric_id].label if metric_id in METRICS else metric_id
    return ChartSpec(f"backtest_{metric_id}_h{horizon}_{mode}", f"{name} · {title} · h={horizon}", series=series, note="Каждый прогноз построен в своём прошлом окне. Линия прогнозов не является прогнозом из одной даты. Разброс моделей — не доверительный интервал.")


def model_error_chart(state, metric_id, horizon=1, score="mae"):
    summaries = state.backtest_h1 if horizon == 1 else state.backtest_h3
    summary = summaries.get(metric_id)
    values = tuple((i, getattr(summary.model_metrics[key], score).value if summary else None) for i, key in enumerate(MODEL_NAMES))
    name = METRICS[metric_id].label if metric_id in METRICS else metric_id
    return ChartSpec(f"errors_{metric_id}_{horizon}_{score}", f"{name} · точность {score.upper()} · h={horizon}", unit="×" if score == "mase" else "USD млн", kind="ratio" if score == "mase" else "money", chart_type="bar", series=(PlotSeries("Ошибка · меньше лучше", values),), labels=tuple(MODEL_NAMES.values()), note="MASE сравнивается с масштабом наивной ошибки обучения, а не гарантирует превосходство над baseline на тесте.")


def growth_chart(state):
    points = tuple((r.revenue_growth.value * 100, r.spread.value * 100) for r in state.diagnostics if r.revenue_growth.value is not None and r.spread.value is not None)
    labels = tuple(str(r.fiscal_year) for r in state.diagnostics if r.revenue_growth.value is not None and r.spread.value is not None)
    period = f" · {labels[0]}–{labels[-1]}" if labels else ""
    return ChartSpec("growth_spread", "Рост выручки × спред ROIC − WACC" + period, unit="% / процентные пункты", kind="ratio", chart_type="scatter", series=(PlotSeries("Годы", points),), labels=labels, note="Нулевые линии, не средние по отрасли. Координаты: рост выручки, %; спред, п.п. Связь не доказывает причинность.")
