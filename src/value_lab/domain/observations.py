"""Каноническая модель наблюдений, отбор истории (latest / as-of) и таблица покрытия по docs/DATA_CONTRACT.md."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

from .results import DomainError, Issue
from .validation import finite

VALID_FREQUENCIES = frozenset({"annual", "quarterly"})
VALID_STATEMENT_TYPES = frozenset({"IS", "BS", "CF", "OTHER"})
VALID_STATUSES = frozenset({"reported", "derived", "assumed", "missing"})
VALID_SCOPES = frozenset({"consolidated", "segment"})
VALID_RESTATEMENT_STATUSES = frozenset({"initial", "comparative", "restated"})
VALID_HISTORY_MODES = frozenset({"latest", "as_of"})


@dataclass(frozen=True, slots=True)
class Observation:
    """Единичное финансовое наблюдение с полным происхождением (provenance)."""

    company_id: str
    metric_id: str
    fiscal_year: int
    value: float | None
    currency: str = "USD"
    unit: str = "USD"
    scale: str = "million"
    period_start: str | None = None
    period_end: str | None = None
    as_of_date: str | None = None
    frequency: str = "annual"
    filing_date: str = ""
    available_at: str = ""
    report_year: int = 0
    vintage_id: str = ""
    restatement_status: str = "initial"
    statement_type: str = "IS"
    source_relative_path: str = ""
    source_sha256: str = ""
    sheet_or_table: str = ""
    row_index: int = 0
    col_index: int = 0
    original_label: str = ""
    original_value: str = ""
    transformation: str = "identity"
    mapping_version: str = "boeing_10k_v1"
    status: str = "reported"
    quality_flags: tuple[str, ...] = field(default_factory=tuple)
    consolidation_scope: str = "consolidated"
    segment_id: str | None = None

    def __post_init__(self) -> None:
        if not self.company_id or not self.company_id.strip():
            raise DomainError("company_id не может быть пустым")
        if not self.metric_id or not self.metric_id.strip():
            raise DomainError("metric_id не может быть пустым")
        if isinstance(self.fiscal_year, bool) or not isinstance(self.fiscal_year, int) or not (1900 <= self.fiscal_year <= 2100):
            raise DomainError("fiscal_year должен быть целым годом в диапазоне [1900; 2100]")
        if self.value is not None:
            object.__setattr__(self, "value", finite("observation.value", self.value))
        if self.frequency not in VALID_FREQUENCIES:
            raise DomainError(f"Неподдерживаемая частота: {self.frequency}")
        if self.statement_type not in VALID_STATEMENT_TYPES:
            raise DomainError(f"Неподдерживаемый тип формы: {self.statement_type}")
        if self.status not in VALID_STATUSES:
            raise DomainError(f"Неподдерживаемый статус наблюдения: {self.status}")
        if self.consolidation_scope not in VALID_SCOPES:
            raise DomainError(f"Неподдерживаемый контур: {self.consolidation_scope}")
        if self.restatement_status not in VALID_RESTATEMENT_STATUSES:
            raise DomainError(f"Неподдерживаемый restatement_status: {self.restatement_status}")
        if not self.available_at and self.filing_date:
            object.__setattr__(self, "available_at", self.filing_date)
        if not self.available_at:
            raise DomainError("available_at (дата доступности/подачи) обязательна")
        object.__setattr__(self, "quality_flags", tuple(str(f) for f in self.quality_flags))

    def to_dict(self) -> dict[str, Any]:
        return {
            "company_id": self.company_id,
            "metric_id": self.metric_id,
            "fiscal_year": self.fiscal_year,
            "value": self.value,
            "currency": self.currency,
            "unit": self.unit,
            "scale": self.scale,
            "period_start": self.period_start,
            "period_end": self.period_end,
            "as_of_date": self.as_of_date,
            "frequency": self.frequency,
            "filing_date": self.filing_date,
            "available_at": self.available_at,
            "report_year": self.report_year,
            "vintage_id": self.vintage_id,
            "restatement_status": self.restatement_status,
            "statement_type": self.statement_type,
            "source_relative_path": self.source_relative_path,
            "source_sha256": self.source_sha256,
            "sheet_or_table": self.sheet_or_table,
            "row_index": self.row_index,
            "col_index": self.col_index,
            "original_label": self.original_label,
            "original_value": self.original_value,
            "transformation": self.transformation,
            "mapping_version": self.mapping_version,
            "status": self.status,
            "quality_flags": list(self.quality_flags),
            "consolidation_scope": self.consolidation_scope,
            "segment_id": self.segment_id,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Observation:
        flags = data.get("quality_flags") or ()
        return cls(
            company_id=str(data["company_id"]),
            metric_id=str(data["metric_id"]),
            fiscal_year=int(data["fiscal_year"]),
            value=None if data.get("value") is None else float(data["value"]),
            currency=str(data.get("currency", "USD")),
            unit=str(data.get("unit", "USD")),
            scale=str(data.get("scale", "million")),
            period_start=data.get("period_start"),
            period_end=data.get("period_end"),
            as_of_date=data.get("as_of_date"),
            frequency=str(data.get("frequency", "annual")),
            filing_date=str(data.get("filing_date", "")),
            available_at=str(data.get("available_at", data.get("filing_date", ""))),
            report_year=int(data.get("report_year", data["fiscal_year"])),
            vintage_id=str(data.get("vintage_id", "")),
            restatement_status=str(data.get("restatement_status", "initial")),
            statement_type=str(data.get("statement_type", "IS")),
            source_relative_path=str(data.get("source_relative_path", "")),
            source_sha256=str(data.get("source_sha256", "")),
            sheet_or_table=str(data.get("sheet_or_table", "")),
            row_index=int(data.get("row_index", 0)),
            col_index=int(data.get("col_index", 0)),
            original_label=str(data.get("original_label", "")),
            original_value=str(data.get("original_value", "")),
            transformation=str(data.get("transformation", "identity")),
            mapping_version=str(data.get("mapping_version", "boeing_10k_v1")),
            status=str(data.get("status", "reported")),
            quality_flags=tuple(str(f) for f in flags),
            consolidation_scope=str(data.get("consolidation_scope", "consolidated")),
            segment_id=data.get("segment_id"),
        )


def select_history(
    observations: Sequence[Observation],
    *,
    mode: str = "latest",
    cutoff_date: str | None = None,
    scope: str = "consolidated",
) -> dict[tuple[str, int], Observation]:
    """
    Отбирает уникальные наблюдения (metric_id, fiscal_year) без дублирования версий:
    - mode="latest": самая поздняя по available_at (затем report_year) версия показателя;
      при наличии cutoff_date дополнительно отсекает наблюдения с available_at > cutoff_date.
    - mode="as_of": первоначальная или доступная на cutoff_date версия;
      если cutoff_date задан, строго требует available_at <= cutoff_date (защита от look-ahead bias)
      и выбирает наиболее актуальную на момент cutoff_date версию;
      если cutoff_date не задан, выбирает самый ранний отчёт (initial reporting).
    """
    if mode not in VALID_HISTORY_MODES:
        raise DomainError(f"mode должен быть одним из {sorted(VALID_HISTORY_MODES)}")
    selected: dict[tuple[str, int], Observation] = {}
    for obs in observations:
        if obs.consolidation_scope != scope:
            continue
        if cutoff_date is not None and obs.available_at > cutoff_date:
            continue
        key = (obs.metric_id, obs.fiscal_year)
        existing = selected.get(key)
        if existing is None:
            selected[key] = obs
            continue
        if mode == "latest" or cutoff_date is not None:
            # На дату отсечения (или без неё в режиме latest) действует последний опубликованный к этому моменту отчёт
            if (obs.available_at, obs.report_year) >= (existing.available_at, existing.report_year):
                selected[key] = obs
        else:
            # mode == "as_of" без cutoff_date -> самая первая публикация (initial 10-K за данный год)
            if (obs.available_at, obs.report_year) < (existing.available_at, existing.report_year):
                selected[key] = obs
    return selected


@dataclass(frozen=True, slots=True)
class FilingCoverageRow:
    """Сводка покрытия и сверок для одного годового комплекта отчётности."""

    report_year: int
    filing_date: str
    period_end: str
    is_source: str
    bs_source: str
    cf_source: str
    years_covered_is: tuple[int, ...]
    years_covered_bs: tuple[int, ...]
    years_covered_cf: tuple[int, ...]
    balance_sheet_diff: float | None
    balance_sheet_ok: bool
    cash_bridge_diff: float | None
    cash_bridge_ok: bool
    missing_core_metrics: tuple[str, ...]
    issues: tuple[Issue, ...] = field(default_factory=tuple)

    def to_dict(self) -> dict[str, Any]:
        return {
            "report_year": self.report_year,
            "filing_date": self.filing_date,
            "period_end": self.period_end,
            "is_source": self.is_source,
            "bs_source": self.bs_source,
            "cf_source": self.cf_source,
            "years_covered_is": list(self.years_covered_is),
            "years_covered_bs": list(self.years_covered_bs),
            "years_covered_cf": list(self.years_covered_cf),
            "balance_sheet_diff": self.balance_sheet_diff,
            "balance_sheet_ok": self.balance_sheet_ok,
            "cash_bridge_diff": self.cash_bridge_diff,
            "cash_bridge_ok": self.cash_bridge_ok,
            "missing_core_metrics": list(self.missing_core_metrics),
            "issues": [{"code": i.code, "message": i.message} for i in self.issues],
        }
