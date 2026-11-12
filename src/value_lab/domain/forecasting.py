"""Модели прогнозирования (Naive, Drift, SES) и expanding-window backtest без заглядывания в будущее (docs/MATH_SPEC.md)."""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass, field

from .observations import Observation, select_history
from .results import DomainError, Issue, Metric
from .validation import finite, finite_tuple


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


@dataclass(frozen=True, slots=True)
class SesFitResult:
    alpha: float
    initial_level: float
    final_level: float
    sse: float
    forecasts: tuple[float, ...]


def ses_forecast(
    history: Sequence[float],
    horizon: int = 1,
    *,
    alpha: float | None = None,
) -> SesFitResult:
    """
    Простое экспоненциальное сглаживание (SES):
      level_t = alpha * y_t + (1 - alpha) * level_(t-1), t = 1..T
      yhat_(T+h) = level_T
    Инициализация level_0 = y_1 и параметр alpha (если не задан явно) оцениваются
    исключительно внутри переданного обучающего окна history минимизацией одношаговой SSE.
    """
    values = finite_tuple("history", history)
    steps = _horizon(horizon)
    if len(values) < 2:
        raise DomainError("ses: нужны хотя бы две наблюдаемые точки для оценки сглаживания")

    init_level = values[0]

    def _eval_alpha(a: float) -> tuple[float, float]:
        lvl = init_level
        sse_val = 0.0
        for y in values[1:]:
            err = y - lvl
            sse_val += err * err
            lvl = a * y + (1.0 - a) * lvl
        return sse_val, lvl

    if alpha is not None:
        a_val = finite("alpha", alpha)
        if not (0.0 <= a_val <= 1.0):
            raise DomainError("alpha должен находиться в диапазоне [0; 1]")
        best_sse, best_lvl = _eval_alpha(a_val)
        best_alpha = a_val
    else:
        # Детерминированный двухуровневый поиск на сетке внутри [0.01; 0.99] без внешних оптимизаторов
        best_alpha = 0.5
        best_sse, best_lvl = _eval_alpha(best_alpha)
        for i in range(1, 100):
            cand = i / 100.0
            sse_c, lvl_c = _eval_alpha(cand)
            if sse_c < best_sse:
                best_sse, best_lvl, best_alpha = sse_c, lvl_c, cand
        # Локальное уточнение с шагом 0.001 вокруг найденного минимума
        low_i = max(1, int(round((best_alpha - 0.01) * 1000)))
        high_i = min(999, int(round((best_alpha + 0.01) * 1000)))
        for i in range(low_i, high_i + 1):
            cand = i / 1000.0
            sse_c, lvl_c = _eval_alpha(cand)
            if sse_c < best_sse:
                best_sse, best_lvl, best_alpha = sse_c, lvl_c, cand

    return SesFitResult(
        alpha=best_alpha,
        initial_level=init_level,
        final_level=best_lvl,
        sse=best_sse,
        forecasts=(best_lvl,) * steps,
    )


@dataclass(frozen=True, slots=True)
class ForecastErrorMetrics:
    mae: Metric
    rmse: Metric
    mase: Metric
    n_evaluated: int
    n_failed: int


