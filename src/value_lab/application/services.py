"""Прикладные сервисы Any Economica: сборка рабочего состояния проекта, пересчёт сценариев, сохранение и загрузка."""

from __future__ import annotations

import uuid
from dataclasses import asdict, replace
from value_lab import __version__
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from value_lab.domain import (
    EquityBridgeInputs,
    FilingCoverageRow,
    HorizonBacktestSummary,
    InvestedCapitalPolicy,
    Observation,
    ScenarioBase,
    ScenarioValuationBundle,
    SensitivityGridResult,
    Metric,
    Issue,
    DomainError,
    YearlyDiagnosticRow,
    compute_historical_diagnostics,
    compute_wacc_growth_sensitivity,
    evaluate_scenario_bundle,
    run_expanding_backtest,
    select_history,
)
from value_lab.infrastructure.project_store import load_project, save_project

from .dto import AssumptionRecord, ProjectWorkspaceState, ScenarioDefinitionDTO

DEFAULT_WACC_GRID = (0.07, 0.08, 0.09, 0.10, 0.11, 0.12)
DEFAULT_GROWTH_GRID = (0.00, 0.01, 0.02, 0.025, 0.03)
DEFAULT_BACKTEST_METRICS = ("revenue", "ebit", "cfo", "capex")


def default_boeing_assumptions(wacc: float = 0.09, tax_rate: float = 0.21) -> tuple[AssumptionRecord, ...]:
    return (
        AssumptionRecord(
            assumption_id="assum_wacc_manual",
            parameter_id="wacc",
            name_ru="Базовая стоимость капитала (WACC, предположение аналитика)",
            value=wacc,
            unit="ratio",
            as_of_date="2025-02-03",
            source="user",
            comment="Заданная вручную ставка дисконтирования для базового анализа экономической прибыли и DCF (не рыночная котировка).",
            synthetic=False,
        ),
        AssumptionRecord(
            assumption_id="assum_tax_rate_statutory",
            parameter_id="tax_rate",
            name_ru="Расчётная предельная ставка налога на прибыль США",
            value=tax_rate,
            unit="ratio",
            as_of_date="2025-02-03",
            source="user",
            comment="Федеральная корпоративная ставка США 21%; при операционном убытке текущий операционный налог полагается равным 0.",
            synthetic=False,
        ),
        AssumptionRecord(
            assumption_id="assum_terminal_growth_base",
            parameter_id="terminal_growth",
            name_ru="Долгосрочный темп роста в постпрогнозном периоде (g)",
            value=0.02,
            unit="ratio",
            as_of_date="2025-02-03",
            source="user",
            comment="Консервативный долгосрочный номинальный темп роста в пределах инфляции/роста ВВП.",
            synthetic=False,
        ),
    )


