"""VL-SA-007 — тесты ForecastPage (Qt-gated, offscreen).

Данные синтетические (компания «ACME (синтетика)»): генерируются доменными
функциями из фиктивных наблюдений, чтобы не зависеть от файла проекта и
параллельных изменений ведущего. Проверяются: данные фильтров, переключение
показателя/режима/горизонта/представления, вызовы согласованных builders,
пояснение выбранного fold (cutoff, train_years, метрики), пустые folds и
пустое состояние без проекта, защита от рекурсивных сигналов, компактная
компоновка 1024×768 с одной крупной диаграммой.
"""

from __future__ import annotations

import dataclasses
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

try:
    from PySide6.QtWidgets import QApplication, QScrollArea

    HAS_QT = True
except ImportError:  # pragma: no cover - окружение без PySide6
    HAS_QT = False

pytestmark = pytest.mark.skipif(not HAS_QT, reason="Qt runtime unavailable")


@pytest.fixture(scope="session")
def qapp():
    # Реальная цепочка применения темы (QSS влияет на минимальные размеры виджетов).
    from value_lab.ui.main_window import get_application

    return get_application([])


# ----------------------------------------------------------- синтетика ----
def _obs(metric_id: str, year: int, value: float):
    from value_lab.domain import Observation

    avail = f"{year + 1}-02-15"
    return Observation(
        company_id="acme",
        metric_id=metric_id,
        fiscal_year=year,
        value=float(value),
        unit="USD",
        scale="million",
        period_end=f"{year}-12-31",
        filing_date=avail,
        available_at=avail,
        report_year=year,
        restatement_status="initial",
        statement_type="IS",
        source_relative_path="tests/synthetic",
    )


def _series(metric_id, years, fn):
    return tuple(_obs(metric_id, y, fn(y)) for y in years)


def make_state():
    """Синтетическое состояние: revenue/capex с полной историей, rd — короткая."""
    from value_lab.application.dto import ProjectWorkspaceState
    from value_lab.domain import (
        InvestedCapitalPolicy,
        SensitivityGridResult,
        run_expanding_backtest,
        select_history,
    )

    years = list(range(2010, 2025))
    revenue = _series("revenue", years, lambda y: 20000 + 900 * (y - 2010) + 40 * (y % 7))
    capex = _series("capex", years, lambda y: 1800 + 70 * (y - 2010) - 25 * (y % 5))
    rd = _series("rd", years[:5], lambda y: 400 + 12 * (y - 2010))  # пустые folds
    obs = revenue + capex + rd
    metrics = ("revenue", "capex", "rd")
    return ProjectWorkspaceState(
        project_id="synthetic-forecast",
        name="Синтетический набор ForecastPage",
        created_at="2026-11-11T00:00:00+03:00",
        updated_at="2026-11-11T00:00:00+03:00",
        company_id="acme",
        company_name="ACME (синтетика)",
        history_mode="as_of",
        cutoff_date=None,
        wacc=0.09,
        tax_rate=0.21,
        ic_policy=InvestedCapitalPolicy(),
        observations=obs,
        coverage=(),
        selected_observations=select_history(obs, mode="latest"),
        diagnostics=(),
        assumptions=(),
        scenario_defs=(),
        scenario_bundles=(),
        sensitivity_grid=SensitivityGridResult(wacc_values=(), growth_values=(), cells=()),
        backtest_h1={
            m: run_expanding_backtest(obs, metric_id=m, horizon=1, min_train_size=8, history_mode="as_of")
            for m in metrics
        },
        backtest_h3={
            m: run_expanding_backtest(obs, metric_id=m, horizon=3, min_train_size=8, history_mode="as_of")
            for m in metrics
        },
    )


@pytest.fixture()
def state():
    return make_state()


@pytest.fixture()
def page(qapp, state):
    from value_lab.ui.forecast_page import ForecastPage

    widget = ForecastPage()
    widget.set_state(state)
    return widget


def _combo_data(combo):
    return [combo.itemData(i) for i in range(combo.count())]


# ---------------------------------------------------------------- тесты ----
def test_fresh_page_without_project_has_explained_empty_state(qapp):
    from value_lab.ui.forecast_page import ForecastPage

    widget = ForecastPage()
    assert widget.empty_frame.isVisibleTo(widget)
    assert not widget.chart_card.isVisibleTo(widget)
    assert "не загружен" in widget.empty_label.text()
    assert "не загружен" in widget.detail_label.text()
    assert not widget.fold_combo.isEnabled()


