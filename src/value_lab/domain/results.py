"""Общие типы результата: недоступность числа всегда имеет объяснение."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True, slots=True)
class Issue:
    code: str
    message: str


@dataclass(frozen=True, slots=True)
class Metric:
    value: float | None
    issues: tuple[Issue, ...] = field(default_factory=tuple)

    @property
    def available(self) -> bool:
        return self.value is not None


class DomainError(ValueError):
    """Вход нарушает явное соглашение расчётной модели."""