def default_boeing_scenarios(base_year: int = 2024, wacc: float = 0.09, tax_rate: float = 0.21) -> tuple[ScenarioDefinitionDTO, ...]:
    """
    Три прозрачных детерминированных сценария (what-if гипотезы, не вероятностные прогнозы):
    1. Базовый (восстановление операционной рентабельности к исторической норме 8-10%).
    2. Инвестиционный (ускоренная модернизация мощностей и рост выпуска с повышенным CapEx в первые годы).
    3. Стресс-сценарий (затяжная задержка сертификации/поставок, низкая маржа и повышенный WACC).
    """
    return (
        ScenarioDefinitionDTO(
            scenario_id="base_recovery",
            name="Базовый (постепенная нормализация)",
            description=(
                "Условный сценарий постепенного восстановления поставок после кризиса 2024 года: "
                "выход из операционного убытка к марже EBIT 9,5% к 5-му году при умеренном CapEx."
            ),
            base_year=base_year,
            horizon=5,
            sales_growth=(0.08, 0.07, 0.06, 0.05, 0.04),
            operating_margin=(0.02, 0.055, 0.075, 0.085, 0.095),
            capex_ratio=(0.032, 0.030, 0.028, 0.027, 0.026),
            da_ratio=(0.027, 0.026, 0.025, 0.024, 0.024),
            nwc_ratio=(-0.030, -0.020, -0.010, 0.000, 0.010),
            wacc=(wacc,) * 5,
            other_investment=(0.0,) * 5,
            tax_rate=tax_rate,
            terminal_growth=0.02,
            terminal_wacc=wacc,
            terminal_roic=0.12,
            terminal_enabled=True,
        ),
        ScenarioDefinitionDTO(
            scenario_id="investment_expansion",
            name="Инвестиционный (модернизация и рост)",
            description=(
                "Условная гипотеза активного капитального перевооружения: повышенная доля CapEx (4,0–4,5% выручки) "
                "в первые три года и выход на операционную маржу 11,5% к концу горизонта."
            ),
            base_year=base_year,
            horizon=5,
            sales_growth=(0.10, 0.09, 0.08, 0.06, 0.05),
            operating_margin=(0.015, 0.060, 0.090, 0.105, 0.115),
            capex_ratio=(0.045, 0.042, 0.038, 0.032, 0.028),
            da_ratio=(0.027, 0.027, 0.026, 0.026, 0.025),
            nwc_ratio=(-0.025, -0.010, 0.005, 0.015, 0.020),
            wacc=(wacc,) * 5,
            other_investment=(0.0,) * 5,
            tax_rate=tax_rate,
            terminal_growth=0.025,
            terminal_wacc=wacc,
            terminal_roic=0.14,
            terminal_enabled=True,
        ),
        ScenarioDefinitionDTO(
            scenario_id="stress_prolonged",
            name="Стресс-сценарий (затяжное давление)",
            description=(
                "Условный стресс-тест: медленное восстановление выручки, сохранение убытка в 1-м прогнозном году, "
                "низкая предельная маржа 4,5% и повышенная стоимость капитала (WACC + 1,5 п.п.)."
            ),
            base_year=base_year,
            horizon=5,
            sales_growth=(0.02, 0.03, 0.04, 0.03, 0.03),
            operating_margin=(-0.03, 0.015, 0.030, 0.040, 0.045),
            capex_ratio=(0.030, 0.028, 0.026, 0.025, 0.025),
            da_ratio=(0.028, 0.027, 0.026, 0.025, 0.025),
            nwc_ratio=(-0.040, -0.035, -0.030, -0.025, -0.020),
            wacc=(wacc + 0.015,) * 5,
            other_investment=(0.0,) * 5,
            tax_rate=tax_rate,
            terminal_growth=0.015,
            terminal_wacc=wacc + 0.015,
            terminal_roic=0.08,
            terminal_enabled=True,
        ),
    )


def _extract_scenario_base_and_bridge(
    diagnostics: Sequence[YearlyDiagnosticRow],
    selected_obs: Mapping[tuple[str, int], Observation],
    base_year: int,
    policy: InvestedCapitalPolicy,
) -> tuple[ScenarioBase, EquityBridgeInputs]:
    row_map = {r.fiscal_year: r for r in diagnostics}
    base_row = row_map.get(base_year) or (diagnostics[-1] if diagnostics else None)
    if base_row is None:
        raise DomainError("Нет доступного базового года для сценария; финансовые значения не подставлялись.")

    fy = base_row.fiscal_year
    rev = base_row.revenue.value
    ppe = base_row.ic_breakdown.ppe_net.value
    nwc = base_row.net_working_capital.value
    ic_val = base_row.invested_capital_end.value
    required = {"Выручка": rev, "Net PPE": ppe, "NWC": nwc, "IC": ic_val, "Денежные средства": base_row.cash_and_st_investments.value, "Долг": base_row.total_debt.value}
    missing = [name for name, value in required.items() if value is None]
    if missing:
        raise DomainError("Недостаточно данных базового года: " + ", ".join(missing) + ". Пропуски не заменяются нулями.")

    cash_non_op = base_row.cash_and_st_investments.value
    debt_total = base_row.total_debt.value
    pen_obs = selected_obs.get(("pension_liability", fy))
    ret_obs = selected_obs.get(("retiree_health_care", fy))
    pen_claims = max(0.0, (pen_obs.value if pen_obs and pen_obs.value else 0.0) + (ret_obs.value if ret_obs and ret_obs.value else 0.0))

    nci_obs = selected_obs.get(("noncontrolling_interest", fy))
    nci_val = max(0.0, nci_obs.value if (nci_obs and nci_obs.value) else 0.0)

    return (
        ScenarioBase(revenue=rev, invested_capital=ic_val, net_ppe=ppe, nwc=nwc),
        EquityBridgeInputs(
            non_operating_cash=cash_non_op,
            other_non_operating_assets=0.0,
            total_debt=debt_total,
            pension_and_postretirement_claims=pen_claims,
            minority_interest_and_preferred=nci_val,
            cash_excluded_from_operating_ic=policy.exclude_cash_from_ic,
        ),
    )