def test_filter_combo_data(page, state):
    assert _combo_data(page.metric_combo) == list(state.backtest_h1)
    assert _combo_data(page.horizon_combo) == [1, 3]
    assert _combo_data(page.view_combo) == ["forecast", "predictions", "errors", "mae", "rmse", "mase"]
    assert page.metric_combo.itemText(0) != "revenue"  # подставлена RU-метка
    assert page.metric_combo.currentData() == "revenue"
    # Дефолт — представление прогноза с горизонтом h=3.
    assert page.view_combo.currentData() == "forecast"
    assert page.horizon_combo.currentData() == 3


def test_forecast_view_uses_real_forecast_chart_with_all_models(page):
    spec = page.chart_card.spec
    assert spec.chart_id == "forecast_revenue_h3"
    names = [s.name for s in spec.series]
    assert names == ["История", "Наивная", "Дрейф", "Сглаживание SES"]
    assert "не доверительные интервалы" in spec.note
    assert page.models_row.isVisibleTo(page)
    # В прогнозе проверочное окно скрыто и отключено: оно про прошлые прогнозы.
    assert not page.fold_combo.isVisibleTo(page)
    assert not page.fold_combo.isEnabled()
    assert not page.fold_caption.isVisibleTo(page)


def test_forecast_detail_shows_future_context_not_fold(page):
    detail = page.detail_label.text()
    assert "Будущий прогноз от исторической базы" in detail
    assert "База 2024" in detail  # note спеки: база и доступность
    assert "информация на 2025-02-15" in detail
    assert "к этому графику не относятся" in detail
    assert "Дата отсечения" not in detail
    assert "обучено лет" not in detail


def test_model_checkboxes_change_forecast_series(page):
    page.model_checks["ses"].setChecked(False)
    assert [s.name for s in page.chart_card.spec.series] == ["История", "Наивная", "Дрейф"]
    page.model_checks["ses"].setChecked(True)
    assert len(page.chart_card.spec.series) == 4


def test_unchecking_all_models_shows_explained_empty_state(page):
    for check in page.model_checks.values():
        check.setChecked(False)
    assert page.empty_frame.isVisibleTo(page)
    assert not page.chart_card.isVisibleTo(page)
    assert "модели" in page.empty_label.text().lower()
    # Детали не затираются fold-контекстом и не содержат прошлых окон.
    assert "модели" in page.detail_label.text().lower()
    assert "Проверочное окно" not in page.detail_label.text()
    assert "Дата отсечения" not in page.detail_label.text()


def test_show_mode_backtest_switches_view_horizon_and_chart(page):
    page.show_mode("backtest")
    assert page.view_combo.currentData() == "predictions"
    assert page.horizon_combo.currentData() == 1
    spec = page.chart_card.spec
    assert spec.chart_id == "backtest_revenue_h1_predictions"
    assert "Факт" in [s.name for s in spec.series]
    assert "Наивная" in [s.name for s in spec.series]
    assert "в своём прошлом окне" in spec.note
    assert not page.models_row.isVisibleTo(page)
    page.show_mode("forecast")
    assert page.view_combo.currentData() == "forecast"
    assert page.horizon_combo.currentData() == 3


def test_show_mode_invalid_value_raises(page):
    with pytest.raises(ValueError):
        page.show_mode("crystal-ball")


def test_forecast_detail_has_no_stale_fold_context(page):
    """Регрессия: после бэктеста возврат к прогнозу не должен показывать прошлый fold."""
    page.show_mode("backtest")
    assert page.fold_caption.text() == "Проверочное окно"
    assert page.fold_caption.isVisibleTo(page)
    assert page.fold_combo.isEnabled() and page.fold_combo.isVisibleTo(page)
    assert "Дата отсечения" in page.detail_label.text()
    stale_cutoff = page.fold_combo.currentText()
    page.show_mode("forecast")
    detail = page.detail_label.text()
    assert not page.fold_combo.isVisibleTo(page)
    assert not page.fold_caption.isVisibleTo(page)
    assert "Дата отсечения" not in detail
    assert "обучено лет" not in detail
    assert "Проверочное окно 1 из" not in detail
    assert stale_cutoff not in detail
    assert "2024-02-15" not in detail  # cutoff последнего fold бэктеста
    assert "База 2024" in detail  # контекст именно будущего прогноза


