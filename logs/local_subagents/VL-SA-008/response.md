# VL-SA-008 — отчёт исполнителя

## Реализовано

- `application/visuals.py`: `OPTIONAL_CLAIM_SIMPLIFICATION`, `bridge_claim_notes()`,
  `policy_support_notes()`, `SUPPORTED_POLICY_ID`; примечание упрощения добавлено в
  подпись `bridge_chart`. Presentation-only, формулы не менялись.
- `application/visual_report.py`: неподдерживаемый `cmap.set_bad` →
  `with_extremes(bad=...)` (убран единственный warning прогона); в «Ограничения
  показателей» добавлены упрощение моста + факт-строки NCI/пенсионных; в «Методику»
  — границы политики IC (`Граница политики: …`).
- `ui/valuation_page.py`: в сводке режима «мост» — статическое примечание упрощения
  и динамические строки по фактическим наблюдениям базового года.
- `ui/main_window.py`: `ic_policy_label` показывает границы политики (нереализованный
  `capitalize_rd`, неверифицированная нестандартная политика); tooltip строки
  «Пенсионные и прочие обязательства (−)» сводки — текст упрощения + факт-строки.
- `scripts/validate_visual_completion.py`: `--empty-smoke` (пустой проект по
  маршрутам + отчёт с причиной) и `notes_sources.json` (provenance NCI/пенсионных
  базового года + тексты примечаний).
- Тесты: 6 новых Qt- regressions в `tests/test_completed_workflows.py` (пустой
  проект по 17 маршрутам + отчёт; неполный датасет без fallback Boeing; отсутствие
  горизонтального overflow 1400×900/1024×768 с min 410/250; round-trip правки
  конструктора; раскрытие `capitalize_rd`; видимость упрощения моста) и 4 в
  `tests/test_visual_contracts.py` (примечания в HTML/MD отчёта, поведение
  `policy_support_notes`, факт-строки NCI).

## Фактические проверки (подробно в verification.md и experiments/007_visual_completion/checks.json)

- pytest: **146 passed, 79 subtests, 0 warnings** (после 136+60 до этой работы).
- `validate_visual_completion.py --report --empty-smoke`: 16 скриншотов,
  перегнанный `boeing_visual_v030.valuelab.json`, отчёт 69 файлов; внешняя сверка:
  63/63 img, 0 расхождений CSV↔ChartSpec из 122 серий, 0 `<script>`, 20 vintages,
  104 fold, режимы {as_of}; MD-экспорт тоже сверен (11/11 img).
- Конструктор визуально: горизонтального скроллбара нет (hbar max 0 на обеих
  ширинах), checkbox короткий, min высоты не понижены; QT_SCALE_FACTOR=1.5 smoke OK.
- verify_bundle 232/0; git diff --check чисто; compileall rc=0; pip check чисто;
  source smoke rc=0; PyInstaller rc=0; binary smoke rc=0 с runtime, rc=1
  (`ImportError: libGL.so.1`) без `LD_LIBRARY_PATH`.

## Не сделано / честно вне объёма

- Тёмная тема, pan/zoom, Chernoff, Windows/macOS, интерактив и реальный HiDPI на
  хосте; общий `logs/local_subagents.jsonl` не трогался (по указанию ведущего).
- Формула `max(0)` моста и классификация не изменялись — решение за ведущим;
  добавлено только раскрытие.
- `.venv312` на хосте пользователя не проверялась; замеры этого среза выполнены
  на `.venv` (Python 3.11.2).

## Изменённые/созданные файлы

src/value_lab/application/{visuals.py, visual_report.py};
src/value_lab/ui/{main_window.py, valuation_page.py};
tests/{test_completed_workflows.py, test_visual_contracts.py};
scripts/validate_visual_completion.py;
README.md; docs/{STATUS.md, PROJECT_HISTORY.md, DECISIONS.md, EVIDENCE_INDEX.md,
UI_DESIGN.md, ENVIRONMENT.md};
experiments/007_visual_completion/* (screenshots, report.html, report_assets,
bundle, boeing_visual_v030.valuelab.json, notes_sources.json, input_versions.json,
checks.json, pytest.log, validation_run.log, qt_scale_1_5_smoke.log,
pyinstaller_build.log, binary_smoke.log, binary_smoke_without_ld_path.log,
source_smoke.log, empty/report.html);
logs/local_subagents/VL-SA-008/*.