def build_workspace_state(
    *,
    observations: Sequence[Observation],
    coverage: Sequence[FilingCoverageRow] = (),
    project_id: str | None = None,
    name: str = "The Boeing Company (2005–2024)",
    created_at: str = "2026-11-10T12:00:00+03:00",
    updated_at: str = "2026-11-10T12:00:00+03:00",
    company_id: str = "boeing",
    company_name: str = "The Boeing Company",
    history_mode: str = "latest",
    cutoff_date: str | None = None,
    wacc: float = 0.09,
    tax_rate: float = 0.21,
    ic_policy: InvestedCapitalPolicy = InvestedCapitalPolicy(),
    assumptions: Sequence[AssumptionRecord] | None = None,
    scenario_defs: Sequence[ScenarioDefinitionDTO] | None = None,
    analyst_comment: str = "",
    mapping_version: str = "boeing_10k_v1",
    code_version: str = __version__,
    extra_fields: dict[str, Any] | None = None,
    synthetic: bool = False,
) -> ProjectWorkspaceState:
    """Собирает полное неизменяемое состояние рабочего пространства из наблюдений и допущений."""
    obs_tuple = tuple(observations)
    cov_tuple = tuple(coverage)
    selected = select_history(obs_tuple, mode=history_mode, cutoff_date=cutoff_date)
    # Для основного отчётного диапазона 2005..2024 фильтруем годы >= 2005 (а 2004/2003 из 2005 10-K дают начальную базу для 2005!)
    all_fy = sorted({fy for (_, fy) in selected if fy >= 2004})
    diag_all = compute_historical_diagnostics(
        selected,
        wacc=wacc,
        tax_rate=tax_rate,
        policy=ic_policy,
        years=all_fy if all_fy else None,
    )
    # Оставляем в витрине диагностики годы 2005..2024 (при этом 2005 год уже получил IC_begin и Revenue_2004 из 2004 года!)
    diag_2005_2024 = tuple(r for r in diag_all if r.fiscal_year >= 2005)
    if not diag_2005_2024:
        diag_2005_2024 = diag_all

    base_yr = diag_2005_2024[-1].fiscal_year if diag_2005_2024 else 2024
    assum_tuple = tuple(assumptions) if assumptions is not None else default_boeing_assumptions(wacc=wacc, tax_rate=tax_rate)
    scen_defs = tuple(scenario_defs) if scenario_defs is not None else default_boeing_scenarios(base_year=base_yr, wacc=wacc, tax_rate=tax_rate)
    if not scen_defs:
        raise DomainError("Нужен хотя бы один сценарий")
    if scen_defs:
        available_years = {r.fiscal_year for r in diag_2005_2024}
        requested_base = scen_defs[0].base_year
        if requested_base in available_years:
            base_yr = requested_base
        scen_defs = tuple(replace(d, base_year=base_yr) for d in scen_defs)

    result_extra = dict(extra_fields or {})
    result_extra.pop("scenario_unavailable_reason", None)
    try:
        scen_base, bridge_inputs = _extract_scenario_base_and_bridge(diag_2005_2024, selected, base_yr, ic_policy)
    except DomainError as exc:
        scen_base = bridge_inputs = None
        result_extra["scenario_unavailable_reason"] = str(exc)

    bundles: list[ScenarioValuationBundle] = []
    for s_def in scen_defs if scen_base is not None else ():
        bundles.append(
            evaluate_scenario_bundle(
                scenario_id=s_def.scenario_id,
                name=s_def.name,
                description=s_def.description,
                base=scen_base,
                drivers=s_def.to_drivers(),
                tax_rate=s_def.tax_rate,
                terminal_config=s_def.to_terminal_config(),
                bridge_inputs=bridge_inputs,
            )
        )

    primary_scen = scen_defs[0]
    sens_grid: SensitivityGridResult = compute_wacc_growth_sensitivity(
        scen_base,
        primary_scen.to_drivers(),
        primary_scen.tax_rate,
        wacc_grid=DEFAULT_WACC_GRID,
        growth_grid=DEFAULT_GROWTH_GRID,
        terminal_roic=primary_scen.terminal_roic,
        bridge_inputs=bridge_inputs,
    ) if scen_base is not None else SensitivityGridResult((), (), ())
    if not primary_scen.terminal_enabled:
        unavailable = Metric(None, (Issue("terminal_disabled_by_user", "TV отключена; полная стоимость в сетке недоступна."),))
        sens_grid = replace(sens_grid, cells=tuple(tuple(replace(cell, value_operations=unavailable, equity_value=unavailable, terminal_value_share=unavailable) for cell in row) for row in sens_grid.cells))

    bt_h1: dict[str, HorizonBacktestSummary] = {}
    bt_h3: dict[str, HorizonBacktestSummary] = {}
    backtest_observations = tuple(o for o in obs_tuple if cutoff_date is None or o.available_at <= cutoff_date)
    for m_id in DEFAULT_BACKTEST_METRICS:
        bt_h1[m_id] = run_expanding_backtest(
            backtest_observations,
            metric_id=m_id,
            horizon=1,
            min_train_size=8,
            history_mode="as_of",
        )
        bt_h3[m_id] = run_expanding_backtest(
            backtest_observations,
            metric_id=m_id,
            horizon=3,
            min_train_size=8,
            history_mode="as_of",
        )

    return ProjectWorkspaceState(
        project_id=project_id or str(uuid.uuid4()),
        name=name,
        created_at=created_at,
        updated_at=updated_at,
        company_id=company_id,
        company_name=company_name,
        history_mode=history_mode,
        cutoff_date=cutoff_date,
        wacc=wacc,
        tax_rate=tax_rate,
        ic_policy=ic_policy,
        observations=obs_tuple,
        coverage=cov_tuple,
        selected_observations=selected,
        diagnostics=diag_2005_2024,
        assumptions=assum_tuple,
        scenario_defs=scen_defs,
        scenario_bundles=tuple(bundles),
        sensitivity_grid=sens_grid,
        backtest_h1=bt_h1,
        backtest_h3=bt_h3,
        analyst_comment=analyst_comment,
        mapping_version=mapping_version,
        code_version=code_version,
        extra_fields=result_extra,
        synthetic=synthetic,
    )