def compute_error_metrics(
    actuals: Sequence[float],
    predictions: Sequence[float],
    train_insample_abs_diffs: Sequence[float],
    *,
    n_failed: int = 0,
) -> ForecastErrorMetrics:
    """
    Вычисляет MAE, RMSE и MASE по вектору ошибок e_i = y_i - yhat_i.
    Если масштаб наивного прогноза на обучающей выборке равен нулю, MASE возвращает Metric(None, issues).
    """
    act = finite_tuple("actuals", actuals)
    pred = finite_tuple("predictions", predictions)
    diffs = finite_tuple("train_insample_abs_diffs", train_insample_abs_diffs)
    if len(act) != len(pred):
        raise DomainError("actuals и predictions должны иметь одинаковую длину")
    n = len(act)
    if n == 0:
        issue = Issue("no_evaluated_folds", "Нет доступных проверочных точек (folds) для оценки точности.")
        return ForecastErrorMetrics(Metric(None, (issue,)), Metric(None, (issue,)), Metric(None, (issue,)), 0, n_failed)

    errors = [y - yhat for y, yhat in zip(act, pred, strict=True)]
    abs_errors = [abs(e) for e in errors]
    mae_val = sum(abs_errors) / n
    rmse_val = math.sqrt(sum(e * e for e in errors) / n)

    if not diffs:
        mase_m = Metric(None, (Issue("empty_train_diffs", "Недостаточно точек обучения для расчёта масштаба MASE."),))
    else:
        scale = sum(abs(d) for d in diffs) / len(diffs)
        if scale == 0.0:
            mase_m = Metric(
                None,
                (Issue("zero_naive_scale", "Нулевой масштаб наивной ошибки на обучении: MASE не определён."),),
            )
        else:
            mase_m = Metric(mae_val / scale)

    return ForecastErrorMetrics(
        mae=Metric(mae_val),
        rmse=Metric(rmse_val),
        mase=mase_m,
        n_evaluated=n,
        n_failed=n_failed,
    )


@dataclass(frozen=True, slots=True)
class BacktestFoldRecord:
    origin_year: int
    target_year: int
    horizon: int
    cutoff_date: str
    train_years: tuple[int, ...]
    actual: float
    naive_pred: float
    drift_pred: float
    ses_pred: float
    ses_alpha: float


@dataclass(frozen=True, slots=True)
class HorizonBacktestSummary:
    metric_id: str
    horizon: int
    min_train_size: int
    history_mode: str
    folds: tuple[BacktestFoldRecord, ...]
    model_metrics: dict[str, ForecastErrorMetrics]
    issues: tuple[Issue, ...] = field(default_factory=tuple)


