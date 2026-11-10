# Индекс доказательств

| ID | Утверждение | Артефакт | Статус |
|---|---|---|---|
| E001 | В корпусе 20 открываемых Excel-книг | workbook_inventory.json, DATA_AUDIT.md | Проверено чтение, не содержание |
| E002 | Исходные байты и литература проверяемы | ../MANIFEST.sha256, ../references/download_manifest.json | Контроль комплектности |
| E003 | Приложение реализовано | — | Не выполнено |
| E004 | Прогноз превосходит baseline | — | Не проверено; не заявлять |
| E005 | Синтетические эталоны A–G и крайние случаи реализованы | ../tests/, ../experiments/000_bootstrap/checks.json | 19 unittest; pytest 19 + 4 subtests; не данные Boeing |
| E006 | Выбранный стек и архитектурные границы зафиксированы | DECISIONS.md, ARCHITECTURE.md, ../pyproject.toml, ../requirements.lock | Qt/packaging ещё не прошли runtime smoke |
| E007 | Пакеты Python устанавливаются в проектную среду | ENVIRONMENT.md, ../requirements.lock | Первая загрузка Qt неуспешна; повтор без кэша успешен |
| E008 | Qt runtime и PyInstaller проверены фактически | ENVIRONMENT.md, ../experiments/000_bootstrap/pyinstaller_build.log | Оба smoke неуспешны: system libglib и libpython3.11 отсутствуют |
| E009 | XLS повторно читаются после настройки среды | ../experiments/000_bootstrap/workbook_inventory_recheck.log | 20/20, warnings у всех; содержание не сверено |
| E010 | Методика выборочно сверена с первоисточниками | LITERATURE_REVIEW.md, MATH_IMPLEMENTATION.md | Только выбранные страницы S1/S3/S4 и разделы S5/S6 |
| E011 | Подготовлена проверяемая очередь делегирования | orchestration/READY_TASKS.md | Карточки готовы; фактических вызовов и доступности модели нет |
| E012 | Структурный профиль книг 2005/2014/2024 получен без извлечения финансовых данных | ../experiments/001_workbook_profile/workbook_profile.json, ../experiments/001_workbook_profile/summary.md | CLI дважды, sha256 побайтово совпадают; 21 unittest; это НЕ выбор консолидированных форм и НЕ сверка с PDF |
| E013 | Первая делегация субагенту выполнена и принята | ../logs/local_subagents.jsonl | VL-SA-001, claude_opus_5_5_fast, принята с первого предъявления; токены/длительность не измерялись |
| E014 | Атомарное JSON-хранилище v1 реализовано и протестировано | ../src/value_lab/infrastructure/project_store.py, ../tests/test_project_store.py | 33 unittest; pytest 33 passed + 23 subtests; контракт PROJECT_FORMAT.md; защиты от параллельной записи нет (по спецификации) |
| E015 | Qt offscreen smoke пройден в песочнице 2026-11-10 | ../experiments/000_bootstrap/qt_smoke_sandbox.png, ENVIRONMENT.md | Окно создано, exit 0; offscreen не доказывает HiDPI и платформенные диалоги |
| E016 | Русская Qt-оболочка Value Lab запускается | ../src/value_lab/ui/main_window.py, ../tests/test_ui_smoke.py | offscreen exit 0; 7 UI-тестов; 40 unittest (7 skipped без Qt); это shell, не сквозной сценарий; упаковка не проверена |
| E017 | Консолидированный отчёт о прибылях/убытках Boeing 2022–2024 найден в XLS 2024 | data/raw/boeing/…/2024/2024.xls, лист INCOME_STATEMENT | Разведка ведущим, сверка с PDF 10-K ещё не выполнена; BALANCE_SHEET в этой книге — Note 15, не баланс |

Добавляй результат каждой значимой проверки: утверждение → команда/метод → файл → версия входов/кода → ограничения. Для графиков сохраняй таблицу исходных чисел. Скриншот интерфейса не доказывает правильность расчёта.
