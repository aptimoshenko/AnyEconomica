"""Visual diagnostics workspace, backed exclusively by existing application DTOs."""

from __future__ import annotations

from PySide6.QtCore import QPoint, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPixmap, QRegion
from PySide6.QtWidgets import (
    QComboBox, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QLabel, QLayout,
    QPushButton, QScrollArea, QVBoxLayout, QWidget,
)

from . import theme
from .analysis_model import GROUPS, METRICS, format_value, metric_at, series_for
from .trend_chart import TrendChart


class MetricCard(QFrame):
    def __init__(self, spec, parent=None):
        super().__init__(parent)
        self.spec = spec
        self.setObjectName("metric_card")
        layout = QVBoxLayout(self)
        self.name_label = QLabel(spec.label)
        self.name_label.setObjectName("metric_name")
        self.name_label.setWordWrap(True)
        self.value_label = QLabel("—")
        self.value_label.setObjectName("metric_value")
        self.detail_label = QLabel("Нет данных")
        self.detail_label.setObjectName("metric_detail")
        self.detail_label.setWordWrap(True)
        self.spark = TrendChart(compact=True)
        self.spark.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        for widget in (self.name_label, self.value_label, self.detail_label, self.spark):
            layout.addWidget(widget)

    def set_rows(self, rows):
        self.spark.set_series(series_for(rows, self.spec.key), kind=self.spec.kind)
        if not rows:
            self.value_label.setText("N/A")
            self.detail_label.setText("Нет доступной истории")
            return
        row = rows[-1]
        metric = metric_at(row, self.spec.key)
        self.value_label.setText(format_value(metric.value, self.spec.kind))
        self.detail_label.setText(f"{row.fiscal_year} · {self.spec.unit}")
        self.setToolTip("; ".join(i.message for i in metric.issues) or self.spec.explanation)


class ChartCard(QFrame):
    inspectRequested = Signal(str, int)
    yearSelected = Signal(int)

    def __init__(self, key, parent=None):
        super().__init__(parent)
        self.key = key
        self.spec = METRICS[key]
        self.rows = ()
        self.setObjectName("chart_card")
        layout = QVBoxLayout(self)
        header = QHBoxLayout()
        title = QLabel(self.spec.label)
        title.setWordWrap(True)
        title.setObjectName("chart_title")
        header.addWidget(title, 1)
        save = QPushButton("PNG")
        save.setToolTip("Сохранить текущую диаграмму в PNG")
        save.setAccessibleName(f"Сохранить диаграмму: {self.spec.label}")
        save.clicked.connect(self._save_png)
        header.addWidget(save)
        layout.addLayout(header)
        self.value_label = QLabel("—")
        self.value_label.setObjectName("metric_detail")
        self.value_label.setWordWrap(True)
        layout.addWidget(self.value_label)
        self.chart = TrendChart()
        self.chart.setAccessibleName(self.spec.label)
        self.chart.yearSelected.connect(self.yearSelected)
        self.chart.pointActivated.connect(lambda year: self.inspectRequested.emit(self.key, year))
        layout.addWidget(self.chart, 1)
        self.inspect_button = QPushButton("Число и объяснение")
        self.inspect_button.clicked.connect(self._inspect_selected)
        layout.addWidget(self.inspect_button, 0, Qt.AlignmentFlag.AlignLeft)
        self.setMinimumWidth(280)
        self.setMinimumHeight(310)

    def set_rows(self, rows):
        self.rows = tuple(rows)
        self.chart.set_series(series_for(self.rows, self.key), kind=self.spec.kind)
        if self.rows:
            self.select_year(self.rows[-1].fiscal_year)
        else:
            self.value_label.setText("Нет доступной истории")

    def select_year(self, year):
        self.chart.select_year(year)
        row = next((r for r in self.rows if r.fiscal_year == year), None)
        if row is None:
            return
        metric = metric_at(row, self.key)
        text = f"{year} · {format_value(metric.value, self.spec.kind)}"
        if self.spec.kind == "money":
            text += f" · {self.spec.unit}"
        if metric.issues:
            text += " · Есть ограничения"
        self.value_label.setText(text)
        self.value_label.setToolTip("\n".join(filter(None, [self.spec.explanation, *(i.message for i in metric.issues)])))
        self.chart.setAccessibleDescription(text + ". Стрелки выбирают год, Enter открывает объяснение.")

    def _inspect_selected(self):
        if self.chart.selected_year is not None:
            self.inspectRequested.emit(self.key, self.chart.selected_year)

    def _save_png(self):
        path, _ = QFileDialog.getSaveFileName(self, "Сохранить диаграмму", f"{self.key}.png", "PNG (*.png)")
        if path:
            if not self.save_png(path):
                from PySide6.QtWidgets import QMessageBox
                QMessageBox.warning(self, "Экспорт", "Не удалось сохранить изображение.")

    def save_png(self, path):
        """Export graph, title and units; omit interactive buttons from the image."""
        tokens = theme.colors()
        width = max(400, self.chart.width())
        height = self.chart.height() + 92
        image = QPixmap(width * 2, height * 2)
        image.setDevicePixelRatio(2)
        image.fill(QColor(tokens["canvas"]))
        painter = QPainter(image)
        try:
            painter.setPen(QColor(tokens["text"]))
            font = self.font()
            font.setBold(True)
            painter.setFont(font)
            painter.drawText(16, 24, self.spec.label)
            font.setBold(False)
            painter.setFont(font)
            painter.drawText(16, 46, self.value_label.text())
            painter.translate(0, 60)
            self.chart.render(painter, QPoint(), QRegion(), QWidget.RenderFlag.DrawChildren)
        finally:
            # A Python exception must never leave the native paint device active.
            painter.end()
        return image.save(str(path))


