# VL-SA-009 — verification (фактические команды и результаты)

Среда: контейнер Linux x86_64, `.venv` (CPython 3.11.2, PySide6-Essentials
6.8.3), `QT_QPA_PLATFORM=offscreen`, Qt runtime из `.cache/qt-runtime` через
`LD_LIBRARY_PATH`/`FONTCONFIG_FILE`. Логи прогонов — здесь же
(`pytest_baseline.log`, `pytest_full.log`, `pytest_full_fixed.log`,
`theme_suite_fixed.log`, `source_smoke.log`, `capture_dark_theme.log`);
вспомогательные пробы — `.cache/qa/` (scratch, не поставка).

## Неудачная попытка приёмки (зафиксирована, не переписывается)

Первая редакция была принята частично: 24 новых теста + 4 subtest прошли
независимо, но за **84.73 s**, а полный `pytest` у ведущего **не завершился**
— тайм-ауты **120 s** и **360 s** (остановка на 82%); stack по `faulthandler`
указывал на `theme.py:828 app.setStyleSheet`. Дополнительно: отсутствовали
скриншоты тёмной темы, `docs/STATUS.md`/`docs/PROJECT_HISTORY.md` не были
обновлены, в документации встречались неверные отсылки к несуществующему
«другому dark-срезу». Ниже — Diagnosis и исправление.

## Диагноз деградации

- После `app.setStyleSheet(...)` метод `app.style()` возвращает
  `QStyleSheetStyle` — обёртку Qt над базовым стилем. Прежняя проверка
  `app.style().metaObject().className() != "QFusionStyle"` при активной QSS
  истинна всегда, поэтому **каждый** `apply_theme` переустанавливал
  `setStyle("Fusion")`, `setFont` и `setStyleSheet` с переполировкой всех
  виджетов.
- Утяжеляющий фактор: `close()` тестового `MainWindow` не удаляет объект,
  закрытые окна накапливались в прогоне, и каждая такая переустановка
  обрабатывала всё их дерево.

## Исправление

- `theme._ensure_base_style`: базовый Fusion устанавливается только когда его
  действительно нет; `QStyleSheetStyle` считается корректным состоянием.
- `theme._ensure_font`: шрифт (он не зависит от темы) ставится один раз.
- `apply_theme` для уже применённой темы (совпадают тема, QSS и палитра)
  завершается без переустановки чего-либо.
- `conftest.drain_deferred_deletions(app)` + `deleteLater()` в tearDown всех
  Qt-наборов (`test_ui_theme_switch`, `test_visual_workspace`,
  `test_completed_workflows`, `test_ui_smoke`, `test_end_to_end_workflow`).

| # | Команда | Результат |
|---|---|---|
| 1 | `.venv/bin/python -m pytest -q` **до** правок среза (baseline) | 146 passed, 79 subtests, 46.13 s (`pytest_baseline.log`) |
| 2 | `.venv/bin/python -m pytest -q` после первой редакции (с деградацией) | 170 passed, 83 subtests, **499.83 s** (`pytest_full.log`); у ведущего — timeout 120 s и 360 s на 82% |
| 3 | `pytest tests/test_ui_theme.py tests/test_ui_theme_switch.py -q` после исправления | **46 passed, 4 subtests за 9.69 s** (`theme_suite_fixed.log`; только switch-файл до фикса — 84.73 s) |
| 4 | `.venv/bin/python -m pytest -q` после исправления | **170 passed, 83 subtests, 0 warnings за 56.45 s**, exit 0 (`pytest_full_fixed.log`) |
| 5 | Проба ореола (пиксельный счётчик `#2563EB` вокруг строки дерева) | с `outline`: 878 px точного акцента; без `outline`: 54 px (метка выделения); причина доказана |
| 6 | Проба делегата (`focus_ring` до/после blur) | строка с фокусом ring=241 px, accent=35 px; blur → ring=0, accent_soft-выделение сохранено |
| 7 | `.venv/bin/python experiments/008_dark_theme/capture_dark_theme.py` | rc=0; 5 PNG 1024×768 сохранены с проверкой bool (`all_saved=true`): dark overview/scenarios/forecast/sensitivity + light navigation focus; `checks.json` с размерами и sha256 (`capture_dark_theme.log`) |
| 8 | Проверка изображений | все PNG декодируются 1024×768 RGB32, размеры 94–132 KB, тёмные кадры без светлых областей, на светлом — кольцо фокуса без ореола |
| 9 | PNG-экспорт карточки в двух темах | light: `saved=True`, угол `#FFFFFF`; dark: `saved=True`, угол `#182231` |
| 10 | Настройки | пишут только в изолированный `XDG_CONFIG_HOME`; `~/.config/ValueLab` после полных прогонов отсутствует; первый запуск приложения в чистом HOME даёт `[ui] theme=light` |
| 11 | `python3 scripts/verify_bundle.py` | `Checked 232 immutable source files; errors: 0` |
| 12 | `.venv/bin/python -m compileall -q src scripts tests` | rc=0 |
| 13 | `git diff --check`; `git status` | чисто; коммитов нет, грязный workspace не откатывался |

