# Задание VL-SA-005: Полный нативный русский GUI Value Lab (PySide6 + matplotlib) и сквозной демонстрационный проход

## Контекст и цель
Ведущий агент завершил доменное ядро (`src/value_lab/domain/`) и прикладной слой (`src/value_lab/application/`), включая DTO (`ProjectWorkspaceState`, `ScenarioDefinitionDTO`, `AssumptionRecord`, `METRIC_LABELS_RU`), сервисы (`build_workspace_state`, `save_workspace_project`, `load_workspace_project`) и экспортёры (`export_full_bundle`, `export_charts_png`, `export_markdown_report`).

Твоя задача — расширить `src/value_lab/ui/main_window.py` и `src/value_lab/ui/app.py` до полноценного русскоязычного настольного приложения Value Lab (PySide6 + matplotlib) с сохранением 100% обратной совместимости со старыми тестами в `tests/test_ui_smoke.py`, а также написать сквозной интеграционный тест обязательного демонстрационного прохода (`tests/test_end_to_end_workflow.py`) и скрипт генерации скриншотов всех вкладок (`scripts/capture_ui_screenshots.py`).

## Жёсткие ограничения
- **КАТЕГОРИЧЕСКИ ЗАПРЕЩЕНО** изменять `data/raw/` и `references/`.
- Разрешено создавать/редактировать только:
  - `src/value_lab/ui/main_window.py`
  - `src/value_lab/ui/app.py`
  - `src/value_lab/ui/__init__.py`
  - `tests/test_end_to_end_workflow.py`
  - `scripts/capture_ui_screenshots.py`
  - файлы внутри `experiments/003_full_pipeline/`
- Все финансовые формулы уже находятся в `domain/` и вызываются через `application/services.py` (`build_workspace_state`). В обработчиках виджетов не должно быть собственных формул расчёта DCF/EP/NOPAT!
- Обратная совместимость с `tests/test_ui_smoke.py` обязательна:
  - `MainWindow(on_open=...)` без загруженного проекта должен иметь:
    - `windowTitle() == "Value Lab"`
    - `objectName() == "main_window"`
    - `self.empty_label` (`QLabel("Проект не открыт")`, `objectName="empty_state_label"`) видимым в пустом состоянии
    - `self.open_action` (`text="Открыть…"`, `objectName="action_open"`, `isEnabled() == (on_open is not None)`)
    - `self.exit_action` (`text="Выход"`, `objectName="action_exit"`)
    - `self.disabled_actions` (список из действий «Сохранить» и «Экспорт…», которые `isEnabled() == False`, пока проект не загружен!)

## Архитектура и вкладки `MainWindow`
В `MainWindow` используй `QStackedWidget` в качестве центрального виджета:
- Страница 0: `self.empty_label` («Проект не открыт») — показывается при старте без проекта.
- Страница 1: рабочая панель проекта (`QWidget`), которая активируется при вызове `window.load_workspace(state: ProjectWorkspaceState)` или `window.import_boeing_corpus_action(raw_root: Path)` или `window.open_project_file(path: Path)`. Когда проект загружен, действия «Сохранить» (`self.save_action`) и «Экспорт…» (`self.export_action`) из `self.disabled_actions` становятся `setEnabled(True)`. Также добавь в меню «Файл» действие «Импортировать корпус Boeing…» (`self.import_action`, `objectName="action_import_boeing"`).

Рабочая панель проекта (страница 1) должна содержать:
1. **Верхнюю панель управления (`QWidget`)**:
   - Название проекта и компании (`QLabel`).
   - Переключатель режима истории `history_mode_combo` (`QComboBox`: `"latest"` — «Последняя пересмотренная (latest)», `"as_of"` — «Первоначальная без заглядывания (as-of)»).
   - Поле даты отсечения `cutoff_edit` (`QLineEdit`, пусто = без отсечения, либо `YYYY-MM-DD`).
   - Поле ввода `wacc_spin` (`QDoubleSpinBox`, в процентах, например `9.00%`, диапазон `0.1%..50.0%`, шаг `0.25%`) — «Базовый WACC (допущение аналитика)».
   - Поле ввода `tax_spin` (`QDoubleSpinBox`, в процентах, например `21.00%`, диапазон `0.0%..60.0%`).
   - Кнопку «Пересчитать» (`recalc_button`, `objectName="btn_recalculate"`), которая вызывает `build_workspace_state` с обновлёнными параметрами и обновляет все 5 вкладок!

