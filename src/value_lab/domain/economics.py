"""Экономическая прибыль, FCFF и дисконтирование по docs/MATH_SPEC.md."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field

from .results import DomainError, Issue, Metric
from .validation import finite, finite_tuple, nonnegative


def _tax_rate(value: float) -> float:
    rate = finite("tax_rate", value)
    if not 0 <= rate <= 1:
        raise DomainError("tax_rate: ставка задаётся долей в диапазоне [0; 1]")
    return rate


def _wacc(value: float) -> float:
    rate = finite("wacc", value)
    if rate < 0:
        raise DomainError("wacc: отрицательная стоимость капитала не поддерживается")
    return rate


def operating_tax(ebit: float, tax_rate: float) -> float:
    """Текущий операционный налог без немедленного возврата в убыточном году."""
    profit = finite("ebit", ebit)
    rate = _tax_rate(tax_rate)
    return profit * rate if profit > 0 else 0.0


def nopat(ebit: float, tax_rate: float) -> float:
    """Упрощённый NOPAT; не полная EVA с фирменными корректировками."""
    profit = finite("ebit", ebit)
    return profit - operating_tax(profit, tax_rate)


@dataclass(frozen=True, slots=True)
class EconomicProfitResult:
    economic_profit: Metric
    roic: Metric
    spread: Metric


def economic_profit(
    nopat_value: float,
    invested_capital_begin: float | None,
    wacc: float,
) -> EconomicProfitResult:
    """EP на начальном капитале; ROIC/спред не определены при IC <= 0 или пропуске."""
    profit = finite("nopat", nopat_value)
    rate = _wacc(wacc)
    if invested_capital_begin is None:
        issue = Issue(
            "missing_opening_invested_capital",
            "Нет капитала на начало года: EP, ROIC и спред не рассчитываются.",
        )
        return EconomicProfitResult(Metric(None, (issue,)), Metric(None, (issue,)), Metric(None, (issue,)))

    capital = finite("invested_capital_begin", invested_capital_begin)
    ep = profit - rate * capital
    if capital <= 0:
        issue = Issue(
            "non_positive_opening_invested_capital",
            "Начальный инвестированный капитал неположительный: обычные ROIC и спред не интерпретируются.",
        )
        warning = Issue(
            "ep_requires_capital_review",
            "EP показан арифметически, но требует проверки классификации капитала.",
        )
        return EconomicProfitResult(Metric(ep, (warning,)), Metric(None, (issue,)), Metric(None, (issue,)))

    roic = profit / capital
    return EconomicProfitResult(Metric(ep), Metric(roic), Metric(roic - rate))


def fcff(
    nopat_value: float,
    depreciation_amortization: float,
    capex: float,
    delta_nwc: float,
    other_investment: float = 0.0,
) -> float:
    """FCFF; CapEx и прочие инвестиции передаются положительными величинами."""
    return (
        finite("nopat", nopat_value)
        + nonnegative("depreciation_amortization", depreciation_amortization)
        - nonnegative("capex", capex)
        - finite("delta_nwc", delta_nwc)
        - finite("other_investment", other_investment)
    )


def invested_capital_roll_forward(
    invested_capital_begin: float,
    capex: float,
    depreciation_amortization: float,
    delta_nwc: float,
    other_investment: float = 0.0,
) -> float:
    """Упрощённый сценарный IC без приобретений, FX и обесценения."""
    return (
        finite("invested_capital_begin", invested_capital_begin)
        + nonnegative("capex", capex)
        - nonnegative("depreciation_amortization", depreciation_amortization)
        + finite("delta_nwc", delta_nwc)
        + finite("other_investment", other_investment)
    )


def _discount_factors(waccs: Sequence[float]) -> tuple[float, ...]:
    if not waccs:
        raise DomainError("waccs: нужен хотя бы один явный прогнозный год")
    factors: list[float] = []
    cumulative = 1.0
    for index, value in enumerate(waccs):
        rate = finite(f"waccs[{index}]", value)
        if rate < 0:
            raise DomainError(f"waccs[{index}]: отрицательная стоимость капитала не поддерживается")
        cumulative *= 1 + rate
        factors.append(1 / cumulative)
    return tuple(factors)


def terminal_value(next_fcff: float, terminal_wacc: float, terminal_growth: float) -> float:
    """Модель Гордона для уже согласованного устойчивого FCFF следующего года."""
    cash_flow = finite("terminal_next_fcff", next_fcff)
    rate = finite("terminal_wacc", terminal_wacc)
    growth = finite("terminal_growth", terminal_growth)
    if rate < 0:
        raise DomainError("terminal_wacc: отрицательная стоимость капитала не поддерживается")
    if growth <= -1:
        raise DomainError("terminal_growth: бессрочный рост должен быть больше -1")
    if rate <= growth:
        raise DomainError("terminal_value: требуется terminal_wacc > terminal_growth")
    return cash_flow / (rate - growth)


@dataclass(frozen=True, slots=True)
class DcfResult:
    pv_explicit: float
    terminal_value: float | None
    pv_terminal: float
    value_operations: float | None
    terminal_value_share: float | None
    issues: tuple[Issue, ...] = field(default_factory=tuple)


def dcf_valuation(
    cash_flows: Sequence[float],
    waccs: Sequence[float],
    *,
    terminal_next_fcff: float | None = None,
    terminal_wacc: float | None = None,
    terminal_growth: float | None = None,
) -> DcfResult:
    """PV явных FCFF; без TV полная стоимость бизнеса намеренно недоступна."""
    flows = finite_tuple("cash_flows", cash_flows)
    if not flows:
        raise DomainError("cash_flows: нужен хотя бы один явный прогнозный год")
    factors = _discount_factors(waccs)
    if len(flows) != len(factors):
        raise DomainError("cash_flows и waccs должны иметь одинаковую длину")
    pv_explicit = sum(flow * factor for flow, factor in zip(flows, factors, strict=True))
    terminal_args = (terminal_next_fcff, terminal_wacc, terminal_growth)
    if all(value is None for value in terminal_args):
        issue = Issue(
            "terminal_value_disabled",
            "Показан только PV явных потоков; это не полная стоимость бизнеса.",
        )
        return DcfResult(pv_explicit, None, 0.0, None, None, (issue,))
    if any(value is None for value in terminal_args):
        raise DomainError("Для терминальной стоимости заполните все три параметра либо отключите её")

    tv = terminal_value(terminal_next_fcff, terminal_wacc, terminal_growth)  # type: ignore[arg-type]
    pv_terminal = tv * factors[-1]
    total = pv_explicit + pv_terminal
    issues: list[Issue] = []
    share: float | None
    if total == 0:
        share = None
        issues.append(Issue("undefined_terminal_share", "Доля TV не определена при нулевой оценке."))
    else:
        share = pv_terminal / total
    if total <= 0:
        issues.append(Issue("non_positive_operations_value", "Неположительная модельная оценка требует проверки допущений."))
    return DcfResult(pv_explicit, tv, pv_terminal, total, share, tuple(issues))


def economic_profit_valuation(
    opening_invested_capital: float,
    economic_profits: Sequence[float],
    waccs: Sequence[float],
    *,
    terminal_next_ep: float,
    terminal_wacc: float,
    terminal_growth: float,
) -> float:
    """IC_0 + PV(EP) для независимой сверки с согласованным DCF."""
    capital = finite("opening_invested_capital", opening_invested_capital)
    result = dcf_valuation(
        economic_profits,
        waccs,
        terminal_next_fcff=terminal_next_ep,
        terminal_wacc=terminal_wacc,
        terminal_growth=terminal_growth,
    )
    if result.value_operations is None:  # защита контракта, терминальный блок здесь обязателен
        raise DomainError("Для EP-оценки требуется терминальный блок")
    return capital + result.value_operations
