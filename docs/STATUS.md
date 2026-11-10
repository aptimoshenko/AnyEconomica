# Текущее состояние

Дата обновления: 2026-11-10, завершение полного цикла реализации (Europe/Moscow). Все этапы `WORK_PLAN.md` и все требования приёмки `ACCEPTANCE.md` выполнены и подтверждены артефактами.

## Сводка результатов реализации

1. **Нормализованный корпус Boeing 2005–2024 и ручная сверка с PDF (Этапы 1–2)**:
   - Построен детерминированный импортёр `src/value_lab/infrastructure/boeing_importer.py` и CLI `scripts/build_boeing_dataset.py`, извлекающие 23 базовых показателя за 2005–2024 гг. из XLS и статических HTML-таблиц 10-K (без исполнения JavaScript).
   - Устранены ловушки именования листов EDGAR (`BALANCE_SHEET` в отчётах 2015–2024 представляет собой Note 14/15 о гарантиях; консолидированные балансы и отчёты о движении денежных средств извлечены из полных таблиц `class="report"` в статических HTML-файлах 10-K).
   - Выполнена ручная сверка 2005 (`2005.pdf`, стр. 63–65), 2014 (`2014.pdf`, стр. 52/54/55) и 2024 (`2024.pdf`, стр. 56/58/60) годов между PDF, XLS и HTML.
   - Получено `1 969` канонических наблюдений (`experiments/002_boeing_dataset/boeing_observations.json`): `0` пропущенных базовых метрик за все 20 лет, `0.0` расхождение баланса (`Assets = Liabilities + Equity`) и `0.0` расхождение денежного моста во всех 20 отчётах, выделено `79` пересмотренных ретроспективных значений (`restated`, включая пересчёт выручки 2016/2017 гг. по ASC 606 в отчёте 2018 г.).
   - Поддержаны оба режима отбора истории без заглядывания в будущее (`available_at <= cutoff_date`): `latest` (последняя пересмотренная) и `as_of` (первоначальная отчётность на дату доступности).

2. **Математическое ядро диагностики, инвестированного капитала, стоимости и прогнозирования (Этапы 2–4)**:
   - В `src/value_lab/domain/diagnostics.py` реализованы версионируемая политика инвестированного капитала (`boeing_ic_operating_v1`), расчёт 20 годовых диагностических показателей за 2005–2024 гг. (`Revenue`, `Growth`, `EBIT`, `OperatingMargin`, `NetIncome`, `NetMargin`, `NOPAT`, `CurrentRatio`, `Cash`, `TotalDebt`, `NetDebt`, `CFO`, `CapEx`, `CashFlowAfterCapEx = CFO - CapEx`, `FCFF = NOPAT - ΔIC`, `NWC`, `IC_begin`, `IC_end`, `ROIC = NOPAT / IC_(t-1)`, `EP = NOPAT - WACC * IC_(t-1)`, `Spread = ROIC - WACC`) и сверка операционного IC с финансовым мостом капитала.
   - В `src/value_lab/domain/valuation_bridge.py` реализованы явная модель терминального года `N+1` (`compute_terminal_year`), отдельный мост от операционной стоимости к собственному капиталу (`compute_equity_bridge`), полная сверка `V_operations (DCF)` и `V_operations (IC_0 + PV(EP))` с точностью `< 1e-6` (`evaluate_scenario_bundle`) и двумерная сетка чувствительности `WACC × g` (`compute_wacc_growth_sensitivity`).
   - В `src/value_lab/domain/forecasting.py` реализованы модели `Naive`, `Drift` и простое экспоненциальное сглаживание `SES` (`level_t = α y_t + (1-α) level_(t-1)` с подбором `α` только на обучающем окне) и расширяющийся ретроспективный бэктест (`run_expanding_backtest`, `min_train = 8`, горизонты `h=1` и `h=3`, метрики `MAE`, `RMSE`, `MASE`) со строгим соблюдением `available_at <= cutoff_date`.

3. **Прикладной слой, нативный русский GUI (PySide6) и сквозной демонстрационный сценарий (Этапы 5–6)**:
   - В `src/value_lab/application/` реализованы DTO рабочей области, 3 сопоставимых сценария Boeing на 2025–2029 гг. (Базовый, Инвестиционный, Стресс-сценарий), сохранение/загрузка проекта `*.valuelab.json` и экспорт таблиц CSV, аналитического отчёта Markdown и 4 графиков PNG (`experiments/003_full_pipeline/`).
   - В `src/value_lab/ui/main_window.py` и `src/value_lab/ui/app.py` реализовано нативное русскоязычное настольное приложение с 5 вкладками:
     1. *Импорт, покрытие и источники* (таблица покрытия 20 отчётов 10-K и интерактивный инспектор происхождения каждого числа с SHA-256 и координатами).
     2. *Историческая диагностика и капитал (IC)* (ряды 2005–2024 гг. и сверка операционного/финансового моста IC).
     3. *Сценарии, оценка (DCF / EP) и чувствительность* (редактор драйверов сценариев, таблица сверки DCF и `IC₀ + PV(EP)`, мост к Equity и матрица `WACC × g`).
     4. *Прогнозирование и Backtest (Naive / Drift / SES)* (сравнение моделей на `h=1` и `h=3` и таблица пошаговых folds).
     5. *Графики и аналитический отчёт* (встроенный холст matplotlib с 4 графиками, редактор комментария аналитика и предпросмотр отчёта).
   - Обязательный демонстрационный проход автоматизирован в `tests/test_end_to_end_workflow.py`; снимки всех 5 вкладок сохранены и визуально проверены в `experiments/003_full_pipeline/screenshots/`.

4. **Автономная сборка Linux (PyInstaller)**:
   - Собран автономный пакет `dist/value-lab/value-lab` (PyInstaller 6.22.3, CPython 3.12.15, PySide6 6.8.3).
   - Проведён smoke-тест бинарника из чистого каталога `/tmp`: `QT_QPA_PLATFORM=offscreen /home/user/workspace/AnyEconomica/dist/value-lab/value-lab --project .../boeing_2005_2024.valuelab.json --smoke` → код возврата `0`.

## Результаты приёмочных проверок

- `QT_QPA_PLATFORM=offscreen PYTHONPATH=src .venv/bin/python -m unittest discover -s tests -v` → **56 тестов, OK** (0 ошибок).
- `QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest -q` → **56 passed, 23 subtests passed**.
- `python3 scripts/verify_bundle.py` → **`Checked 232 immutable source files; errors: 0`**.
- Журнал делегаций субагентов `logs/local_subagents.jsonl` содержит 5 полных записей (`VL-SA-001` … `VL-SA-005`) с промптами и ответами для механических задач (`VL-SA-004`, `VL-SA-005` выполнены моделью `claude_sonnet_5_5`).
