"""DTO и конфигурационные структуры прикладного слоя Any Economica (без зависимости от Qt)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
from value_lab import __version__

from value_lab.domain import (
    EquityBridgeInputs,
    FilingCoverageRow,
    HorizonBacktestSummary,
    InvestedCapitalPolicy,
    Observation,
    ScenarioBase,
    ScenarioDrivers,
    ScenarioValuationBundle,
    SensitivityGridResult,
    TerminalYearConfig,
    YearlyDiagnosticRow,
)

METRIC_LABELS_RU: dict[str, str] = {
    "revenue": "Выручка (Total revenues)",
    "cost_of_revenue": "Себестоимость (Total costs and expenses)",
    "gross_profit": "Валовая прибыль (Gross profit)",
    "sga": "Общие и административные расходы (SG&A)",
    "rd": "Расходы на НИОКР (R&D)",
    "ebit": "Операционная прибыль/убыток (EBIT)",
    "interest_expense": "Процентные расходы (Interest and debt expense)",
    "ebt": "Прибыль/убыток до налогообложения (EBT)",
    "income_tax": "Налог на прибыль (Income tax)",
    "net_income": "Чистая прибыль/убыток (Net earnings/loss)",
    "cash_and_equivalents": "Денежные средства и эквиваленты (Cash & equivalents)",
    "short_term_investments": "Краткосрочные финансовые вложения (Short-term investments)",
    "accounts_receivable": "Дебиторская задолженность (Accounts receivable, net)",
    "inventories": "Запасы и незавершённое производство (Inventories)",
    "current_assets": "Итого оборотные активы (Total current assets)",
    "ppe_net": "Основные средства, нетто (Property, plant and equipment, net)",
    "goodwill": "Гудвилл (Goodwill)",
    "intangibles_net": "Нематериальные активы, нетто (Intangibles, net)",
    "total_assets": "Итого активы (Total assets)",
    "accounts_payable": "Кредиторская задолженность (Accounts payable)",
    "customer_advances": "Авансы и промежуточные счета заказчиков (Advances & billings)",
    "short_term_debt": "Краткосрочный долг и текущая часть ДЗ (Short-term debt)",
    "current_liabilities": "Итого краткосрочные обязательства (Total current liabilities)",
    "pension_liability": "Пенсионные обязательства (Accrued pension liability)",
    "retiree_health_care": "Обязательства по медицине пенсионеров (Retiree health care)",
    "long_term_debt": "Долгосрочный долг (Long-term debt)",
    "total_liabilities": "Итого обязательства (Total liabilities)",
    "shareholders_equity": "Капитал акционеров (Total shareholders' equity/deficit)",
    "noncontrolling_interest": "Неконтролирующая доля (Noncontrolling interests)",
    "total_equity": "Итого собственный капитал (Total equity/deficit)",
    "total_liabilities_and_equity": "Итого пассивы (Total liabilities and equity)",
    "depreciation_amortization": "Амортизация (Depreciation & amortization)",
    "cfo": "Операционный денежный поток (CFO)",
    "capex": "Капитальные затраты (CapEx)",
    "cfi": "Инвестиционный денежный поток (CFI)",
    "cff": "Финансовый денежный поток (CFF)",
    "fx_on_cash": "Влияние валютных курсов на денежные средства",
    "net_change_in_cash": "Чистое изменение денежных средств",
    "cash_beginning": "Денежные средства на начало года",
    "cash_ending": "Денежные средства на конец года",
}


@dataclass(frozen=True, slots=True)
class AssumptionRecord:
    """Явно сохранённое допущение аналитика (не превращается в факт при сохранении)."""

    assumption_id: str
    parameter_id: str
    name_ru: str
    value: float
    unit: str
    as_of_date: str
    source: str = "user"
    comment: str = ""
    synthetic: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "assumption_id": self.assumption_id,
            "parameter_id": self.parameter_id,
            "name_ru": self.name_ru,
            "value": self.value,
            "unit": self.unit,
            "as_of_date": self.as_of_date,
            "source": self.source,
            "comment": self.comment,
            "synthetic": self.synthetic,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> AssumptionRecord:
        return cls(
            assumption_id=str(data["assumption_id"]),
            parameter_id=str(data["parameter_id"]),
            name_ru=str(data.get("name_ru", data["parameter_id"])),
            value=float(data["value"]),
            unit=str(data.get("unit", "ratio")),
            as_of_date=str(data.get("as_of_date", "2025-02-03")),
            source=str(data.get("source", "user")),
            comment=str(data.get("comment", "")),
            synthetic=bool(data.get("synthetic", False)),
        )


@dataclass(frozen=True, slots=True)
class ScenarioDefinitionDTO:
    """Сериализуемое описание сценария в файле проекта *.valuelab.json."""

    scenario_id: str
    name: str
    description: str
    base_year: int
    horizon: int
    sales_growth: tuple[float, ...]
    operating_margin: tuple[float, ...]
    capex_ratio: tuple[float, ...]
    da_ratio: tuple[float, ...]
    nwc_ratio: tuple[float, ...]
    wacc: tuple[float, ...]
    other_investment: tuple[float, ...]
    tax_rate: float
    terminal_growth: float
    terminal_wacc: float
    terminal_roic: float | None = None
    terminal_enabled: bool = True

    def to_drivers(self) -> ScenarioDrivers:
        return ScenarioDrivers(
            sales_growth=self.sales_growth,
            operating_margin=self.operating_margin,
            capex_ratio=self.capex_ratio,
            da_ratio=self.da_ratio,
            nwc_ratio=self.nwc_ratio,
            wacc=self.wacc,
            other_investment=self.other_investment,
        )

    def to_terminal_config(self) -> TerminalYearConfig:
        return TerminalYearConfig(
            terminal_growth=self.terminal_growth,
            terminal_wacc=self.terminal_wacc,
            terminal_roic=self.terminal_roic,
            enabled=self.terminal_enabled,
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "scenario_id": self.scenario_id,
            "name": self.name,
            "description": self.description,
            "base_year": self.base_year,
            "horizon": self.horizon,
            "sales_growth": list(self.sales_growth),
            "operating_margin": list(self.operating_margin),
            "capex_ratio": list(self.capex_ratio),
            "da_ratio": list(self.da_ratio),
            "nwc_ratio": list(self.nwc_ratio),
            "wacc": list(self.wacc),
            "other_investment": list(self.other_investment),
            "tax_rate": self.tax_rate,
            "terminal_growth": self.terminal_growth,
            "terminal_wacc": self.terminal_wacc,
            "terminal_roic": self.terminal_roic,
            "terminal_enabled": self.terminal_enabled,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ScenarioDefinitionDTO:
        h = int(data["horizon"])
        other = tuple(float(x) for x in data.get("other_investment", [0.0] * h))
        return cls(
            scenario_id=str(data["scenario_id"]),
            name=str(data["name"]),
            description=str(data.get("description", "")),
            base_year=int(data.get("base_year", 2024)),
            horizon=h,
            sales_growth=tuple(float(x) for x in data["sales_growth"]),
            operating_margin=tuple(float(x) for x in data["operating_margin"]),
            capex_ratio=tuple(float(x) for x in data["capex_ratio"]),
            da_ratio=tuple(float(x) for x in data["da_ratio"]),
            nwc_ratio=tuple(float(x) for x in data["nwc_ratio"]),
            wacc=tuple(float(x) for x in data["wacc"]),
            other_investment=other,
            tax_rate=float(data.get("tax_rate", 0.21)),
            terminal_growth=float(data.get("terminal_growth", 0.02)),
            terminal_wacc=float(data.get("terminal_wacc", 0.09)),
            terminal_roic=None if data.get("terminal_roic") is None else float(data["terminal_roic"]),
            terminal_enabled=bool(data.get("terminal_enabled", True)),
        )


@dataclass(frozen=True, slots=True)
class ProjectWorkspaceState:
    """Единое неизменяемое состояние открытого проекта и всех рассчитанных витрин для UI и экспорта."""

    project_id: str
    name: str
    created_at: str
    updated_at: str
    company_id: str
    company_name: str
    history_mode: str
    cutoff_date: str | None
    wacc: float
    tax_rate: float
    ic_policy: InvestedCapitalPolicy
    observations: tuple[Observation, ...]
    coverage: tuple[FilingCoverageRow, ...]
    selected_observations: dict[tuple[str, int], Observation]
    diagnostics: tuple[YearlyDiagnosticRow, ...]
    assumptions: tuple[AssumptionRecord, ...]
    scenario_defs: tuple[ScenarioDefinitionDTO, ...]
    scenario_bundles: tuple[ScenarioValuationBundle, ...]
    sensitivity_grid: SensitivityGridResult
    backtest_h1: dict[str, HorizonBacktestSummary]
    backtest_h3: dict[str, HorizonBacktestSummary]
    analyst_comment: str = ""
    mapping_version: str = "boeing_10k_v1"
    code_version: str = __version__
    extra_fields: dict[str, Any] = field(default_factory=dict)
    synthetic: bool = False
