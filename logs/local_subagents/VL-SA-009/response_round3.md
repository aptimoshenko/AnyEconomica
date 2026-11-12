# VL-SA-009 — отчёт третьего раунда (продолжение в новой сессии)

Сессия `ses_e332c7526ffeNoBKC5vH492I79` оборвалась на компакции контекста
(«Compaction produced no summary»). Продолжение — `ses_e323ab835ffeVhgKYBgI7JRgET`.
Работу не начинали заново: принятое (тема, делегат, идемпотентный `apply_theme`)
сохранено без откатов, изменён только слой доказательств и проверок.

## Что проверено независимо (главное)

Замечание ведущего — «пустой скруглённый прямоугольник с синей рамкой слева от
выбранного узла, x≈6..53, в `screenshots/light_05_navigation_focus_1024x768.png`
и `screenshots/dark_03_forecast_1024x768.png`» — **не воспроизводится в текущем
коде и в действующих снимках**:

| Объект | Полоса `x 6..53` (branch-отступ выбранной строки) |
|---|---|
| `before_20261112_focusfix/light_05…` | foreign=295 px, accent=53 px, chromatic=166 px — коробка есть |
| `before_20261112_focusfix/dark_03…` | foreign=295 px, accent=53 px, chromatic=166 px — коробка есть |
| `screenshots/*` (действующие, обе темы) | foreign=0, accent=0, ring=0, chromatic=0 |
| текущий код, прогон в Qt (light/dark × мышь/клавиатура) | foreign=0 во всех четырёх режимах |

Причина подмены: `before_20261112_focusfix/checks.json` перечисляет пути
`experiments/008_dark_theme/screenshots/*`, поэтому «неудачная» партия читается
как действующая. Побочное подтверждение: пересъёмка дала **побайтово те же**
пять PNG (`sha256 -c` → OK), значит предыдущая правка была и в коде, и в кадрах,
и рендер детерминирован.

Диагноз природы дефекта (для справки, он закрыт в прошлом раунде): `border`
любого правила `::item` Qt переносит на cell-подобласти ветки, поэтому у
`#navigation_tree::item`/`QTreeView::item` рамки нет; правила `::branch` не
вводятся; кольцо фокуса рисует `NavigationDelegate`. Presentation-код в этом
раунде **не менялся** (`theme.py` и `navigation.py` побайтово совпадают с
состоянием до пробы после мутационного теста).

## Что сделано (presentation only: tests / experiments / docs)

1. **`tests/test_ui_theme_switch.py`** — прежняя эвристическая проверка полосы
   заменена строгой и расширена:
   - `_strip_report/_row_pixels/_band_left_edge/_pixel_mix`: в полосе
     `x ∈ [0, visualItemRect.left)` разрешены только `surface`, `accent_soft` и
     их смеси (допуск 6); `accent`/`focus_ring` (допуск 3) — 0 px; насыщенность
     `max−min > 60` — 0 px (у рамки дефекта 134…198, у нейтральной стрелки ≤36);
   - `test_branch_indent_stays_clean_for_mouse_and_keyboard` — вся полоса
     строки на всю ширину viewport: отступ пуст, заливка доходит до левого края,
     второго accent-выделения нет, кольцо `focus_ring` только при фокусе; мышь и
     клавиатура, обе темы;
   - `test_branch_indent_keeps_expand_arrows` — у строки с детьми в отступе
     обязана остаться нейтральная стрелка раскрытия и не должно быть заливки;
   - `CapturedScreenshotTest` — регрессия на сами закоммиченные PNG: sha256
     кадров сверяется с `checks.json`, кадры декодируются 1024×768, полоса
     отступа пересчитывается независимым классификатором.
2. **`experiments/008_dark_theme/capture_dark_theme.py`** — съёмка сама себе
   проверка: bool у `QPixmap.save`, обратное декодирование `QImage`, геометрия и
   пиксельные счётчики branch-полосы каждого кадра, флаги `all_decoded`,
   `branch_indent_clean`, `expand_arrows_visible`, `violations`, `replaced_batch`
   (sha256 заменённой партии), ненулевой код возврата при любом нарушении.
3. **`experiments/008_dark_theme/make_branch_strip_evidence.py`** — монтаж
   `branch_strip_before_after.png` (увеличенные полосы «было/стало» для светлой
   и тёмной навигации + строка со стрелкой). Только PySide6, новых зависимостей нет.
4. **Документация:** `docs/UI_QA.md` (правила полосы + фактические прогоны),
   `docs/STATUS.md` (итог третьего раунда, свежие времена), `docs/PROJECT_HISTORY.md`
   (отдельный пункт третьего раунда, неудачные партии и сбой компакции),
   `docs/EVIDENCE_INDEX.md` (E025/E026 обновлены, добавлен E027), README —
   отсылка к воспроизводимой съёмке.

## Изменённые файлы

- `tests/test_ui_theme_switch.py`
- `experiments/008_dark_theme/capture_dark_theme.py`
- `experiments/008_dark_theme/make_branch_strip_evidence.py` (новый)
- `experiments/008_dark_theme/checks.json`, `screenshots/*.png` (пересняты,
  побайтово совпали с предыдущей партией),
  `branch_strip_before_after.png` (новый)
- `docs/UI_QA.md`, `docs/STATUS.md`, `docs/PROJECT_HISTORY.md`,
  `docs/EVIDENCE_INDEX.md`, `README.md`
- `logs/local_subagents/VL-SA-009/{verification.md,response_round3.md,
  capture_dark_theme_round3.log,pytest_full_round3.log,source_smoke_round3.log,
  recapture_lineage.txt}`, `logs/local_subagents.jsonl` (1 запись VL-SA-009)

Не трогались: `src/` (presentation-код не потребовал изменений), application/
domain, `data/raw/`, `references/`, старые `experiments/001…007`, зависимости,
конфигурация модели, настройки ОС, git (коммитов нет).

## Проверки (подробности — verification.md, строки 14…26)

- полная выборка: **173 passed, 87 subtests, 0 warnings за 59.93 s** (rc 0);
  контрольный повтор того же состояния — **53.99 s** (`pytest_full_round3_rerun.log`);
- theme-пара: **49 passed, 8 subtests за 10.93 s**; switch-файл: 27 + 8 subtests;
- съёмка: rc 0, `all_saved/all_decoded/branch_indent_clean/expand_arrows_visible
  = true`, `violations = []`; `sha256 -c` новой партии против предыдущей — OK;
- мутация (возврат `border` у `::item`): **6 failed** в обеих темах →
  регрессия действительно ловит дефект; `cmp` подтверждает побайтовое
  восстановление `theme.py`;
- `verify_bundle` 232/0; `compileall` rc 0; `git diff --check` чисто;
  source smoke rc 0 (`--smoke` и `--smoke --project`), HOME не загрязнён.

## Не проверено (не заявляется)

- Интерактив на реальном мониторе пользователя (мышь, HiDPI, живое переключение
  темы) — только offscreen-рендер в контейнере.
- PyInstaller-бинарник не пересобран: в `dist/` лежит старая сборка без
  переключателя темы и без этого исправления.
