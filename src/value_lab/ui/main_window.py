"""Главное окно Value Lab: 5 вкладок анализа Boeing. Все расчёты выполняются в domain/application."""
from __future__ import annotations

import dataclasses
import tempfile
from pathlib import Path
from typing import Callable, Optional

from PySide6.QtCore import QSignalBlocker, Qt
from PySide6.QtGui import QAction
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSplitter,
    QStackedWidget,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from value_lab.application import (
    METRIC_LABELS_RU,
    ProjectWorkspaceState,
    build_workspace_state,
    export_full_bundle,
    export_markdown_report,
    load_workspace_project,
    save_workspace_project,
)

OpenCallback = Callable[[], None]

TAB_TITLES = (
    "1. Импорт, покрытие и источники",
    "2. Историческая диагностика и капитал (IC)",
    "3. Сценарии, оценка (DCF / EP) и чувствительность",
    "4. Прогнозирование и Backtest (Naive / Drift / SES)",
    "5. Графики и аналитический отчёт",
)
DRIVER_NAMES = ("sales_growth", "operating_margin", "capex_ratio", "da_ratio", "nwc_ratio", "wacc")
DRIVER_LABELS = {
    "sales_growth": "Рост выручки",
    "operating_margin": "Операционная маржа (EBIT)",
    "capex_ratio": "CapEx / выручка",
    "da_ratio": "D&A / выручка",
    "nwc_ratio": "NWC / выручка (изменение)",
    "wacc": "WACC",
}
CHART_TITLES = (
    "1. Выручка, EBIT и EP",
    "2. Сравнение сценариев FCFF и EP",
    "3. Тепловая карта чувствительности WACC×g",
    "4. Матрица роста и спреда Ивашковской",
)
VALUATION_WARNING = "Условная модельная оценка при заданных допущениях, не рыночная котировка"
NA = "N/A"


def _num(v: Optional[float], d: int = 1) -> str:
    return NA if v is None else f"{v:,.{d}f}".replace(",", " ")


def _pct(v: Optional[float], d: int = 2) -> str:
    return NA if v is None else f"{v * 100:.{d}f}%"


def _make_table(name: str) -> QTableWidget:
    t = QTableWidget()
    t.setObjectName(name)
    t.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
    t.setAlternatingRowColors(True)
    return t


def _set_item(t: QTableWidget, r: int, c: int, text: str, tooltip: str = "", right: bool = False) -> None:
    it = QTableWidgetItem(text)
    if tooltip:
        it.setToolTip(tooltip)
    if right:
        it.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
    t.setItem(r, c, it)


