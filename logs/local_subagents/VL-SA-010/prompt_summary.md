# VL-SA-010 — постановка (кратко)

- Исполнитель: subbuild-агент (lemonade/Qwen3.8-Flash-Next-GGUF).
- Постановка пользователя (узкая, только локальная правка): «убери пунктирную
  обводку пункта в дереве, достаточно просто подсветить фон этого пункта».
- Обязательное поведение: `NavigationDelegate` снимает нативный
  `State_HasFocus` с копии option (сохранить!), собственную пунктирную
  отрисовку убрать; фон `selected` и StrongFocus/клавиатурную навигацию
  сохранить; фокус графиков/полей и тему в целом не менять.
- Тесты: обновить актуальные регрессии `tests/test_ui_theme_switch.py`
  (у focused и blurred строк не бывает ring-пикселей; selected фон есть;
  стрелки/Tab работают; другие проверки не ослаблять). Проверить capture
  скрипт 008 и screenshot-тесты, ожидающие ring: обновить контракт и
  переснять 5 существующих текущих PNG, если необходимо для тестов; старые
  before-партии не переписывать.
- Документация: не переписывать исторический ADR-012; добавить короткий
  новый ADR-013 (решение пользователя); `STATUS.md` / `PROJECT_HISTORY.md` /
  `EVIDENCE_INDEX.md` с датой 2026-11-12.
- Запреты: ничего в application/domain/deps; настройки ОС и модели не менять;
  git commit не делать; общий `logs/local_subagents.jsonl` пока НЕ трогать.
- Проверки: полный pytest c baseline 173 passed + 87 subtests (env:
  `LD_LIBRARY_PATH=.cache/qt-runtime/...`, `FONTCONFIG_FILE`,
  `QT_QPA_PLATFORM=offscreen`, `PYTHONPATH=src`); diffcheck; скриншот
  светлого узла для review; редизайн не устраивать. Логи 010
  (prompt/summary/response/verification) сохранить здесь.
