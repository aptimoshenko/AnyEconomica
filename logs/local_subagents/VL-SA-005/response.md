# Ответ субагента VL-SA-005

VL-SA-005 выполнено.
Файлы: `src/value_lab/ui/main_window.py` (`QStackedWidget`, 5 вкладок, API: `load_workspace`, `import_boeing_corpus_action`, `open_project_file`, `save_project_file`, `export_bundle`, `recalculate`, `inspect_observation`, `update_scenario_driver`), `src/value_lab/ui/app.py` (`--project`, `--import-boeing`, `--smoke`, `QFileDialog` для открытия/сохранения/экспорта), `scripts/capture_ui_screenshots.py`, `tests/test_end_to_end_workflow.py`, 5 PNG в `experiments/003_full_pipeline/screenshots/` (`1400x900`, проверены визуально вкладки 1 и 3).
Результаты: `unittest discover` (`offscreen`) — 55 тестов, OK, старые тесты `test_ui_smoke` проходят; `verify_bundle.py` — `Checked 232 immutable source files; errors: 0`. `data/raw` и `references` не менялись.
Допущения: при смене WACC/налога в верхней панели сценарии сдвигаются на разницу WACC (и получают новый `tax_rate`), допущения пересоздаются по умолчанию; формул в UI нет, всё идёт через `build_workspace_state`. Графики на вкладке 5 рисуются отдельно в Qt-холсте (не через `export_charts_png`). Замечание: заголовок проекта в верхней панели может обрезаться при узком окне.
