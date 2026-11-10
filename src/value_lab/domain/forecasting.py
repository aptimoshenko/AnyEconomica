"""Минимальные baseline-модели; backtest и SES реализуются отдельным этапом."""

from __future__ import annotations

from collections.abc import Sequence

from .results import DomainError
from .validation import finite_tuple


def _horizon(value: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise DomainError("horizon: требуется целое число >= 1")
    return value


def naive_forecast(history: Sequence[float], horizon: int = 1) -> tuple[float, ...]:
    values = finite_tuple("history", history)
    steps = _horizon(horizon)
    if not values:
        raise DomainError("naive: нужна хотя бы одна наблюдаемая точка")
    return (values[-1],) * steps


def drift_forecast(history: Sequence[float], horizon: int = 1) -> tuple[float, ...]:
    values = finite_tuple("history", history)
    steps = _horizon(horizon)
    if len(values) < 2:
        raise DomainError("drift: нужны хотя бы две наблюдаемые точки")
    slope = (values[-1] - values[0]) / (len(values) - 1)
    return tuple(values[-1] + step * slope for step in range(1, steps + 1))
