"""Экран «Прогнозирование и проверка моделей» (VL-SA-007).

Нативная Qt-страница без WebView и сетевых шрифтов: одна крупная диаграмма
(SpecChartCard из ui.visual_charts), фильтры «показатель / горизонт /
представление / fold» в две строки и пояснение выбранного fold в прокручиваемой
области ниже. Страница ничего не считает: все ChartSpec приходят из
value_lab.application.visuals (forecast_chart / backtest_chart /
model_error_chart). Никаких выдуманных точек: если данных нет — объяснимое
пустое состояние с указанием, чего именно не хватает.

Композиция (сверху вниз):
    заголовок + провенанс (компания, профиль, режим истории, единицы);
    панель фильтров (2 строки + строка чекбоксов моделей для прогноза);
    большая диаграмма (растяжение 4:1, минимум по высоте);
    пустое состояние (заменяет диаграмму, когда строить нечего);
    scroll-area с пояснением: в прогнозе — база/доступность/условность,
    в бэктесте — выбранное проверочное окно (fold) с cutoff и метриками.

Сигналы ComboBox защищены флагом self._syncing: программные перестановки
комбобоксов в set_state/show_mode не вызывают рекурсивные обновления.
"""

from __future__ import annotations

from contextlib import contextmanager
from typing import TYPE_CHECKING

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from value_lab.application import METRIC_LABELS_RU, visuals

from .visual_charts import SpecChartCard

if TYPE_CHECKING:  # только для подсказок типов, рантайм-импорт не нужен
    from value_lab.application.dto import ProjectWorkspaceState
    from value_lab.domain.forecasting import HorizonBacktestSummary

MODEL_KEYS: tuple[str, ...] = ("naive", "drift", "ses")

#: (RU-подпись, itemData) списка представлений; itemData совпадает с режимом builders.
VIEW_ITEMS: tuple[tuple[str, str], ...] = (
    ("Прогноз из последней точки", "forecast"),
    ("Бэктест · факт и прогнозы", "predictions"),
    ("Бэктест · ошибки (факт − прогноз)", "errors"),
    ("Точность моделей · MAE", "mae"),
    ("Точность моделей · RMSE", "rmse"),
    ("Точность моделей · MASE", "mase"),
)

#: show_mode() → представление и рекомендуемый горизонт (как в контракте builders).
MODE_TO_VIEW: dict[str, str] = {"forecast": "forecast", "backtest": "predictions"}
MODE_HORIZON: dict[str, int] = {"forecast": 3, "backtest": 1}

HISTORY_MODES_RU = {
    "latest": "последние пересмотренные значения",
    "as_of": "значения на дату отсечения",
}

_EMPTY_NO_PROJECT = (
    "Проект не загружен.\n\n"
    "Откройте или создайте проект, чтобы увидеть прогноз и результаты "
    "ретроспективной проверки моделей."
)
_EMPTY_NO_METRICS = (
    "Нет ни одного показателя с рассчитанным бэктестом "
    "(state.backtest_h1 пуст).\n\n"
    "Расчёт выполняется в прикладном слое (build_workspace_state); "
    "страница прогнозирования намеренно ничего не считает сама."
)
_EMPTY_NO_MODELS = (
    "Не выбрано ни одной модели для прогноза.\n\n"
    "Отметьте хотя бы одну: наивную, дрейф или SES. Пустой набор моделей "
    "не рисуется, чтобы не создавать впечатление «прогноза по умолчанию»."
)

_FOOTNOTE = (
    "Каждый прогноз бэктеста построен только из наблюдений с датой доступности "
    "≤ даты отсечения (as_of), независимо от режима истории проекта. "
    "Значения — условный результат модели, не рыночная котировка и не "
    "инвестиционная рекомендация."
)

_FOOTNOTE_FORECAST = (
    "Прогноз строится от последней доступной точки истории базы. Значения — "
    "условный результат модели, не рыночная котировка и не инвестиционная "
    "рекомендация."
)


def _fmt(v: float | None, decimals: int = 1) -> str:
    """Число в компактном русском виде: пробелы-разделители, «—» для пропусков."""
    if v is None:
        return "—"
    return f"{v:,.{decimals}f}".replace(",", " ")


