# AnyEconomica (Value Lab)

Нативное русскоязычное настольное приложение (Python 3.12 + PySide6 / Qt Widgets + matplotlib) для комплексной финансовой диагностики, ретроспективного прогнозирования и сценарного анализа стоимости компании по годовой отчётности SEC Form 10-K.

Экспериментальный стенд: **The Boeing Company (2005–2024, 20 годовых комплектов 10-K)**. Концептуальная основа — модель анализа и создания стоимости И. В. Ивашковской («Управление стоимостью компании: вызовы российскому менеджменту», 2004).

## Основные возможности

1. **Импорт отчётности, сверки и прослеживаемость (Provenance)**:
   - Детерминированный импорт всех 20 отчётов Boeing (2005–2024) из XLS и статических HTML-таблиц 10-K (без исполнения JavaScript): `1 969` канонических наблюдений, 23 базовых показателя, `0` пропусков.
   - Автоматическая сверка бухгалтерского баланса (`Assets = Liabilities + Equity`, расхождение `0.0` во всех 20 отчётах) и денежного моста (`0.0` во всех 20 отчётах).
   - Карточка происхождения каждого числа в интерфейсе: относительный путь к файлу, SHA-256, лист/таблица, строка/столбец, исходная метка, дата подачи (`filing_date`), версия (`vintage_id`) и статус пересмотра (`initial`, `comparative`, `restated`).
   - Переключение режимов истории: `latest` (последняя пересмотренная) и `as_of` (первоначальная отчётность без заглядывания в будущее, `available_at <= cutoff_date`).
2. **Историческая диагностика и инвестированный капитал (IC Bridge)**:
   - Расчёт 20 показателей за 2005–2024 гг.: `Выручка`, `Темп роста`, `EBIT`, `Операционная маржа`, `Чистая прибыль`, `NOPAT`, `Current Ratio`, `Денежные средства`, `Общий долг`, `Чистый долг`, `CFO`, `CapEx`, `CashFlowAfterCapEx (CFO − CapEx)`, `FCFF аналитический (NOPAT − ΔIC)`, `NWC`, `IC нач.`, `IC кон.`, `ROIC`, `Экономическая прибыль (EP)` и `Спред (ROIC − WACC)`.
   - Сверка операционного инвестированного капитала (`boeing_ic_operating_v1`) с финансовым мостом капитала.
3. **Сценарное моделирование, сверка DCF / EP и сетка чувствительности**:
   - Интерактивное редактирование драйверов трёх 5-летних сценариев (`Базовый`, `Инвестиционный`, `Стресс-сценарий`).
   - Явный расчёт терминального года `N+1` и строгая сверка `V_operations (DCF)` с `IC₀ + PV(EP)` с точностью `< 1e-6`.
   - Отдельный мост к стоимости собственного капитала (`Equity Bridge`: `+ Неоперационные денежные средства − Общий долг − Пенсионные и прочие обязательства`).
   - Двумерная сетка чувствительности `WACC × g` с отображением доли `PV(TV)`.
4. **Ретроспективная проверка прогнозов (Expanding-Window Backtest)**:
   - Честное сравнение `Naive`, `Drift` и простого экспоненциального сглаживания `SES` на расширяющемся окне (`min_train = 8` лет, горизонты `h = 1` и `h = 3`) по метрикам `MAE`, `RMSE` и `MASE`.
5. **Графики, аналитический отчёт и офлайн-хранение**:
   - Встроенный холст matplotlib (4 аналитических графика, включая матрицу качества роста Ивашковской «Темп роста выручки × Спред ROIC − WACC»).
   - Сохранение и повторное открытие файла проекта `*.valuelab.json` (атомарное JSON-хранилище v1).
   - Однокликовый экспорт таблиц CSV, аналитического отчёта Markdown и графиков PNG.

## Быстрый старт и команды проверки (Ubuntu / Debian Linux)

### 1. Проверка неизменности исходного корпуса (232 файла)
```bash
python3 scripts/verify_bundle.py
```

### 2. Настройка виртуального окружения
```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.lock
```

### 3. Запуск полного набора тестов (56 тестов: математика, импорт Boeing, JSON-хранилище и сквозной сценарий GUI)
```bash
QT_QPA_PLATFORM=offscreen PYTHONPATH=src .venv/bin/python -m unittest discover -s tests -v
QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest -q
```

### 4. Сборка канонического датасета Boeing 2005–2024 из сырых отчётов
```bash
PYTHONPATH=src .venv/bin/python scripts/build_boeing_dataset.py
```

### 5. Запуск настольного приложения Value Lab
Обычный интерактивный запуск:
```bash
PYTHONPATH=src .venv/bin/python -m value_lab
```
Запуск сразу с открытием готового канонического проекта Boeing 2005–2024:
```bash
PYTHONPATH=src .venv/bin/python -m value_lab --project experiments/003_full_pipeline/boeing_2005_2024.valuelab.json
```
Запуск с прямым импортом сырого корпуса Boeing:
```bash
PYTHONPATH=src .venv/bin/python -m value_lab --import-boeing "data/raw/boeing/Отчеты Боинг Метт"
```

### 6. Сборка автономного исполняемого пакета Linux (PyInstaller)
```bash
.venv/bin/pyinstaller --noconfirm --clean --onedir --windowed --name value-lab --paths src src/value_lab/__main__.py
# Smoke-проверка собранного бинарника:
QT_QPA_PLATFORM=offscreen ./dist/value-lab/value-lab --project experiments/003_full_pipeline/boeing_2005_2024.valuelab.json --smoke
```

## Ключевые артефакты репозитория
- `experiments/002_boeing_dataset/` — нормализованный корпус `boeing_observations.json` (1 969 наблюдений), таблица покрытия `coverage_table.json` и сводка сверки `coverage_summary.md`.
- `experiments/003_full_pipeline/` — сохранённый проект `boeing_2005_2024.valuelab.json`, экспортированные таблицы (`diagnostics_2005_2024.csv`, `scenarios_comparison.csv`, `backtest_summary.csv`), аналитический отчёт `analytical_report.md`, 4 графика в `charts/*.png` и 5 снимков вкладок приложения в `screenshots/*.png`.
- `docs/STATUS.md`, `docs/PROJECT_HISTORY.md`, `docs/DECISIONS.md`, `docs/EVIDENCE_INDEX.md`, `docs/REPORT_OUTLINE.md` — полная инженерная документация и материалы для доклада.
- `logs/local_subagents.jsonl` — журнал оценки делегированных задач (`VL-SA-001` … `VL-SA-005`).