def test_metric_and_horizon_switch_reroute_chart_specs(page):
    page.show_mode("backtest")
    idx = page.metric_combo.findData("capex")
    page.metric_combo.setCurrentIndex(idx)
    assert page.chart_card.spec.chart_id == "backtest_capex_h1_predictions"
    page.horizon_combo.setCurrentIndex(page.horizon_combo.findData(3))
    assert page.chart_card.spec.chart_id == "backtest_capex_h3_predictions"
    # Ожидание по h=3 для capex: origins 2017..2021 → 5 fold.
    assert page.fold_combo.count() == 5
    page.view_combo.setCurrentIndex(page.view_combo.findData("errors"))
    assert page.chart_card.spec.chart_id == "backtest_capex_h3_errors"


def test_score_views_use_model_error_chart(page):
    page.show_mode("backtest")
    page.view_combo.setCurrentIndex(page.view_combo.findData("mae"))
    spec = page.chart_card.spec
    assert spec.chart_type == "bar"
    assert spec.chart_id == "errors_revenue_1_mae"
    page.view_combo.setCurrentIndex(page.view_combo.findData("mase"))
    assert page.chart_card.spec.unit == "×"


def test_fold_detail_reports_cutoff_train_window_and_metrics(page):
    page.show_mode("backtest")
    # По умолчанию выбрано самое свежее окно: origin 2023 → fact 2024.
    detail = page.detail_label.text()
    assert detail.startswith("Проверочное окно 7 из 7")
    assert "origin 2023 → факт 2024" in detail
    assert "2024-02-15" in detail
    assert "обучено лет: 14 (2010–2023)" in detail
    assert "α =" in detail
    assert "MAE" in detail and "RMSE" in detail and "MASE" in detail
    assert "оценено 7 · сбоев 0" in detail
    # Первый fold: origin 2017, cutoff — дата подачи за 2017 год.
    page.fold_combo.setCurrentIndex(0)
    detail = page.detail_label.text()
    assert "origin 2017 → факт 2018" in detail
    assert "2018-02-15" in detail
    assert "обучено лет: 8 (2010–2017)" in detail


def test_empty_folds_explain_missing_windows(page):
    page.show_mode("backtest")
    page.metric_combo.setCurrentIndex(page.metric_combo.findData("rd"))
    assert page.empty_frame.isVisibleTo(page)
    assert not page.chart_card.isVisibleTo(page)
    assert "Проверочных окон" in page.empty_label.text()
    assert not page.fold_combo.isEnabled()
    assert "требуется минимум" in page.detail_label.text()


def test_state_without_metrics_explains_and_disables(qapp, state):
    from value_lab.application.dto import ProjectWorkspaceState
    from value_lab.ui.forecast_page import ForecastPage

    no_bt = dataclasses.replace(state, backtest_h1={}, backtest_h3={})
    assert isinstance(no_bt, ProjectWorkspaceState)
    widget = ForecastPage()
    widget.set_state(no_bt)
    assert widget.metric_combo.count() == 0
    assert widget.empty_frame.isVisibleTo(widget)
    assert "backtest_h1" in widget.empty_label.text()
    assert not widget.fold_combo.isEnabled()


def test_single_refresh_per_user_change(qapp, state, monkeypatch):
    from value_lab.application import visuals
    from value_lab.ui.forecast_page import ForecastPage

    calls: list[str] = []
    real = visuals.forecast_chart
    monkeypatch.setattr(
        visuals, "forecast_chart",
        lambda *args, **kwargs: (calls.append("fc"), real(*args, **kwargs))[1],
    )
    widget = ForecastPage()
    widget.set_state(state)
    assert len(calls) == 1  # один refresh, без рекурсии сигналов комбобоксов
    widget.model_checks["drift"].setChecked(False)
    assert len(calls) == 2
    widget.metric_combo.setCurrentIndex(widget.metric_combo.findData("capex"))
    assert len(calls) == 3
    widget.show_mode("forecast")  # view уже forecast, горизонт 3 уже выбран
    assert len(calls) == 4


def test_compact_1024x768_keeps_one_large_chart(page, qapp):
    page.resize(1024, 768)
    page.show()
    qapp.processEvents()
    assert page.minimumSizeHint().width() <= 1024
    assert page.minimumSizeHint().height() <= 768
    assert page.chart_card.minimumHeight() >= 410  # floor SpecChartCard сохранён
    assert page.chart_card.height() >= page.minimumSizeHint().height() * 0.45
    detail_scroll = next(w for w in page.findChildren(QScrollArea) if w.objectName() == "fold_detail_scroll")
    assert detail_scroll.height() <= 220
    assert page.chart_card.height() >= detail_scroll.height() * 1.5
    page.hide()
