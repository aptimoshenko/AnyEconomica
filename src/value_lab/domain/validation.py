"""Валидация чисел на границе предметной области."""

from __future__ import annotations

import math
from collections.abc import Iterable

from .results import DomainError


def finite(name: str, value: float) -> float:
    if isinstance(value, bool):
        raise DomainError(f"{name}: булево значение не является числом модели")
    try:
        result = float(value)
    except (TypeError, ValueError) as exc:
        raise DomainError(f"{name}: ожидалось конечное число") from exc
    if not math.isfinite(result):
        raise DomainError(f"{name}: NaN и бесконечность недопустимы")
    return result


def nonnegative(name: str, value: float) -> float:
    result = finite(name, value)
    if result < 0:
        raise DomainError(f"{name}: значение должно быть неотрицательным")
    return result


def finite_tuple(name: str, values: Iterable[float]) -> tuple[float, ...]:
    return tuple(finite(f"{name}[{index}]", value) for index, value in enumerate(values))