class MainWindow(QMainWindow):
    """Оболочка + рабочая панель проекта из 5 вкладок."""

    def __init__(self, on_open: Optional[OpenCallback] = None, parent=None) -> None:
        super().__init__(parent)
        self._on_open = on_open
        self.state: Optional[ProjectWorkspaceState] = None
        self.project_path: Optional[Path] = None
        self._filling = False
        self.setObjectName("main_window")
        self.setWindowTitle("Value Lab")
        self.resize(1400, 900)

        self.empty_label = QLabel("Проект не открыт", self)
        self.empty_label.setObjectName("empty_state_label")
        self.empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.stack = QStackedWidget(self)
        self.stack.addWidget(self.empty_label)
        self.workspace = self._build_workspace()
        self.stack.addWidget(self.workspace)
        self.setCentralWidget(self.stack)

        menu = self.menuBar().addMenu("Файл")
        self.open_action = QAction("Открыть…", self)
        self.open_action.setObjectName("action_open")
        self.open_action.setEnabled(on_open is not None)
        self.open_action.triggered.connect(self._handle_open)
        menu.addAction(self.open_action)

        self.import_action = QAction("Импортировать корпус Boeing…", self)
        self.import_action.setObjectName("action_import_boeing")
        self.import_action.triggered.connect(self._handle_import_dialog)
        menu.addAction(self.import_action)

        self.save_action = QAction("Сохранить", self)
        self.save_action.setObjectName("action_save")
        self.save_action.setEnabled(False)
        self.save_action.triggered.connect(self._handle_save_dialog)
        menu.addAction(self.save_action)
        self.export_action = QAction("Экспорт…", self)
        self.export_action.setObjectName("action_export")
        self.export_action.setEnabled(False)
        self.export_action.triggered.connect(self._handle_export_dialog)
        menu.addAction(self.export_action)
        self.disabled_actions = [self.save_action, self.export_action]

        menu.addSeparator()
        self.exit_action = QAction("Выход", self)
        self.exit_action.setObjectName("action_exit")
        self.exit_action.triggered.connect(self.close)
        menu.addAction(self.exit_action)

        self.statusBar().showMessage("Проект не открыт")

    # ------------------------------------------------------------ построение UI
    def _build_workspace(self) -> QWidget:
        w = QWidget()
        w.setObjectName("workspace_panel")
        lay = QVBoxLayout(w)

        top = QWidget()
        top.setObjectName("control_panel")
        tl = QHBoxLayout(top)
        tl.setContentsMargins(0, 0, 0, 0)
        self.project_label = QLabel("")
        self.project_label.setObjectName("project_label")
        tl.addWidget(self.project_label, 1)
        tl.addWidget(QLabel("История:"))
        self.history_mode_combo = QComboBox()
        self.history_mode_combo.setObjectName("history_mode_combo")
        self.history_mode_combo.addItem("Последняя пересмотренная (latest)", "latest")
        self.history_mode_combo.addItem("Первоначальная без заглядывания (as-of)", "as_of")
        tl.addWidget(self.history_mode_combo)
        tl.addWidget(QLabel("Отсечение:"))
        self.cutoff_edit = QLineEdit()
        self.cutoff_edit.setObjectName("cutoff_edit")
        self.cutoff_edit.setPlaceholderText("YYYY-MM-DD")
        self.cutoff_edit.setMinimumWidth(115)
        self.cutoff_edit.setMaximumWidth(140)
        tl.addWidget(self.cutoff_edit)
        lbl = QLabel("Базовый WACC:")
        tl.addWidget(lbl)
        self.wacc_spin = self._pct_spin("wacc_spin", 0.1, 50.0, 0.25, 9.0)
        tl.addWidget(self.wacc_spin)
        tl.addWidget(QLabel("Налог:"))
        self.tax_spin = self._pct_spin("tax_spin", 0.0, 60.0, 0.25, 21.0)
        tl.addWidget(self.tax_spin)
        self.recalc_button = QPushButton("Пересчитать")
        self.recalc_button.setObjectName("btn_recalculate")
        self.recalc_button.clicked.connect(self.recalculate)
        tl.addWidget(self.recalc_button)
        lay.addWidget(top)

        self.tabs = QTabWidget()
        self.tabs.setObjectName("workspace_tabs")
        self.tabs.addTab(self._build_tab_coverage(), TAB_TITLES[0])
        self.tabs.addTab(self._build_tab_diagnostics(), TAB_TITLES[1])
        self.tabs.addTab(self._build_tab_scenarios(), TAB_TITLES[2])
        self.tabs.addTab(self._build_tab_backtest(), TAB_TITLES[3])
        self.tabs.addTab(self._build_tab_charts(), TAB_TITLES[4])
        lay.addWidget(self.tabs, 1)
        return w

    @staticmethod
    def _pct_spin(name: str, lo: float, hi: float, step: float, val: float) -> QDoubleSpinBox:
        s = QDoubleSpinBox()
        s.setObjectName(name)
        s.setDecimals(2)
        s.setRange(lo, hi)
        s.setSingleStep(step)
        s.setSuffix("%")
        s.setValue(val)
        return s

    def _build_tab_coverage(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.addWidget(QLabel("Покрытие годовых комплектов отчётности (10-K) и сверки"))
        self.coverage_table = _make_table("coverage_table")
        lay.addWidget(self.coverage_table, 2)
        lay.addWidget(QLabel("Наблюдения выбранной истории (выберите строку для карточки источника)"))
        split = QSplitter(Qt.Orientation.Horizontal)
        self.observations_table = _make_table("observations_table")
        self.observations_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.observations_table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.observations_table.itemSelectionChanged.connect(self._on_observation_selected)
        split.addWidget(self.observations_table)
        right = QWidget()
        rl = QVBoxLayout(right)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.addWidget(QLabel("Инспектор происхождения числа (Provenance)"))
        self.provenance_box = QTextEdit()
        self.provenance_box.setObjectName("provenance_box")
        self.provenance_box.setReadOnly(True)
        rl.addWidget(self.provenance_box)
        split.addWidget(right)
        split.setSizes([800, 550])
        lay.addWidget(split, 3)
        return w

    def _build_tab_diagnostics(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        self.ic_policy_label = QLabel("")
        self.ic_policy_label.setObjectName("ic_policy_label")
        self.ic_policy_label.setWordWrap(True)
        lay.addWidget(self.ic_policy_label)
        self.diagnostics_table = _make_table("diagnostics_table")
        lay.addWidget(self.diagnostics_table, 1)
        self.diag_note = QLabel("N/A означает, что показатель не определён; причина — во всплывающей подсказке ячейки. $ млн.")
        self.diag_note.setWordWrap(True)
        lay.addWidget(self.diag_note)
        return w

    def _build_tab_scenarios(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        row = QHBoxLayout()
        row.addWidget(QLabel("Активный сценарий:"))
        self.scenario_combo = QComboBox()
        self.scenario_combo.setObjectName("scenario_combo")
        self.scenario_combo.currentIndexChanged.connect(self._on_scenario_changed)
        row.addWidget(self.scenario_combo, 1)
        lay.addLayout(row)
        self.scenario_desc = QLabel("")
        self.scenario_desc.setWordWrap(True)
        lay.addWidget(self.scenario_desc)
        top = QSplitter(Qt.Orientation.Horizontal)
        self.scenario_drivers_table = QTableWidget()
        self.scenario_drivers_table.setObjectName("scenario_drivers_table")
        self.scenario_drivers_table.itemChanged.connect(self._on_driver_item_changed)
        top.addWidget(self.scenario_drivers_table)
        self.scenarios_summary_table = _make_table("scenarios_summary_table")
        top.addWidget(self.scenarios_summary_table)
        top.setSizes([600, 800])
        lay.addWidget(top, 3)
        self.valuation_warning = QLabel(VALUATION_WARNING)
        self.valuation_warning.setObjectName("valuation_warning")
        self.valuation_warning.setStyleSheet("color: #a33; font-weight: bold;")
        lay.addWidget(self.valuation_warning)
        bot = QSplitter(Qt.Orientation.Horizontal)
        self.scenario_years_table = _make_table("scenario_years_table")
        bot.addWidget(self.scenario_years_table)
        self.sensitivity_table = _make_table("sensitivity_table")
        bot.addWidget(self.sensitivity_table)
        bot.setSizes([800, 600])
        lay.addWidget(bot, 3)
        return w

    def _build_tab_backtest(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        self.backtest_info = QLabel("")
        self.backtest_info.setWordWrap(True)
        lay.addWidget(self.backtest_info)
        self.backtest_summary_table = _make_table("backtest_summary_table")
        lay.addWidget(self.backtest_summary_table, 3)
        row = QHBoxLayout()
        row.addWidget(QLabel("Пошаговые проверки — показатель:"))
        self.backtest_metric_combo = QComboBox()
        self.backtest_metric_combo.setObjectName("backtest_metric_combo")
        self.backtest_metric_combo.currentIndexChanged.connect(self._fill_backtest_folds)
        row.addWidget(self.backtest_metric_combo)
        row.addWidget(QLabel("Горизонт:"))
        self.backtest_horizon_combo = QComboBox()
        self.backtest_horizon_combo.setObjectName("backtest_horizon_combo")
        self.backtest_horizon_combo.addItem("h = 1", 1)
        self.backtest_horizon_combo.addItem("h = 3", 3)
        self.backtest_horizon_combo.currentIndexChanged.connect(self._fill_backtest_folds)
        row.addWidget(self.backtest_horizon_combo)
        row.addStretch(1)
        lay.addLayout(row)
        self.backtest_folds_table = _make_table("backtest_folds_table")
        lay.addWidget(self.backtest_folds_table, 3)
        return w

    def _build_tab_charts(self) -> QWidget:
        from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
        from matplotlib.figure import Figure

        w = QWidget()
        lay = QHBoxLayout(w)
        left = QVBoxLayout()
        self.chart_combo = QComboBox()
        self.chart_combo.setObjectName("chart_combo")
        self.chart_combo.addItems(CHART_TITLES)
        self.chart_combo.currentIndexChanged.connect(self._draw_chart)
        left.addWidget(self.chart_combo)
        self.figure = Figure(figsize=(8, 5), tight_layout=True)
        self.canvas = FigureCanvasQTAgg(self.figure)
        self.canvas.setObjectName("chart_canvas")
        left.addWidget(self.canvas, 1)
        lay.addLayout(left, 3)
        right = QVBoxLayout()
        right.addWidget(QLabel("Комментарий аналитика"))
        self.analyst_comment_edit = QTextEdit()
        self.analyst_comment_edit.setObjectName("analyst_comment_edit")
        self.analyst_comment_edit.setMaximumHeight(110)
        self.analyst_comment_edit.textChanged.connect(self._on_comment_changed)
        right.addWidget(self.analyst_comment_edit)
        right.addWidget(QLabel("Предпросмотр Markdown-отчёта"))
        self.report_preview = QTextEdit()
        self.report_preview.setObjectName("report_preview")
        self.report_preview.setReadOnly(True)
        right.addWidget(self.report_preview, 1)
        lay.addLayout(right, 2)
        return w

    # ------------------------------------------------------------ действия меню
    def _handle_open(self) -> None:
        if self._on_open is not None:
            self._on_open()

    def open_project_dialog(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Открыть проект", "", "Проект Value Lab (*.valuelab.json);;Все файлы (*)")
        if path:
            self._safe(lambda: self.open_project_file(Path(path)))

    def _handle_import_dialog(self) -> None:
        d = QFileDialog.getExistingDirectory(self, "Папка корпуса Boeing (data/raw/boeing/…)")
        if d:
            self._safe(lambda: self.import_boeing_corpus_action(Path(d)))

    def _handle_save_dialog(self) -> None:
        if self.state is None:
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Сохранить проект", str(self.project_path or "project.valuelab.json"), "Проект Value Lab (*.valuelab.json)"
        )
        if path:
            self._safe(lambda: self.save_project_file(Path(path)))

    def _handle_export_dialog(self) -> None:
        if self.state is None:
            return
        d = QFileDialog.getExistingDirectory(self, "Папка экспорта таблиц, графиков и отчёта")
        if d:
            self._safe(lambda: self.export_bundle(Path(d)))

    def _safe(self, fn: Callable[[], object]) -> None:
        try:
            fn()
        except Exception as exc:  # noqa: BLE001 — показываем пользователю
            QMessageBox.critical(self, "Ошибка", f"{type(exc).__name__}: {exc}")

    # ------------------------------------------------------------ публичный API
    def import_boeing_corpus_action(self, raw_root: Path) -> ProjectWorkspaceState:
        from value_lab.infrastructure.boeing_importer import import_boeing_corpus

        self.statusBar().showMessage("Импорт корпуса Boeing…")
        QApplication.processEvents()
        bundle = import_boeing_corpus(Path(raw_root))
        state = build_workspace_state(
            observations=bundle.observations,
            coverage=bundle.coverage,
            mapping_version=bundle.mapping_version,
        )
        self.project_path = None
        self.load_workspace(state)
        return state

    def open_project_file(self, path: Path) -> ProjectWorkspaceState:
        state = load_workspace_project(Path(path))
        self.project_path = Path(path)
        self.load_workspace(state)
        return state

    def save_project_file(self, path: Path) -> None:
        if self.state is None:
            raise RuntimeError("Проект не открыт")
        self._sync_comment()
        save_workspace_project(Path(path), self.state)
        self.project_path = Path(path)
        self.statusBar().showMessage(f"Проект сохранён: {path}")

    def export_bundle(self, out_dir: Path) -> dict[str, Path]:
        if self.state is None:
            raise RuntimeError("Проект не открыт")
        self._sync_comment()
        files = export_full_bundle(Path(out_dir), self.state)
        self.statusBar().showMessage(f"Экспортировано файлов: {len(files)} → {out_dir}")
        return files

    def load_workspace(self, state: ProjectWorkspaceState) -> None:
        self.state = state
        self.save_action.setEnabled(True)
        self.export_action.setEnabled(True)
        self.stack.setCurrentWidget(self.workspace)
        self._refresh_all(reset_controls=True)

    def recalculate(self) -> ProjectWorkspaceState:
        """Пересчёт через application-слой с параметрами из верхней панели."""
        st = self.state
        if st is None:
            raise RuntimeError("Проект не открыт")
        wacc = self.wacc_spin.value() / 100.0
        tax = self.tax_spin.value() / 100.0
        defs = st.scenario_defs
        d_wacc = wacc - st.wacc
        if abs(d_wacc) > 1e-12 or abs(tax - st.tax_rate) > 1e-12:
            # Сдвигаем только параметры-допущения сценариев; расчёты остаются в domain.
            defs = tuple(
                dataclasses.replace(
                    d,
                    wacc=tuple(x + d_wacc for x in d.wacc),
                    terminal_wacc=d.terminal_wacc + d_wacc,
                    tax_rate=tax,
                )
                for d in defs
            )
        cutoff = self.cutoff_edit.text().strip() or None
        self._rebuild(
            history_mode=self.history_mode_combo.currentData(),
            cutoff_date=cutoff,
            wacc=wacc,
            tax_rate=tax,
            scenario_defs=defs,
            assumptions=None if abs(d_wacc) > 1e-12 or abs(tax - st.tax_rate) > 1e-12 else st.assumptions,
        )
        return self.state  # type: ignore[return-value]

    def update_scenario_driver(self, scenario_index: int, driver_name: str, year_idx: int, new_value: float) -> None:
        st = self.state
        if st is None:
            raise RuntimeError("Проект не открыт")
        if driver_name not in DRIVER_NAMES:
            raise ValueError(f"Неизвестный драйвер: {driver_name}")
        d = st.scenario_defs[scenario_index]
        vals = list(getattr(d, driver_name))
        vals[year_idx] = float(new_value)
        new_d = dataclasses.replace(d, **{driver_name: tuple(vals)})
        defs = list(st.scenario_defs)
        defs[scenario_index] = new_d
        self._rebuild(scenario_defs=tuple(defs), keep_scenario=scenario_index)

    def _rebuild(self, keep_scenario: Optional[int] = None, **overrides) -> None:
        st = self.state
        assert st is not None
        self._sync_comment()
        params = dict(
            observations=st.observations,
            coverage=st.coverage,
            project_id=st.project_id,
            name=st.name,
            created_at=st.created_at,
            updated_at=st.updated_at,
            company_id=st.company_id,
            company_name=st.company_name,
            history_mode=st.history_mode,
            cutoff_date=st.cutoff_date,
            wacc=st.wacc,
            tax_rate=st.tax_rate,
            ic_policy=st.ic_policy,
            assumptions=st.assumptions,
            scenario_defs=st.scenario_defs,
            analyst_comment=st.analyst_comment,
            mapping_version=st.mapping_version,
            code_version=st.code_version,
            extra_fields=st.extra_fields,
        )
        params.update(overrides)
        self.state = build_workspace_state(**params)
        self._refresh_all(keep_scenario=keep_scenario)

    def _sync_comment(self) -> None:
        if self.state is not None:
            text = self.analyst_comment_edit.toPlainText()
            if text != self.state.analyst_comment:
                self.state = dataclasses.replace(self.state, analyst_comment=text)

    def _on_comment_changed(self) -> None:
        if not self._filling:
            self._sync_comment()

    # ------------------------------------------------------------ заполнение
    def _refresh_all(self, reset_controls: bool = False, keep_scenario: Optional[int] = None) -> None:
        st = self.state
        assert st is not None
        self._filling = True
        try:
            self.project_label.setText(f"<b>{st.name}</b>")
            self.project_label.setToolTip(f"{st.name} — {st.company_name}")
            self.statusBar().showMessage(
                f"Проект: {st.name} | история: {st.history_mode} | WACC {st.wacc * 100:.2f}% | наблюдений: {len(st.observations)}"
            )
            with QSignalBlocker(self.history_mode_combo), QSignalBlocker(self.wacc_spin), QSignalBlocker(self.tax_spin):
                idx = self.history_mode_combo.findData(st.history_mode)
                self.history_mode_combo.setCurrentIndex(max(idx, 0))
                self.wacc_spin.setValue(st.wacc * 100.0)
                self.tax_spin.setValue(st.tax_rate * 100.0)
                self.cutoff_edit.setText(st.cutoff_date or "")
            if reset_controls or self.analyst_comment_edit.toPlainText() != st.analyst_comment:
                self.analyst_comment_edit.setPlainText(st.analyst_comment)
            self._fill_coverage()
            self._fill_observations()
            self._fill_diagnostics()
            self._fill_scenarios(keep_scenario)
            self._fill_backtest()
            self._draw_chart()
            self._fill_report()
        finally:
            self._filling = False

    def _fill_coverage(self) -> None:
        t = self.coverage_table
        heads = ["Год отчёта", "Дата подачи", "Период", "Источник IS", "Источник BS", "Источник CF",
                 "Сверка баланса Δ", "Статус баланса", "Денежный мост Δ", "Статус моста", "Пропущенные метрики"]
        t.clear()
        t.setColumnCount(len(heads))
        t.setHorizontalHeaderLabels(heads)
        rows = self.state.coverage
        t.setRowCount(len(rows))
        for r, c in enumerate(rows):
            tip = "; ".join(i.message for i in c.issues)
            vals = [str(c.report_year), c.filing_date, c.period_end, c.is_source, c.bs_source, c.cf_source,
                    _num(c.balance_sheet_diff, 2), "OK" if c.balance_sheet_ok else "Расхождение",
                    _num(c.cash_bridge_diff, 2), "OK" if c.cash_bridge_ok else "Расхождение",
                    ", ".join(c.missing_core_metrics) if c.missing_core_metrics else "нет"]
            for k, v in enumerate(vals):
                _set_item(t, r, k, v, tip)
        t.resizeColumnsToContents()

    def _fill_observations(self) -> None:
        t = self.observations_table
        heads = ["Показатель", "Год", "Значение", "Ед./масштаб", "Источник"]
        blocker = QSignalBlocker(t)
        t.clear()
        t.setColumnCount(len(heads))
        t.setHorizontalHeaderLabels(heads)
        keys = sorted(self.state.selected_observations, key=lambda k: (k[0], k[1]))
        t.setRowCount(len(keys))
        for r, k in enumerate(keys):
            o = self.state.selected_observations[k]
            _set_item(t, r, 0, METRIC_LABELS_RU.get(o.metric_id, o.metric_id))
            t.item(r, 0).setData(Qt.ItemDataRole.UserRole, (o.metric_id, o.fiscal_year))
            _set_item(t, r, 1, str(o.fiscal_year))
            _set_item(t, r, 2, NA if o.value is None else f"{o.value:,.2f}", right=True)
            _set_item(t, r, 3, f"{o.unit}, {o.scale}")
            _set_item(t, r, 4, o.source_relative_path)
        t.resizeColumnsToContents()
        del blocker
        self.provenance_box.setPlainText("Выберите строку наблюдения, чтобы увидеть происхождение числа.")

    def _on_observation_selected(self) -> None:
        if self._filling:
            return
        rows = self.observations_table.selectionModel().selectedRows()
        if not rows:
            return
        data = self.observations_table.item(rows[0].row(), 0).data(Qt.ItemDataRole.UserRole)
        if data:
            self._show_provenance(*data)

    def inspect_observation(self, metric_id: str, fiscal_year: int) -> str:
        """Выбирает строку в таблице и показывает карточку источника; возвращает её текст."""
        t = self.observations_table
        for r in range(t.rowCount()):
            if t.item(r, 0).data(Qt.ItemDataRole.UserRole) == (metric_id, fiscal_year):
                blocker = QSignalBlocker(t)
                t.selectRow(r)
                t.scrollToItem(t.item(r, 0))
                del blocker
                break
        return self._show_provenance(metric_id, fiscal_year)

    def _show_provenance(self, metric_id: str, fiscal_year: int) -> str:
        o = self.state.selected_observations.get((metric_id, fiscal_year))
        if o is None:
            text = f"Наблюдение {metric_id} за {fiscal_year} отсутствует в выбранной истории ({self.state.history_mode})."
        else:
            val = NA if o.value is None else format(o.value, ".10g")
            text = "\n".join([
                f"Показатель: {METRIC_LABELS_RU.get(o.metric_id, o.metric_id)} [{o.metric_id}]",
                f"Финансовый год: {o.fiscal_year}",
                f"Значение: {val}",
                f"Единица / масштаб: {o.unit} / {o.scale} ({o.currency})",
                f"Исходный файл: {o.source_relative_path}",
                f"SHA-256: {o.source_sha256}",
                f"Лист / таблица: {o.sheet_or_table}",
                f"Строка: {o.row_index}; столбец: {o.col_index}",
                f"Исходная метка: {o.original_label}",
                f"Исходное строковое значение: {o.original_value}",
                f"Дата подачи: {o.filing_date}",
                f"Доступно с (available_at): {o.available_at}",
                f"Версия (vintage_id): {o.vintage_id}",
                f"Статус пересмотра: {o.restatement_status}",
                f"Преобразование: {o.transformation}",
                f"Режим истории: {self.state.history_mode}",
            ])
        self.provenance_box.setPlainText(text)
        return text

    def _fill_diagnostics(self) -> None:
        st = self.state
        self.ic_policy_label.setText(f"<b>Политика капитала ({st.ic_policy.policy_id}):</b> {st.ic_policy.description}")
        rows = st.diagnostics
        spec = [
            ("Выручка", lambda r: r.revenue, "n"), ("Темп роста", lambda r: r.revenue_growth, "p"),
            ("EBIT", lambda r: r.ebit, "n"), ("Операционная маржа", lambda r: r.operating_margin, "p"),
            ("Чистая прибыль", lambda r: r.net_income, "n"), ("NOPAT", lambda r: r.nopat, "n"),
            ("Current Ratio", lambda r: r.current_ratio, "r"), ("Денежные средства", lambda r: r.cash_and_st_investments, "n"),
            ("Общий долг", lambda r: r.total_debt, "n"), ("Чистый долг", lambda r: r.net_debt, "n"),
            ("CFO", lambda r: r.cfo, "n"), ("CapEx", lambda r: r.capex, "n"),
            ("CashFlowAfterCapEx (CFO−CapEx)", lambda r: r.cash_flow_after_capex, "n"),
            ("FCFF аналитический", lambda r: r.fcff_historical, "n"), ("NWC", lambda r: r.net_working_capital, "n"),
            ("IC нач.", lambda r: r.invested_capital_begin, "n"), ("IC кон.", lambda r: r.invested_capital_end, "n"),
            ("ROIC", lambda r: r.roic, "p"), ("Экономическая прибыль (EP)", lambda r: r.economic_profit, "n"),
            ("Спред ROIC−WACC", lambda r: r.spread, "p"),
            ("Финансовый мост IC", lambda r: r.ic_breakdown.financing_capital_bridge, "n"),
            ("Разница моста", lambda r: r.ic_breakdown.bridge_difference, "n"),
        ]
        t = self.diagnostics_table
        t.clear()
        t.setRowCount(len(spec))
        t.setColumnCount(len(rows))
        t.setHorizontalHeaderLabels([str(r.fiscal_year) for r in rows])
        t.setVerticalHeaderLabels([s[0] for s in spec])
        for i, (_, getter, kind) in enumerate(spec):
            for j, r in enumerate(rows):
                m = getter(r)
                if m.value is None:
                    _set_item(t, i, j, NA, "; ".join(x.message for x in m.issues) or "Значение не определено", True)
                else:
                    txt = _pct(m.value) if kind == "p" else (f"{m.value:.2f}" if kind == "r" else _num(m.value, 0))
                    _set_item(t, i, j, txt, "; ".join(x.message for x in m.issues), True)
        t.resizeColumnsToContents()

    def _fill_scenarios(self, keep: Optional[int] = None) -> None:
        st = self.state
        cur = keep if keep is not None else max(self.scenario_combo.currentIndex(), 0)
        with QSignalBlocker(self.scenario_combo):
            self.scenario_combo.clear()
            for d in st.scenario_defs:
                self.scenario_combo.addItem(d.name, d.scenario_id)
            self.scenario_combo.setCurrentIndex(min(cur, max(len(st.scenario_defs) - 1, 0)))
        self._fill_scenario_details()
        # сводная таблица
        bs = st.scenario_bundles
        rows = [
            ("PV явных FCFF", lambda b: _num(b.dcf.pv_explicit)),
            ("PV(TV)", lambda b: _num(b.dcf.pv_terminal)),
            ("Доля TV", lambda b: _pct(b.dcf.terminal_value_share, 1)),
            ("V_operations (DCF)", lambda b: _num(b.dcf.value_operations)),
            ("V_operations (IC₀ + PV(EP))", lambda b: _num(b.ep_valuation)),
            ("Сверка DCF − EP", lambda b: "N/A" if b.dcf_ep_reconciliation_diff is None else f"{b.dcf_ep_reconciliation_diff:.6f}"),
            ("Неоперационные денежные средства (+)", lambda b: _num(b.equity_bridge.non_operating_assets_added)),
            ("Общий долг (−)", lambda b: _num(b.equity_bridge.total_debt_deducted)),
            ("Пенсионные и прочие обязательства (−)", lambda b: _num(b.equity_bridge.other_claims_deducted)),
            ("Модельная оценка Equity", lambda b: _num(b.equity_bridge.equity_value.value)),
        ]
        t = self.scenarios_summary_table
        t.clear()
        t.setRowCount(len(rows))
        t.setColumnCount(len(bs))
        t.setHorizontalHeaderLabels([b.name for b in bs])
        t.setVerticalHeaderLabels([r[0] for r in rows])
        for i, (_, f) in enumerate(rows):
            for j, b in enumerate(bs):
                tip = "; ".join(x.message for x in (*b.dcf.issues, *b.equity_bridge.issues))
                _set_item(t, i, j, f(b), tip, True)
        t.resizeColumnsToContents()
        # чувствительность
        g = st.sensitivity_grid
        s = self.sensitivity_table
        s.clear()
        s.setRowCount(len(g.wacc_values))
        s.setColumnCount(len(g.growth_values))
        s.setHorizontalHeaderLabels([f"g = {x * 100:.1f}%" for x in g.growth_values])
        s.setVerticalHeaderLabels([f"WACC {x * 100:.1f}%" for x in g.wacc_values])
        for i, row in enumerate(g.cells):
            for j, c in enumerate(row):
                tip = "; ".join(x.message for x in c.value_operations.issues)
                _set_item(s, i, j, _num(c.value_operations.value, 0), tip or "V_operations, $ млн (базовый сценарий)", True)
        s.resizeColumnsToContents()

    def _fill_scenario_details(self) -> None:
        st = self.state
        i = max(self.scenario_combo.currentIndex(), 0)
        d = st.scenario_defs[i]
        b = st.scenario_bundles[i]
        self.scenario_desc.setText(d.description)
        t = self.scenario_drivers_table
        blocker = QSignalBlocker(t)
        t.clear()
        t.setRowCount(len(DRIVER_NAMES))
        t.setColumnCount(d.horizon)
        t.setHorizontalHeaderLabels([f"Год {k + 1}" for k in range(d.horizon)])
        t.setVerticalHeaderLabels([DRIVER_LABELS[n] + ", %" for n in DRIVER_NAMES])
        for r, n in enumerate(DRIVER_NAMES):
            for c, v in enumerate(getattr(d, n)):
                _set_item(t, r, c, f"{v * 100:.2f}", "Редактируемое допущение сценария, в %", True)
        t.resizeColumnsToContents()
        del blocker
        heads = ["Год", "Выручка", "EBIT", "NOPAT", "CapEx", "D&A", "ΔNWC", "IC кон.", "FCFF", "EP", "ROIC", "Спред", "WACC"]
        y = self.scenario_years_table
        y.clear()
        y.setColumnCount(len(heads))
        y.setHorizontalHeaderLabels(heads)
        y.setRowCount(len(b.years))
        for r, sy in enumerate(b.years):
            vals = [str(sy.year_index), _num(sy.revenue, 0), _num(sy.ebit, 0), _num(sy.nopat, 0), _num(sy.capex, 0),
                    _num(sy.depreciation_amortization, 0), _num(sy.delta_nwc, 0), _num(sy.invested_capital, 0),
                    _num(sy.fcff, 0), _num(sy.economic_profit, 0), _pct(sy.roic), _pct(sy.spread), _pct(sy.wacc)]
            tip = "; ".join(x.message for x in sy.issues)
            for k, v in enumerate(vals):
                _set_item(y, r, k, v, tip, k > 0)
        y.resizeColumnsToContents()

    def _on_scenario_changed(self, _i: int = 0) -> None:
        if self.state is not None and not self._filling:
            self._fill_scenario_details()

    def _on_driver_item_changed(self, item: QTableWidgetItem) -> None:
        if self._filling or self.state is None:
            return
        try:
            val = float(item.text().replace(",", ".").replace("%", "").strip()) / 100.0
        except ValueError:
            self._fill_scenario_details()
            return
        idx = max(self.scenario_combo.currentIndex(), 0)
        self._safe(lambda: self.update_scenario_driver(idx, DRIVER_NAMES[item.row()], item.column(), val))

    def _fill_backtest(self) -> None:
        st = self.state
        self.backtest_info.setText(
            f"Расширяющееся окно, min_train = 8 лет, режим истории: {st.history_mode}. "
            "MASE < 1 означает ошибку меньше in-sample наивной. Прогнозы строятся только по данным, доступным на дату отсечения."
        )
        heads = ["Показатель", "Горизонт", "Модель", "Число проверок (folds)", "MAE", "RMSE", "MASE", "Примечания"]
        t = self.backtest_summary_table
        t.clear()
        t.setColumnCount(len(heads))
        t.setHorizontalHeaderLabels(heads)
        names = (("naive", "Naive"), ("drift", "Drift"), ("ses", "SES"))
        data = []
        for bt in (st.backtest_h1, st.backtest_h3):
            for m_id, s in bt.items():
                for key, nm in names:
                    data.append((m_id, s, key, nm))
        t.setRowCount(len(data))
        for r, (m_id, s, key, nm) in enumerate(data):
            mm = s.model_metrics[key]
            notes = "; ".join(i.message for i in (*s.issues, *mm.mase.issues))
            vals = [METRIC_LABELS_RU.get(m_id, m_id), f"h={s.horizon}", nm, str(mm.n_evaluated),
                    _num(mm.mae.value), _num(mm.rmse.value), _num(mm.mase.value, 3), notes]
            for k, v in enumerate(vals):
                _set_item(t, r, k, v, notes, 3 <= k <= 6)
        t.resizeColumnsToContents()
        with QSignalBlocker(self.backtest_metric_combo):
            prev = self.backtest_metric_combo.currentData()
            self.backtest_metric_combo.clear()
            for m_id in st.backtest_h1:
                self.backtest_metric_combo.addItem(METRIC_LABELS_RU.get(m_id, m_id), m_id)
            i = self.backtest_metric_combo.findData(prev)
            self.backtest_metric_combo.setCurrentIndex(max(i, 0))
        self._fill_backtest_folds()

    def _fill_backtest_folds(self, *_a) -> None:
        if self.state is None:
            return
        m_id = self.backtest_metric_combo.currentData()
        h = self.backtest_horizon_combo.currentData()
        bt = self.state.backtest_h1 if h == 1 else self.state.backtest_h3
        s = bt.get(m_id)
        heads = ["origin_year", "target_year", "cutoff_date", "actual", "naive_pred", "drift_pred", "ses_pred", "ses_alpha"]
        t = self.backtest_folds_table
        t.clear()
        t.setColumnCount(len(heads))
        t.setHorizontalHeaderLabels(heads)
        folds = s.folds if s else ()
        t.setRowCount(len(folds))
        for r, f in enumerate(folds):
            vals = [str(f.origin_year), str(f.target_year), f.cutoff_date, _num(f.actual), _num(f.naive_pred),
                    _num(f.drift_pred), _num(f.ses_pred), f"{f.ses_alpha:.3f}"]
            for k, v in enumerate(vals):
                _set_item(t, r, k, v, right=k >= 3)
        t.resizeColumnsToContents()

    # ------------------------------------------------------------ графики
    def _draw_chart(self, *_a) -> None:
        st = self.state
        if st is None:
            return
        import numpy as np

        fig = self.figure
        fig.clear()
        k = self.chart_combo.currentIndex()
        nan = float("nan")
        yrs = [r.fiscal_year for r in st.diagnostics]
        if k == 0:
            ax = fig.add_subplot(111)
            w = 0.4
            ax.bar([y - w / 2 for y in yrs], [r.revenue.value or 0 for r in st.diagnostics], w, label="Выручка")
            ax.bar([y + w / 2 for y in yrs], [r.ebit.value or 0 for r in st.diagnostics], w, label="EBIT")
            ax.plot(yrs, [r.economic_profit.value if r.economic_profit.value is not None else nan for r in st.diagnostics],
                    "r-o", label="EP", ms=3)
            ax.set_xticks(yrs[::2])
            ax.set_xlabel("Финансовый год")
            ax.set_ylabel("USD млн")
            ax.set_title("Выручка, EBIT и экономическая прибыль, $ млн")
            ax.legend()
            ax.grid(True, ls="--", alpha=0.4)
        elif k == 1:
            ax = fig.add_subplot(111)
            n = len(st.scenario_bundles)
            w = 0.8 / max(n, 1)
            for i, b in enumerate(st.scenario_bundles):
                xs = np.arange(1, len(b.years) + 1) + (i - (n - 1) / 2) * w
                ax.bar(xs, [y.fcff for y in b.years], w * 0.9, label=f"FCFF — {b.name}")
                ax.plot(np.arange(1, len(b.years) + 1), [y.economic_profit if y.economic_profit is not None else nan for y in b.years],
                        "--o", ms=3, label=f"EP — {b.name}")
            if st.scenario_bundles:
                ax.set_xticks(range(1, len(st.scenario_bundles[0].years) + 1))
            ax.set_title("Сценарии: FCFF и EP по годам прогноза, $ млн")
            ax.set_xlabel("Год прогноза")
            ax.legend(fontsize=6)
            ax.grid(True, ls="--", alpha=0.4)
        elif k == 2:
            ax = fig.add_subplot(111)
            g = st.sensitivity_grid
            z = np.array([[c.value_operations.value if c.value_operations.value is not None else nan for c in row] for row in g.cells], float)
            im = ax.imshow(z, aspect="auto", cmap="viridis")
            ax.set_xticks(range(len(g.growth_values)), [f"{x * 100:.1f}%" for x in g.growth_values])
            ax.set_yticks(range(len(g.wacc_values)), [f"{x * 100:.1f}%" for x in g.wacc_values])
            ax.set_xlabel("g")
            ax.set_ylabel("WACC")
            for i in range(z.shape[0]):
                for j in range(z.shape[1]):
                    if not np.isnan(z[i, j]):
                        ax.text(j, i, f"{z[i, j]:,.0f}", ha="center", va="center", color="w", fontsize=7)
            fig.colorbar(im, ax=ax, label="V_operations, $ млн")
            ax.set_title("Чувствительность V_operations (базовый сценарий)")
        else:
            ax = fig.add_subplot(111)
            pts = [(r.revenue_growth.value, r.spread.value, r.fiscal_year) for r in st.diagnostics
                   if r.revenue_growth.value is not None and r.spread.value is not None]
            if pts:
                ax.scatter([p[0] * 100 for p in pts], [p[1] * 100 for p in pts], c=[p[2] for p in pts], cmap="plasma")
                for p in pts:
                    ax.annotate(str(p[2]), (p[0] * 100, p[1] * 100), fontsize=6)
            ax.axhline(0, color="k", lw=0.8)
            ax.axvline(0, color="k", lw=0.8)
            ax.set_xlabel("Темп роста выручки, %")
            ax.set_ylabel("Спред ROIC − WACC, %")
            ax.set_title("Матрица роста и спреда (Ивашковская)")
            ax.grid(True, ls="--", alpha=0.4)
        self.canvas.draw()

    def _fill_report(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "report.md"
            export_markdown_report(p, self.state)
            self.report_preview.setMarkdown(p.read_text(encoding="utf-8"))


def get_application(argv: Optional[list] = None) -> QApplication:
    """Возвращает существующий QApplication или создаёт единственный."""
    app = QApplication.instance()
    if app is None:
        app = QApplication(argv if argv is not None else [])
    return app