class ForecastPage(QWidget):
    """Главный экран прогнозирования: крупная диаграмма + фильтры + пояснение fold."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._state: ProjectWorkspaceState | None = None
        self._syncing = False
        self._fold_key: tuple | None = None
        self._build_ui()
        self._show_empty(_EMPTY_NO_PROJECT)

    # ------------------------------------------------------------------ UI --
    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(12, 10, 12, 10)
        root.setSpacing(8)

        heading = QLabel("Прогнозирование и проверка моделей")
        heading.setObjectName("page_heading")
        self.provenance_label = QLabel("Проект не загружен")
        self.provenance_label.setObjectName("page_subtitle")
        self.provenance_label.setWordWrap(True)
        root.addWidget(heading)
        root.addWidget(self.provenance_label)

        # --- Фильтры: ровно две строки + строка чекбоксов (forecast). ---
        filters = QFrame()
        filters.setObjectName("context_panel")
        grid = QGridLayout(filters)
        grid.setContentsMargins(10, 8, 10, 8)
        grid.setSpacing(8)

        metric_caption = QLabel("Показатель")
        self.metric_combo = QComboBox()
        self.metric_combo.setMinimumContentsLength(14)
        self.metric_combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.metric_combo.setAccessibleName("Показатель для прогноза и проверки моделей")
        metric_caption.setToolTip("Финансовый показатель из рассчитанного бэктеста")
        metric_caption.setBuddy(self.metric_combo)

        horizon_caption = QLabel("Горизонт")
        self.horizon_combo = QComboBox()
        self.horizon_combo.setAccessibleName("Горизонт прогнозирования в годах")
        horizon_caption.setToolTip("Горизонт прогноза в годах: h = 1 или h = 3")
        horizon_caption.setBuddy(self.horizon_combo)
        for h in (1, 3):
            self.horizon_combo.addItem(f"h = {h}", h)

        view_caption = QLabel("Вид")
        self.view_combo = QComboBox()
        self.view_combo.setMinimumContentsLength(14)
        self.view_combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.view_combo.setAccessibleName("Вид диаграммы прогноза и бэктеста")
        view_caption.setToolTip("Что показать: прогноз из базы, факты и прогнозы бэктеста, ошибки или точность моделей")
        view_caption.setBuddy(self.view_combo)
        for label, data in VIEW_ITEMS:
            self.view_combo.addItem(label, data)
        self._select_data(self.view_combo, "forecast")
        # Дефолт представления — прогноз, поэтому и горизонт по умолчанию h=3.
        self._select_data(self.horizon_combo, 3)

        fold_caption = QLabel("Проверочное окно")
        self.fold_caption = fold_caption
        self.fold_combo = QComboBox()
        self.fold_combo.setMinimumContentsLength(16)
        self.fold_combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.fold_combo.setAccessibleName("Выбор проверочного окна бэктеста для пояснения")
        fold_caption.setToolTip("Проверочное окно бэктеста: год прогноза, год факта и дата отсечения данных")
        fold_caption.setBuddy(self.fold_combo)
        self.fold_combo.setEnabled(False)
        # В представлении прогноза проверочные окна не участвуют — скрываем до backtest.
        fold_caption.setVisible(False)
        self.fold_combo.setVisible(False)

        grid.addWidget(metric_caption, 0, 0)
        grid.addWidget(self.metric_combo, 0, 1)
        grid.addWidget(horizon_caption, 0, 2)
        grid.addWidget(self.horizon_combo, 0, 3)
        grid.addWidget(view_caption, 1, 0)
        grid.addWidget(self.view_combo, 1, 1)
        grid.addWidget(fold_caption, 1, 2)
        grid.addWidget(self.fold_combo, 1, 3)
        grid.setColumnStretch(1, 3)
        grid.setColumnStretch(3, 2)

        # Модели для прогноза: только в представлении forecast.
        self.models_row = QWidget()
        models_layout = QHBoxLayout(self.models_row)
        models_layout.setContentsMargins(0, 0, 0, 0)
        models_layout.setSpacing(12)
        models_caption = QLabel("Модели прогноза:")
        models_caption.setObjectName("metric_name")
        models_layout.addWidget(models_caption)
        self.model_checks: dict[str, QCheckBox] = {}
        names = getattr(visuals, "MODEL_NAMES", {})
        for key in MODEL_KEYS:
            check = QCheckBox(names.get(key, key))
            check.setChecked(True)
            check.setAccessibleName(f"Включить модель в прогноз: {names.get(key, key)}")
            self.model_checks[key] = check
            models_layout.addWidget(check)
        models_layout.addStretch(1)
        grid.addWidget(self.models_row, 2, 0, 1, 4)
        self.models_row.setVisible(True)
        root.addWidget(filters)

        # --- Диаграмма (главный объект) и пустое состояние ---
        self.chart_card = SpecChartCard()
        # Минимум высоты (410) задаёт сам SpecChartCard — не понижаем: ниже canvas
        # сжимается ниже собственного минимума и подпись осей наезжает на примечание.
        self.chart_card.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        root.addWidget(self.chart_card, 4)

        self.empty_frame = QFrame()
        self.empty_frame.setObjectName("chart_card")
        empty_layout = QVBoxLayout(self.empty_frame)
        empty_layout.setContentsMargins(16, 16, 16, 16)
        self.empty_label = QLabel(_EMPTY_NO_PROJECT)
        self.empty_label.setObjectName("empty_state_label")
        self.empty_label.setWordWrap(True)
        self.empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        empty_layout.addStretch(1)
        empty_layout.addWidget(self.empty_label)
        empty_layout.addStretch(1)
        self.empty_frame.setMinimumHeight(340)
        self.empty_frame.setVisible(False)
        root.addWidget(self.empty_frame, 4)

        # --- Пояснение выбранного fold: текст ниже диаграммы, в scroll. ---
        detail_scroll = QScrollArea()
        detail_scroll.setObjectName("fold_detail_scroll")
        detail_scroll.setWidgetResizable(True)
        detail_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        detail_scroll.setMinimumHeight(60)
        detail_scroll.setMaximumHeight(220)
        self.detail_label = QLabel("Нет данных для пояснения.")
        self.detail_label.setObjectName("metric_detail")
        self.detail_label.setWordWrap(True)
        self.detail_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.detail_label.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self.detail_label.setContentsMargins(8, 6, 8, 6)
        detail_scroll.setWidget(self.detail_label)
        root.addWidget(detail_scroll, 1)

        self.metric_combo.currentIndexChanged.connect(self._on_filter_changed)
        self.horizon_combo.currentIndexChanged.connect(self._on_filter_changed)
        self.view_combo.currentIndexChanged.connect(self._on_view_changed)
        self.fold_combo.currentIndexChanged.connect(self._on_fold_changed)
        for check in self.model_checks.values():
            check.toggled.connect(self._on_models_changed)

    # ------------------------------------------------------- публичный API --
    def set_state(self, state: ProjectWorkspaceState) -> None:
        """Принять состояние проекта; selection сохраняется, если данные не изменились."""
        self._state = state
        with self._muting():
            self._rebuild_metric_combo()
            if self.metric_combo.count() == 0:
                self._show_empty(_EMPTY_NO_METRICS)
        self._refresh()

    def show_mode(self, mode: str) -> None:
        """Переключить представление: 'forecast' (прогноз) или 'backtest' (факт/прогнозы)."""
        if mode not in MODE_TO_VIEW:
            raise ValueError(f"mode должен быть 'forecast' или 'backtest', получено {mode!r}")
        with self._muting():
            self._select_data(self.view_combo, MODE_TO_VIEW[mode])
            self._select_data(self.horizon_combo, MODE_HORIZON[mode])
        self._refresh()

    # ------------------------------------------------------ внутренние ---
    @contextmanager
    def _muting(self):
        """Программные изменения комбобоксов не должны звать обработчики сигналов."""
        prev, self._syncing = self._syncing, True
        try:
            yield
        finally:
            self._syncing = prev

    @staticmethod
    def _select_data(combo: QComboBox, data) -> None:
        index = combo.findData(data)
        if index >= 0 and combo.currentIndex() != index:
            combo.blockSignals(True)
            combo.setCurrentIndex(index)
            combo.blockSignals(False)

    @staticmethod
    def _data(combo: QComboBox):
        return combo.currentData() if combo.currentIndex() >= 0 else None

    def _rebuild_metric_combo(self) -> None:
        state = self._state
        combo = self.metric_combo
        previous = self._data(combo)
        combo.blockSignals(True)
        combo.clear()
        metric_ids = tuple(state.backtest_h1) if state is not None else ()
        for metric_id in metric_ids:
            combo.addItem(METRIC_LABELS_RU.get(metric_id, metric_id), metric_id)
        index = combo.findData(previous) if previous is not None else -1
        if index < 0:
            index = 0
        combo.blockSignals(False)
        if index >= 0:
            combo.setCurrentIndex(index)

    def _summary(self, horizon: int) -> HorizonBacktestSummary | None:
        state = self._state
        if state is None:
            return None
        summaries = state.backtest_h1 if horizon == 1 else state.backtest_h3
        return summaries.get(self._data(self.metric_combo))

    def _selected_models(self) -> tuple[str, ...]:
        return tuple(key for key in MODEL_KEYS if self.model_checks[key].isChecked())

    # --------------------------------------------------------- сигналы ----
    def _on_filter_changed(self) -> None:
        if self._syncing:
            return
        self._refresh()

    def _on_view_changed(self) -> None:
        if self._syncing:
            return
        self._refresh()

    def _on_fold_changed(self) -> None:
        if self._syncing or self._data(self.view_combo) == "forecast":
            return
        self._update_fold_detail()

    def _on_models_changed(self) -> None:
        if self._syncing:
            return
        if self._data(self.view_combo) == "forecast":
            self._refresh()

    # ---------------------------------------------------------- отрисовка --
    def _show_empty(self, message: str, footnote: str = _FOOTNOTE) -> None:
        self.empty_label.setText(message)
        self.empty_frame.setVisible(True)
        self.chart_card.setVisible(False)
        with self._muting():
            self.fold_combo.blockSignals(True)
            self.fold_combo.clear()
            self.fold_combo.setEnabled(False)
            self.fold_combo.blockSignals(False)
        self.detail_label.setText(message + "\n\n" + _FOOTNOTE)

    def _refresh(self) -> None:
        state = self._state
        view = self._data(self.view_combo)
        horizon = self._data(self.horizon_combo)
        metric_id = self._data(self.metric_combo)

        self.models_row.setVisible(view == "forecast")

        if state is None:
            self.provenance_label.setText("Проект не загружен")
            self._show_empty(_EMPTY_NO_PROJECT)
            return

        self.provenance_label.setText(self._provenance_text(state, metric_id))
        if metric_id is None:
            self._show_empty(_EMPTY_NO_METRICS)
            return

        # Подсказки с полным текстом: подписи фильтров могут сокращаться по ширине.
        self.metric_combo.setToolTip(METRIC_LABELS_RU.get(metric_id, metric_id))
        self.view_combo.setToolTip(self.view_combo.currentText())
        if self.fold_combo.currentText():
            self.fold_combo.setToolTip("Проверочное окно: " + self.fold_combo.currentText())

        summary = self._summary(horizon)

        if view == "forecast":
            # Проверочные окна бэктеста — только про прошлые прогнозы; в виде
            # «прогноз из базы» они путают, поэтому скрываем и не трогаем detail.
            self.fold_caption.setVisible(False)
            self.fold_combo.setVisible(False)
            self.fold_combo.setEnabled(False)
            models = self._selected_models()
            if not models:
                self._show_empty(_EMPTY_NO_MODELS, footnote=_FOOTNOTE_FORECAST)
                return
            # forecast_chart — согласованный интерфейс visuals; при его отсутствии
            # пусть звучит честный AttributeError интеграции, а не заглушка.
            spec = visuals.forecast_chart(state, metric_id, horizon=horizon, models=models)
            self._show_chart(spec)
            self._update_forecast_detail(spec, horizon)
            return

        self.fold_caption.setVisible(True)
        self.fold_combo.setVisible(True)
        if summary is None:
            self._show_empty(
                f"Нет результатов бэктеста для показателя «{METRIC_LABELS_RU.get(metric_id, metric_id)}» "
                f"на горизонте h={horizon}.\n\n"
                f"Проверьте расчёт state.backtest_h{horizon} в прикладном слое "
                "или выберите другой горизонт."
            )
            return
        if not summary.folds:
            issues = " ".join(issue.message for issue in summary.issues)
            self._show_empty(
                f"Проверочных окон (fold) нет: строить диаграмму не из чего.\n\n{issues}".strip()
            )
            return

        if view == "mae" or view == "rmse" or view == "mase":
            spec = visuals.model_error_chart(state, metric_id, horizon=horizon, score=view)
        else:
            spec = visuals.backtest_chart(state, metric_id, horizon=horizon, mode=view)
        self._show_chart(spec)
        self._rebuild_fold_combo(summary)

    def _show_chart(self, spec) -> None:
        self.chart_card.set_spec(spec)
        self.chart_card.setVisible(True)
        self.empty_frame.setVisible(False)

    def _update_forecast_detail(self, spec, horizon: int) -> None:
        """Пояснение именно будущего прогноза: база, доступность, условность.

        Проверочные окна бэктеста (прошлые прогнозы) здесь не упоминаются:
        активный график построен от последней точки базы, а не из cutoff fold.
        """
        metric_id = self._data(self.metric_combo)
        label = METRIC_LABELS_RU.get(metric_id, metric_id) if metric_id else "—"
        names = getattr(visuals, "MODEL_NAMES", {})
        models = " · ".join(names.get(k, k) for k in self._selected_models())
        lines = [
            "Будущий прогноз от исторической базы",
            f"{label} · h = {horizon} · модели: {models}",
            spec.note,
            "Проверочные окна бэктеста описывают прошлые прогнозы и к этому "
            "графику не относятся; они доступны в режиме проверки моделей.",
            _FOOTNOTE_FORECAST,
        ]
        self.detail_label.setText("\n".join(line for line in lines if line))

    def _provenance_text(self, state, metric_id: str) -> str:
        unit_text = self._units_text(state, metric_id)
        mode_ru = HISTORY_MODES_RU.get(state.history_mode, state.history_mode)
        parts = [
            state.company_name or state.company_id,
            f"профиль: {state.mapping_version}",
            f"история: {mode_ru}",
            unit_text,
        ]
        if state.cutoff_date:
            parts.append(f"дата отсечения: {state.cutoff_date}")
        parts.append("бэктест всегда использует as_of-данные")
        return " · ".join(parts)

    @staticmethod
    def _units_text(state, metric_id: str) -> str:
        for obs in state.observations:
            if obs.metric_id == metric_id:
                if obs.unit == "USD" and obs.scale in {"million", "mln"}:
                    return "единицы: USD млн"
                return f"единицы: {obs.unit}, масштаб {obs.scale}"
        return "единицы в источнике не указаны"

    # ------------------------------------------------------------- fold ----
    def _rebuild_fold_combo(self, summary: HorizonBacktestSummary | None) -> None:
        combo = self.fold_combo
        folds = summary.folds if summary is not None else ()
        key = (self._data(self.metric_combo), self._data(self.horizon_combo))
        keep_index = combo.currentData() if key == self._fold_key else None
        self._fold_key = key
        combo.blockSignals(True)
        combo.clear()
        for i, fold in enumerate(folds):
            combo.addItem(
                f"{fold.origin_year} → факт {fold.target_year} · срез {fold.cutoff_date}",
                i,
            )
        combo.setEnabled(bool(folds))
        index = combo.findData(keep_index) if keep_index is not None else -1
        if index < 0 and folds:
            index = len(folds) - 1  # по умолчанию — самое свежее проверочное окно
        if index >= 0:
            combo.blockSignals(False)
            combo.setCurrentIndex(index)
        else:
            combo.blockSignals(False)
        self._update_fold_detail()

    def _update_fold_detail(self) -> None:
        state = self._state
        summary = self._summary(self._data(self.horizon_combo))
        folds = summary.folds if summary is not None else ()
        if state is None:
            self.detail_label.setText("Нет данных для пояснения.\n\n" + _FOOTNOTE)
            return
        if not folds:
            issues = " ".join(issue.message for issue in summary.issues) if summary else ""
            base = "Пояснение недоступно: нет ни одного проверочного окна."
            if issues:
                base += f"\n\n{issues}"
            self.detail_label.setText(base + f"\n\n{_FOOTNOTE}")
            return
        index = self.fold_combo.currentData()
        if index is None or not (0 <= index < len(folds)):
            index = len(folds) - 1
        fold = folds[index]
        names = getattr(visuals, "MODEL_NAMES", {})
        train = fold.train_years
        span = f"{train[0]}–{train[-1]}" if train else "нет"
        lines = [
            f"Проверочное окно {index + 1} из {len(folds)}: origin {fold.origin_year} → факт {fold.target_year} (h={fold.horizon})",
            f"Дата отсечения: {fold.cutoff_date} · обучено лет: {len(train)} ({span})",
            (
                f"Факт {fold.target_year}: {_fmt(fold.actual)} · "
                f"{names.get('naive', 'naive')}: {_fmt(fold.naive_pred)} · "
                f"{names.get('drift', 'drift')}: {_fmt(fold.drift_pred)} · "
                f"{names.get('ses', 'ses')}: {_fmt(fold.ses_pred)} "
                f"(α = {_fmt(fold.ses_alpha, 3)})"
            ),
            "",
            f"Точность по всем fold (h={fold.horizon}):",
        ]
        for key in MODEL_KEYS:
            mm = summary.model_metrics.get(key)
            name = names.get(key, key)
            if mm is None:
                lines.append(f"• {name}: метрики отсутствуют")
                continue
            mase = mm.mase.value
            mase_text = _fmt(mase, 2) if mase is not None else "—"
            if mase is None and mm.mase.issues:
                mase_text = f"— ({mm.mase.issues[0].message})"
            lines.append(
                f"• {name}: MAE {_fmt(mm.mae.value)} · RMSE {_fmt(mm.rmse.value)} · "
                f"MASE {mase_text} · оценено {mm.n_evaluated} · сбоев {mm.n_failed}"
            )
        lines.append("")
        lines.append(_FOOTNOTE)
        self.detail_label.setText("\n".join(lines))