2. **Пять вкладок (`QTabWidget`, `self.tabs`, `objectName="workspace_tabs"`)**:
   - **Вкладка 0: «1. Импорт, покрытие и источники»**:
     - Верхняя таблица `coverage_table` (`QTableWidget`): 20 строк из `state.coverage` (Год отчёта, Дата подачи `filing_date`, Период `period_end`, Источник IS, Источник BS, Источник CF, Сверка баланса Δ, Статус баланса, Денежный мост Δ, Статус моста, Пропущенные метрики).
     - Нижняя таблица наблюдений выбранной истории `observations_table` (`QTableWidget`) + правая панель **«Инспектор происхождения числа (Provenance)»** (`provenance_box`, `QTextEdit` read-only): при выборе любой строки в `observations_table` (или вызове метода `window.inspect_observation(metric_id, fiscal_year)`) показывает полную карточку источника: показатель, год, значение, единицу/масштаб, исходный файл (`source_relative_path`), SHA-256 (`source_sha256`), лист/таблицу (`sheet_or_table`), строку и столбец (`row_index`, `col_index`), оригинальную метку (`original_label`) и исходное строковое значение (`original_value`), дату подачи (`filing_date`), `available_at`, `vintage_id`, `restatement_status` и `transformation`.
   - **Вкладка 1: «2. Историческая диагностика и капитал (IC)»**:
     - Таблица `diagnostics_table` (`QTableWidget`): 20 лет (`2005..2024`) по строкам или столбцам, отображающая ключевые показатели из `state.diagnostics` (`Выручка`, `Темп роста`, `EBIT`, `Операционная маржа`, `Чистая прибыль`, `NOPAT`, `Current Ratio`, `Денежные средства`, `Общий долг`, `Чистый долг`, `CFO`, `CapEx`, `CashFlowAfterCapEx (CFO−CapEx)`, `FCFF аналитический`, `NWC`, `IC нач.`, `IC кон.`, `ROIC`, `Экономическая прибыль (EP)`, `Спред ROIC−WACC`, а также `Финансовый мост IC` и `Разница моста`). Если метрика `None` или содержит `issues`, показывать `N/A` и текст объяснения в tooltip / нижней строке пояснения.
     - Описание активной политики капитала `state.ic_policy.description`.
   - **Вкладка 2: «3. Сценарии, оценка (DCF / EP) и чувствительность»**:
     - Выбор активного сценария (`scenario_combo`: Базовый, Инвестиционный, Стресс-сценарий) и таблица редактирования годовых драйверов сценария (`scenario_drivers_table`: `sales_growth`, `operating_margin`, `capex_ratio`, `da_ratio`, `nwc_ratio`, `wacc` по 5 годам) + метод `window.update_scenario_driver(scenario_index, driver_name, year_idx, new_value)` для удобного программного и интерактивного изменения маржи/CapEx.
     - Сводная таблица сравнения трёх сценариев (`scenarios_summary_table`): `PV явных FCFF`, `PV(TV)`, `Доля TV`, `V_operations (DCF)`, `V_operations (IC₀ + PV(EP))`, `Сверка DCF − EP`, `Неоперационные денежные средства (+)`, `Общий долг (−)`, `Пенсионные и прочие обязательства (−)`, `Модельная оценка Equity` и предупреждение: *«Условная модельная оценка при заданных допущениях, не рыночная котировка»*.
     - Пошаговая таблица прогнозных лет выбранного сценария (`scenario_years_table`) и таблица двумерной чувствительности `WACC × g` (`sensitivity_table`).
   - **Вкладка 3: «4. Прогнозирование и Backtest (Naive / Drift / SES)»**:
     - Сводная таблица точности моделей (`backtest_summary_table`) на горизонтах `h=1` и `h=3` (`min_train=8`, режим истории `state.history_mode`): Показатель, Горизонт, Модель (`Naive`, `Drift`, `SES`), Число проверок (`folds`), `MAE`, `RMSE`, `MASE` и методологические примечания.
     - Таблица пошаговых проверок (`backtest_folds_table`) для выбранного показателя (`origin_year`, `target_year`, `cutoff_date`, `actual`, `naive_pred`, `drift_pred`, `ses_pred`, `ses_alpha`).
   - **Вкладка 4: «5. Графики и аналитический отчёт»**:
     - Встроенный холст `FigureCanvasQTAgg` (`matplotlib`) с переключателем из 4 графиков (`chart_combo`: 1. Выручка, EBIT и EP; 2. Сравнение сценариев FCFF и EP; 3. Тепловая карта чувствительности WACC×g; 4. Матрица роста и спреда Ивашковской) и текстовое поле комментария аналитика (`analyst_comment_edit`) + предпросмотр Markdown-отчёта.

