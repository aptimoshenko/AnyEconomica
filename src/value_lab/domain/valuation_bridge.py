"""Сценарный терминальный год N+1, мост к собственному капиталу (Equity Bridge) и сетка чувствительности WACC x g."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field

from .economics import DcfResult, dcf_valuation, economic_profit_valuation
from .results import DomainError, Issue, Metric
from .scenarios import ScenarioBase, ScenarioDrivers, ScenarioYear, project_scenario
from .validation import finite, finite_tuple, nonnegative


@dataclass(frozen=True, slots=True)
class TerminalYearConfig:
    """
    Параметры устойчивого постпрогнозного года N+1 по docs/MATH_SPEC.md:
    NOPAT_(N+1) = NOPAT_N * (1 + g)
    reinvestment_rate = g / ROIC_terminal (при g != 0)
    FCFF_(N+1) = NOPAT_(N+1) * (1 - reinvestment_rate)
    """

    terminal_growth: float
    terminal_wacc: float
    terminal_roic: float | None = None
    enabled: bool = True

    def __post_init__(self) -> None:
        g = finite("terminal_growth", self.terminal_growth)
        w = finite("terminal_wacc", self.terminal_wacc)
        if w < 0:
            raise DomainError("terminal_wacc: отрицательная стоимость капитала не поддерживается")
        if g <= -1:
            raise DomainError("terminal_growth: бессрочный темп роста должен быть больше -1")
        object.__setattr__(self, "terminal_growth", g)
        object.__setattr__(self, "terminal_wacc", w)
        if self.terminal_roic is not None:
            object.__setattr__(self, "terminal_roic", finite("terminal_roic", self.terminal_roic))


@dataclass(frozen=True, slots=True)
class TerminalYearResult:
    enabled: bool
    nopat_next: float | None
    reinvestment_rate: float | None
    fcff_next: float | None
    ep_next: float | None
    issues: tuple[Issue, ...] = field(default_factory=tuple)


def compute_terminal_year(
    last_year: ScenarioYear,
    config: TerminalYearConfig,
) -> TerminalYearResult:
    """
    Рассчитывает показатели устойчивого терминального года N+1.
    Если устойчивость не выполняется (NOPAT_N <= 0, WACC <= g, ROIC_terminal <= 0 или reinvestment >= 1),
    терминальный блок отключается с явной причиной в issues (не маскируется фиктивным числом).
    """
    if not config.enabled:
        return TerminalYearResult(
            enabled=False,
            nopat_next=None,
            reinvestment_rate=None,
            fcff_next=None,
            ep_next=None,
            issues=(Issue("terminal_disabled_by_user", "Терминальная стоимость отключена настройками сценария."),),
        )
    if config.terminal_wacc <= config.terminal_growth:
        return TerminalYearResult(
            enabled=False,
            nopat_next=None,
            reinvestment_rate=None,
            fcff_next=None,
            ep_next=None,
            issues=(
                Issue(
                    "invalid_terminal_spread",
                    f"Терминальная стоимость не рассчитывается: WACC ({config.terminal_wacc:.2%}) <= g ({config.terminal_growth:.2%}).",
                ),
            ),
        )
    if last_year.nopat <= 0:
        return TerminalYearResult(
            enabled=False,
            nopat_next=None,
            reinvestment_rate=None,
            fcff_next=None,
            ep_next=None,
            issues=(
                Issue(
                    "non_positive_terminal_nopat",
                    "NOPAT последнего прогнозного года неположителен: бессрочная модель Гордона неприменима без выхода на устойчивую прибыль.",
                ),
            ),
        )

    nopat_next = last_year.nopat * (1.0 + config.terminal_growth)
    roic_term = config.terminal_roic if config.terminal_roic is not None else last_year.roic

    if config.terminal_growth == 0.0:
        reinv = 0.0
    else:
        if roic_term is None or roic_term <= 0:
            return TerminalYearResult(
                enabled=False,
                nopat_next=nopat_next,
                reinvestment_rate=None,
                fcff_next=None,
                ep_next=None,
                issues=(
                    Issue(
                        "non_positive_terminal_roic",
                        "Неположительный или неопределённый терминальный ROIC при ненулевом росте g: норма реинвестирования g/ROIC не интерпретируется.",
                    ),
                ),
            )
        reinv = config.terminal_growth / roic_term
        if reinv >= 1.0:
            return TerminalYearResult(
                enabled=False,
                nopat_next=nopat_next,
                reinvestment_rate=reinv,
                fcff_next=None,
                ep_next=None,
                issues=(
                    Issue(
                        "unsustainable_terminal_reinvestment",
                        f"Норма реинвестирования g/ROIC = {reinv:.1%} >= 100%: бессрочный поток FCFF_(N+1) неположителен.",
                    ),
                ),
            )

    fcff_next = nopat_next * (1.0 - reinv)
    # В согласованной модели Коллера:
    # V_ops = IC_0 + sum_{t=1..N} DF_t * EP_t + DF_N * TV_EP_N,
    # где TV_EP_N = TV_DCF_N - IC_N = FCFF_(N+1) / (WACC - g) - IC_N = (FCFF_(N+1) - (WACC - g) * IC_N) / (WACC - g).
    # Таким образом, эквивалентный терминальный поток для economic_profit_valuation равен:
    # EP_(N+1)_equiv = FCFF_(N+1) - (WACC_terminal - g_terminal) * IC_N.
    ep_next_equiv = fcff_next - (config.terminal_wacc - config.terminal_growth) * last_year.invested_capital
    return TerminalYearResult(
        enabled=True,
        nopat_next=nopat_next,
        reinvestment_rate=reinv,
        fcff_next=fcff_next,
        ep_next=ep_next_equiv,
        issues=(),
    )


@dataclass(frozen=True, slots=True)
class EquityBridgeInputs:
    """
    Параметры моста от операционной стоимости бизнеса (V_operations) к стоимости собственного капитала (Equity Value):
    EquityValue = V_operations + NonOperatingAssets - TotalDebt - OtherClaims
    Денежные средства включаются в NonOperatingAssets только если они исключены из операционного IC.
    """

    non_operating_cash: float = 0.0
    other_non_operating_assets: float = 0.0
    total_debt: float = 0.0
    pension_and_postretirement_claims: float = 0.0
    minority_interest_and_preferred: float = 0.0
    cash_excluded_from_operating_ic: bool = True

    def __post_init__(self) -> None:
        object.__setattr__(self, "non_operating_cash", nonnegative("non_operating_cash", self.non_operating_cash))
        object.__setattr__(
            self, "other_non_operating_assets", nonnegative("other_non_operating_assets", self.other_non_operating_assets)
        )
        object.__setattr__(self, "total_debt", nonnegative("total_debt", self.total_debt))
        object.__setattr__(
            self,
            "pension_and_postretirement_claims",
            nonnegative("pension_and_postretirement_claims", self.pension_and_postretirement_claims),
        )
        object.__setattr__(
            self,
            "minority_interest_and_preferred",
            nonnegative("minority_interest_and_preferred", self.minority_interest_and_preferred),
        )


@dataclass(frozen=True, slots=True)
class EquityBridgeResult:
    value_operations: Metric
    non_operating_assets_added: float
    total_debt_deducted: float
    other_claims_deducted: float
    equity_value: Metric
    issues: tuple[Issue, ...] = field(default_factory=tuple)


def compute_equity_bridge(
    value_operations: float | None,
    inputs: EquityBridgeInputs,
    upstream_issues: Sequence[Issue] = (),
) -> EquityBridgeResult:
    """Строит явный мост от стоимости операционного бизнеса к модельной оценке собственного капитала."""
    non_op = (inputs.non_operating_cash if inputs.cash_excluded_from_operating_ic else 0.0) + inputs.other_non_operating_assets
    other_claims = inputs.pension_and_postretirement_claims + inputs.minority_interest_and_preferred
    issues = list(upstream_issues)
    if not inputs.cash_excluded_from_operating_ic and inputs.non_operating_cash > 0:
        issues.append(
            Issue(
                "cash_omitted_to_avoid_double_counting",
                "Денежные средства уже включены в операционный IC и не добавляются повторно в Equity Bridge.",
            )
        )

    if value_operations is None:
        issues.append(
            Issue(
                "equity_bridge_unavailable_without_v_ops",
                "Полная операционная стоимость V_operations недоступна (терминальная стоимость отключена): полная оценка собственного капитала не рассчитывается.",
            )
        )
        return EquityBridgeResult(
            value_operations=Metric(None, tuple(issues)),
            non_operating_assets_added=non_op,
            total_debt_deducted=inputs.total_debt,
            other_claims_deducted=other_claims,
            equity_value=Metric(None, tuple(issues)),
            issues=tuple(issues),
        )

    v_ops = finite("value_operations", value_operations)
    eq_val = v_ops + non_op - inputs.total_debt - other_claims
    if eq_val <= 0:
        issues.append(
            Issue(
                "non_positive_model_equity_value",
                "Модельная оценка собственного капитала неположительна (долговая и пенсионная нагрузка превышает расчётную стоимость операций при заданных допущениях). Это условный модельный результат, а не рыночная котировка.",
            )
        )
    return EquityBridgeResult(
        value_operations=Metric(v_ops),
        non_operating_assets_added=non_op,
        total_debt_deducted=inputs.total_debt,
        other_claims_deducted=other_claims,
        equity_value=Metric(eq_val, tuple(issues)),
        issues=tuple(issues),
    )


@dataclass(frozen=True, slots=True)
class ScenarioValuationBundle:
    """Полный результат расчёта сценария: пошаговая таблица, DCF, сверка с EP, Equity Bridge и операционный дефицит."""

    scenario_id: str
    name: str
    description: str
    base: ScenarioBase
    drivers: ScenarioDrivers
    tax_rate: float
    years: tuple[ScenarioYear, ...]
    terminal_config: TerminalYearConfig
    terminal_result: TerminalYearResult
    dcf: DcfResult
    ep_valuation: float | None
    dcf_ep_reconciliation_diff: float | None
    equity_bridge: EquityBridgeResult
    cumulative_explicit_fcff: float
    operating_fcff_deficit_years: tuple[int, ...]


def evaluate_scenario_bundle(
    *,
    scenario_id: str,
    name: str,
    description: str,
    base: ScenarioBase,
    drivers: ScenarioDrivers,
    tax_rate: float,
    terminal_config: TerminalYearConfig,
    bridge_inputs: EquityBridgeInputs,
) -> ScenarioValuationBundle:
    """Выполняет полный детерминированный расчёт сценария со сверкой DCF и IC_0 + PV(EP)."""
    years = project_scenario(base, drivers, tax_rate=tax_rate)
    term_res = compute_terminal_year(years[-1], terminal_config)

    cash_flows = [y.fcff for y in years]
    waccs = list(drivers.wacc)

    if term_res.enabled and term_res.fcff_next is not None:
        dcf_res = dcf_valuation(
            cash_flows,
            waccs,
            terminal_next_fcff=term_res.fcff_next,
            terminal_wacc=terminal_config.terminal_wacc,
            terminal_growth=terminal_config.terminal_growth,
        )
    else:
        dcf_res = dcf_valuation(cash_flows, waccs)
        merged_issues = tuple(dict.fromkeys((*term_res.issues, *dcf_res.issues)))
        dcf_res = DcfResult(
            pv_explicit=dcf_res.pv_explicit,
            terminal_value=None,
            pv_terminal=0.0,
            value_operations=None,
            terminal_value_share=None,
            issues=merged_issues,
        )

    # Независимая сверка с IC_0 + PV(EP) при доступном терминальном блоке
    ep_val: float | None = None
    reconcil_diff: float | None = None
    if (
        term_res.enabled
        and term_res.ep_next is not None
        and dcf_res.value_operations is not None
        and all(y.economic_profit is not None for y in years)
    ):
        ep_series = [float(y.economic_profit) for y in years if y.economic_profit is not None]
        ep_val = economic_profit_valuation(
            base.invested_capital,
            ep_series,
            waccs,
            terminal_next_ep=term_res.ep_next,
            terminal_wacc=terminal_config.terminal_wacc,
            terminal_growth=terminal_config.terminal_growth,
        )
        reconcil_diff = dcf_res.value_operations - ep_val

    eq_bridge = compute_equity_bridge(dcf_res.value_operations, bridge_inputs, dcf_res.issues)
    cum_fcff = sum(cash_flows)
    deficit_years = tuple(y.year_index for y in years if y.fcff < 0)

    return ScenarioValuationBundle(
        scenario_id=scenario_id,
        name=name,
        description=description,
        base=base,
        drivers=drivers,
        tax_rate=tax_rate,
        years=years,
        terminal_config=terminal_config,
        terminal_result=term_res,
        dcf=dcf_res,
        ep_valuation=ep_val,
        dcf_ep_reconciliation_diff=reconcil_diff,
        equity_bridge=eq_bridge,
        cumulative_explicit_fcff=cum_fcff,
        operating_fcff_deficit_years=deficit_years,
    )


@dataclass(frozen=True, slots=True)
class SensitivityCell:
    wacc: float
    terminal_growth: float
    value_operations: Metric
    equity_value: Metric
    terminal_value_share: Metric


@dataclass(frozen=True, slots=True)
class SensitivityGridResult:
    wacc_values: tuple[float, ...]
    growth_values: tuple[float, ...]
    cells: tuple[tuple[SensitivityCell, ...], ...]


def compute_wacc_growth_sensitivity(
    base: ScenarioBase,
    drivers: ScenarioDrivers,
    tax_rate: float,
    *,
    wacc_grid: Sequence[float],
    growth_grid: Sequence[float],
    terminal_roic: float | None = None,
    bridge_inputs: EquityBridgeInputs = EquityBridgeInputs(),
) -> SensitivityGridResult:
    """
    Двумерная сетка чувствительности WACC x g.
    На каждом узле (wacc_i, g_j) пересчитываются коэффициенты дисконтирования явного периода,
    терминальный год N+1, стоимость операций, доля TV и мост к собственному капиталу.
    Недопустимые ячейки (wacc_i <= g_j или неустойчивое реинвестирование) возвращают Metric(None, issues).
    """
    w_tuple = finite_tuple("wacc_grid", wacc_grid)
    g_tuple = finite_tuple("growth_grid", growth_grid)
    if not w_tuple or not g_tuple:
        raise DomainError("Сетка чувствительности должна содержать хотя бы одно значение WACC и g")
    for w in w_tuple:
        if w < 0:
            raise DomainError("wacc_grid: отрицательный WACC не поддерживается")
    for g in g_tuple:
        if g <= -1:
            raise DomainError("growth_grid: бессрочный темп роста должен быть больше -1")

    horizon = len(drivers.sales_growth)
    rows: list[tuple[SensitivityCell, ...]] = []
    for w in w_tuple:
        row_cells: list[SensitivityCell] = []
        w_drivers = ScenarioDrivers(
            sales_growth=drivers.sales_growth,
            operating_margin=drivers.operating_margin,
            capex_ratio=drivers.capex_ratio,
            da_ratio=drivers.da_ratio,
            nwc_ratio=drivers.nwc_ratio,
            wacc=(w,) * horizon,
            other_investment=drivers.other_investment,
        )
        proj_years = project_scenario(base, w_drivers, tax_rate=tax_rate)
        flows = [y.fcff for y in proj_years]
        for g in g_tuple:
            t_cfg = TerminalYearConfig(
                terminal_growth=g,
                terminal_wacc=w,
                terminal_roic=terminal_roic,
                enabled=True,
            )
            t_res = compute_terminal_year(proj_years[-1], t_cfg)
            if not t_res.enabled or t_res.fcff_next is None:
                v_ops_m = Metric(None, t_res.issues)
                eq_m = Metric(None, t_res.issues)
                tv_share_m = Metric(None, t_res.issues)
            else:
                dcf_r = dcf_valuation(
                    flows,
                    [w] * horizon,
                    terminal_next_fcff=t_res.fcff_next,
                    terminal_wacc=w,
                    terminal_growth=g,
                )
                eq_r = compute_equity_bridge(dcf_r.value_operations, bridge_inputs, dcf_r.issues)
                v_ops_m = Metric(dcf_r.value_operations, dcf_r.issues)
                eq_m = eq_r.equity_value
                tv_share_m = (
                    Metric(dcf_r.terminal_value_share, dcf_r.issues)
                    if dcf_r.terminal_value_share is not None
                    else Metric(None, dcf_r.issues)
                )
            row_cells.append(
                SensitivityCell(
                    wacc=w,
                    terminal_growth=g,
                    value_operations=v_ops_m,
                    equity_value=eq_m,
                    terminal_value_share=tv_share_m,
                )
            )
        rows.append(tuple(row_cells))

    return SensitivityGridResult(
        wacc_values=w_tuple,
        growth_values=g_tuple,
        cells=tuple(rows),
    )