def run_expanding_backtest(
    observations: Sequence[Observation],
    *,
    metric_id: str,
    horizon: int = 1,
    min_train_size: int = 8,
    history_mode: str = "as_of",
) -> HorizonBacktestSummary:
    """
    Expanding-window backtest без заглядывания в будущее (zero look-ahead):
    - В режиме "as_of" на каждом шаге origin_year дата отсечения cutoff_date равна дате подачи
      первоначального отчёта за origin_year; обучающее окно формируется строго из наблюдений с available_at <= cutoff_date.
    - Все три модели (Naive, Drift, SES) обучаются и оцениваются на одних и тех же origins и одинаковых обучающих окнах.
    """
    steps = _horizon(horizon)
    if isinstance(min_train_size, bool) or not isinstance(min_train_size, int) or min_train_size < 2:
        raise DomainError("min_train_size должен быть целым числом >= 2")

    # Полный ряд последних пересмотренных значений используется как эталон факта (или as-of для сопоставления)
    latest_map = select_history(observations, mode="latest")
    initial_map = select_history(observations, mode="as_of")

    all_years = sorted(fy for (m_id, fy) in latest_map if m_id == metric_id)
    if len(all_years) < min_train_size + steps:
        issue = Issue(
            "insufficient_history_for_backtest",
            f"Для показателя {metric_id} доступно {len(all_years)} лет, требуется минимум {min_train_size + steps}.",
        )
        empty = compute_error_metrics([], [], [])
        return HorizonBacktestSummary(
            metric_id=metric_id,
            horizon=steps,
            min_train_size=min_train_size,
            history_mode=history_mode,
            folds=(),
            model_metrics={"naive": empty, "drift": empty, "ses": empty},
            issues=(issue,),
        )

    folds: list[BacktestFoldRecord] = []
    naive_scaled_errors: list[float] = []
    drift_scaled_errors: list[float] = []
    ses_scaled_errors: list[float] = []
    actuals_list: list[float] = []
    naive_preds: list[float] = []
    drift_preds: list[float] = []
    ses_preds: list[float] = []
    all_train_diffs: list[float] = []
    n_failed = 0

    for idx in range(min_train_size - 1, len(all_years) - steps):
        origin_yr = all_years[idx]
        target_yr = origin_yr + steps

        # Определяем дату отсечения на момент публикации отчёта за origin_yr
        origin_obs = initial_map.get((metric_id, origin_yr)) or latest_map.get((metric_id, origin_yr))
        if origin_obs is None:
            n_failed += 1
            continue
        cutoff = origin_obs.available_at

        # Revised-history experiments may only use revisions already known then.
        avail_map = select_history(observations, mode=history_mode, cutoff_date=cutoff)

        train_yrs = sorted(fy for (m_id, fy), o in avail_map.items() if m_id == metric_id and fy <= origin_yr and o.value is not None)
        if len(train_yrs) < min_train_size:
            n_failed += 1
            continue
        if any(b != a + 1 for a, b in zip(train_yrs, train_yrs[1:])):
            n_failed += 1
            continue  # Do not compress missing years into adjacent annual points.

        target_obs = initial_map.get((metric_id, target_yr)) if history_mode == "as_of" else latest_map.get((metric_id, target_yr))
        if target_obs is None or target_obs.value is None:
            n_failed += 1
            continue

        train_vals = [float(avail_map[(metric_id, y)].value) for y in train_yrs]  # type: ignore[arg-type]
        actual_val = float(target_obs.value)

        n_fc = naive_forecast(train_vals, steps)[-1]
        d_fc = drift_forecast(train_vals, steps)[-1]
        s_fit = ses_forecast(train_vals, steps)
        s_fc = s_fit.forecasts[-1]

        train_diffs = [abs(train_vals[i] - train_vals[i - 1]) for i in range(1, len(train_vals))]
        all_train_diffs.extend(train_diffs)
        fold_scale = sum(train_diffs) / len(train_diffs) if train_diffs else 0.0
        if fold_scale > 0:
            naive_scaled_errors.append(abs(actual_val - n_fc) / fold_scale)
            drift_scaled_errors.append(abs(actual_val - d_fc) / fold_scale)
            ses_scaled_errors.append(abs(actual_val - s_fc) / fold_scale)

        actuals_list.append(actual_val)
        naive_preds.append(n_fc)
        drift_preds.append(d_fc)
        ses_preds.append(s_fc)

        folds.append(
            BacktestFoldRecord(
                origin_year=origin_yr,
                target_year=target_yr,
                horizon=steps,
                cutoff_date=cutoff,
                train_years=tuple(train_yrs),
                actual=actual_val,
                naive_pred=n_fc,
                drift_pred=d_fc,
                ses_pred=s_fc,
                ses_alpha=s_fit.alpha,
            )
        )

    def _build_metrics(preds: list[float], scaled_errs: list[float]) -> ForecastErrorMetrics:
        base_m = compute_error_metrics(actuals_list, preds, all_train_diffs, n_failed=n_failed)
        if scaled_errs and len(scaled_errs) == len(actuals_list):
            mase_metric = Metric(sum(scaled_errs) / len(scaled_errs))
        else:
            mase_metric = Metric(None, (Issue("undefined_fold_naive_scale", "MASE не определён: хотя бы в одном обучающем окне нулевой масштаб наивной ошибки."),))
        return ForecastErrorMetrics(
            mae=base_m.mae,
            rmse=base_m.rmse,
            mase=mase_metric,
            n_evaluated=base_m.n_evaluated,
            n_failed=base_m.n_failed,
        )

    issues: list[Issue] = []
    if steps > 1:
        issues.append(
            Issue(
                "overlapping_forecast_horizons",
                f"При горизонте h={steps} проверочные интервалы соседних origins пересекаются и не являются статистически независимыми.",
            )
        )

    return HorizonBacktestSummary(
        metric_id=metric_id,
        horizon=steps,
        min_train_size=min_train_size,
        history_mode=history_mode,
        folds=tuple(folds),
        model_metrics={
            "naive": _build_metrics(naive_preds, naive_scaled_errors),
            "drift": _build_metrics(drift_preds, drift_scaled_errors),
            "ses": _build_metrics(ses_preds, ses_scaled_errors),
        },
        issues=tuple(issues),
    )
