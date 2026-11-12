# VL-SA-006 — исходное задание

Задача VL-SA-006: @ui-ux-pro-max. Используй этот скилл именно как @ui-ux-pro-max
(загрузи доступный skill или прочитай .opencode/skills/ui-ux-pro-max/SKILL.md).
Проект Value Lab /workspace: нативный Python/PySide6 Qt Widgets. Пользователь
требует спокойный современный визуальный UI вместо spreadsheet; ведущий сам
меняет main_window и создаёт экран графиков.

ТВОИ ЕДИНСТВЕННЫЕ разрешённые файлы: src/value_lab/ui/theme.py и
tests/test_ui_theme.py. Не менять другие файлы, raw/references/настройки модели.
Цель: компактная светлая дизайн-система для desktop financial analytics.
Интерфейс: COLORS: dict[str,str], build_stylesheet() -> str,
apply_theme(app) -> None. apply_theme принимает QApplication, задаёт
палитру/stylesheet, системный sans-serif с кириллицей без сетевых шрифтов,
базовый размер 10-11pt; не создаёт QApplication.

COLORS ключи background (#F4F6FA), surface (#FFFFFF), text (#172B4D),
muted (#52647A), border (#DCE3ED), accent (#2563EB), positive (#147D64),
negative (#C2414B) плюс по желанию. QSS по objectName: navigation_tree,
page_heading, page_subtitle, metric_card, metric_name, metric_value,
metric_detail, chart_card, chart_title, context_panel; общие
QTreeWidget/QPushButton/QTableWidget/QHeaderView/QMenuBar/QMenu, видимый
keyboard focus, selection, disabled. Не перегружать тенями/градиентами,
не навязывать fixed sizes, не применять phone/web CSS.

Можно читать main_window/app но не править. Тесты должны проверять dict/QSS
без обязательного Qt (apply_theme импортирует Qt локально), обязательные
ключи/контраст text-surface >=4.5, accent focus стиль, отсутствие remote font URL.
Проверка: PYTHONPATH=src .venv/bin/python -m pytest tests/test_ui_theme.py -q.
Коротко сообщи файлы/команды/ограничения. Не обновляй общие docs/logs: это
делает ведущий после приёмки. Избегай длинного вывода поискового скилла.
Не создавать планы вне разрешённых файлов.
