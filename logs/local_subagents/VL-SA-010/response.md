# VL-SA-010 — отчёт исполнителя

## Что реализовано

- **`src/value_lab/ui/navigation.py`** — удалена собственная пунктирная
  отрисовка кольца (`QPen` DashLine, `drawRoundedRect`, `shows_focus`,
  `ITEM_RADIUS`, импорты `QtGui`/`QRectF`/`theme`). `NavigationDelegate`
  сохранён в минимальной форме: только снимает нативный `State_HasFocus` с
  копии option перед `super().paint` — иначе Qt рисует focus-рамку цветом
  выделения (прежний «синий ореол»). Фон `selected` (`accent_soft`, QSS
  `::item:selected`) и StrongFocus/клавиатурная навигация не менялись.
- **`src/value_lab/ui/theme.py`, `src/value_lab/ui/main_window.py`** — только
  комментарии, описывавшие кольцо как действующее поведение (QSS-правила,
  палитра и токены не тронуты; `focus_ring` остался и используется фокусом
  графиков/полей).
- **`tests/test_ui_theme_switch.py`** — регрессии переведены на новый
  контракт без ослабления остальных проверок:
  - `test_branch_indent_stays_clean_for_mouse_and_keyboard` — ring = 0 px
    при мыши И при клавиатурном фокусе (было `ring>100` при фокусе);
    проверка ring в branch-полосе осталась 0; заливка до левого края,
    запрет accent-выделения и чистота отступа — без изменений;
  - `test_navigation_tree_focus_has_no_accent_halo` — у focused строки
    `focus_ring` = 0 px (было `>0`) и добавлен обязательный фон
    `accent_soft`; blurred-проверки без изменений;
  - новый `test_tree_arrow_and_tab_navigation_work_without_ring` —
    StrongFocus, фокус вводится Tab, стрелка вниз двигает текущий пункт,
    Tab уводит фокус; на текущей строке и после ухода фокуса ring = 0,
    фон выделения следует за текущим пунктом;
  - `CapturedScreenshotTest` — независимо от скрипта съёмки пересчитывает
    каждую строку кадра: ring = 0 px и заливка `accent_soft` ≥ 1/3 площади
    строки (именно эта проверка «поймала» устаревшие PNG до пересъёмки);
  - `test_chart_focus_uses_theme_ring_color` (фокус графика) не тронут.
- **`experiments/008_dark_theme/capture_dark_theme.py`** — контракт съёмки
  обновлён (кольца в дереве больше нет): docstring, новые поля строки
  `row_ring_px`/`row_soft_px`, нарушения в `verify_records` (ring≠0 или
  заливка < 1/3 строки ⇒ rc≠0), расширенный `print_shot`.
- **Пересъёмка:** 5 действующих PNG пересняты (все изменились: в прежней
  партии дерево имело фокус на всех кадрах — light_05 ring=238 px,
  dark_01 ring=302 px); повторный прогон побайтово идентичен; sha256
  заменённой партии — в `checks.json.replaced_batch`; прежнее кольцо
  сохранено в `before_20261112_ring/` (+`SHA256SUMS.txt`);
  `before_20261112_focusfix/` не тронут.
- **Review-артефакты:** `focus_ring_before_after.png`
  (новый `make_focus_ring_evidence.py`: было — пунктир, стало — только фон);
  `branch_strip_before_after.png` пересобран под действующую партию.
- **Документация:** ADR-013 (новый, ADR-012 не переписан), новый раздел в
  `STATUS.md`, датированная запись в `PROJECT_HISTORY.md`, строка E028 в
  `EVIDENCE_INDEX.md`, датированная пометка-ссылка в `UI_QA.md` (исторические
  разделы не переписаны).

## Изменённые файлы

`src/value_lab/ui/navigation.py`; комментарии в `src/value_lab/ui/theme.py`
и `src/value_lab/ui/main_window.py`; `tests/test_ui_theme_switch.py`;
`experiments/008_dark_theme/{capture_dark_theme.py,checks.json,screenshots/*.png (5),
make_focus_ring_evidence.py,focus_ring_before_after.png,
branch_strip_before_after.png,before_20261112_ring/*}`;
`docs/{DECISIONS.md,STATUS.md,PROJECT_HISTORY.md,EVIDENCE_INDEX.md,UI_QA.md}`;
логи в `logs/local_subagents/VL-SA-010/`. Общий `logs/local_subagents.jsonl`
не трогал. Коммиты не делал.

## Ограничения

- Проверки выполнены на Linux offscreen; интерактивный запуск на хосте
  (реальный фокус Tab/стрелок под глазами) и пересборка `dist/`-бинарника
  не выполнялись — требуется подтверждение ведущего на хосте.
