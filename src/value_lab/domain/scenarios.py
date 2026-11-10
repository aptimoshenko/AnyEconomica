"""Связанная операционная модель: выручка, капитал и FCFF не прогнозируются изолированно."""

from __future__ import annotations

from dataclasses import dataclass, field

from .economics import economic_profit, fcff, invested_capital_roll_forward, nopat, operating_tax
from .results import DomainError, Issue
from .validation import finite, finite_tuple, nonnegative


@dataclass(frozen=True, slots=True)
class ScenarioBase:
    revenue: float
    invested_capital: float
    net_ppe: float
    nwc: float

    def __post_init__(self) -> None:
        object.__setattr__(self, "revenue", nonnegative("base.revenue", self.revenue))
        object.__setattr__(self, "invested_capital", finite("base.invested_capital", self.invested_capital))
        object.__setattr__(self, "net_ppe", nonnegative("base.net_ppe", self.net_ppe))
        object.__setattr__(self, "nwc", finite("base.nwc", self.nwc))


@dataclass(frozen=True, slots=True)
class ScenarioDrivers:
    """Годовые допущения; все непустые ряды имеют одинаковый горизонт."""

    sales_growth: tuple[float, ...]
    operating_margin: tuple[float, ...]
    capex_ratio: tuple[float, ...]
    da_ratio: tuple[float, ...]
    nwc_ratio: tuple[float, ...]
    wacc: tuple[float, ...]
    other_investment: tuple[float, ...] = field(default_factory=tuple)

    def __post_init__(self) -> None:
        names = ("sales_growth", "operating_margin", "capex_ratio", "da_ratio", "nwc_ratio", "wacc", "other_investment")
        for name in names:
            object.__setattr__(self, name, finite_tuple(name, getattr(self, name)))
        horizon = len(self.sales_growth)
        if horizon == 0:
            raise DomainError("Сценарий должен содержать хотя бы один год")
        if not self.other_investment:
            object.__setattr__(self, "other_investment", (0.0,) * horizon)
        for name in names:
            if len(getattr(self, name)) != horizon:
                raise DomainError(f"{name}: длина должна совпадать с sales_growth ({horizon})")
        for index, growth in enumerate(self.sales_growth):
            if growth <= -1:
                raise DomainError(f"sales_growth[{index}]: требуется значение больше -1")
        for name in ("capex_ratio", "da_ratio"):
            for index, value in enumerate(getattr(self, name)):
                if value < 0:
                    raise DomainError(f"{name}[{index}]: значение должно быть неотрицательным")
        for index, rate in enumerate(self.wacc):
            if rate < 0:
                raise DomainError(f"wacc[{index}]: отрицательная стоимость капитала не поддерживается")

    @classmethod
    def constant(
        cls,
        horizon: int,
        *,
        sales_growth: float,
        operating_margin: float,
        capex_ratio: float,
        da_ratio: float,
        nwc_ratio: float,
        wacc: float,
        other_investment: float = 0.0,
    ) -> ScenarioDrivers:
        if isinstance(horizon, bool) or not isinstance(horizon, int) or horizon < 1:
            raise DomainError("horizon: требуется целое число лет >= 1")
        values = {
            "sales_growth": sales_growth,
            "operating_margin": operating_margin,
            "capex_ratio": capex_ratio,
            "da_ratio": da_ratio,
            "nwc_ratio": nwc_ratio,
            "wacc": wacc,
            "other_investment": other_investment,
        }
        return cls(**{name: (value,) * horizon for name, value in values.items()})


@dataclass(frozen=True, slots=True)
class ScenarioYear:
    year_index: int
    revenue: float
    ebit: float
    operating_tax: float
    nopat: float
    capex: float
    depreciation_amortization: float
    nwc: float
    delta_nwc: float
    net_ppe: float
    opening_invested_capital: float
    invested_capital: float
    other_investment: float
    fcff: float
    economic_profit: float | None
    roic: float | None
    spread: float | None
    wacc: float
    issues: tuple[Issue, ...] = field(default_factory=tuple)


def project_scenario(base: ScenarioBase, drivers: ScenarioDrivers, tax_rate: float) -> tuple[ScenarioYear, ...]:
    """Детерминированный what-if расчёт, не причинная и не вероятностная модель."""
    rate = finite("tax_rate", tax_rate)
    if not 0 <= rate <= 1:
        raise DomainError("tax_rate: ставка задаётся долей в диапазоне [0; 1]")
    revenue = base.revenue
    ppe = base.net_ppe
    nwc = base.nwc
    capital = base.invested_capital
    results: list[ScenarioYear] = []

    for index in range(len(drivers.sales_growth)):
        opening_capital = capital
        revenue *= 1 + drivers.sales_growth[index]
        ebit = revenue * drivers.operating_margin[index]
        tax = operating_tax(ebit, rate)
        after_tax = nopat(ebit, rate)
        capex = revenue * drivers.capex_ratio[index]
        da = revenue * drivers.da_ratio[index]
        next_nwc = revenue * drivers.nwc_ratio[index]
        delta_nwc = next_nwc - nwc
        other = drivers.other_investment[index]
        next_ppe = ppe + capex - da
        if next_ppe < 0:
            raise DomainError(f"Год {index + 1}: NetPPE становится отрицательным; измените CapEx/амортизацию")
        next_capital = invested_capital_roll_forward(opening_capital, capex, da, delta_nwc, other)
        cash_flow = fcff(after_tax, da, capex, delta_nwc, other)
        ep = economic_profit(after_tax, opening_capital, drivers.wacc[index])
        issues = tuple(dict.fromkeys((*ep.economic_profit.issues, *ep.roic.issues, *ep.spread.issues)))
        results.append(ScenarioYear(
            year_index=index + 1,
            revenue=revenue,
            ebit=ebit,
            operating_tax=tax,
            nopat=after_tax,
            capex=capex,
            depreciation_amortization=da,
            nwc=next_nwc,
            delta_nwc=delta_nwc,
            net_ppe=next_ppe,
            opening_invested_capital=opening_capital,
            invested_capital=next_capital,
            other_investment=other,
            fcff=cash_flow,
            economic_profit=ep.economic_profit.value,
            roic=ep.roic.value,
            spread=ep.spread.value,
            wacc=drivers.wacc[index],
            issues=issues,
        ))
        ppe, nwc, capital = next_ppe, next_nwc, next_capital

    return tuple(results)