## Не проверено (не заявляется)

- Интерактивный запуск на реальном мониторе/HiDPI пользователя (только offscreen).
- Пересборка PyInstaller-бинарника с переключателем (`dist/` не пересобран).
- Длительность/токены/quantization исполнения агента — не измерялись (null).

---

## Третий раунд приёмки: независимая перепроверка branch-дефекта (2026-11-12, продолжение в новой сессии)

Предыстория: сессия `ses_e332c7526ffeNoBKC5vH492I79` оборвалась на компакции
контекста («Compaction produced no summary»). Работу не начинали заново:
изучены файлы, грязный workspace и снимки, все ранее принятые правки сохранены.

| # | Команда | Результат |
|---|---|---|
| 14 | `sha256sum experiments/008_dark_theme/screenshots/*.png` до пересъёмки | партия 03:07 зафиксирована отдельно (`recapture_lineage.txt`) |
| 15 | Пиксельный разбор действующих и прежних кадров (`.cache/qa/branch/inspect_shots.py`) | «коробка» с рамкой accent есть только в `before_20261112_focusfix/` (x 6..53, y 114..140 / 465..491); в действующих кадрах в этой полосе 0 пикселей |
| 16 | A/B-проба `probe_branch.py` (та же сборка против QSS с возвращённым `border` у `::item`) | current: `foreign=0` во всех четырёх режимах (light/dark × мышь/клавиатура); with-border: `foreign=166`, из них 32 точных accent — детектор ловит дефект |
| 17 | `LD_LIBRARY_PATH=… FONTCONFIG_FILE=… QT_QPA_PLATFORM=offscreen PYTHONPATH=src .venv/bin/python experiments/008_dark_theme/capture_dark_theme.py` | rc=0; 5 PNG 1024×768; `all_saved/all_decoded/branch_indent_clean/expand_arrows_visible = true`, `violations=[]`; строки без детей: foreign/accent/ring/chromatic = 0; строка с детьми: 28 px нейтральной стрелки (`capture_dark_theme_round3.log`) |
| 18 | `sha256sum -c` новой партии против партии 03:07 | все пять файлов **OK** (побайтово идентичны) — съёмка детерминирована, прежняя правка действительно была в коде |
| 19 | `pytest tests/test_ui_theme_switch.py -q` после усиления регрессии | **27 passed, 8 subtests за 11.06 s** |
| 20 | Мутация: временно вернуть `border: 1px solid $accent; border-radius: 6px` в `#navigation_tree::item` | `6 failed, 4 passed` (все три теста дерева в обеих темах; `accent=493 px`); файл восстановлен из копии, `cmp` — побайтовое совпадение, повторный прогон 27 passed |
| 21 | Строгость на прежних кадрах (`.cache/qa/branch/strictness.py`, счётчики из теста) | `before_20261112_focusfix/`: `foreign=295, accent=53, chromatic=166` (light и dark) против нулей в действующих |
| 22 | `pytest tests/test_ui_theme.py tests/test_ui_theme_switch.py -q` | **49 passed, 8 subtests за 10.93 s** |
| 23 | `LD_LIBRARY_PATH=… QT_QPA_PLATFORM=offscreen PYTHONPATH=src .venv/bin/python -m pytest -q` | **173 passed, 87 subtests, 0 warnings за 59.93 s**, exit 0 (`pytest_full_round3.log`); контрольный повтор того же состояния — **173 passed, 87 subtests за 53.99 s** (`pytest_full_round3_rerun.log`); до правок раунда — 171 passed, 85 subtests за 57.98 s |
| 24 | `.venv/bin/python experiments/008_dark_theme/make_branch_strip_evidence.py` | rc=0, `branch_strip_before_after.png` 690×531 (19 KB) — увеличенные полосы «было/стало» + строка со стрелкой |
| 25 | `python3 scripts/verify_bundle.py`; `compileall -q src scripts tests`; `git diff --check` | 232/0; rc=0; чисто, коммитов нет |
| 26 | `XDG_CONFIG_HOME=.cache/qa/smoke-settings … .venv/bin/python -m value_lab --smoke` и тот же с `--project …` | rc=0 и rc=0 (`source_smoke_round3.log`); `~/.config/ValueLab` не создан — HOME чист |

### Итог раунда

Дефект «пустая скруглённая рамка в branch-отступе» в поставке отсутствует
(код и снимки), замечание ревью отнесено к сохранённой неудачной партии.
Изменений presentation-кода в этом раунде не потребовалось: `ui/theme.py` и
`ui/navigation.py` не менялись (после мутации восстановлены побайтово).
Добавлены: усиленная регрессия на всю полосу строки, тест сохранности стрелок
раскрытия, регрессия на сами PNG, пиксельные самопроверки съёмки и монтаж
«было/стало».
