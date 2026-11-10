# AnyEconomica — стартовый репозиторий

Десктопный инструмент экономиста для комплексной диагностики, прогнозирования и сценарного управления стоимостью компании. Эксперимент: Boeing, 2005–2024. Концептуальная основа — И. В. Ивашковская, «Управление стоимостью компании: вызовы российскому менеджменту» (2004).

## Начало работы
1. Открой эту папку как рабочий каталог coding-агента.
2. Передай агенту полный текст `START_PROMPT.md`. Постоянные правила находятся в `AGENTS.md`.
3. Агент изучает задание и данные, сам выбирает архитектуру, записывает решение и приступает к реализации первого сквозного сценария.
4. Предварительный стек: Python + PySide6 (Qt Widgets), pandas/NumPy, matplotlib, SQLite/JSON. Это предложение, не обязательная архитектура.

Это подготовленный комплект, **не готовое приложение**. Реализован независимый расчётный домен с синтетическими тестами; GUI, импорт финансовых строк, сохранение проекта и упаковка ещё не реализованы. Скрипты проверяют комплект, инвентаризируют XLS и выполняют Qt smoke после настройки system libraries.

## Навигация
- `docs/PRODUCT_BRIEF.md` — цель, границы, пользовательский сценарий.
- `docs/WORK_PLAN.md` — этапы и критерии завершения.
- `docs/MATH_SPEC.md` — соглашения, формулы, ошибки применения.
- `docs/DATA_CONTRACT.md` — происхождение данных, версии и правила импорта.
- `docs/ACCEPTANCE.md` — воспроизводимая приёмка.
- `docs/STACK_OPTIONS.md` — варианты стека без навязывания архитектуры.
- `docs/PROJECT_HISTORY.md`, `docs/STATUS.md`, `docs/DECISIONS.md` — история и текущее состояние.
- `docs/ARCHITECTURE.md`, `docs/PROJECT_FORMAT.md` — границы слоёв и хранение.
- `docs/MATH_IMPLEMENTATION.md`, `docs/LITERATURE_REVIEW.md` — реализованная математика и источники.
- `docs/ENVIRONMENT.md` — фактические версии, команды и блокеры runtime.
- `docs/orchestration/READY_TASKS.md` — готовые задания будущему локальному субагенту.
- `docs/REPORT_OUTLINE.md`, `docs/EVIDENCE_INDEX.md` — материал для доклада и презентации.
- `docs/LOCAL_SUBAGENT_EVALUATION.md`, `logs/local_subagents.jsonl` — протокол оценки локального агента.
- `references/README.md` — порядок чтения литературы и ссылки.
- `data/raw/boeing/` — весь исходный архив Boeing в распакованном виде, без изменений файлов.
- `references/user/` — все остальные прикреплённые материалы.
- `references/downloaded/` — загруженные первоисточники.
- `docs/workbook_inventory.json`, `docs/DATA_AUDIT.md` — предварительная инвентаризация.
- `data/examples/scenarios_demo.json` — явно синтетические настройки, не оценка Boeing.

## Проверка комплекта
```bash
python3 scripts/verify_bundle.py
```
Настройка изолированной среды и повторная инвентаризация:
```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.lock
.venv/bin/python scripts/inspect_workbooks.py
```
Проверка расчётного ядра (не требует Qt):
```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
.venv/bin/python -m pytest -q
```
Фактические версии и системные блокеры Qt/PyInstaller перечислены в `docs/ENVIRONMENT.md`. Команды запуска приложения пока нет: работающий GUI ещё не создан; `scripts/qt_smoke.py` проверяет только среду и в текущем контейнере останавливается на отсутствующем libglib.

ZIP содержит рабочее дерево без `.git`. Для нового локального репозитория:
```bash
git init -b main
git add .
git commit -m "Bootstrap Value Lab research and implementation brief"
```
Удалённый репозиторий не создавался. До публичной публикации проверь права на распространение вложенной литературы и выгрузок отчётности: открытый доступ не равен свободной лицензии.
