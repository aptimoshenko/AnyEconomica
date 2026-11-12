"""Native driver editor and visual consequences, not spreadsheet-first UI."""

from dataclasses import replace

from PySide6.QtCore import QSignalBlocker, Signal, Qt
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QFormLayout, QComboBox,
    QDoubleSpinBox, QSpinBox, QLabel, QPushButton, QCheckBox, QScrollArea, QSplitter)

from value_lab.application.scenario_tools import DRIVERS
from value_lab.application.visuals import scenario_chart
from value_lab.application.metric_catalog import format_value
from .visual_charts import SpecChartCard

LABELS = {"sales_growth": "Рост выручки", "operating_margin": "Маржа EBIT", "capex_ratio": "CapEx / выручка", "da_ratio": "Амортизация / выручка", "nwc_ratio": "NWC / выручка", "wacc": "WACC", "other_investment": "Прочие инвестиции, USD млн"}


class ScenarioPage(QWidget):
    applyRequested = Signal(int, object)
    detailsRequested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.state = None
        self.draft = None
        self._loading = False
        layout = QVBoxLayout(self)
        top = QHBoxLayout()
        self.scenario_combo = QComboBox(); self.scenario_combo.setAccessibleName("Редактируемый сценарий")
        top.addWidget(self.scenario_combo, 1)
        details = QPushButton("Таблицы и сверки"); details.clicked.connect(self.detailsRequested)
        top.addWidget(details); layout.addLayout(top)
        self.scenario_combo.currentIndexChanged.connect(self._select_scenario)
        splitter = QSplitter()
        scroll = QScrollArea(); scroll.setWidgetResizable(True); scroll.setMinimumWidth(330); scroll.setMaximumWidth(350)
        editor = QWidget(); form = QFormLayout(editor)
        form.setHorizontalSpacing(8)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        self.horizon_spin = QSpinBox(); self.horizon_spin.setRange(1, 5)
        self.base_year_combo = QComboBox()
        self.year_combo = QComboBox()
        form.addRow("Базовый год", self.base_year_combo)
        form.addRow("Горизонт, лет", self.horizon_spin); form.addRow("Редактируемый год", self.year_combo)
        self.inputs = {}
        for key in DRIVERS:
            spin = QDoubleSpinBox(); spin.setDecimals(2); spin.setSingleStep(.25)
            spin.setRange(-99 if key == "sales_growth" else (-1000 if key in ("operating_margin", "nwc_ratio", "other_investment") else 0), 1000 if key != "other_investment" else 1e9)
            if key != "other_investment": spin.setSuffix(" %")
            spin.setAccessibleName(LABELS[key]); spin.valueChanged.connect(lambda value, name=key: self._driver_changed(name, value))
            self.inputs[key] = spin; form.addRow(LABELS[key], spin)
        self.terminal_enabled = QCheckBox("Терминальная стоимость (TV)")
        form.addRow(self.terminal_enabled)
        self.terminal_wacc = QDoubleSpinBox(); self.terminal_wacc.setRange(0, 100); self.terminal_wacc.setSuffix(" %")
        self.terminal_growth = QDoubleSpinBox(); self.terminal_growth.setRange(-5, 15); self.terminal_growth.setSuffix(" %")
        self.terminal_roic = QDoubleSpinBox(); self.terminal_roic.setRange(-1000, 1000); self.terminal_roic.setSuffix(" %")
        self.auto_roic = QCheckBox("ROIC из последнего года")
        form.addRow("WACC после прогноза", self.terminal_wacc); form.addRow("Устойчивый рост g", self.terminal_growth)
        form.addRow(self.auto_roic); form.addRow("Терминальный ROIC", self.terminal_roic)
        self.apply_button = QPushButton("Применить и сравнить"); self.apply_button.setDefault(True)
        self.apply_button.clicked.connect(self._apply); form.addRow(self.apply_button)
        reset = QPushButton("Сбросить черновик"); reset.clicked.connect(self._select_scenario); form.addRow(reset)
        self.draft_note = QLabel("Все драйверы — предположения, не доказанные эффекты действий."); self.draft_note.setWordWrap(True); form.addRow(self.draft_note)
        hint = QLabel("Горизонт общий для сравниваемых сценариев. При продлении повторяется последнее допущение; его можно изменить по годам."); hint.setWordWrap(True); hint.setObjectName("page_subtitle"); form.addRow(hint)
        for i in range(form.rowCount()):
            item = form.itemAt(i, QFormLayout.ItemRole.LabelRole)
            if item is not None and isinstance(item.widget(), QLabel):
                item.widget().setWordWrap(True); item.widget().setMaximumWidth(140)
        scroll.setWidget(editor); splitter.addWidget(scroll)
        right = QWidget(); right_layout = QVBoxLayout(right)
        self.metric_combo = QComboBox()
        for key, text in (("fcff", "FCFF"), ("economic_profit", "Экономическая прибыль"), ("revenue", "Выручка"), ("invested_capital", "Капитал"), ("nopat", "NOPAT")):
            self.metric_combo.addItem(text, key)
        self.metric_combo.currentIndexChanged.connect(self._refresh_chart)
        right_layout.addWidget(self.metric_combo)
        self.chart_card = SpecChartCard(); right_layout.addWidget(self.chart_card, 1)
        self.summary_label = QLabel(); self.summary_label.setWordWrap(True); right_layout.addWidget(self.summary_label)
        splitter.addWidget(right); splitter.setStretchFactor(1, 1); layout.addWidget(splitter, 1)
        self.year_combo.currentIndexChanged.connect(self._load_year)
        self.horizon_spin.valueChanged.connect(self._horizon_changed)
        self.base_year_combo.currentIndexChanged.connect(self._base_changed)
        self.auto_roic.toggled.connect(lambda checked: self.terminal_roic.setEnabled(not checked))
        for spin in (self.terminal_wacc, self.terminal_growth, self.terminal_roic): spin.valueChanged.connect(self._mark_dirty)
        self.terminal_enabled.toggled.connect(self._mark_dirty); self.auto_roic.toggled.connect(self._mark_dirty)

    def set_state(self, state):
        previous = self.scenario_combo.currentIndex()
        self.state = state
        with QSignalBlocker(self.scenario_combo):
            self.scenario_combo.clear()
            for definition in state.scenario_defs: self.scenario_combo.addItem(definition.name)
            self.scenario_combo.setCurrentIndex(max(0, min(previous, len(state.scenario_defs) - 1)))
        self._select_scenario()

    def _select_scenario(self, *_):
        if self.state is None: return
        self._loading = True
        try:
            self.draft = self.state.scenario_defs[max(0, self.scenario_combo.currentIndex())]
            with QSignalBlocker(self.base_year_combo):
                self.base_year_combo.clear()
                for row in self.state.diagnostics: self.base_year_combo.addItem(str(row.fiscal_year), row.fiscal_year)
                self.base_year_combo.setCurrentIndex(self.base_year_combo.findData(self.draft.base_year))
            self.horizon_spin.setValue(self.draft.horizon)
            self._set_years()
            self.terminal_enabled.setChecked(self.draft.terminal_enabled)
            self.terminal_wacc.setValue(self.draft.terminal_wacc * 100)
            self.terminal_growth.setValue(self.draft.terminal_growth * 100)
            self.auto_roic.setChecked(self.draft.terminal_roic is None)
            self.terminal_roic.setValue((self.draft.terminal_roic or 0) * 100)
            self.terminal_roic.setEnabled(self.draft.terminal_roic is not None)
            self.draft_note.setText("Показаны сохранённые допущения. Изменения применяются кнопкой.")
            self._load_year()
        finally: self._loading = False
        self._refresh_chart()

    def _set_years(self):
        current = max(0, self.year_combo.currentIndex())
        with QSignalBlocker(self.year_combo):
            self.year_combo.clear()
            for i in range(self.draft.horizon): self.year_combo.addItem(str(self.draft.base_year + i + 1))
            self.year_combo.setCurrentIndex(min(current, self.draft.horizon - 1))

    def _load_year(self, *_):
        if self.draft is None: return
        index = max(0, self.year_combo.currentIndex())
        for key, spin in self.inputs.items():
            with QSignalBlocker(spin): spin.setValue(getattr(self.draft, key)[index] * (1 if key == "other_investment" else 100))

    def _driver_changed(self, key, value):
        if self._loading or self.draft is None: return
        values = list(getattr(self.draft, key)); values[max(0, self.year_combo.currentIndex())] = value / (1 if key == "other_investment" else 100)
        self.draft = replace(self.draft, **{key: tuple(values)})
        self._mark_dirty()

    def _horizon_changed(self, value):
        if self._loading or self.draft is None: return
        values = {key: (getattr(self.draft, key) + (getattr(self.draft, key)[-1],) * value)[:value] for key in DRIVERS}
        self.draft = replace(self.draft, horizon=value, **values)
        self._set_years(); self._load_year(); self._mark_dirty()

    def _base_changed(self, *_):
        if self._loading or self.draft is None: return
        year = self.base_year_combo.currentData()
        if year is not None:
            self.draft = replace(self.draft, base_year=year)
            self._set_years(); self._mark_dirty()

    def _mark_dirty(self, *_):
        if not self._loading:
            self.draft_note.setText("Есть неприменённый черновик. График пока показывает последний расчёт.")
            self.apply_button.setEnabled(self.draft is not None)

    def _apply(self):
        if self.draft is None: return
        definition = replace(self.draft, terminal_enabled=self.terminal_enabled.isChecked(), terminal_wacc=self.terminal_wacc.value() / 100, terminal_growth=self.terminal_growth.value() / 100, terminal_roic=None if self.auto_roic.isChecked() else self.terminal_roic.value() / 100)
        self.applyRequested.emit(self.scenario_combo.currentIndex(), definition)

    def _refresh_chart(self, *_):
        if self.state is None: return
        if not self.state.scenario_bundles:
            from value_lab.application.visuals import ChartSpec
            reason = self.state.extra_fields.get("scenario_unavailable_reason", "Нет достаточной базы сценариев")
            self.chart_card.set_spec(ChartSpec("scenario_unavailable", "Расчёт недоступен", note=reason))
            self.summary_label.setText(reason); self.apply_button.setEnabled(False)
            return
        self.apply_button.setEnabled(True)
        self.chart_card.set_spec(scenario_chart(self.state, self.metric_combo.currentData()))
        index = max(0, self.scenario_combo.currentIndex()); bundle = self.state.scenario_bundles[index]
        base = self.state.scenario_bundles[0].dcf.value_operations
        value = bundle.dcf.value_operations
        delta = None if value is None or base is None else value - base
        issues = [i.message for i in (*bundle.terminal_result.issues, *bundle.dcf.issues, *bundle.equity_bridge.issues)] + [i.message for year in bundle.years for i in year.issues]
        self.summary_label.setText(f"Выбранный сценарий: {bundle.name}\nБизнес: {format_value(value)} USD млн · к базовому: {format_value(delta)} USD млн · доля TV: {format_value(bundle.dcf.terminal_value_share, 'percent')}\n" + "\n".join(dict.fromkeys(issues)) + "\nУсловная оценка, не котировка. Отрицательный FCFF — операционный дефицит, не точный размер кредита.")
