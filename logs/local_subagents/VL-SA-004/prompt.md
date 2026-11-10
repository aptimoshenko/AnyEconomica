# Задание VL-SA-004: Импортер отчётности Boeing 2005–2024 (XLS + HTML) и таблица покрытия

## Контекст и цель
Ведущий агент завершил ручную сверку консолидированных форм 10-K Boeing (2005, 2014, 2024) по XLS, статическим HTML и PDF, а также реализовал доменную модель `Observation`, `FilingCoverageRow` и `select_history` в `src/value_lab/domain/observations.py`.

Твоя задача — механически реализовать адаптер импорта `src/value_lab/infrastructure/boeing_importer.py`, CLI-скрипт `scripts/build_boeing_dataset.py` и модульные тесты `tests/test_boeing_importer.py`, а также сгенерировать артефакты эксперимента `experiments/002_boeing_dataset/`.

## Жёсткие ограничения
- **КАТЕГОРИЧЕСКИ ЗАПРЕЩЕНО** изменять любые файлы в `data/raw/` и `references/`.
- Разрешено создавать/редактировать только:
  - `src/value_lab/infrastructure/boeing_importer.py`
  - `src/value_lab/infrastructure/__init__.py`
  - `scripts/build_boeing_dataset.py`
  - `tests/test_boeing_importer.py`
  - файлы внутри `experiments/002_boeing_dataset/`
- Не исполнять JavaScript из HTML; парсить только статическую разметку таблиц `class="report"`.
- Для запуска Python и тестов используй виртуальное окружение `/home/user/workspace/AnyEconomica/.venv/bin/python`.

## Спецификация источников по годам (2005–2024)
Корневой каталог корпуса: `data/raw/boeing/Отчеты Боинг Метт` (или переданный `raw_root: Path`).
Для каждого отчётного года `y` в `2005..2024`:
1. Метаданные `Period End` и `Date Filed` читаются из первых строк первого листа книги `{y}/{y}.xls` и преобразуются в ISO 8601 (`YYYY-MM-DD`), например `Feb 28, 2006` -> `2006-02-28`, `Dec 31, 2005` -> `2005-12-31`. Поле `available_at` полагается равным `filing_date`.
2. Карта источников для трёх консолидированных форм (`IS`, `BS`, `CF`):
   - `2005`: IS=`XLS:INCOME_STATEMENT`, BS=`XLS:BALANCE_SHEET2`, CF=`XLS:CASH_FLOW2`
   - `2006..2009`: IS=`XLS:INCOME_STATEMENT`, BS=`XLS:BALANCE_SHEET`, CF=`XLS:CASH_FLOW2`
   - `2010..2011`: IS=`XLS:INCOME_STATEMENT2`, BS=`XLS:BALANCE_SHEET`, CF=`XLS:CASH_FLOW2`
   - `2012`: IS=`XLS:INCOME_STATEMENT2`, BS=`XLS:BALANCE_SHEET`, CF=`XLS:CASH_FLOW`
   - `2013..2017`, `2019`: IS=`XLS:INCOME_STATEMENT`, BS=`XLS:BALANCE_SHEET`, CF=`XLS:CASH_FLOW`
   - `2018`: IS=`XLS:INCOME_STATEMENT`, BS=`XLS:BALANCE_SHEET`, CF=`HTML:Consolidated Statements Of Cash Flows` (из `2018/2018.html`)
   - `2020..2024`: IS=`XLS:INCOME_STATEMENT`, BS=`HTML:Consolidated Statements of Financial Position` (из `{y}/{y}.html`), CF=`HTML:Consolidated Statements of Cash Flows` (из `{y}/{y}.html`)
3. Из каждой формы извлекаются **все представленные в ней годовые колонки** (например, в отчёте `report_year=2024` форма IS содержит `fiscal_year` 2024, 2023, 2022; форма BS — 2024, 2023; форма CF — 2024, 2023, 2022).
   - Если `fiscal_year == report_year`, то `restatement_status = "initial"`.
   - Если `fiscal_year < report_year`, то `restatement_status = "comparative"` (или `"restated"`, если значение отличается от ранее поданного за этот же `fiscal_year`).

## Канонические `metric_id`
Извлечь следующие канонические показатели (единица `USD`, масштаб `million`):
- **IS**:
  - `revenue` (`Total revenues`)
  - `cost_of_revenue` (`Total costs and expenses`)
  - `gross_profit` (безымянная строка сразу после `Total costs and expenses` в XLS либо `Gross profit` в HTML)
  - `sga` (`General and administrative expense`)
  - `rd` (`Research and development expense, net`)
  - `ebit` (`Earnings from operations` / `Loss from operations` / `(Loss)/earnings from operations` / `Earnings from continuing operations` в 2005)
  - `interest_expense` (`Interest and debt expense`)
  - `ebt` (`Earnings before income taxes` / `Loss before income taxes` / `(Loss)/earnings before income taxes`)
  - `income_tax` (`Income tax expense` / `Income tax benefit/(expense)` / `Income tax (expense)/benefit`)
  - `net_income` (`Net earnings` / `Net loss` / `Net (loss)/earnings`)
