"""IDE-style project tree and visual diagnostics. Financial logic stays in application."""
from __future__ import annotations

import dataclasses
from pathlib import Path
from typing import Callable, Optional

from PySide6.QtCore import QEvent, QSignalBlocker, Qt, QThreadPool
from PySide6.QtGui import QAction, QActionGroup
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDoubleSpinBox,
    QDialog,
    QDockWidget,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QProgressBar,
    QScrollArea,
    QSplitter,
    QStackedWidget,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from . import theme
from .analysis_model import GROUPS, METRICS, format_value, metric_at
from .financial_analysis import CompanyOverview, FinancialAnalysisPage
from .navigation import NavigationDelegate
from .scenario_page import ScenarioPage
from .valuation_page import ValuationPage
from .jobs import FunctionJob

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

DRIVER_NAMES = ("sales_growth", "operating_margin", "capex_ratio", "da_ratio", "nwc_ratio", "wacc")
DRIVER_LABELS = {
    "sales_growth": "Рост выручки",
    "operating_margin": "Операционная маржа (EBIT)",
    "capex_ratio": "CapEx / выручка",
    "da_ratio": "D&A / выручка",
    "nwc_ratio": "NWC / выручка (изменение)",
    "wacc": "WACC",
}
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
    """Дерево компании, визуальный анализ и доступные расчётные подробности."""

    def __init__(self, on_open: Optional[OpenCallback] = None, parent=None) -> None:
        super().__init__(parent)
        self._on_open = on_open
        self.state: Optional[ProjectWorkspaceState] = None
        self.project_path: Optional[Path] = None
        self._filling = False
        # Тема rich-text подписей; сверяется в changeEvent, чтобы не перерисовывать
        # таблицы на каждом StyleChange.
        self._themed_text_theme: Optional[str] = None
        self.theme_actions: dict[str, QAction] = {}
        self.busy = False
        self._job = None
        self.setObjectName("main_window")
        self.setWindowTitle("Any Economica")
        self.resize(1400, 900)

        self.empty_panel = QWidget()
        empty_layout = QVBoxLayout(self.empty_panel)
        empty_layout.addStretch()
        welcome = QLabel("Any Economica")
        welcome.setObjectName("page_heading")
        welcome.setAlignment(Qt.AlignmentFlag.AlignCenter)
        empty_layout.addWidget(welcome)
        self.empty_label = QLabel("Проект не открыт", self)
        self.empty_label.setObjectName("empty_state_label")
        self.empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        empty_layout.addWidget(self.empty_label)
        hint = QLabel("Откройте сохранённый проект или импортируйте годовую отчётность Boeing.")
        hint.setObjectName("page_subtitle")
        hint.setWordWrap(True)
        hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        empty_layout.addWidget(hint)
        empty_buttons = QHBoxLayout()
        empty_buttons.addStretch()
        open_button = QPushButton("Открыть проект…")
        open_button.setEnabled(on_open is not None)
        open_button.clicked.connect(lambda: self.open_action.trigger())
        import_button = QPushButton("Импортировать Boeing…")
        import_button.clicked.connect(lambda: self.import_action.trigger())
        empty_buttons.addWidget(open_button)
        empty_buttons.addWidget(import_button)
        empty_buttons.addStretch()
        empty_layout.addLayout(empty_buttons)
        empty_layout.addStretch()
        self.stack = QStackedWidget(self)
        self.stack.addWidget(self.empty_panel)
        self.workspace = self._build_workspace()
        self.stack.addWidget(self.workspace)
        self.setCentralWidget(self.stack)

        self.source_dock = QDockWidget("Число и его происхождение", self)
        self.source_dock.setObjectName("source_dock")
        self.source_dock.setWidget(self.provenance_box)
        self.provenance_box.setMinimumWidth(320)
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self.source_dock)
        self.source_dock.hide()

        menu = self.menuBar().addMenu("Файл")
        self.open_action = QAction("Открыть…", self)
        self.open_action.setObjectName("action_open")
        self.open_action.setEnabled(on_open is not None)
        self.open_action.triggered.connect(self._handle_open)
        menu.addAction(self.open_action)

        data_menu = self.menuBar().addMenu("Данные")
        self.import_action = QAction("Импортировать корпус Boeing…", self)
        self.import_action.setObjectName("action_import_boeing")
        self.import_action.triggered.connect(self._handle_import_dialog)
        data_menu.addAction(self.import_action)
        sources_action = data_menu.addAction("Проверка данных и источники")
        sources_action.triggered.connect(lambda: self.navigate("sources"))

        self._build_theme_menu()

        self.save_action = QAction("Сохранить", self)
        self.save_action.setObjectName("action_save")
        self.save_action.setEnabled(False)
        self.save_action.triggered.connect(self._handle_save_dialog)
        menu.addAction(self.save_action)
        tools_menu = self.menuBar().addMenu("Инструменты")
        self.methodology_dialog = QDialog(self); self.methodology_dialog.setWindowTitle("Модели: формулы, источники и ограничения")
        method_layout = QVBoxLayout(self.methodology_dialog)
        methods_box = QTextEdit(); methods_box.setReadOnly(True)
        from value_lab.application.methodology import METHODS
        methods_box.setPlainText(METHODS); method_layout.addWidget(methods_box)
        self.methodology_dialog.resize(760, 620)
        method_action = tools_menu.addAction("Методика и источники моделей…")
        method_action.triggered.connect(self.methodology_dialog.show)
        self.parameters_action = tools_menu.addAction("Параметры расчёта…")
        self.parameters_action.triggered.connect(self.parameters_dialog.show)
        comment_action = tools_menu.addAction("Комментарий аналитика…")
        comment_action.triggered.connect(self.comment_dialog.show)
        export_menu = tools_menu.addMenu("Экспорт")
        self.report_action = export_menu.addAction("Аналитический отчёт…")
        self.report_action.setObjectName("action_export_report")
        self.report_action.setEnabled(False)
        self.report_action.triggered.connect(self._handle_report_export)
        self.export_action = QAction("Отчёт, таблицы и графики…", self)
        self.export_action.setObjectName("action_export")
        self.export_action.setEnabled(False)
        self.export_action.triggered.connect(self._handle_export_dialog)
        export_menu.addAction(self.export_action)
        self.disabled_actions = [self.save_action, self.export_action, self.report_action, self.parameters_action, comment_action]
        self.comment_action = comment_action
        for action in self.disabled_actions:
            action.setEnabled(False)

        menu.addSeparator()
        self.exit_action = QAction("Выход", self)
        self.exit_action.setObjectName("action_exit")
        self.exit_action.triggered.connect(self.close)
        menu.addAction(self.exit_action)

        self.statusBar().showMessage("Проект не открыт")
        self.busy_indicator = QProgressBar()
        self.busy_indicator.setRange(0, 0); self.busy_indicator.setMaximumWidth(140)
        self.busy_indicator.setTextVisible(False); self.busy_indicator.setAccessibleName("Выполняется операция")
        self.statusBar().addPermanentWidget(self.busy_indicator); self.busy_indicator.hide()

    # ------------------------------------------------------------ построение UI
    def _build_workspace(self) -> QWidget:
        w = QWidget()
        w.setObjectName("workspace_panel")
        lay = QHBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        split = QSplitter(Qt.Orientation.Horizontal)
        self.navigation_tree = QTreeWidget()
        self.navigation_tree.setObjectName("navigation_tree")
        self.navigation_tree.setHeaderHidden(True)
        self.navigation_tree.setAccessibleName("Структура анализа компании")
        self.navigation_tree.setMinimumWidth(220)
        self.navigation_tree.setMaximumWidth(360)
        self.navigation_tree.setIndentation(16)
        # Строка с клавиатурным фокусом подсвечена только фоном выделения:
        # делегат снимает нативную focus-рамку («синий ореол»), QSS
        # ::item:focused в Qt 6 к строкам не применяется, ореол от outline
        # убран из темы (VL-SA-010, ADR-013).
        self.navigation_tree.setItemDelegate(NavigationDelegate(self.navigation_tree))
        self.nav_items = {}

        def node(title, route, parent=None):
            item = QTreeWidgetItem(parent if parent is not None else self.navigation_tree, [title])
            item.setData(0, Qt.ItemDataRole.UserRole, route)
            item.setToolTip(0, title)
            self.nav_items[route] = item
            return item

        self.company_node = node("Компания", "overview")
        analysis = node("Операционный анализ", "analysis", self.company_node)
        for route, (title, _) in GROUPS.items():
            node(title, route, analysis)
        node("Все показатели · таблица", "diagnostics", analysis)
        scenarios = node("Моделирование", "modeling", self.company_node)
        node("Конструктор сценариев", "scenarios", scenarios)
        node("Сравнение сценариев", "scenario_charts", scenarios)
        node("Оценка капитала", "valuation", scenarios)
        node("Чувствительность", "sensitivity", scenarios)
        node("Карта роста и спреда", "growth", scenarios)
        node("Таблицы и сверки", "scenario_details", scenarios)
        forecast = node("Прогнозирование", "forecast", self.company_node)
        node("Прогноз показателей", "forecast_view", forecast)
        node("Проверка моделей", "backtest", forecast)
        node("Подробные расчёты", "backtest_details", forecast)
        node("Данные и источники", "sources", self.company_node)
        self.navigation_tree.expandAll()
        split.addWidget(self.navigation_tree)

        right = QWidget()
        body = QVBoxLayout(right)
        body.setContentsMargins(24, 18, 24, 18)
        self.page_heading = QLabel("Обзор компании")
        self.page_heading.setObjectName("page_heading")
        body.addWidget(self.page_heading)
        self.project_label = QLabel("")
        self.project_label.setObjectName("page_subtitle")
        self.project_label.setWordWrap(True)
        body.addWidget(self.project_label)

        # Contextual parameters live in a dialog, not a permanent global toolbar.
        self.parameters_dialog = QDialog(self)
        self.parameters_dialog.setWindowTitle("Параметры расчёта")
        params_layout = QVBoxLayout(self.parameters_dialog)
        param_note = QLabel("WACC и налог — допущения. Изменение базового WACC сдвигает WACC всех сценариев на ту же величину. Режим истории влияет на выбранные версии данных.")
        param_note.setWordWrap(True)
        params_layout.addWidget(param_note)
        tl = QVBoxLayout()
        params_layout.addLayout(tl)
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
        self.recalc_button.clicked.connect(self._recalculate_async)
        tl.addWidget(self.recalc_button)
        self.comment_dialog = QDialog(self)
        self.comment_dialog.setWindowTitle("Комментарий аналитика")
        cl = QVBoxLayout(self.comment_dialog)
        self.analyst_comment_edit = QTextEdit()
        self.analyst_comment_edit.setObjectName("analyst_comment_edit")
        self.analyst_comment_edit.textChanged.connect(self._on_comment_changed)
        cl.addWidget(self.analyst_comment_edit)

        self.pages = QStackedWidget()
        self.pages.setObjectName("analysis_pages")
        self.overview = CompanyOverview()
        self.overview.navigateRequested.connect(self.navigate)
        self.overview_scroll = QScrollArea()
        self.overview_scroll.setWidgetResizable(True)
        self.overview_scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        self.overview_scroll.setWidget(self.overview)
        self.analysis_page = FinancialAnalysisPage()
        self.analysis_page.inspectRequested.connect(self._inspect_chart_metric)
        self.scenario_editor = ScenarioPage()
        self.scenario_editor.applyRequested.connect(self._apply_definition)
        self.scenario_editor.detailsRequested.connect(lambda: self.navigate("scenario_details"))
        self.valuation_page = ValuationPage()
        from .forecast_page import ForecastPage
        self.forecast_page = ForecastPage()
        self.forecast_scroll = QScrollArea(); self.forecast_scroll.setWidgetResizable(True)
        self.forecast_scroll.setFrameShape(QScrollArea.Shape.NoFrame); self.forecast_scroll.setWidget(self.forecast_page)
        heading = self.forecast_page.findChild(QLabel, "page_heading")
        if heading is not None: heading.hide()
        self.scenario_scroll = QScrollArea(); self.scenario_scroll.setWidgetResizable(True)
        self.scenario_scroll.setFrameShape(QScrollArea.Shape.NoFrame); self.scenario_scroll.setWidget(self.scenario_editor)
        self.route_pages = {
            "overview": self.overview_scroll,
            "analysis": self.analysis_page,
            "sources": self._build_tab_coverage(),
            "diagnostics": self._build_tab_diagnostics(),
            "scenarios": self.scenario_scroll,
            "scenario_details": self._build_tab_scenarios(),
            "backtest_details": self._build_tab_backtest(),
            "valuation": self.valuation_page,
            "forecast_view": self.forecast_scroll,
        }
        for page in self.route_pages.values():
            self.pages.addWidget(page)
        body.addWidget(self.pages, 1)
        split.addWidget(right)
        split.setStretchFactor(1, 1)
        split.setSizes([260, 1140])
        lay.addWidget(split)
        self.navigation_tree.currentItemChanged.connect(self._on_navigation)
        self.navigate("overview")
        return w

    # ------------------------------------------------------------ тема интерфейса
    def _build_theme_menu(self) -> None:
        """Вид → Тема → Светлая/Тёмная: применение немедленное, предпочтение — в QSettings приложения."""
        view_menu = self.menuBar().addMenu("Вид")
        theme_menu = view_menu.addMenu("Тема")
        theme_menu.setAccessibleName("Тема интерфейса")
        group = QActionGroup(self)
        group.setExclusive(True)
        active = theme.current_theme()
        for name in theme.THEME_NAMES:
            action = QAction(theme.THEME_LABELS[name], self)
            action.setObjectName(f"action_theme_{name}")
            action.setCheckable(True)
            action.setChecked(name == active)
            action.setToolTip(
                "Светлая или тёмная палитра всего окна, включая графики. "
                "Предпочтение хранится в настройках приложения, а не в проекте."
            )
            action.triggered.connect(lambda checked=False, target=name: self.set_ui_theme(target))
            group.addAction(action)
            theme_menu.addAction(action)
            self.theme_actions[name] = action

    def set_ui_theme(self, name: str) -> str:
        """Переключает тему всех открытых экранов и сохраняет предпочтение приложения."""
        app = QApplication.instance()
        if app is None:  # pragma: no cover - окно без QApplication невозможно
            raise RuntimeError("Нет QApplication для применения темы")
        applied = theme.set_theme(app, name)
        for action_name, action in self.theme_actions.items():
            action.setChecked(action_name == applied)
        self._refresh_themed_text()
        self.statusBar().showMessage(
            f"Тема интерфейса: {theme.THEME_LABELS[applied].lower()} · выбор сохранён в настройках приложения"
        )
        return applied

    def changeEvent(self, event) -> None:
        super().changeEvent(event)
        if event.type() in (QEvent.Type.StyleChange, QEvent.Type.PaletteChange):
            self._refresh_themed_text()

    def _refresh_themed_text(self) -> None:
        """Перерисовывает подписи с встроенным цветом только когда активная тема сменилась."""
        active = theme.current_theme()
        if active == self._themed_text_theme:
            return
        self._themed_text_theme = active
        if self.state is not None and not self._filling:
            self._fill_diagnostics()

    def current_ui_theme(self) -> str:
        return theme.current_theme()

    def navigate(self, route):
        item = self.nav_items.get(route)
        if item is not None:
            self.navigation_tree.setCurrentItem(item)

    def _on_navigation(self, item, previous=None):
        if item is None:
            return
        route = item.data(0, Qt.ItemDataRole.UserRole)
        self.current_route = route
        self.page_heading.setText("Обзор компании" if route == "overview" else item.text(0))
        if route in GROUPS or route == "analysis":
            self.analysis_page.set_group(route if route in GROUPS else "performance")
            self.pages.setCurrentWidget(self.analysis_page)
        elif route in ("scenario_charts", "sensitivity", "growth", "valuation"):
            self.valuation_page.show_mode({"scenario_charts": "comparison", "sensitivity": "sensitivity", "growth": "growth", "valuation": "bridge"}[route])
            self.pages.setCurrentWidget(self.valuation_page)
        elif route in ("forecast", "forecast_view", "backtest"):
            self.forecast_page.show_mode("backtest" if route == "backtest" else "forecast")
            self.pages.setCurrentWidget(self.forecast_scroll)
        else:
            route = {"modeling": "scenarios"}.get(route, route)
            self.pages.setCurrentWidget(self.route_pages.get(route, self.overview_scroll))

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
        self.observations_table = _make_table("observations_table")
        self.observations_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.observations_table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.observations_table.itemSelectionChanged.connect(self._on_observation_selected)
        self.provenance_box = QTextEdit()
        self.provenance_box.setObjectName("provenance_box")
        self.provenance_box.setReadOnly(True)
        lay.addWidget(self.observations_table, 3)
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
        # Calculation details are separate views, never four competing panes.
        views = QTabWidget()
        views.setObjectName("scenario_detail_views")
        self.scenario_drivers_table = QTableWidget()
        self.scenario_drivers_table.setObjectName("scenario_drivers_table")
        self.scenario_drivers_table.itemChanged.connect(self._on_driver_item_changed)
        views.addTab(self.scenario_drivers_table, "Допущения по годам")
        self.scenarios_summary_table = _make_table("scenarios_summary_table")
        views.addTab(self.scenarios_summary_table, "Оценка и сверки")
        self.valuation_warning = QLabel(VALUATION_WARNING)
        self.valuation_warning.setObjectName("valuation_warning")
        lay.addWidget(self.valuation_warning)
        self.scenario_years_table = _make_table("scenario_years_table")
        views.addTab(self.scenario_years_table, "Результаты по годам")
        self.sensitivity_table = _make_table("sensitivity_table")
        views.addTab(self.sensitivity_table, "Матрица чувствительности")
        lay.addWidget(views, 1)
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

    # ------------------------------------------------------------ действия меню
    def _handle_open(self) -> None:
        if self._on_open is not None:
            self._on_open()

    def open_project_dialog(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Открыть проект", "", "Проект Any Economica (*.valuelab.json);;Все файлы (*)")
        if path:
            self._run_job(lambda: load_workspace_project(Path(path)), lambda state: self._opened_async(state, Path(path)), "Открытие проекта…")

    def _handle_import_dialog(self) -> None:
        d = QFileDialog.getExistingDirectory(self, "Папка корпуса Boeing (data/raw/boeing/…)")
        if d:
            def import_project():
                from value_lab.infrastructure.boeing_importer import import_boeing_corpus
                bundle = import_boeing_corpus(Path(d))
                return build_workspace_state(observations=bundle.observations, coverage=bundle.coverage, mapping_version=bundle.mapping_version)
            self.project_path = None
            self._run_job(import_project, self.load_workspace, "Импорт и проверка отчётности…")

    def _opened_async(self, state, path):
        self.project_path = path
        self.load_workspace(state)

    def _run_job(self, function, callback, message):
        if self.busy: return
        self.busy = True
        self._job_callback = callback
        self.statusBar().showMessage(message)
        self.busy_indicator.show()
        for action in (self.open_action, self.import_action, *self.disabled_actions): action.setEnabled(False)
        self.scenario_editor.setEnabled(False); self.parameters_dialog.setEnabled(False)
        self._job = FunctionJob(function)
        self._job.signals.succeeded.connect(self._job_succeeded)
        self._job.signals.failed.connect(self._job_failed)
        QThreadPool.globalInstance().start(self._job)

    def _end_job(self):
        self.busy = False
        self.busy_indicator.hide()
        self.open_action.setEnabled(self._on_open is not None); self.import_action.setEnabled(True)
        for action in self.disabled_actions: action.setEnabled(self.state is not None)
        self.scenario_editor.setEnabled(True); self.parameters_dialog.setEnabled(True)
        self._job = None

    def _job_succeeded(self, result):
        callback = self._job_callback
        self._end_job()
        self._safe(lambda: callback(result))

    def _job_failed(self, error):
        self._end_job()
        self.statusBar().showMessage("Операция не выполнена; предыдущий результат сохранён.")
        QMessageBox.critical(self, "Ошибка", error)

    def _apply_definition(self, index, definition):
        from value_lab.application.scenario_tools import replace_scenario
        if self.state is None: return
        definitions = replace_scenario(self.state, index, definition)
        params = self._workspace_parameters(); params["scenario_defs"] = definitions
        def accepted(state):
            self.state = state; self._refresh_all(keep_scenario=index)
        self._run_job(lambda: build_workspace_state(**params), accepted, "Расчёт сценариев…")

    def _recalculate_async(self):
        if self.state is None: return
        params = self._workspace_parameters(); params.update(self._recalculation_options())
        self._run_job(lambda: build_workspace_state(**params), self.load_workspace, "Пересчёт допущений…")

    def _handle_save_dialog(self) -> None:
        if self.state is None:
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Сохранить проект", str(self.project_path or "project.valuelab.json"), "Проект Any Economica (*.valuelab.json)"
        )
        if path:
            self._safe(lambda: self.save_project_file(Path(path)))

    def _handle_export_dialog(self) -> None:
        if self.state is None:
            return
        d = QFileDialog.getExistingDirectory(self, "Папка экспорта таблиц, графиков и отчёта")
        if d:
            self._sync_comment(); state = self.state
            self._run_job(lambda: export_full_bundle(Path(d), state), lambda files: self.statusBar().showMessage(f"Экспортировано файлов: {len(files)} → {d}"), "Экспорт таблиц и диаграмм…")

    def _handle_report_export(self) -> None:
        if self.state is None:
            return
        from .report_dialog import ReportDialog
        options = ReportDialog(self, years=tuple(r.fiscal_year for r in self.state.diagnostics))
        if options.exec() != QDialog.DialogCode.Accepted: return
        path, _ = QFileDialog.getSaveFileName(self, "Экспорт аналитического отчёта", "analytical_report.html", "HTML-документ (*.html);;Markdown (*.md)")
        if path:
            from value_lab.application.visual_report import export_visual_report
            self._sync_comment(); state = self.state; sections = options.selected_sections(); period = options.selected_period()
            self._run_job(lambda: export_visual_report(Path(path), state, sections, period=period), lambda files: self.statusBar().showMessage(f"Отчёт сохранён: {path}"), "Формирование аналитического отчёта…")

    def export_report(self, path: Path, sections=None) -> Path:
        if self.state is None:
            raise RuntimeError("Проект не открыт")
        self._sync_comment()
        from value_lab.application.visual_report import export_visual_report
        export_visual_report(path, self.state, sections)
        self.statusBar().showMessage(f"Отчёт сохранён: {path}")
        return path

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
        for action in self.disabled_actions:
            action.setEnabled(True)
        self.stack.setCurrentWidget(self.workspace)
        self._refresh_all(reset_controls=True)

    def recalculate(self) -> ProjectWorkspaceState:
        """Пересчёт через application-слой с параметрами из верхней панели."""
        self._rebuild(**self._recalculation_options())
        return self.state

    def _recalculation_options(self):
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
        return dict(
            history_mode=self.history_mode_combo.currentData(),
            cutoff_date=cutoff,
            wacc=wacc,
            tax_rate=tax,
            scenario_defs=defs,
            assumptions=None if abs(d_wacc) > 1e-12 or abs(tax - st.tax_rate) > 1e-12 else st.assumptions,
        )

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
        params = self._workspace_parameters()
        params.update(overrides)
        self.state = build_workspace_state(**params)
        self._refresh_all(keep_scenario=keep_scenario)

    def _workspace_parameters(self):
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
            synthetic=st.synthetic,
        )
        return params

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
            history_label = "Последняя пересмотренная история" if st.history_mode == "latest" else "История на дату отсечения"
            years = [row.fiscal_year for row in st.diagnostics]
            period = f"{min(years)}–{max(years)}" if years else "История недоступна"
            self.project_label.setText(f"{'СИНТЕТИЧЕСКИЕ ДАННЫЕ · ' if st.synthetic else ''}{period} · {history_label} · WACC {st.wacc:.1%}, налог {st.tax_rate:.1%} — допущения")
            self.project_label.setToolTip(f"{st.name} — {st.company_name}")
            self.company_node.setText(0, st.company_name)
            self.overview.set_state(st)
            self.analysis_page.set_rows(st.diagnostics)
            self.scenario_editor.set_state(st)
            self.valuation_page.set_state(st)
            self.forecast_page.set_state(st)
            self.statusBar().showMessage(
                f"{len(st.coverage)} отчётов · {len(st.observations)} наблюдений · {history_label}"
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
            self._open_source_panel()

    def _open_source_panel(self):
        # Never squeeze source text into an unreadable sliver on a laptop.
        compact = self.width() < 1200
        self.source_dock.setFloating(compact)
        if compact:
            self.source_dock.resize(440, 620)
        self.source_dock.show()
        if not compact:
            self.resizeDocks([self.source_dock], [360], Qt.Orientation.Horizontal)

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

    def _inspect_chart_metric(self, key: str, year: int) -> None:
        if self.state is None:
            return
        spec = METRICS[key]
        row = next((r for r in self.state.diagnostics if r.fiscal_year == year), None)
        if row is None:
            return
        metric = metric_at(row, key)
        sections = [f"{spec.label}\n{year}: {format_value(metric.value, spec.kind)} · {spec.unit}"]
        if spec.explanation:
            sections.append(spec.explanation)
        if metric.issues:
            sections.append("Предупреждения:\n" + "\n".join(i.message for i in metric.issues))
        if spec.sources:
            sections.append("Источник показателя:" if spec.sources == (key,) else "Входные наблюдения (не полный граф происхождения производного показателя):")
            sections.extend(self._show_provenance(source, year) for source in spec.sources)
        else:
            sections.append(f"Производный показатель. Политика IC: {self.state.ic_policy.description}\nWACC: {self.state.wacc:.2%}; налог: {self.state.tax_rate:.2%} — допущения. Подробные входы доступны в разделе «Данные и источники».")
        self.provenance_box.setPlainText("\n\n".join(sections))
        self._open_source_panel()

    def _fill_diagnostics(self) -> None:
        st = self.state
        policy_text = f"<b>Политика капитала ({st.ic_policy.policy_id}):</b> {st.ic_policy.description}"
        from value_lab.application.visuals import policy_support_notes
        notes = policy_support_notes(st.ic_policy)
        if notes:
            policy_text += (
                f"<br><span style='color:{theme.colors()['warning']}'>" + "<br>".join(notes) + "</span>"
            )
        self.ic_policy_label.setText(policy_text)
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
        header = t.verticalHeaderItem(8)
        if header is not None:
            from value_lab.application.visuals import OPTIONAL_CLAIM_SIMPLIFICATION, bridge_claim_notes
            note_text = OPTIONAL_CLAIM_SIMPLIFICATION + (" " + " ".join(bridge_claim_notes(st)) if st.scenario_bundles else "")
            header.setToolTip(note_text)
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
        if not st.scenario_bundles:
            self.scenario_desc.setText(st.extra_fields.get("scenario_unavailable_reason", "Недостаточно данных для сценария"))
            self.scenario_drivers_table.setRowCount(0); self.scenario_years_table.setRowCount(0)
            return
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
            "Расширяющееся окно, min_train = 8 лет; обучение as-of на дату каждого прошлого окна. "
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

def get_application(argv: Optional[list] = None) -> QApplication:
    """Возвращает существующий QApplication или создаёт единственный."""
    app = QApplication.instance()
    if app is None:
        app = QApplication(argv if argv is not None else [])
    if not app.property("valueLabThemeApplied"):
        # System font and offline Qt styling; no online assets. Тема — сохранённое
        # предпочтение приложения (по умолчанию светлая).
        theme.apply_theme(app)
        app.setProperty("valueLabThemeApplied", True)
    return app
