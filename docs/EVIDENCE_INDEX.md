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

Добавляй результат каждой значимой проверки: утверждение → команда/метод → файл → версия входов/кода → ограничения. Для графиков сохраняй таблицу исходных чисел. Скриншот интерфейса не доказывает правильность расчёта.
