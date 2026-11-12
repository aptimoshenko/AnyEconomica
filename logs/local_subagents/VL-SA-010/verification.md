# VL-SA-010 — verification (фактические команды и результаты)

Среда: контейнер Linux x86_64, `.venv` (CPython 3.11.2, PySide6-Essentials
6.8.3), `QT_QPA_PLATFORM=offscreen`, Qt runtime из `.cache/qt-runtime` через
`LD_LIBRARY_PATH`/`FONTCONFIG_FILE`. Логи прогонов — здесь же. Вспомогательные
пробы — `.cache/qa/` (scratch, не поставка).

## Мутационная проба строгости нового контракта

- **До:** временный возврат пунктирного кольца в `NavigationDelegate.paint`
  (мутация только в рабочем дереве) — `pytest tests/test_ui_theme_switch.py
  -k "branch_indent_stays or accent_halo or arrow_and_tab or
  CapturedScreenshot"` → **5 failed, 3 passed** (обе темы в двух тестах
  дерева + тест стрелок/Tab; `CapturedScreenshotTest` не изменился — он
  проверяет закоммиченные PNG, так и задумано).
  `mutation_check.log`.
- **После:** файл восстановлен, `cmp` с резервной копией — идентичен;
  `git diff --check` — чисто.

| # | Команда | Результат |
|---|---|---|
| 1 | `.venv/bin/python -m pytest -q` **до** правок (baseline) | 173 passed, 87 subtests за 54.38 s (замер того же прогона; отдельный лог baseline не сохранён — изменения вносились поверх того же грязного дерева) |
| 2 | `pytest tests/test_ui_theme_switch.py tests/test_ui_theme.py -q` сразу после правок кода, **до** пересъёмки | 1 failed, 49 passed, 8 subtests: `CapturedScreenshotTest` — `dark_01: 302 px focus_ring в строке` (старые PNG не соответствуют новому контракту; живой код про все тесты прошёл) |
| 3 | `capture_dark_theme.py` после обновления контракта | rc=0; все 5 кадров: `row_ring_px=0`, `row_soft_px` 3923…5110 px (≥ 1/3 строки); `branch_indent_clean=True`, `violations=[]` (`capture_dark_theme.log`) |
| 4 | Повторный `capture_dark_theme.py` + `diff` sha256 кадров | rc=0, `DETERMINISTIC` — побайтово те же 5 PNG (`capture_dark_theme_rerun.log`) |
| 5 | `pytest tests/test_ui_theme_switch.py tests/test_ui_theme.py -q` после пересъёмки | 50 passed, 8 subtests за 11.54 s (`theme_suite_after_recapture.log`) |
| 6 | `.venv/bin/python -m pytest -q` полная выборка | **174 passed, 87 subtests, 0 warnings за 55.19 s** (`pytest_full.log`; baseline 173+87 ⇒ +1 новый тест) |
| 7 | Мутация (возврат пунктира) → `pytest -k "tree-фокус"` | 5 failed / 3 passed; после отката `cmp` — `navigation.py` идентичен (`mutation_check.log`) |
| 8 | `make_focus_ring_evidence.py` | rc=0: до ring=238 px (фон 3731), после ring=0 px (фон 4016); монтаж 945×210, sha256 `e6910c0856…`, повторный прогон — тот же sha256 (`focus_ring_evidence.log`) |
| 9 | `make_branch_strip_evidence.py` (пересборка монтажа) | rc=0, sha256 `e93131e67ff1df1a` (`branch_strip_evidence.log`) |
| 10 | `git diff --check` | чисто |
| 11 | `python3 scripts/verify_bundle.py` | `Checked 232 immutable source files; errors: 0` (исходники `data/raw/`, `references/` не тронуты) |
| 12 | Линейка кадров | новые 5 PNG отличаются от `before_20261112_ring/` (все 5 CHANGED); `checks.json.replaced_batch` = sha256 заменённой партии; `before_20261112_focusfix/` не изменялся (`recapture_lineage.txt`) |

## Не проверялось (честно)

- Интерактивный запуск на хосте: фактическое поведение Tab/стрелок и вида
  «только фон» под глазами пользователя (offscreen-тесты и снимки — да;
  реальный дисплей — нет). **Требует запуска приложения на хосте.**
- Пересборка `dist/`-бинарника PyInstaller (в scope не входила).
- Оценка качества модели/токены — не измерялись в этом срезе.
