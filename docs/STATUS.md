# Текущее состояние

Дата обновления: 2026-11-10, поздний вечер (Europe/Moscow). Этап 0.7: все три карточки VL-SA закрыты; есть запускаемая Qt-оболочка. Критический путь — ручной mapping/сверка форм.

## Выполнено в этом рабочем сеансе (2026-11-10, вечер)

- **VL-SA-003 выполнена делегированием** (claude_opus_5_5_fast, принята с первого предъявления): `src/value_lab/ui/main_window.py` (MainWindow с on_open-инъекцией, objectName, честные disabled-заглушки «Сохранить»/«Экспорт…», второй QApplication не создаётся), `ui/app.py` (run c --smoke/VALUE_LAB_SMOKE), `__main__.py`, `tests/test_ui_smoke.py` (7 тестов, skip без PySide6). Это оболочка, не сквозной сценарий; упаковка не проверялась.
- Приёмка ведущим: `QT_QPA_PLATFORM=offscreen PYTHONPATH=src .venv/bin/python -m value_lab --smoke` → exit 0; UI-тесты 7 OK; discover без Qt — 40 OK (7 skipped, домен не требует Qt); pytest 40 passed + 23 subtests; verify_bundle 232/0. Один FAILED при приёмке был ошибкой формы вызова unittest ведущим (без `.py`/точек), не дефектом агента.
- **Разведка книг среза 2022–2024 завершена (ведущий)**: консолидированный P&L есть в XLS всех трёх лет (лист `INCOME_STATEMENT`: 2024-я книга покрывает 2024/2023/2022 — выручка 66517/77794/66608 млн USD, чистый убыток −11829/−2242/−5035). **Полного консолидированного баланса и отчёта о движении денег в XLS-экспортах нет**: именованный лист `BALANCE_SHEET` во всех трёх книгах — ловушка (Note 14/15 о гарантиях); `TABLE21` «Cash Flow Summary» (2024) — MD&A-сводка; `TABLE76`/`TABLE79` — примечания (деривативы, fair value). Обе формы есть в `2024.html` (EDGAR-выгрузка полного 10-K, статические таблицы): «Consolidated Statements of Financial Position» и «Consolidated Statements of Cash Flows». Следствие для DATA_CONTRACT: XLS-экспорт — не полный источник; баланс и cash flow для среза парсить из HTML (без исполнения JS), со сверкой с PDF.

- **VL-SA-002 выполнена делегированием** (claude_opus_5_5_fast, принята с первого предъявления): `src/value_lab/infrastructure/project_store.py` — атомарное JSON-хранилище v1 (валидация до записи; mkstemp → fsync → os.replace → fsync каталога; NaN/Inf отклоняются при load и save; детерминированные байты через sort_keys; только stdlib) и `tests/test_project_store.py` (12 тестов, включая mock сбоя os.replace).
- Приёмка ведущим повторена: unittest 33 OK (21 + 12), pytest 33 passed + 23 subtests, verify_bundle 232/0, изменения только в двух разрешённых файлах. REQUIRED_FIELDS (13) сверены с минимальным корневым объектом `PROJECT_FORMAT.md` — совпадают; расхождение при первом просмотре оказалось ошибкой ревьюера (вложенные поля), не агента.
- **Qt offscreen smoke в текущей среде пройден**: установлены недостающие GUI system libraries (libEGL, libxcb-*) в одноразовой песочнице через apt; `QT_QPA_PLATFORM=offscreen .venv/bin/python scripts/qt_smoke.py` — окно создано, скриншот `experiments/000_bootstrap/qt_smoke_sandbox.png` проверен визуально. Блокеры предыдущей среды (libglib, libpython3.11) здесь не воспроизводятся.
- **VL-SA-003 разблокирована**: оба условия (успешный Qt smoke + принятие VL-SA-002) выполнены; карточка выдается следующей.

## Утренний блок (2026-11-10)

