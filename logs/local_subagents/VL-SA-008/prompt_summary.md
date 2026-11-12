# VL-SA-008 — постановка (кратко)

- Исполнитель: subbuild-агент (lemonade/Qwen3.8-Flash-Next-GGUF), запись задачи — @ui-ux-pro-max.
- Роль: единственный активный subbuild; ведущий только оркестрирует/принимает.
- Цель: экономно завершить ВСЕ оставшиеся обязательные этапы визуальной переработки
  Value Lab (native desktop Qt), не ослабляя финансовые защитные правила ведущего
  (as-of train ≤ cutoff, независимый as_of backtest в GUI, MASE N/A при нулевом
  масштабе окна, без сжатия gaps, без подмены отрицательных IC, без fallback
  Boeing-значений при пустых входах).
- Обязательные пункты: 1) фактический интеграционный прогон; 2) пустой/неполный
  датасет во всех маршрутах + regression Qt; 3) визуальная проверка конструктора
  (overflow, 1400×900 и 1024×768, опционально QT_SCALE_FACTOR=1.5 smoke);
  4) HTML+MD отчёт из Инструменты → Экспорт (PNG, отсутствие script-инъекции,
  совпадение CSV/ChartSpec, допущения/источники/TV/DCF/EP/формулы, без preview);
  5) явное обозначение границы `max(0)` для необязательных требований моста и
  флага `capitalize_rd` (формулы не менять); 6) прогон
  `scripts/validate_visual_completion.py --report` в experiments/007_visual_completion;
  7) verify_bundle, git diff --check, compileall, pip check, source smoke,
  PyInstaller + бинарный smoke (с runtime и без LD_LIBRARY_PATH);
  8) документация и логи без выдуманных измерений.
- Границы изменений: `src/value_lab/ui/*`, `application/{visuals.py,visual_report.py,scenario_tools.py}`
  только presentation/integration, тесты, скрипты валидации/скриншотов, документация,
  experiments/007, logs VL-SA-008. Не трогать raw/references/MANIFEST, domain,
  services.py, opencode-конфиги; не коммитить; общих jsonl-журналов не касаться.
- Дополнительная граница от ведущего (в ходе работы): поддерживаемая UI политика
  IC — `boeing_ic_operating_v1`; `capitalize_rd=True` не реализует капитализацию
  R&D и не трактуется как полная EVA; ручные нетипичные политики не обещают
  методической верификации. Достаточна явная presentation-граница с тестом.
