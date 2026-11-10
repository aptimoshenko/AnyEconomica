# Состояние и реализация математики

Все разделы `docs/MATH_SPEC.md` реализованы в чистом доменном слое `src/value_lab/domain/` (без зависимостей от Qt или внешних сетевых сервисов) и проверены как на синтетических эталонах A–G (`tests/test_domain_benchmarks.py`, `tests/test_domain_extensions.py`), так и на полном 20-летнем корпусе отчётности Boeing (`tests/test_boeing_importer.py`, `tests/test_end_to_end_workflow.py`).

## Реализованные модули доменного ядра

| Область | Модуль и функции | Проверка и статус |
|---|---|---|
| NOPAT без мгновенного налогового возврата при убытке (`EBIT <= 0 -> tax = 0`) | `domain/economics.py`: `nopat` | Эталон D, убыточный сценарий, Boeing 2019–2024 |
| EP, ROIC и спред `ROIC - WACC` на начальном капитале `IC_(t-1)` | `domain/economics.py`: `roic`, `economic_profit`, `spread_roic_wacc` | Эталон A; нулевой/отрицательный `IC` возвращает `Metric` с предупреждением |
| Свободный денежный поток `FCFF = NOPAT - ΔIC` и отличие от `CFO - CapEx` | `domain/economics.py`: `fcff`, `cash_flow_after_capex`; `domain/diagnostics.py` | Эталон B, тождество `FCFF = NOPAT - ΔIC`, диагностика Boeing 2005–2024 |
| Канонические наблюдения и отбор истории (`latest` vs `as_of` с `available_at <= cutoff_date`) | `domain/observations.py`: `Observation`, `FilingCoverageRow`, `select_history` | 1 969 наблюдений Boeing, 79 `restated`, 0 утечек из будущего |
| Версионируемая политика инвестированного капитала (`boeing_ic_operating_v1`) и финансовый мост IC | `domain/diagnostics.py`: `InvestedCapitalPolicy`, `compute_ic_breakdown`, `compute_historical_diagnostics` | 20 годовых строк диагностики Boeing (2005–2024) |
| Явный терминальный год `N+1` и отключение TV при `WACC <= g` или неустойчивых параметрах | `domain/valuation_bridge.py`: `TerminalYearConfig`, `compute_terminal_year` | Эталоны C, E, F и крайние случаи |
| Эквивалентность `V_operations (DCF)` и `IC₀ + PV(EP)` | `domain/valuation_bridge.py`: `evaluate_scenario_bundle` | Эталон G и все 3 сценария Boeing (`|DCF - EP| < 1e-6`) |
| Мост от стоимости операций к собственному капиталу (`Equity Bridge`) | `domain/valuation_bridge.py`: `EquityBridgeInputs`, `compute_equity_bridge` | Учёт неоперационного кэша, общего долга и пенсионных обязательств Boeing |
| Двумерная сетка чувствительности `WACC × g` с долей `PV(TV)` | `domain/valuation_bridge.py`: `compute_wacc_growth_sensitivity` | Сетка 6×5 для базового сценария Boeing |
| Модели прогноза (`Naive`, `Drift`, `SES`) и расширяющийся бэктест (`h=1`, `h=3`, `MAE`, `RMSE`, `MASE`) | `domain/forecasting.py`: `naive_forecast`, `drift_forecast`, `ses_forecast`, `run_expanding_backtest` | Эталон F и ретроспективный бэктест Boeing (`min_train = 8`) |

## Команда полного прогона тестов

```bash
QT_QPA_PLATFORM=offscreen PYTHONPATH=src .venv/bin/python -m unittest discover -s tests -v
QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest -q
```
Результат: **56 passed, 23 subtests passed** (`0` ошибок).
