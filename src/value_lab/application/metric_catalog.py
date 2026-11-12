"""Shared metric presentation metadata; no Qt and no financial recalculation."""

from dataclasses import dataclass


@dataclass(frozen=True)
class MetricSpec:
    key: str
    label: str
    unit: str = "USD млн"
    kind: str = "money"
    sources: tuple[str, ...] = ()
    explanation: str = ""


METRICS = {
    s.key: s for s in (
        MetricSpec("revenue", "Выручка", sources=("revenue",)),
        MetricSpec("revenue_growth", "Рост выручки", "%", "percent", ("revenue",), "Выручка / выручка предыдущего года − 1. При неположительной базе — N/A."),
        MetricSpec("ebit", "Операционная прибыль · EBIT", sources=("ebit",)),
        MetricSpec("operating_margin", "Операционная маржа", "%", "percent", ("ebit", "revenue"), "EBIT / выручка."),
        MetricSpec("net_income", "Чистая прибыль", sources=("net_income",)),
        MetricSpec("net_margin", "Чистая маржа", "%", "percent", ("net_income", "revenue"), "Чистая прибыль / выручка."),
        MetricSpec("nopat", "Операционная прибыль после налога · NOPAT", sources=("ebit",), explanation="EBIT минус текущий операционный налог. Налоговая ставка — допущение; немедленный возврат при убытке не моделируется."),
        MetricSpec("current_ratio", "Текущая ликвидность", "×", "ratio", ("current_assets", "current_liabilities"), "Оборотные активы / краткосрочные обязательства. Универсальный порог «хорошо» не задан."),
        MetricSpec("cash_and_st_investments", "Деньги и краткосрочные вложения", sources=("cash_and_equivalents", "short_term_investments")),
        MetricSpec("total_debt", "Общий долг", sources=("short_term_debt", "long_term_debt")),
        MetricSpec("net_debt", "Чистый долг", sources=("short_term_debt", "long_term_debt", "cash_and_equivalents", "short_term_investments")),
        MetricSpec("cfo", "Операционный денежный поток · CFO", sources=("cfo",)),
        MetricSpec("capex", "Капитальные вложения · CapEx", sources=("capex",), explanation="Положительная величина инвестиций. Рост сам по себе не означает улучшение или ухудшение."),
        MetricSpec("cash_flow_after_capex", "Денежный поток после CapEx", sources=("cfo", "capex"), explanation="CFO − CapEx. Это не автоматически FCFF."),
        MetricSpec("fcff_historical", "FCFF · аналитическая оценка", sources=("ebit",), explanation="NOPAT − изменение операционного инвестированного капитала. Применимость зависит от политики IC; это не строка отчётности. Начальные остатки относятся к предыдущему году."),
        MetricSpec("net_working_capital", "Оборотный капитал · NWC", sources=("current_assets", "current_liabilities"), explanation="Состав определяется политикой операционного капитала; отрицательное значение не является автоматически ошибкой."),
        MetricSpec("invested_capital_begin", "Инвестированный капитал · начало года", explanation="Операционный IC предыдущего года. Для первого года без начального остатка — N/A."),
        MetricSpec("invested_capital_end", "Инвестированный капитал · конец года", explanation="Операционные активы минус беспроцентные операционные обязательства по выбранной политике IC."),
        MetricSpec("roic", "Доходность капитала · ROIC", "%", "percent", (), "NOPAT / начальный IC. При IC ≤ 0 обычная интерпретация отключена."),
        MetricSpec("economic_profit", "Экономическая прибыль · EP", explanation="NOPAT − WACC × начальный IC. WACC — допущение; EP не является полной EVA с фирменными корректировками."),
        MetricSpec("spread", "Спред · ROIC − WACC", "%", "percent", (), "Спред положителен, когда ROIC превышает заданный WACC. При неопределённом ROIC — N/A."),
        MetricSpec("financing_capital_bridge", "Финансовый мост IC", explanation="Диагностический мост капитала по выбранной политике; не независимая оценка стоимости."),
        MetricSpec("bridge_difference", "Расхождение мостов IC", explanation="Разница операционного IC и финансового моста. Нулевое расхождение — согласованность определений, а не доказательство полной корректности классификации."),
    )
}

GROUPS = {
    "performance": ("Выручка и прибыль", ("revenue", "revenue_growth", "ebit", "operating_margin", "net_income", "net_margin", "nopat")),
    "cashflow": ("Денежные потоки", ("cfo", "capex", "cash_flow_after_capex", "fcff_historical")),
    "capital": ("Активы и капитал", ("net_working_capital", "invested_capital_begin", "invested_capital_end", "financing_capital_bridge", "bridge_difference")),
    "liquidity": ("Долг и ликвидность", ("total_debt", "cash_and_st_investments", "net_debt", "current_ratio")),
    "value": ("Создание стоимости", ("economic_profit", "roic", "spread")),
}


def metric_at(row, key):
    if key in ("financing_capital_bridge", "bridge_difference"):
        return getattr(row.ic_breakdown, key)
    return getattr(row, key)


def series_for(rows, key):
    """Keep missing values as None: never invent zeros or interpolate gaps."""
    return tuple((row.fiscal_year, metric_at(row, key).value) for row in rows)


def format_value(value, kind="money"):
    if value is None:
        return "N/A"
    if kind == "percent":
        return f"{value * 100:,.1f}%".replace(",", " ")
    if kind == "ratio":
        return f"{value:.2f}×"
    return f"{value:,.0f}".replace(",", " ")