- Проект перенесён в приватный репозиторий GitHub `AnyEconomica` (доступ оркестратора — SSH deploy key только на этот репозиторий). Целостность сверена: `verify_bundle.py` — 232 файла, 0 ошибок; 19 доменных тестов зелёные.
- Среда новой песочницы: Debian, CPython 3.14.8 системный, проектная `.venv` на CPython 3.12 с xlrd 2.0.2 и pytest. GUI system libraries (libglib, X11) присутствуют — блокер Qt из предыдущей среды здесь не воспроизводится; Qt smoke в этой среде ещё не запускался.
- **VL-SA-001 выполнена делегированием** облачному субагенту (claude_opus_5_5_fast): `scripts/profile_boeing_workbooks.py` — структурный профиль книг 2005/2014/2024 без извлечения финансовых данных и без автовыбора консолидированной формы; `tests/test_workbook_profile.py` (2 теста чистых функций); артефакты в `experiments/001_workbook_profile/`.
- Приёмка ведущим повторена независимо: два прогона CLI дают побайтово одинаковые JSON/MD (sha256 совпадают с артефактом субагента); unittest 21 OK (19 доменных + 2 новых); pytest 21 passed + 4 subtests; verify_bundle — 0 ошибок; `data/raw/` и `references/` не изменялись.
- Наблюдения по книгам: 2005 — 139 листов, 2014 — 107, 2024 — 135; у каждой 2 предупреждения xlrd. Кандидаты по ключевым словам: INCOME_STATEMENT (все годы), BALANCE_SHEET..4, CASH_FLOW/2 (2005, 2014); в 2024 явного кандидата cash-flow листа по первым 8 строкам нет — требуется ручной поиск. «Consolidated» в первых 8 строках не найдено нигде — заголовки форм, вероятно, ниже. Дубликаты TABLE1..128, NAME_AND_TITLE..5 и др. перечислены в `summary.md`.

## Проверенные ограничения среды

- Среда 2026-11-08 (Debian 12 / CPython 3.11.2): Qt smoke не прошёл из-за отсутствия `libglib-2.0.so.0`; PyInstaller не дошёл до бинарника из-за отсутствия `libpython3.11.so.1.0`. Лог — `experiments/000_bootstrap/pyinstaller_build.log`. Эта среда больше не используется.
- Среда 2026-11-10 (текущая песочница): CPython 3.14.8 системный, `.venv` на CPython 3.12 (uv); xlrd 2.0.2 и pytest установлены, PySide6 из `requirements.lock` ещё не устанавливался. GUI system libraries в системе есть, но фактический Qt smoke и PyInstaller в этой среде не запускались — до запуска не считать их пройденными.
- Глобальная ОС не изменялась; проектный Dockerfile доступен как запасной вариант runtime.

## Не реализовано

GUI приложения, нормализованный financial dataset, ручная сверка 2005/2014/2024 с PDF, mapping консолидированных форм, canonical observations, сохранение проекта, SES/backtest, equity bridge, экспорт и упакованное приложение. Наличие формул и тестов не означает работающий desktop-сценарий.

## Следующий шаг и критический путь

1. Ведущий: ручной mapping листов 2005/2014/2024 по профилю из `experiments/001_workbook_profile/` и сверка с PDF; затем canonical observation/application DTO.
2. Субагент: VL-SA-002 (JSON store) — карточка готова к выдаче.
3. Ведущий: Qt smoke в текущей среде (PySide6 из `requirements.lock` на CPython 3.12) — до этого VL-SA-003 не выдавать.
4. VL-SA-003 выдавать только после успешного Qt smoke и принятия VL-SA-002.

## Субагент

Первая фактическая делегация выполнена 2026-11-10: VL-SA-001 на облачном субагенте платформы (claude_opus_5_5_fast), принята с первого предъявления. Запись с приёмкой и оценками — `logs/local_subagents.jsonl` по протоколу `LOCAL_SUBAGENT_EVALUATION.md`. Токены и длительность не измерялись — не выдуманы.
