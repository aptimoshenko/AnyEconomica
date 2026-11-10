"""Историческая диагностика, политика инвестированного капитала и сверка мостов по docs/MATH_SPEC.md."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

from .economics import economic_profit, fcff, nopat, operating_tax
from .observations import Observation
from .results import DomainError, Issue, Metric
from .validation import finite


@dataclass(frozen=True, slots=True)
class InvestedCapitalPolicy:
    """
    Явная версионируемая политика расчёта инвестированного капитала (IC).
    Операционный подход:
      OperatingWorkingCapital = (CurrentAssets - ExcludedCurrentAssets) - (CurrentLiabilities - ShortTermDebt)
      InvestedCapital = OperatingWorkingCapital + NetPPE + Intangibles + Goodwill (если включён)
    Финансовый мост (диагностическая сверка, не слепая подстановка):
      FinancingCapital = TotalEquity + TotalDebt - NonOperatingCash
    """

    policy_id: str = "boeing_ic_operating_v1"
    exclude_cash_from_ic: bool = True
    exclude_short_term_investments_from_ic: bool = True
    include_goodwill: bool = True
    include_intangibles: bool = True
    treat_customer_advances_as_operating: bool = True
    include_pension_in_operating_ic: bool = False
    capitalize_rd: bool = False
    description: str = (
        "Операционный капитал: (Оборотные активы без денежных средств и краткосрочных финвложений) "
        "минус безпроцентные краткосрочные обязательства (включая авансы заказчиков), "
        "плюс чистые основные средства (Net PP&E), нематериальные активы и гудвилл. "
        "Пенсионные обязательства и долговой капитал учитываются в мосте к стоимости собственного капитала."
    )


@dataclass(frozen=True, slots=True)
class InvestedCapitalBreakdown:
    """Детализация операционного капитала и сверка с финансовым мостом за один год."""

    fiscal_year: int
    operating_current_assets: Metric
    non_interest_current_liabilities: Metric
    net_working_capital: Metric
    ppe_net: Metric
    goodwill_and_intangibles: Metric
    invested_capital_operating: Metric
    total_debt: Metric
    non_operating_cash_and_st_inv: Metric
    total_equity: Metric
    financing_capital_bridge: Metric
    bridge_difference: Metric
    policy_id: str


@dataclass(frozen=True, slots=True)
class YearlyDiagnosticRow:
    """Набор из 18 ключевых диагностических показателей за один финансовый год."""

    fiscal_year: int
    revenue: Metric
    revenue_growth: Metric
    ebit: Metric
    operating_margin: Metric
    net_income: Metric
    net_margin: Metric
    nopat: Metric
    current_ratio: Metric
    cash_and_st_investments: Metric
    total_debt: Metric
    net_debt: Metric
    cfo: Metric
    capex: Metric
    cash_flow_after_capex: Metric
    fcff_historical: Metric
    net_working_capital: Metric
    invested_capital_end: Metric
    invested_capital_begin: Metric
    roic: Metric
    economic_profit: Metric
    spread: Metric
    ic_breakdown: InvestedCapitalBreakdown


def _get_val(year_obs: Mapping[str, Observation], metric_id: str, label_ru: str) -> Metric:
    obs = year_obs.get(metric_id)
    if obs is None or obs.value is None:
        return Metric(
            None,
            (Issue(f"missing_{metric_id}", f"Отсутствует показатель «{label_ru}» ({metric_id})."),),
        )
    return Metric(obs.value)


def _safe_ratio(
    numerator: Metric,
    denominator: Metric,
    *,
    zero_code: str,
    zero_msg: str,
    neg_code: str | None = None,
    neg_msg: str | None = None,
) -> Metric:
    issues = list(dict.fromkeys((*numerator.issues, *denominator.issues)))
    if numerator.value is None or denominator.value is None:
        return Metric(None, tuple(issues))
    if denominator.value == 0:
        issues.append(Issue(zero_code, zero_msg))
        return Metric(None, tuple(issues))
    if neg_code is not None and denominator.value < 0:
        issues.append(Issue(neg_code, neg_msg or zero_msg))
        return Metric(None, tuple(issues))
    return Metric(numerator.value / denominator.value, tuple(issues))


def compute_ic_breakdown(
    fiscal_year: int,
    year_obs: Mapping[str, Observation],
    policy: InvestedCapitalPolicy = InvestedCapitalPolicy(),
) -> InvestedCapitalBreakdown:
    """Расчёт операционного инвестированного капитала и сверка с финансовым мостом."""
    ca = _get_val(year_obs, "current_assets", "Оборотные активы")
    cash = _get_val(year_obs, "cash_and_equivalents", "Денежные средства и эквиваленты")
    st_inv_obs = year_obs.get("short_term_investments")
    st_inv_val = st_inv_obs.value if (st_inv_obs and st_inv_obs.value is not None) else 0.0

    cl = _get_val(year_obs, "current_liabilities", "Краткосрочные обязательства")
    st_debt_obs = year_obs.get("short_term_debt")
    st_debt_val = st_debt_obs.value if (st_debt_obs and st_debt_obs.value is not None) else 0.0
    lt_debt = _get_val(year_obs, "long_term_debt", "Долгосрочный долг")

    ppe = _get_val(year_obs, "ppe_net", "Основные средства (Net PP&E)")
    gw_obs = year_obs.get("goodwill")
    gw_val = gw_obs.value if (gw_obs and gw_obs.value is not None) else 0.0
    intang_obs = year_obs.get("intangibles_net")
    intang_val = intang_obs.value if (intang_obs and intang_obs.value is not None) else 0.0

    eq_obs = year_obs.get("total_equity") or year_obs.get("shareholders_equity")
    eq_metric = (
        Metric(eq_obs.value)
        if (eq_obs and eq_obs.value is not None)
        else Metric(None, (Issue("missing_equity", "Отсутствует итоговый собственный капитал."),))
    )

    # Неоперационные денежные средства
    if cash.value is not None:
        non_op_cash_val = (cash.value if policy.exclude_cash_from_ic else 0.0) + (
            st_inv_val if policy.exclude_short_term_investments_from_ic else 0.0
        )
        non_op_cash = Metric(non_op_cash_val)
    else:
        non_op_cash = Metric(None, cash.issues)

    # Операционные оборотные активы
    if ca.value is not None and non_op_cash.value is not None:
        op_ca = Metric(ca.value - non_op_cash.value)
    else:
        op_ca = Metric(None, tuple(dict.fromkeys((*ca.issues, *non_op_cash.issues))))

    # Безпроцентные краткосрочные обязательства
    if cl.value is not None:
        nibcl_val = cl.value - st_debt_val
        if not policy.treat_customer_advances_as_operating:
            adv_obs = year_obs.get("customer_advances")
            if adv_obs and adv_obs.value is not None:
                nibcl_val -= adv_obs.value
        nibcl = Metric(nibcl_val)
    else:
        nibcl = Metric(None, cl.issues)

    # Чистый операционный оборотный капитал (NWC)
    if op_ca.value is not None and nibcl.value is not None:
        nwc_val = op_ca.value - nibcl.value
        nwc_issues: list[Issue] = []
        if nwc_val < 0:
            nwc_issues.append(
                Issue(
                    "negative_operating_nwc",
                    "Отрицательный операционный NWC (характерно при крупных авансах заказчиков).",
                )
            )
        nwc = Metric(nwc_val, tuple(nwc_issues))
    else:
        nwc = Metric(None, tuple(dict.fromkeys((*op_ca.issues, *nibcl.issues))))

    gw_intang_val = (gw_val if policy.include_goodwill else 0.0) + (
        intang_val if policy.include_intangibles else 0.0
    )
    gw_intang = Metric(gw_intang_val)

    # Итого операционный инвестированный капитал (IC)
    if nwc.value is not None and ppe.value is not None:
        ic_val = nwc.value + ppe.value + gw_intang_val
        if policy.include_pension_in_operating_ic:
            pen_obs = year_obs.get("pension_liability")
            if pen_obs and pen_obs.value is not None:
                ic_val -= pen_obs.value
        ic_issues: list[Issue] = []
        if ic_val <= 0:
            ic_issues.append(
                Issue(
                    "non_positive_invested_capital",
                    "Инвестированный капитал неположительный из-за отрицательного NWC/авансов.",
                )
            )
        ic_op = Metric(ic_val, tuple(ic_issues))
    else:
        ic_op = Metric(None, tuple(dict.fromkeys((*nwc.issues, *ppe.issues))))

    # Общий процентный долг
    if lt_debt.value is not None:
        debt = Metric(st_debt_val + lt_debt.value)
    else:
        debt = Metric(None, lt_debt.issues)

    # Финансовый мост: TotalEquity + TotalDebt - NonOperatingCash
    if eq_metric.value is not None and debt.value is not None and non_op_cash.value is not None:
        fin_val = eq_metric.value + debt.value - non_op_cash.value
        fin_issues: list[Issue] = []
        if eq_metric.value < 0:
            fin_issues.append(
                Issue(
                    "negative_book_equity",
                    "Балансовый собственный капитал отрицательный (накопленный дефицит/выкуп акций).",
                )
            )
        fin_bridge = Metric(fin_val, tuple(fin_issues))
    else:
        fin_bridge = Metric(
            None,
            tuple(dict.fromkeys((*eq_metric.issues, *debt.issues, *non_op_cash.issues))),
        )

    if ic_op.value is not None and fin_bridge.value is not None:
        diff_val = ic_op.value - fin_bridge.value
        diff_issues = (
            Issue(
                "ic_bridge_reconciliation_note",
                "Разница между операционным IC и финансовым мостом отражает пенсионные обязательства, "
                "клиентское финансирование (Boeing Capital), отложенные налоги и прочие долгосрочные статьи.",
            ),
        )
        bridge_diff = Metric(diff_val, diff_issues)
    else:
        bridge_diff = Metric(None, tuple(dict.fromkeys((*ic_op.issues, *fin_bridge.issues))))

    return InvestedCapitalBreakdown(
        fiscal_year=fiscal_year,
        operating_current_assets=op_ca,
        non_interest_current_liabilities=nibcl,
        net_working_capital=nwc,
        ppe_net=ppe,
        goodwill_and_intangibles=gw_intang,
        invested_capital_operating=ic_op,
        total_debt=debt,
        non_operating_cash_and_st_inv=non_op_cash,
        total_equity=eq_metric,
        financing_capital_bridge=fin_bridge,
        bridge_difference=bridge_diff,
        policy_id=policy.policy_id,
    )


def compute_historical_diagnostics(
    selected_observations: Mapping[tuple[str, int], Observation],
    *,
    wacc: float,
    tax_rate: float = 0.21,
    policy: InvestedCapitalPolicy = InvestedCapitalPolicy(),
    years: Sequence[int] | None = None,
) -> tuple[YearlyDiagnosticRow, ...]:
    """
    Строит полный ряд исторической диагностики по отобранным наблюдениям.
    Не использует сценарный roll-forward для исторического IC: каждый год рассчитывается по фактическому балансу,
    а в качестве IC_(t-1) для года t берётся фактический IC конца года (t-1), только если год (t-1) присутствует.
    """
    rate_wacc = finite("wacc", wacc)
    if rate_wacc < 0:
        raise DomainError("wacc: отрицательная стоимость капитала не поддерживается")
    rate_tax = finite("tax_rate", tax_rate)
    if not 0 <= rate_tax <= 1:
        raise DomainError("tax_rate: ставка задаётся долей в диапазоне [0; 1]")

    by_year: dict[int, dict[str, Observation]] = {}
    for (m_id, fy), obs in selected_observations.items():
        by_year.setdefault(fy, {})[m_id] = obs

    sorted_years = sorted(years) if years is not None else sorted(by_year.keys())
    ic_by_year: dict[int, InvestedCapitalBreakdown] = {
        fy: compute_ic_breakdown(fy, by_year.get(fy, {}), policy) for fy in sorted_years
    }

    rows: list[YearlyDiagnosticRow] = []
    for fy in sorted_years:
        y_obs = by_year.get(fy, {})
        prev_obs = by_year.get(fy - 1, {})

        rev = _get_val(y_obs, "revenue", "Выручка")
        prev_rev = _get_val(prev_obs, "revenue", "Выручка предыдущего года") if (fy - 1) in by_year else Metric(
            None,
            (Issue("missing_prior_year_revenue", f"Нет наблюдений за {fy - 1} год для расчёта темпа роста выручки."),),
        )
        if rev.value is not None and prev_rev.value is not None:
            if prev_rev.value <= 0:
                rev_growth = Metric(
                    None,
                    (Issue("non_positive_base_revenue", "Базовая выручка неположительна: темп роста не определён."),),
                )
            else:
                rev_growth = Metric(rev.value / prev_rev.value - 1.0)
        else:
            rev_growth = Metric(None, tuple(dict.fromkeys((*rev.issues, *prev_rev.issues))))

        ebit = _get_val(y_obs, "ebit", "Операционная прибыль (EBIT)")
        net_inc = _get_val(y_obs, "net_income", "Чистая прибыль")

        op_margin = _safe_ratio(
            ebit,
            rev,
            zero_code="zero_revenue_for_margin",
            zero_msg="Нулевая выручка: операционная рентабельность не определена.",
            neg_code="negative_revenue_for_margin",
            neg_msg="Отрицательная выручка: рентабельность не интерпретируется.",
        )
        net_margin = _safe_ratio(
            net_inc,
            rev,
            zero_code="zero_revenue_for_margin",
            zero_msg="Нулевая выручка: чистая рентабельность не определена.",
            neg_code="negative_revenue_for_margin",
            neg_msg="Отрицательная выручка: рентабельность не интерпретируется.",
        )

        if ebit.value is not None:
            nopat_val = nopat(ebit.value, rate_tax)
            nopat_issues: list[Issue] = []
            if ebit.value <= 0:
                nopat_issues.append(
                    Issue(
                        "zero_tax_on_operating_loss",
                        "Операционный убыток: текущий операционный налог принят равным 0 (без мгновенного налогового возврата).",
                    )
                )
            nopat_metric = Metric(nopat_val, tuple(nopat_issues))
        else:
            nopat_metric = Metric(None, ebit.issues)

        ca = _get_val(y_obs, "current_assets", "Оборотные активы")
        cl = _get_val(y_obs, "current_liabilities", "Краткосрочные обязательства")
        curr_ratio = _safe_ratio(
            ca,
            cl,
            zero_code="zero_current_liabilities",
            zero_msg="Краткосрочные обязательства равны 0: коэффициент текущей ликвидности не определён.",
            neg_code="negative_current_liabilities",
            neg_msg="Отрицательные краткосрочные обязательства: коэффициент текущей ликвидности не определён.",
        )

        ic_cur = ic_by_year[fy]
        cash_st = ic_cur.non_operating_cash_and_st_inv
        debt = ic_cur.total_debt
        if debt.value is not None and cash_st.value is not None:
            net_debt = Metric(debt.value - cash_st.value)
        else:
            net_debt = Metric(None, tuple(dict.fromkeys((*debt.issues, *cash_st.issues))))

        cfo_m = _get_val(y_obs, "cfo", "Операционный денежный поток (CFO)")
        capex_raw = _get_val(y_obs, "capex", "Капитальные затраты (CapEx)")
        if capex_raw.value is not None:
            # В аналитической модели CapEx всегда хранится положительной величиной инвестиций
            capex_pos = abs(capex_raw.value)
            capex_m = Metric(capex_pos)
        else:
            capex_m = Metric(None, capex_raw.issues)

        if cfo_m.value is not None and capex_m.value is not None:
            cf_after_capex = Metric(
                cfo_m.value - capex_m.value,
                (
                    Issue(
                        "cfo_minus_capex_not_fcff",
                        "CashFlowAfterCapEx = CFO − CapEx включает процентные потоки и не равен операционному FCFF.",
                    ),
                ),
            )
        else:
            cf_after_capex = Metric(None, tuple(dict.fromkeys((*cfo_m.issues, *capex_m.issues))))

        da_m = _get_val(y_obs, "depreciation_amortization", "Амортизация (D&A)")
        nwc_cur = ic_cur.net_working_capital
        prev_ic_bd = ic_by_year.get(fy - 1)

        if prev_ic_bd is not None and prev_ic_bd.net_working_capital.value is not None and nwc_cur.value is not None:
            delta_nwc_val = nwc_cur.value - prev_ic_bd.net_working_capital.value
            if nopat_metric.value is not None and da_m.value is not None and capex_m.value is not None and da_m.value >= 0:
                fcff_val = fcff(nopat_metric.value, da_m.value, capex_m.value, delta_nwc_val)
                fcff_m = Metric(fcff_val)
            else:
                fcff_m = Metric(
                    None,
                    tuple(dict.fromkeys((*nopat_metric.issues, *da_m.issues, *capex_m.issues))),
                )
        else:
            fcff_m = Metric(
                None,
                (
                    Issue(
                        "missing_prior_nwc_for_fcff",
                        f"Для расчёта ΔNWC и аналитического FCFF за {fy} год требуется баланс за {fy - 1} год.",
                    ),
                ),
            )

        ic_end = ic_cur.invested_capital_operating
        if prev_ic_bd is not None and prev_ic_bd.invested_capital_operating.value is not None:
            ic_begin = Metric(prev_ic_bd.invested_capital_operating.value, prev_ic_bd.invested_capital_operating.issues)
        else:
            ic_begin = Metric(
                None,
                (
                    Issue(
                        "missing_opening_invested_capital",
                        f"Нет начального инвестированного капитала (конец {fy - 1} года): EP, ROIC и спред за {fy} год не рассчитываются.",
                    ),
                ),
            )

        if nopat_metric.value is not None:
            ep_res = economic_profit(nopat_metric.value, ic_begin.value, rate_wacc)
            roic_m = ep_res.roic
            ep_m = ep_res.economic_profit
            spread_m = ep_res.spread
        else:
            roic_m = Metric(None, nopat_metric.issues)
            ep_m = Metric(None, nopat_metric.issues)
            spread_m = Metric(None, nopat_metric.issues)

        rows.append(
            YearlyDiagnosticRow(
                fiscal_year=fy,
                revenue=rev,
                revenue_growth=rev_growth,
                ebit=ebit,
                operating_margin=op_margin,
                net_income=net_inc,
                net_margin=net_margin,
                nopat=nopat_metric,
                current_ratio=curr_ratio,
                cash_and_st_investments=cash_st,
                total_debt=debt,
                net_debt=net_debt,
                cfo=cfo_m,
                capex=capex_m,
                cash_flow_after_capex=cf_after_capex,
                fcff_historical=fcff_m,
                net_working_capital=nwc_cur,
                invested_capital_end=ic_end,
                invested_capital_begin=ic_begin,
                roic=roic_m,
                economic_profit=ep_m,
                spread=spread_m,
                ic_breakdown=ic_cur,
            )
        )

    return tuple(rows)