## Расширение `src/value_lab/ui/app.py`
В `run(argv)`:
- Поддержать аргументы `--project <path>` (открывает указанный `*.valuelab.json` при старте) и `--import-boeing <raw_dir>` (импортирует корпус Boeing при старте), а также `--smoke`.
- При обычном запуске подключить диалоги `QFileDialog` для открытия/сохранения проекта и экспорта отчёта.

## Скрипт `scripts/capture_ui_screenshots.py`
Запускает приложение в `QT_QPA_PLATFORM=offscreen` (размер окна `1400x900`), загружает `experiments/003_full_pipeline/boeing_2005_2024.valuelab.json`, переключает по очереди все 5 вкладок (и выбирает наблюдение `revenue` за `2024` год на вкладке 1) и сохраняет 5 PNG-снимков экрана в `experiments/003_full_pipeline/screenshots/`:
- `tab_01_coverage_and_provenance.png`
- `tab_02_historical_diagnostics_ic.png`
- `tab_03_scenarios_valuation_sensitivity.png`
- `tab_04_forecasting_backtest.png`
- `tab_05_charts_and_report.png`

## Тест `tests/test_end_to_end_workflow.py`
Проверяет обязательный демонстрационный проход из `docs/ACCEPTANCE.md` в `QT_QPA_PLATFORM=offscreen`:
1. Запустить `MainWindow` → импортировать корпус Boeing (`window.import_boeing_corpus_action(...)`) → проверить, что в coverage 20 годовых комплектов и 0 пропусков.
2. Переключить режим истории (`latest` / `as_of`) → открыть источник одного показателя (`window.inspect_observation("revenue", 2024)`) → убедиться, что в карточке источника отображаются `2024.xls`, SHA-256, `INCOME_STATEMENT` и `66517`.
3. Изменить WACC (например, с `9.0%` на `8.5%`), нажать пересчёт → увидеть обновлённый EP.
4. Проверить наличие 3 сценариев → изменить операционную маржу и CapEx в сценарии через `window.update_scenario_driver(...)` → убедиться, что `V_operations (DCF)` и `V_operations (IC₀ + PV(EP))` пересчитались и совпадают с точностью до `1e-6`.
5. Сохранить проект во временный файл `*.valuelab.json` → закрыть окно → открыть новое окно и загрузить этот файл → убедиться в полном совпадении результатов → экспортировать таблицы и графики во временную папку и проверить, что все файлы созданы и непусты.

## Приёмка
1. `QT_QPA_PLATFORM=offscreen PYTHONPATH=src .venv/bin/python -m unittest discover -s tests -v` — все старые и новые тесты проходят без ошибок.
2. Сгенерированы 5 скриншотов в `experiments/003_full_pipeline/screenshots/*.png`.
3. `python3 scripts/verify_bundle.py` — `Checked 232 immutable source files; errors: 0`.