def workspace_to_project_payload(state: ProjectWorkspaceState) -> dict[str, Any]:
    """Сериализует рабочее состояние в контракт JSON v1 (docs/PROJECT_FORMAT.md)."""
    payload: dict[str, Any] = dict(state.extra_fields)
    payload.update(
        {
            "schema_version": "1.0",
            "project_id": state.project_id,
            "name": state.name,
            "created_at": state.created_at,
            "updated_at": state.updated_at,
            "synthetic": state.synthetic,
            "company": {
                "company_id": state.company_id,
                "name": state.company_name,
            },
            "observations": [o.to_dict() for o in state.observations],
            "coverage": [c.to_dict() for c in state.coverage],
            "assumptions": [a.to_dict() for a in state.assumptions],
            "scenarios": [s.to_dict() for s in state.scenario_defs],
            "settings": {
                "display_currency": "USD",
                "display_scale": "million",
                "history_mode": state.history_mode,
                "cutoff_date": state.cutoff_date,
                "wacc": state.wacc,
                "tax_rate": state.tax_rate,
                "ic_policy_id": state.ic_policy.policy_id,
                "ic_policy": asdict(state.ic_policy),
            },
            "provenance": {
                "mapping_version": state.mapping_version,
                "code_version": state.code_version,
            },
            "analyst_comment": state.analyst_comment,
        }
    )
    return payload


