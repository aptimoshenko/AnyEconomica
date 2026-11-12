"""Scenario comparison, equity waterfall, heatmap and explanatory cell selection."""

from dataclasses import replace

from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QComboBox, QLabel, QDoubleSpinBox, QPushButton, QScrollArea

from value_lab.application.metric_catalog import format_value
from value_lab.application.scenario_tools import scenario_sensitivity
from value_lab.application.visuals import scenario_chart, bridge_chart, sensitivity_chart, growth_chart, ChartSpec
from .visual_charts import SpecChartCard


class ValuationPage(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.state = None; self.mode = "comparison"; self.grid = None
        outer = QVBoxLayout(self)
        scroll = QScrollArea(); scroll.setWidgetResizable(True)
        content = QWidget(); layout = QVBoxLayout(content); scroll.setWidget(content); outer.addWidget(scroll)
        row = QHBoxLayout()
        self.scenario_combo = QComboBox(); self.scenario_combo.setAccessibleName("Сценарий оценки")
        self.metric_combo = QComboBox()
        self.period_combo = QComboBox()
        for text, count in (("Вся история", None), ("Последние 10 лет", 10), ("Последние 5 лет", 5)): self.period_combo.addItem(text, count)
        for key, name in (("fcff", "FCFF"), ("economic_profit", "Экономическая прибыль"), ("revenue", "Выручка"), ("invested_capital", "Капитал"), ("nopat", "NOPAT")): self.metric_combo.addItem(name, key)
        row.addWidget(self.scenario_combo, 1); row.addWidget(self.metric_combo, 1); row.addWidget(self.period_combo, 1); layout.addLayout(row)
        self.grid_controls = QWidget(); controls = QHBoxLayout(self.grid_controls)
        controls.addWidget(QLabel("Центр сетки WACC:")); self.wacc_center = QDoubleSpinBox(); self.wacc_center.setRange(0, 50); self.wacc_center.setSuffix(" %"); controls.addWidget(self.wacc_center)
        controls.addWidget(QLabel("Рост g:")); self.growth_center = QDoubleSpinBox(); self.growth_center.setRange(-5, 15); self.growth_center.setSuffix(" %"); controls.addWidget(self.growth_center)
        button = QPushButton("Построить сетку"); button.clicked.connect(self._refresh); controls.addWidget(button); layout.addWidget(self.grid_controls)
        self.card = SpecChartCard(); layout.addWidget(self.card, 1)
        self.summary = QLabel(); self.summary.setWordWrap(True); layout.addWidget(self.summary)
        self.cell_info = QLabel(); self.cell_info.setWordWrap(True); layout.addWidget(self.cell_info)
        self.scenario_combo.currentIndexChanged.connect(self._scenario_changed)
        self.metric_combo.currentIndexChanged.connect(self._refresh)
        self.period_combo.currentIndexChanged.connect(self._refresh)
        self.card.plot.cellSelected.connect(self._cell)

    def set_state(self, state):
        index = max(0, self.scenario_combo.currentIndex()); self.state = state
        self.scenario_combo.blockSignals(True); self.scenario_combo.clear()
        for d in state.scenario_defs: self.scenario_combo.addItem(d.name)
        self.scenario_combo.setCurrentIndex(min(index, len(state.scenario_defs) - 1)); self.scenario_combo.blockSignals(False)
        self._scenario_changed()

    def show_mode(self, mode):
        self.mode = mode
        self.scenario_combo.setVisible(mode in ("bridge", "sensitivity"))
        self.metric_combo.setVisible(mode == "comparison")
        self.period_combo.setVisible(mode == "growth")
        self.grid_controls.setVisible(mode == "sensitivity")
        self._refresh()

    def _scenario_changed(self, *_):
        if self.state is None: return
        definition = self.state.scenario_defs[max(0, self.scenario_combo.currentIndex())]
        self.wacc_center.setValue(definition.terminal_wacc * 100); self.growth_center.setValue(definition.terminal_growth * 100)
        self._refresh()

    def _refresh(self, *_):
        if self.state is None: return
        if not self.state.scenario_bundles and self.mode != "growth":
            self.card.set_spec(ChartSpec("valuation_unavailable", "Расчёт недоступен", note=self.state.extra_fields.get("scenario_unavailable_reason", "Нет данных для оценки")))
            self.summary.clear(); self.cell_info.clear(); return
        index = max(0, self.scenario_combo.currentIndex()); bundle = self.state.scenario_bundles[index] if self.state.scenario_bundles else None
        self.cell_info.clear()
        if self.mode == "comparison": spec = scenario_chart(self.state, self.metric_combo.currentData())
        elif self.mode == "bridge": spec = bridge_chart(bundle)
        elif self.mode == "growth":
            count = self.period_combo.currentData()
            spec = growth_chart(replace(self.state, diagnostics=self.state.diagnostics[-count:] if count else self.state.diagnostics))
        else:
            if not bundle.terminal_config.enabled:
                self.card.set_spec(ChartSpec("sensitivity_disabled", "Терминальная стоимость отключена", note="Сначала включите TV в конструкторе сценария. Полная стоимость не подменяется PV явных потоков.")); self.summary.clear(); return
            self.grid = scenario_sensitivity(self.state, index, self.wacc_center.value() / 100, self.growth_center.value() / 100)
            self.card.set_spec(sensitivity_chart(self.grid)); self._cell(0, 0)
            self.summary.setText("Сетка пересчитывает явные потоки и терминальный блок с постоянным WACC в каждом узле. Это отдельное допущение для чувствительности, не неизменность риска.")
            return
        self.card.set_spec(spec)
        if self.mode == "growth":
            self.summary.setText("Точки — финансовые годы. Спред не обрезается ради красивого графика; для подробностей выберите точку стрелками.")
        elif self.mode == "comparison":
            self.summary.setText("\n".join(f"{b.name}: бизнес {format_value(b.dcf.value_operations)} · капитал {format_value(b.equity_bridge.equity_value.value)} USD млн · доля TV {format_value(b.dcf.terminal_value_share, 'percent')}" for b in self.state.scenario_bundles))
        else:
            issues = list(dict.fromkeys([i.message for i in (*bundle.terminal_result.issues, *bundle.equity_bridge.issues)] + [i.message for year in bundle.years for i in year.issues]))
            diff = bundle.dcf_ep_reconciliation_diff
            reconciliation = "N/A" if diff is None else ("пройдена · |Δ| < 0.000001 USD млн" if abs(diff) < 1e-6 else f"Δ = {diff:.6g} USD млн")
            from value_lab.application.visuals import OPTIONAL_CLAIM_SIMPLIFICATION, bridge_claim_notes
            claims = "\n".join((OPTIONAL_CLAIM_SIMPLIFICATION,) + bridge_claim_notes(self.state))
            self.summary.setText(f"PV явных потоков: {format_value(bundle.dcf.pv_explicit)} USD млн · PV(TV): {format_value(bundle.dcf.pv_terminal)} · доля TV: {format_value(bundle.dcf.terminal_value_share, 'percent')}\nСверка DCF и IC₀ + PV(EP): {reconciliation}\n" + "\n".join(issues) + "\n" + claims + "\nУсловная модельная стоимость, не рыночная котировка. Денежные средства добавляются только если исключены из операционного капитала.")

    def _cell(self, row, col):
        if self.grid is None or self.mode != "sensitivity": return
        cell = self.grid.cells[row][col]
        issues = "; ".join(i.message for i in cell.value_operations.issues)
        self.cell_info.setText(f"WACC {cell.wacc:.1%}, g {cell.terminal_growth:.1%}: бизнес {format_value(cell.value_operations.value)} USD млн; доля TV {format_value(cell.terminal_value_share.value, 'percent')}. {issues}")