- **BS**:
  - `cash_and_equivalents` (`Cash and cash equivalents`)
  - `short_term_investments` (`Short-term investments` / `Short-term and other investments`)
  - `accounts_receivable` (`Accounts receivable, net`)
  - `inventories` (`Inventories...`)
  - `current_assets` (`Total current assets`)
  - `ppe_net` (`Property, plant and equipment, net`)
  - `goodwill` (`Goodwill`)
  - `intangibles_net` (`Acquired intangible assets, net` / `Other acquired intangibles, net`)
  - `total_assets` (`Total assets`, а в 2005 — безымянная итоговая строка активов сразу после `Other assets...`)
  - `accounts_payable` (`Accounts payable...`)
  - `customer_advances` (`Advances and billings in excess of related costs` / `Advances and progress billings`)
  - `short_term_debt` (`Short-term debt and current portion of long-term debt`)
  - `current_liabilities` (`Total current liabilities`)
  - `pension_liability` (`Accrued pension plan liability...`)
  - `retiree_health_care` (`Accrued retiree health care`)
  - `long_term_debt` (`Long-term debt`)
  - `total_liabilities` (`Total liabilities`, если строка явно присутствует; если в ранних годах `Total liabilities` нет как отдельной строки, вычислить производное наблюдение `status="derived"`, `transformation="total_assets - total_equity"` с сохранением ссылки на лист)
  - `shareholders_equity` (`Total shareholders' equity` / `Total shareholders' deficit`)
  - `noncontrolling_interest` (`Noncontrolling interests` / `Noncontrolling interest`, если есть)
  - `total_equity` (`Total equity`, а если в 2005–2008 есть только `Total shareholders' equity`, создать также запись `total_equity` со значением `shareholders_equity` и `transformation="equals_shareholders_equity_pre_2009"`)
  - `total_liabilities_and_equity` (`Total liabilities and equity` / `Total liabilities and shareholders' equity`, а в 2005 — безымянная итоговая строка после `Total shareholders' equity`)
- **CF**:
  - `depreciation_amortization`: если в CF есть единая строка `Depreciation and amortization`, берётся она (`status="reported"`); если в 2005–2011 они разделены на `Depreciation` и `Amortization of other acquired intangibles` / `Amortization of acquired intangible assets` (не включая `Amortization of debt discount...`), создаётся запись `depreciation_amortization` как их сумма (`status="derived"`, `transformation="sum(Depreciation, Amortization of intangibles)"`).
  - `cfo` (`Net cash provided by operating activities` / `Net cash (used)/provided by operating activities`)
  - `capex` (`Property, plant and equipment additions` / `Property, plant and equipment, additions` / `Payments to acquire property, plant and equipment`) — сохранять со знаком отчёта (отрицательное число выплат в отчёте) и указывать в `transformation="reported_cash_outflow_negative"`.
  - `cfi` (`Net cash (used)/provided by investing activities` / `Net cash provided/(used) by investing activities` / `Net cash used by investing activities`)
  - `cff` (`Net cash used by financing activities` / `Net cash (used)/provided by financing activities` / `Net cash provided/(used) by financing activities`)
  - `fx_on_cash` (`Effect of exchange rate changes on cash and cash equivalents`, если не пусто)
  - `net_change_in_cash` (`Net increase/(decrease) in cash...`)
  - `cash_beginning` (`Cash and cash equivalents at beginning of year` / `Cash & cash equivalents, including restricted, at beginning of year`)
  - `cash_ending` (`Cash and cash equivalents at end of year` / `Cash & cash equivalents, including restricted, at end of year`)

## Публичный интерфейс `src/value_lab/infrastructure/boeing_importer.py`
```python
@dataclass(frozen=True, slots=True)
class BoeingDatasetBundle:
    observations: tuple[Observation, ...]
    coverage: tuple[FilingCoverageRow, ...]
    mapping_version: str

def import_boeing_corpus(
    raw_root: Path = Path("data/raw/boeing/Отчеты Боинг Метт"),
    years: Sequence[int] = tuple(range(2005, 2025)),
) -> BoeingDatasetBundle:
    ...
```
В каждом `FilingCoverageRow` проверить:
1. Сверку баланса за `report_year`: `balance_sheet_diff = total_assets - total_liabilities_and_equity`, `balance_sheet_ok = abs(diff) <= 1.0`.
2. Сверку денежного моста за `report_year`: `cash_bridge_diff = (cfo + cfi + cff + fx_on_cash) - net_change_in_cash`, `cash_bridge_ok = abs(diff) <= 2.0`.
3. Список `missing_core_metrics` среди 22 обязательных метрик (`revenue`, `ebit`, `interest_expense`, `ebt`, `income_tax`, `net_income`, `cash_and_equivalents`, `short_term_investments`, `current_assets`, `ppe_net`, `goodwill`, `intangibles_net`, `total_assets`, `short_term_debt`, `current_liabilities`, `long_term_debt`, `shareholders_equity`, `total_equity`, `depreciation_amortization`, `cfo`, `capex`, `cfi`, `cff`) должен быть пустым `()` для всех 20 лет `2005..2024`!

## Скрипт `scripts/build_boeing_dataset.py`
Создаёт в `experiments/002_boeing_dataset/`:
- `boeing_observations.json` (все наблюдения и метаданные)
- `coverage_table.json` и `coverage_summary.md` (с таблицей покрытия всех 20 отчётов, сверкой баланса и денежного моста, а также таблицей ручной верификации с PDF для 2005, 2014 и 2024 годов).

## Приёмка
1. Все тесты `QT_QPA_PLATFORM=offscreen PYTHONPATH=src .venv/bin/python -m unittest discover -s tests -v` проходят.
2. В `tests/test_boeing_importer.py` проверяются точные значения за 2005, 2014 и 2024 годы (сверенные с PDF), отсутствие `missing_core_metrics` за все 20 лет, SHA-256 и `available_at`, а также различие между первоначальной и пересмотренной выручкой за 2016 и 2017 годы (пересчёт в отчёте 2018 года по стандарту ASC 606).
3. `python3 scripts/verify_bundle.py` выдаёт `Checked 232 immutable source files; errors: 0`.