def workspace_from_project_payload(payload: Mapping[str, Any]) -> ProjectWorkspaceState:
    """Восстанавливает и пересчитывает ProjectWorkspaceState из словаря JSON v1."""
    known_keys = {
        "schema_version",
        "project_id",
        "name",
        "created_at",
        "updated_at",
        "synthetic",
        "company",
        "observations",
        "coverage",
        "assumptions",
        "scenarios",
        "settings",
        "provenance",
        "analyst_comment",
    }
    extra = {k: v for k, v in payload.items() if k not in known_keys}
    comp = payload.get("company") or {}
    settings = payload.get("settings") or {}
    prov = payload.get("provenance") or {}
    if prov.get("code_version") and prov["code_version"] != __version__:
        extra.setdefault("origin_code_version", prov["code_version"])
    policy_values = settings.get("ic_policy")
    policy = InvestedCapitalPolicy(**policy_values) if policy_values else InvestedCapitalPolicy()
    if not policy_values and settings.get("ic_policy_id", policy.policy_id) != policy.policy_id:
        raise ValueError("Неизвестная политика IC без определения; нельзя молча применить политику по умолчанию")

    obs_list = [Observation.from_dict(item) for item in payload.get("observations", [])]
    cov_list: list[FilingCoverageRow] = []
    for item in payload.get("coverage", []):
        from value_lab.domain import Issue

        cov_list.append(
            FilingCoverageRow(
                report_year=int(item["report_year"]),
                filing_date=str(item["filing_date"]),
                period_end=str(item["period_end"]),
                is_source=str(item["is_source"]),
                bs_source=str(item["bs_source"]),
                cf_source=str(item["cf_source"]),
                years_covered_is=tuple(int(x) for x in item.get("years_covered_is", [])),
                years_covered_bs=tuple(int(x) for x in item.get("years_covered_bs", [])),
                years_covered_cf=tuple(int(x) for x in item.get("years_covered_cf", [])),
                balance_sheet_diff=None if item.get("balance_sheet_diff") is None else float(item["balance_sheet_diff"]),
                balance_sheet_ok=bool(item.get("balance_sheet_ok", True)),
                cash_bridge_diff=None if item.get("cash_bridge_diff") is None else float(item["cash_bridge_diff"]),
                cash_bridge_ok=bool(item.get("cash_bridge_ok", True)),
                missing_core_metrics=tuple(str(x) for x in item.get("missing_core_metrics", [])),
                issues=tuple(Issue(str(i["code"]), str(i["message"])) for i in item.get("issues", [])),
            )
        )

    assum_list = [AssumptionRecord.from_dict(item) for item in payload.get("assumptions", [])]
    scen_list = [ScenarioDefinitionDTO.from_dict(item) for item in payload.get("scenarios", [])]

    wacc_val = float(settings.get("wacc", 0.09))
    tax_val = float(settings.get("tax_rate", 0.21))
    h_mode = str(settings.get("history_mode", "latest"))
    c_date = settings.get("cutoff_date")

    return build_workspace_state(
        observations=obs_list,
        coverage=cov_list,
        project_id=str(payload["project_id"]),
        name=str(payload["name"]),
        created_at=str(payload["created_at"]),
        updated_at=str(payload["updated_at"]),
        company_id=str(comp.get("company_id", "boeing")),
        company_name=str(comp.get("name", "The Boeing Company")),
        history_mode=h_mode,
        cutoff_date=None if not c_date else str(c_date),
        wacc=wacc_val,
        tax_rate=tax_val,
        assumptions=assum_list if assum_list else None,
        scenario_defs=scen_list if scen_list else None,
        analyst_comment=str(payload.get("analyst_comment", "")),
        mapping_version=str(prov.get("mapping_version") or "boeing_10k_v1"),
        code_version=__version__,
        extra_fields=extra,
        synthetic=bool(payload.get("synthetic", False)),
        ic_policy=policy,
    )


def save_workspace_project(path: Path, state: ProjectWorkspaceState) -> None:
    payload = workspace_to_project_payload(state)
    save_project(path, payload)


def load_workspace_project(path: Path) -> ProjectWorkspaceState:
    payload = load_project(path)
    return workspace_from_project_payload(payload)
