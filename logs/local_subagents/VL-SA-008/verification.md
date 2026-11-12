# VL-SA-008 — verification (фактические команды и результаты)

Среда: контейнер Linux x86_64, `.venv` (CPython 3.11.2 — `.venv/bin/python --version`,
подтверждено pyinstaller_build.log и `report_assets/metadata.json`;
PySide6-Essentials 6.8.3),
`QT_QPA_PLATFORM=offscreen`, Qt runtime из `.cache/qt-runtime` через
`LD_LIBRARY_PATH`/`FONTCONFIG_FILE`. Все числа ниже — из фактических прогонов
(логи в `experiments/007_visual_completion/`).

| # | Команда | Результат |
|---|---|---|
| 1 | `PYTHONPATH=src .venv/bin/python -m pytest -q` (после всех правок) | **146 passed, 79 subtests, 0 warnings** (`pytest.log`; до работы: 136+60, 4 warning PendingDeprecation `set_bad`) |
| 2 | `.venv/bin/python scripts/validate_visual_completion.py --report --empty-smoke` | rc=0; «HTML report files: 69», «Bundle files: 74», empty smoke {routes: 6, report_contains_reason: true}; 16 PNG скриншотов (`validation_run.log`) |
| 3 | Внешняя сверка отчёта (`/tmp/report_check.py`, воспроизведена в checks.json) | 63/63 `<img>` ссылок существуют; CSV↔charts.json: 122 серии, 0 расхождений; `<script>`/`onerror`/`javascript:` отсутствуют; формулы (NOPAT=…, MASE=…) и источники (Ивашковская, Damodaran) в приложении; metadata: python/matplotlib версии, code_version 0.3.0, origin 0.2.0, backtest_history_mode as_of; observations 1969 / 20 vintage; folds 104, режимы {as_of} |
| 4 | MD-экспорт (sections=scenarios, рекурсия сверки) | 11/11 img существуют; примечание упрощения и «Граница политики…» присутствуют |
| 5 | Пробы layout (`/tmp/overflow_probe2.py` + regression-тест) | горизонтальный scrollbar формы: max=0 на 1400×900 и 1024×768; checkbox «Терминальная стоимость (TV)» 228 px < 300 px; card min 410 / canvas min 250 сохранены; окно фактически 1400×900 и 1024×768 |
| 6 | `QT_SCALE_FACTOR=1.5` smoke (offscreen) | OK, devicePixelRatio 1.5, overflow 0 (`qt_scale_1_5_smoke.log`); реальным HiDPI не является |
| 7 | Пустой/неполный датасет в MainWindow | все 17 маршрутов без исключений; причина «Нет доступного базового года…»; неполный (только revenue) перечисляет Net PPE/NWC/IC, 66517 отсутствует; отчёты rc=0 с причиной (тесты + `screenshots/empty_scenarios_1400.png`) |
| 8 | `python3 scripts/verify_bundle.py` | `Checked 232 immutable source files; errors: 0` |
| 9 | `git diff --check` / `.venv/bin/python -m compileall -q src scripts tests` / `.venv/bin/python -m pip check` | чисто / rc=0 / `No broken requirements found` |
| 10 | Source smoke: `.venv/bin/python -m value_lab --project experiments/007_visual_completion/boeing_visual_v030.valuelab.json --smoke` | rc=0, 0 traceback (`source_smoke.log`) |
| 11 | PyInstaller `--onedir --windowed --name value-lab-complete` (.cache/complete-build/spec) | rc=0 (`pyinstaller_build.log`) |
| 12 | Бинарник `.cache/complete-smoke/...` без PYTHONPATH, **с** LD_LIBRARY_PATH sysroot | rc=0, 0 traceback (`binary_smoke.log`) |
| 13 | Тот же бинарник **без** LD_LIBRARY_PATH | rc=1, `ImportError: libGL.so.1` (`binary_smoke_without_ld_path.log`) — ограничение контейнера; автономная ОС не заявляется |
| 14 | Границы политики/моста | проба: NCI 2024 = −6 → строка «в мосте принято 0»; capitalize_rd=True → «не реализован … не полная EVA» + «методическая верификация не выполнялась»; дефолтная политика — тихо; `notes_sources.json` с provenance |

## Не проверено (не заявляется)

- Интерактивный запуск на реальном мониторе/HiDPI пользователя; тёмная тема;
  Windows/macOS сборки; реальная мышь/диалоги файлового выбора.
- `.venv312` на хосте пользователя не проверялась; замеры относятся к `.venv`
  (Python 3.11.2).
- Финансовая классификация `max(0)` — оставлена как есть по решению ведущего,
  проверено только раскрытие в UI/отчёте.
