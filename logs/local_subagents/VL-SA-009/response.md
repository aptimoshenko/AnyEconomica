# VL-SA-009 — отчёт исполнителя

## Реализовано

- **Ореол устранён по доказанной причине.** Попиксельная проба показала:
  `#navigation_tree:focus { outline: 2px solid $accent; }` — Qt 6 рисует
  `outline` для item-view вокруг текущей строки (878 px точного `#2563EB`
  вокруг строки; без `outline` — 54 px легитимной левой метки выделения).
  Все `outline`-объявления удалены из QSS (осталось только `outline: none`).
  Точку клавиатурного ввода рисует новый `NavigationDelegate`
  (`ui/navigation.py`): спокойный пунктир 1 px токена `focus_ring` при
  `State_HasFocus | State_Active`; QSS-псевдосостояние `::item:focused` в
  PySide6 6.8.3 к строкам не применяется (проба: 0 px). Фокус панели —
  акцентная граница виджета (`#navigation_tree:focus`,
  `QTreeView/QTableView/QListView:focus`, поля/кнопки).
- **`ui/theme.py` — дизайн-система двух тем:** `LIGHT_COLORS`/`DARK_COLORS`
  (одинаковый набор семантических ключей; тёмная собрана независимо, не
  инвертированием), `COLORS is LIGHT_COLORS` (совместимость),
  `build_stylesheet(name=None)`, `apply_theme(app, name=None)` (первый запуск
  материализует светлую тему как явное предпочтение), `set_theme`,
  `current_theme`, `colors`, `contrast_ratio`, `series_paint_color`,
  `heatmap_cell_color`, `load_preference/has_preference/save_preference`.
  Предпочтение — `QSettings("ValueLab","ValueLab")`, ключ `ui/theme`;
  в `.valuelab.json` не попадает.
- **Немедленная перерисовка открытого окна:** палитра + QSS + обход
  `QWidget.update(widget)` (`_repaint_all`); смена палитры сама по себе
  paintEvent не вызывает (проверено пробой: 0 событий).
- **`ui/main_window.py`:** меню «Вид → Тема → Светлая/Тёмная» (эксклюзивная
  `QActionGroup`), `set_ui_theme`, `changeEvent`/`_refresh_themed_text`
  (inline-спан `warning` в `ic_policy_label` перекрашивается), делегат навигации,
  inline `color:#a33` заменён QSS-правилом `#valuation_warning`.
- **QPainter-графики и PNG:** `trend_chart.py`, `visual_charts.py`,
  `financial_analysis.py` — все жёсткие светлые цвета заменены токенами;
  PNG-экспорт заполняет `canvas` и рисует `text`; цвета серий адаптируются
  только в тёмной теме (осветление до ≥4.5:1 с сохранением тона), ChartSpec не
  меняется; светлый heatmap побайтово равен `application.visuals.heatmap_color`.
  Статический отчёт (Matplotlib/HTML) остаётся светлым — сознательное
  методическое решение, а не незакрытая задача.
- **Исправление приёмки (производительность):** повторный `apply_theme` не
  переустанавливает стиль/шрифт/QSS при уже применённой теме. Первопричина:
  после `setStyleSheet` `app.style()` — `QStyleSheetStyle` (обёртка), и
  наивная проверка `className() != "QFusionStyle"` заставляла каждый раз
  переустанавливать Fusion с переполировкой всех виджетов (полный pytest не
  завершался: timeout 120 s и 360 s, faulthandler на `app.setStyleSheet`).
  Закрытые `close()` тестовые MainWindow перестали накапливаться:
  `deleteLater` + доставка `DeferredDelete`
  (`conftest.drain_deferred_deletions`) в tearDown всех Qt-наборов. Сценарии
  тестов не ослаблены и не удалены.
- **Доказательства-снимки:** `experiments/008_dark_theme/capture_dark_theme.py`
  (воспроизводимый, изолирует настройки, сохраняет с проверкой `bool` и
  пишет `checks.json`) + 5 PNG 1024×768: тёмные overview/scenarios/
  forecast/sensitivity и светлая навигация с кольцом фокуса без ореола.
- **Тесты:** `tests/test_ui_theme_switch.py` — 24 теста + 4 subtest
  (контракт токенов/контрастов, QSS без outline и внешних ресурсов,
  перерисовка того же виджета от действия меню, сохранение состояния при
  двойном переключении, диалог/таблица/combo/всплывающий список, PNG двух тем,
  все маршруты в тёмной теме <2% светлых пикселей, фокус дерева без ореола,
  предпочтение и первый запуск, 0 предупреждений разбора QSS).
  `tests/conftest.py` — изоляция настроек прогона через `XDG_CONFIG_HOME`
  (autouse-очистка предпочтения) и `drain_deferred_deletions`.
- **Документация:** `docs/UI_QA.md`, абзац о теме в README, ADR-012 в
  `docs/DECISIONS.md`, E025/E026 в `docs/EVIDENCE_INDEX.md`, секция в
  `docs/STATUS.md`, датированная запись в `docs/PROJECT_HISTORY.md`
  (с неудачной попыткой приёмки).

## Проверено (детали в verification.md)

- Полная выборка: **170 passed, 83 subtests, 0 warnings за 56.45 s**
  (baseline до среза — 146+79; с деградацией — 499.83 s и тайм-ауты приёмки).
- Theme-пара `test_ui_theme.py + test_ui_theme_switch.py`: **46 passed,
  4 subtests за 9.69 s** (было 84.73 s только за switch-файл).
- Пробы: ring=241 px / accent=35 px на сфокусированной строке; blur → ring=0,
  выделение сохранено; PNG-угол `#FFFFFF`/`#182231`; снимки 008:
  `all_saved=true`, 94–132 KB, декодируются 1024×768.
- verify_bundle 232/0; compileall rc=0; source smoke rc=0; `git diff --check`
  чисто; коммитов нет; `~/.config/ValueLab` после полных прогонов отсутствует
  (изоляция настроек работает; мусор от прежних проб из HOME удалён).

## Вне объёма / честно не заявляется

- Интерактив на хосте (мышь, живой HiDPI) — только offscreen.
- PyInstaller-бинарник `dist/` **не пересобран** (в нём нет переключателя).
- `logs/local_subagents.jsonl` не трогался (по указанию ведущего — до принятия).

## Изменённые/созданные файлы

src/value_lab/ui/{theme.py, navigation.py, main_window.py, trend_chart.py,
visual_charts.py, financial_analysis.py}; tests/{test_ui_theme_switch.py,
conftest.py, test_visual_workspace.py, test_completed_workflows.py,
test_ui_smoke.py, test_end_to_end_workflow.py} (освобождение окон в tearDown);
experiments/008_dark_theme/{capture_dark_theme.py, screenshots/*.png,
checks.json}; README.md; docs/{UI_QA.md, DECISIONS.md, EVIDENCE_INDEX.md,
STATUS.md, PROJECT_HISTORY.md}; logs/local_subagents/VL-SA-009/*.

## Измерения модели

- model_id: `Qwen3.8-Flash-Next-GGUF` (lemonade)
- backend/quantization: null (не измерено)
- duration/tokens: null (не измерялись)
- оценка качества: выставляется ведущим после проверки