class FinancialAnalysisPage(QWidget):
    inspectRequested = Signal(str, int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.rows = ()
        self.group_key = "performance"
        self.all_rows = ()
        self.cards = []
        self._columns = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        controls = QHBoxLayout()
        controls.addWidget(QLabel("Показать:"))
        self.metric_combo = QComboBox()
        self.metric_combo.setObjectName("analysis_metric_combo")
        self.metric_combo.setAccessibleName("Выбор диаграммы")
        self.metric_combo.currentIndexChanged.connect(self._rebuild_cards)
        controls.addWidget(self.metric_combo, 1)
        self.period_label = QLabel("")
        self.period_label.setObjectName("page_subtitle")
        controls.addWidget(self.period_label)
        layout.addLayout(controls)
        period_controls = QHBoxLayout()
        period_controls.addWidget(QLabel("Период с"))
        self.start_year_combo = QComboBox(); self.start_year_combo.setAccessibleName("Начало визуального периода")
        self.end_year_combo = QComboBox(); self.end_year_combo.setAccessibleName("Конец визуального периода")
        period_controls.addWidget(self.start_year_combo); period_controls.addWidget(QLabel("по")); period_controls.addWidget(self.end_year_combo)
        period_controls.addStretch(); layout.addLayout(period_controls)
        self.start_year_combo.currentIndexChanged.connect(self._apply_period)
        self.end_year_combo.currentIndexChanged.connect(self._apply_period)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.content = QWidget()
        self.grid = QGridLayout(self.content)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setSpacing(16)
        self.grid.setSizeConstraint(QLayout.SizeConstraint.SetMinimumSize)
        scroll.setWidget(self.content)
        layout.addWidget(scroll, 1)
        self.set_group("performance")

    def set_group(self, key):
        self.group_key = key
        self.metric_combo.blockSignals(True)
        self.metric_combo.clear()
        self.metric_combo.addItem("Все показатели раздела", None)
        for metric in GROUPS[key][1]:
            self.metric_combo.addItem(METRICS[metric].label, metric)
        self.metric_combo.blockSignals(False)
        self._rebuild_cards()

    def set_rows(self, rows):
        self.all_rows = tuple(rows)
        start, end = self.start_year_combo.currentData(), self.end_year_combo.currentData()
        self.start_year_combo.blockSignals(True); self.end_year_combo.blockSignals(True)
        self.start_year_combo.clear(); self.end_year_combo.clear()
        for row in self.all_rows:
            self.start_year_combo.addItem(str(row.fiscal_year), row.fiscal_year); self.end_year_combo.addItem(str(row.fiscal_year), row.fiscal_year)
        self.start_year_combo.setCurrentIndex(max(0, self.start_year_combo.findData(start)))
        index = self.end_year_combo.findData(end)
        self.end_year_combo.setCurrentIndex(index if index >= 0 else len(self.all_rows) - 1)
        self.start_year_combo.blockSignals(False); self.end_year_combo.blockSignals(False)
        self._apply_period()

    def _apply_period(self, *_):
        start, end = self.start_year_combo.currentData(), self.end_year_combo.currentData()
        self.rows = tuple(row for row in self.all_rows if start is not None and end is not None and start <= row.fiscal_year <= end)
        self.period_label.setText(f"{self.rows[0].fiscal_year}–{self.rows[-1].fiscal_year} · годовые данные" if self.rows else "История недоступна")
        for card in self.cards:
            card.set_rows(self.rows)

    def _rebuild_cards(self, *_):
        while self.grid.count():
            item = self.grid.takeAt(0)
            if item.widget():
                item.widget().hide()
                item.widget().deleteLater()
        self.cards = []
        chosen = self.metric_combo.currentData()
        keys = (chosen,) if chosen else GROUPS[self.group_key][1]
        for key in keys:
            card = ChartCard(key)
            card.inspectRequested.connect(self.inspectRequested)
            card.yearSelected.connect(self._select_year)
            card.set_rows(self.rows)
            self.cards.append(card)
        self._arrange(force=True)

    def _select_year(self, year):
        for card in self.cards:
            card.select_year(year)

    def _arrange(self, force=False):
        columns = 2 if self.width() >= 860 and len(self.cards) > 1 else 1
        if columns == self._columns and not force:
            return
        self._columns = columns
        for card in self.cards:
            self.grid.removeWidget(card)
        for index, card in enumerate(self.cards):
            self.grid.addWidget(card, index // columns, index % columns)
        self.grid.invalidate()
        self.content.updateGeometry()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._arrange()


class CompanyOverview(QWidget):
    navigateRequested = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.company_label = QLabel("Компания")
        self.company_label.setObjectName("page_heading")
        layout.addWidget(self.company_label)
        self.period_label = QLabel("")
        self.period_label.setObjectName("page_subtitle")
        layout.addWidget(self.period_label)
        self.kpi_widget = QWidget()
        self.kpi_grid = QGridLayout(self.kpi_widget)
        self.kpi_grid.setContentsMargins(0, 12, 0, 16)
        self.kpi_grid.setSpacing(12)
        self.cards = [MetricCard(METRICS[key]) for key in ("revenue", "ebit", "cfo", "economic_profit")]
        layout.addWidget(self.kpi_widget)
        instruction = QLabel("Исследуйте компанию: выберите направление или показатель в дереве слева.")
        instruction.setWordWrap(True)
        layout.addWidget(instruction)
        self.branches = []
        for title, description, route in (
            ("Операционный анализ", "Выручка, прибыль, денежные потоки и капитал", "performance"),
            ("Моделирование", "Драйверы, сценарии и условная оценка стоимости", "scenarios"),
            ("Прогнозирование", "Проверка моделей на прошлых данных", "backtest"),
        ):
            button = QPushButton(f"{title}\n{description}")
            button.setMinimumHeight(64)
            button.setAccessibleName(title)
            button.clicked.connect(lambda checked=False, target=route: self.navigateRequested.emit(target))
            layout.addWidget(button)
            self.branches.append(button)
        self.quality_label = QLabel("")
        self.quality_label.setWordWrap(True)
        self.quality_label.setObjectName("page_subtitle")
        layout.addWidget(self.quality_label)
        layout.addStretch()
        self._arrange()

    def _arrange(self):
        columns = 4 if self.width() >= 1000 else 2
        for index, card in enumerate(self.cards):
            self.kpi_grid.addWidget(card, index // columns, index % columns)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._arrange()

    def set_state(self, state):
        self.company_label.setText(state.company_name)
        years = [r.fiscal_year for r in state.diagnostics]
        history_label = "Пересмотренная история" if state.history_mode == "latest" else "История на дату отсечения"
        self.period_label.setText(f"{min(years)}–{max(years)} · USD млн · {history_label}" if years else "Нет доступной истории")
        for card in self.cards:
            card.set_rows(state.diagnostics)
        problems = sum(bool(c.missing_core_metrics) or not c.balance_sheet_ok or not c.cash_bridge_ok for c in state.coverage)
        self.quality_label.setText(
            f"Данные: {len(state.coverage)} отчётов · отчётов с пропусками или расхождениями: {problems}. Подробности — «Данные и источники».\n"
            f"EP зависит от допущений: WACC {state.wacc:.1%}, налог {state.tax_rate:.1%}. Оценка не является инвестиционной рекомендацией."
        )
