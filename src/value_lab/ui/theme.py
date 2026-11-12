"""Дизайн-система Any Economica для нативного Qt Widgets интерфейса.

Спокойный стиль «financial analytics» (minimalism / swiss) в двух темах:
светлой (белые карточки поверх холодного серо-синего фона) и тёмной
(глубокий полуночно-сине-серый фон, приглушённые поверхности, светлый акцент).
Единый акцент, тонкие рамки вместо теней и градиентов, компактная плотность
4/8, видимый, но не кричащий клавиатурный фокус. Никакого phone/web CSS и
сетевых шрифтов: типографика — системный sans-serif с кириллицей (Segoe UI /
Noto Sans / DejaVu Sans и др.), базовый размер 10 pt.

Архитектура токенов (presentation-only, финансового смысла нет):
    LIGHT_COLORS / DARK_COLORS — два словаря семантических токенов с одинаковым
        набором ключей; COLORS — светлый словарь (обратная совместимость).
    build_stylesheet(name)     — один QSS-шаблон, подстановка токенов темы.
    apply_theme(app, name)     — QPalette + шрифт + QSS к QApplication;
        name=None берёт сохранённое предпочтение приложения (первый запуск —
        светлая тема, она же сохраняется как явное предпочтение).
    set_theme(app, name)       — то же плюс сохранение предпочтения в QSettings
        уровня приложения (не файла финансового проекта).
    current_theme() / colors() — активная тема и её токены для QPainter-виджетов.
    series_paint_color() / heatmap_cell_color() — адаптация цветов серий и
        heatmap под тему без изменения исходных данных ChartSpec.

Тема не влияет на статический отчёт (Matplotlib/HTML): он остаётся светлым.

Публичный контракт (стабилен для существующих тестов):
    COLORS: dict[str, str]   — токены палитры светлой темы (семантические имена)
    build_stylesheet() -> str — готовый QSS без внешних ресурсов (по умолчанию
                                светлая тема)
    apply_theme(app) -> None  — применяет палитру, шрифт и QSS к существующему
                                QApplication (Qt импортируется только внутри
                                функции, чтобы тесты палитры и QSS работали без
                                PySide6).
"""
from __future__ import annotations

from colorsys import hls_to_rgb, rgb_to_hls
from string import Template

__all__ = [
    "COLORS",
    "LIGHT_COLORS",
    "DARK_COLORS",
    "THEME_NAMES",
    "THEME_LABELS",
    "DEFAULT_THEME",
    "PREFERENCE_KEY",
    "FONT_FAMILIES",
    "BASE_POINT_SIZE",
    "MIN_TEXT_CONTRAST",
    "MIN_GRAPHIC_CONTRAST",
    "MIN_SERIES_CONTRAST",
    "build_stylesheet",
    "apply_theme",
    "set_theme",
    "current_theme",
    "colors",
    "contrast_ratio",
    "series_paint_color",
    "heatmap_cell_color",
    "load_preference",
    "has_preference",
    "save_preference",
]

# Токены палитры светлой темы. Обязательные ключи: background, surface, text,
# muted, border, accent, positive, negative — остальные уточняют состояния и
# слои рисования (график, heatmap, предупреждения).
# Контраст к поверхности выверен по WCAG: text 14.1:1, muted 6.1:1,
# accent 5.2:1, positive 5.1:1, negative 5.1:1, белый на accent 5.2:1.
LIGHT_COLORS: dict[str, str] = {
    "background": "#F4F6FA",     # фон окна
    "surface": "#FFFFFF",        # карточки, поля, меню
    "surface_hover": "#EEF2F8",  # hover строк и кнопок
    "surface_pressed": "#E2E8F2"  # нажатое состояние
    ,
    "surface_alt": "#F7F9FC",    # чередующиеся строки таблиц
    "text": "#172B4D",           # основной текст (14.1:1 на surface)
    "muted": "#52647A",          # второстепенный текст (6.1:1 на surface)
    "border": "#DCE3ED",         # разделители и рамки карточек
    "border_input": "#C3CDDC",   # рамка полей ввода и кнопок
    "accent": "#2563EB",         # единственный акцент: фокус, выбор, primary
    "accent_hover": "#1D4ED8",
    "accent_soft": "#E8F0FE",    # выбранный пункт навигации, hover меню
    "accent_dim": "#C9D4E3",     # гашеный акцент для disabled-выделения
    "positive": "#147D64",       # рост/прибыль/положительные отклонения
    "negative": "#C2414B",       # падение/убыток/отрицательные отклонения
    "on_accent": "#FFFFFF",      # текст на акценте (5.2:1)
    "disabled_text": "#8A99AD",
    "disabled_surface": "#EEF1F6",
    "focus_ring": "#4E6E9E",     # пунктирная обводка клавиатурного фокуса (5.2:1)
    "warning": "#AA3333",        # текстовые предупреждения (6.5:1 на surface)
    "grid": "#E8EDF4",           # линии сетки графика (декоративные)
    "zero_line": "#A9B8CC",      # нулевая линия и оси координат
    "cursor": "#94A3B8",         # курсор выбранного года
    "canvas": "#FFFFFF",         # фон холста и PNG-экспорта диаграммы
    "marker": "#172B4D",         # рамка выбранной ячейки/подписи на холсте
    "heat_low": "#EFF6FF",       # нижний конец шкалы heatmap (как в отчёте)
    "heat_high": "#1E40AF",      # верхний конец шкалы heatmap (как в отчёте)
    "heat_missing": "#E8EDF4",   # ячейка heatmap без значения (N/A)
}

# Тёмная тема: полуночно-сине-серые поверхности вместо чёрного, светлый акцент
# (чтобы один и тот же токен читался и как графика, и как фон под тёмным
# текстом). Контрасты пересчитаны независимо, а не инвертированием светлой
# палитры: text 13.9:1, muted 7.6:1, accent 6.6:1, on_accent 7.7:1,
# positive 8.6:1, negative 6.8:1, focus_ring 8.5:1, warning 8.4:1 на surface.
DARK_COLORS: dict[str, str] = {
    "background": "#101720",
    "surface": "#182231",
    "surface_hover": "#263343",
    "surface_pressed": "#314053",
    "surface_alt": "#202B3B",
    "text": "#E9EFF8",
    "muted": "#A5B4C8",
    "border": "#2C3A4B",
    "border_input": "#3C4D61",
    "accent": "#6FA8F5",
    "accent_hover": "#8CBAF8",
    "accent_soft": "#21344B",
    "accent_dim": "#2A3D57",
    "positive": "#5CD3A6",
    "negative": "#F58A93",
    "on_accent": "#0A1220",      # тёмный текст на светлом акценте (7.7:1)
    "disabled_text": "#7A8AA0",
    "disabled_surface": "#1B2330",
    "focus_ring": "#9FC0E8",
    "warning": "#E8B26A",
    "grid": "#273444",
    "zero_line": "#7F92A8",
    "cursor": "#5C6F86",
    "canvas": "#182231",
    "marker": "#F5F8FD",
    "heat_low": "#22384F",
    "heat_high": "#9CC8FF",
    "heat_missing": "#202A38",
}

#: Светлая тема — каноническая и единственная по умолчанию (историческое имя
#: COLORS сохранено: существующие тесты и код продолжают работать без изменений).
COLORS: dict[str, str] = LIGHT_COLORS

THEME_NAMES: tuple[str, ...] = ("light", "dark")
THEME_LABELS: dict[str, str] = {"light": "Светлая", "dark": "Тёмная"}
DEFAULT_THEME: str = "light"

#: Предпочтение темы относится к приложению, а не к открытому финансовому
#: проекту: файл настроек ValueLab/ValueLab не участвует в формате .valuelab.json.
SETTINGS_ORGANIZATION: str = "ValueLab"
SETTINGS_APPLICATION: str = "ValueLab"
PREFERENCE_KEY: str = "ui/theme"

# Системные шрифты с кириллицей, без сетевой загрузки. Порядок — от Windows
# к Linux/macOS; Qt подставит первый доступный.
FONT_FAMILIES: tuple[str, ...] = (
    "Segoe UI",
    "Noto Sans",
    "DejaVu Sans",
    "Liberation Sans",
    "Arial",
    "Helvetica",
)

BASE_POINT_SIZE: int = 10  # базовый размер, в диапазоне 10-11 pt

#: Критерии доступности, проверяемые тестами (WCAG 2.2 AA).
MIN_TEXT_CONTRAST: float = 4.5      # обычный текст и подписи
MIN_GRAPHIC_CONTRAST: float = 3.0   # границы состояний: фокус, выбор, нулевая линия
MIN_SERIES_CONTRAST: float = 4.5    # линии и точки данных на холсте

_applied_theme: str = DEFAULT_THEME

# ===== Чистые Python-помощники: контраст и адаптация цветов (без Qt) =====

_LUMINANCE_WEIGHTS = (0.2126, 0.7152, 0.0722)


def _hex_to_rgb(color: str) -> tuple[int, int, int]:
    """#RRGGBB → (r, g, b). Ошибочные значения поднимают ValueError."""
    value = color.strip().lstrip("#")
    if len(value) != 6:
        raise ValueError(f"Ожидается цвет #RRGGBB, получено {color!r}")
    return tuple(int(value[i:i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]


def _rgb_to_hex(rgb: tuple[int, int, int]) -> str:
    return "#{:02X}{:02X}{:02X}".format(*(max(0, min(255, round(v))) for v in rgb))


def _relative_luminance(color: str) -> float:
    rgb = [v / 255.0 for v in _hex_to_rgb(color)]
    linear = [v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in rgb]
    return sum(v * w for v, w in zip(linear, _LUMINANCE_WEIGHTS))


def contrast_ratio(color: str, other: str) -> float:
    """Контраст WCAG 1.4.3: (L_светлого + 0.05) / (L_тёмного + 0.05)."""
    first, second = _relative_luminance(color), _relative_luminance(other)
    if first < second:
        first, second = second, first
    return (first + 0.05) / (second + 0.05)


def _lighten_for_contrast(
    color: str, background: str, target: float = MIN_SERIES_CONTRAST, max_saturation: float = 0.72
) -> str:
    """Самый тёмный из светлых оттенков того же тона с контрастом >= target.

    Используется для тёмной темы: тон (hue) сохраняется, насыщенность
    ограничивается, поэтому разные серии остаются разными оттенками, а тонкие
    линии и точки остаются различимыми.
    """
    if contrast_ratio(color, background) >= target:
        return color
    hue, lightness, saturation = rgb_to_hls(*(v / 255.0 for v in _hex_to_rgb(color)))
    saturation = min(saturation, max_saturation)
    best = color
    for step in range(1, 100):
        red, green, blue = (v * 255.0 for v in hls_to_rgb(hue, min(0.95, lightness + step * 0.01), saturation))
        candidate = _rgb_to_hex((red, green, blue))
        best = candidate
        if contrast_ratio(candidate, background) >= target:
            return candidate
    return best


def _foreground_for_fill(fill: str) -> str:
    """Контрастнее из чисто чёрного/белого: гарантирует >= 4.5:1 на любом заполнении."""
    luminance = _relative_luminance(fill)
    return "#000000" if (luminance + 0.05) / 0.05 >= 1.05 / (luminance + 0.05) else "#FFFFFF"


# ===== Активная тема и токены =====


def _normalize_theme(name: object) -> str:
    key = str(name).strip().lower()
    if key not in THEME_NAMES:
        raise ValueError(f"Неизвестная тема {name!r}; доступны: {', '.join(THEME_NAMES)}")
    return key


def current_theme() -> str:
    """Имя темы, которая сейчас применена к интерфейсу (по умолчанию светлая)."""
    return _applied_theme


def colors(name: str | None = None) -> dict[str, str]:
    """Токены темы (по умолчанию активной) — для QPainter и точечной стилизации."""
    key = _normalize_theme(current_theme() if name is None else name)
    return dict(LIGHT_COLORS if key == "light" else DARK_COLORS)


def series_paint_color(color: str, name: str | None = None) -> str:
    """Цвет серии ChartSpec в красках текущей темы.

    Исходные данные спецификации не меняются: в светлой теме возвращается
    исходный цвет, в тёмной при необходимости осветляется до читаемого
    контраста с холстом (см. _lighten_for_contrast).
    """
    tokens = colors(name)
    if name is None and _applied_theme == DEFAULT_THEME:
        return color
    return _lighten_for_contrast(color, tokens["canvas"], MIN_SERIES_CONTRAST)


def heatmap_cell_color(ratio: float, missing: bool = False, name: str | None = None) -> tuple[str, str]:
    """Заполнение и подпись ячейки heatmap для текущей темы.

    Для светлой темы значения совпадают с application.visuals.heatmap_color
    (общая шкала нативного экрана и статического отчёта проверяется тестом);
    знак и величина читаются по числу в ячейке, а не только по цвету.
    """
    tokens = colors(name)
    ratio = max(0.0, min(1.0, float(ratio)))
    if missing:
        fill = tokens["heat_missing"]
    else:
        low, high = _hex_to_rgb(tokens["heat_low"]), _hex_to_rgb(tokens["heat_high"])
        fill = _rgb_to_hex(tuple(a + (b - a) * ratio for a, b in zip(low, high)))
    return fill, _foreground_for_fill(fill)


# ===== QSS: один шаблон, две темы =====

_QSS_TEMPLATE = Template("""
/* ===== База: цвет наследуется, фон — из палитры QApplication ===== */
QWidget {
    color: $text;
    font-size: ${base_pt}pt;
}
QMainWindow, QDialog, QDockWidget, QStatusBar {
    background-color: $background;
}
QLabel, QCheckBox, QRadioButton {
    background-color: transparent;
    border: none;
}
QGroupBox {
    background-color: transparent;
    border: none;
}
QGroupBox::title {
    color: $muted;
    font-weight: 600;
}
QToolTip {
    background-color: $surface;
    color: $text;
    border: 1px solid $border;
    padding: 4px 6px;
}
QStatusBar {
    color: $muted;
    border-top: 1px solid $border;
}
QDockWidget {
    color: $muted;
    background-color: $background;
}
QDockWidget::title {
    background-color: $background;
    color: $muted;
    padding: 6px 10px;
    border-bottom: 1px solid $border;
}

/* ===== Заголовки страниц ===== */
#page_heading {
    font-size: 15pt;
    font-weight: 700;
    color: $text;
    background-color: transparent;
    border: none;
}
#page_subtitle {
    font-size: 10pt;
    font-weight: 400;
    color: $muted;
    background-color: transparent;
    border: none;
}
#empty_state_label {
    font-size: 12pt;
    color: $muted;
    background-color: transparent;
}
#valuation_warning {
    color: $warning;
    font-weight: 600;
    background-color: transparent;
    border: none;
}

/* ===== Карточки метрик и графиков ===== */
#metric_card, #chart_card, #context_panel {
    background-color: $surface;
    border: 1px solid $border;
    border-radius: 8px;
}
#metric_card { padding: 10px 12px; }
#chart_card { padding: 8px; }
#context_panel { padding: 10px; }
#metric_name {
    font-size: 9pt;
    font-weight: 500;
    color: $muted;
    background-color: transparent;
    border: none;
}
#metric_value {
    font-size: 14pt;
    font-weight: 700;
    color: $text;
    background-color: transparent;
    border: none;
}
#metric_detail {
    font-size: 9pt;
    font-weight: 400;
    color: $muted;
    background-color: transparent;
    border: none;
}
#chart_title {
    font-size: 11pt;
    font-weight: 600;
    color: $text;
    background-color: transparent;
    border: none;
}

/* ===== Боковая навигация =====
   Обводка (outline) в QSS для item-view Qt рисует рамку не вокруг панели, а
   вокруг текущей строки — отсюда «синий ореол» вокруг пунктов. Поэтому outline
   нигде не задаётся: фокус панели показывает акцентная граница, а текущий при
   клавиатурном фокусе пункт — спокойный фон выделения (QSS-псевдосостояние
   ::item:focused к строкам в Qt 6 не применяется, нативную focus-рамку
   снимает NavigationDelegate; собственное кольцо он больше не рисует —
   VL-SA-010).
   Для дерева здесь сознательно НЕТ border/border-radius у ::item: любое
   border-объявление правила ::item Qt переносит и на cell-подобласти ветки,
   из-за чего в пустом branch-отступе выбранной строки рисовалась лишняя
   скруглённая рамка («пустая кнопка», попиксельная проба 2026-11-12).
   Правила `::branch` не добавлять совсем: с ними QStyleSheetStyle забирает
   отрисовку веток себе — отступ выбранной строки заливается сплошным
   акцентом (в пробе — >1200 px), а стрелки раскрытия пропадают. Спокойное
   выделение — сплошной фон accent_soft; отдельной рамки у клавиатурного
   фокуса нет (решение пользователя 2026-11-12, ADR-013). */
#navigation_tree {
    background-color: $surface;
    border: none;
    border-right: 1px solid $border;
    border-radius: 0px;
    padding: 6px;
    outline: none;
}
#navigation_tree::item {
    padding: 5px 8px;
    color: $text;
    background-color: transparent;
}
#navigation_tree::item:hover {
    background-color: $surface_hover;
}
#navigation_tree::item:selected {
    background-color: $accent_soft;
    color: $text;
}
#navigation_tree::item:disabled {
    color: $disabled_text;
    background-color: transparent;
}
/* Панель навигации с фокусом: спокойная акцентная граница вместо ореолов. */
#navigation_tree:focus {
    border-right: 1px solid $accent;
}

/* ===== Списки и таблицы (компактная плотность) ===== */
QTreeWidget, QTreeView, QTableWidget, QTableView, QListWidget, QListView {
    background-color: $surface;
    alternate-background-color: $surface_alt;
    selection-background-color: $accent;
    selection-color: $on_accent;
    border: 1px solid $border;
    border-radius: 6px;
    padding: 2px;
    outline: none;
}
/* border у ::item остаётся только у таблиц и списков: для деревьев любое
   border-объявление ::item Qt переносит на подобласти ветки (см. навигацию). */
QTableView::item, QListWidget::item, QListWidget::item:alternate {
    padding: 4px 6px;
    border: 1px solid transparent;
}
QTreeView::item {
    padding: 4px 6px;
}
QTreeView::item:hover, QTableView::item:hover, QListWidget::item:hover {
    background-color: $surface_hover;
}
QTreeView::item:selected, QTableView::item:selected, QListWidget::item:selected {
    background-color: $accent;
    color: $on_accent;
}
QTreeView::item:selected:!active, QTableView::item:selected:!active,
QListWidget::item:selected:!active {
    background-color: $accent_dim;
    color: $text;
}
/* Фокус ввода показывается рамкой самой панели: псевдосостояние ::item:focused
   к строкам в Qt 6 не применяется, а outline рисует ореол вокруг строки. */
QTreeView:focus, QTableView:focus, QListView:focus {
    border: 1px solid $accent;
}
QHeaderView {
    background-color: $surface;
    border: none;
}
QHeaderView::section {
    background-color: $background;
    color: $muted;
    font-size: 9pt;
    font-weight: 600;
    padding: 4px 8px;
    border: none;
    border-bottom: 1px solid $border;
}
QHeaderView::section:hover {
    background-color: $surface_hover;
}
QTableCornerButton::section {
    background-color: $background;
    border: none;
    border-bottom: 1px solid $border;
}

/* ===== Кнопки ===== */
QPushButton {
    background-color: $surface;
    color: $text;
    border: 1px solid $border_input;
    border-radius: 6px;
    padding: 5px 14px;
}
QPushButton:hover {
    background-color: $surface_hover;
    border-color: $muted;
}
QPushButton:pressed {
    background-color: $surface_pressed;
    border-color: $muted;
}
QPushButton:focus {
    border: 1px solid $accent;
}
QPushButton:default:focus {
    border: 1px solid $text;
}
QPushButton:default {
    background-color: $accent;
    color: $on_accent;
    border: 1px solid $accent;
}
QPushButton:default:hover {
    background-color: $accent_hover;
    border-color: $accent_hover;
}
QPushButton:disabled {
    background-color: $disabled_surface;
    color: $disabled_text;
    border-color: $border;
}

/* ===== Меню ===== */
QMenuBar {
    background-color: $background;
    border-bottom: 1px solid $border;
    padding: 2px 6px;
}
QMenuBar::item {
    background-color: transparent;
    color: $text;
    padding: 4px 10px;
    border-radius: 6px;
}
QMenuBar::item:selected {
    background-color: $accent_soft;
    color: $text;
}
QMenuBar::item:pressed {
    background-color: $accent_soft;
    color: $text;
}
QMenuBar::item:disabled {
    color: $disabled_text;
    background-color: transparent;
}
QMenu {
    background-color: $surface;
    color: $text;
    border: 1px solid $border;
    border-radius: 8px;
    padding: 6px;
}
QMenu::item {
    background-color: transparent;
    color: $text;
    padding: 5px 24px 5px 12px;
    border-radius: 6px;
}
QMenu::item:selected {
    background-color: $accent_soft;
    color: $text;
}
QMenu::item:disabled {
    color: $disabled_text;
    background-color: transparent;
}
QMenu::separator {
    height: 1px;
    background-color: $border;
    margin: 6px 4px;
}
QMenu::indicator {
    width: 14px;
    height: 14px;
}

/* ===== Поля ввода ===== */
QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox, QPlainTextEdit, QTextEdit {
    background-color: $surface;
    color: $text;
    border: 1px solid $border_input;
    border-radius: 6px;
    padding: 4px 8px;
    selection-background-color: $accent;
    selection-color: $on_accent;
}
QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus,
QPlainTextEdit:focus, QTextEdit:focus {
    border: 1px solid $accent;
}
QLineEdit:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled,
QComboBox:disabled, QPlainTextEdit:disabled, QTextEdit:disabled {
    background-color: $disabled_surface;
    color: $disabled_text;
    border-color: $border;
}
QProgressBar {
    background-color: $surface;
    border: 1px solid $border_input;
    border-radius: 6px;
    color: $text;
}
QProgressBar::chunk {
    background-color: $accent;
    border-radius: 5px;
}

/* ===== Вкладки (если используются) ===== */
QTabWidget::pane {
    border: 1px solid $border;
    border-radius: 8px;
    background-color: $surface;
    top: -1px;
}
QTabBar::tab {
    background-color: transparent;
    color: $muted;
    padding: 6px 12px;
    border: 1px solid transparent;
    border-bottom: 2px solid transparent;
}
QTabBar::tab:hover {
    color: $text;
}
QTabBar::tab:selected {
    color: $text;
    font-weight: 600;
    border-bottom: 2px solid $accent;
}
QTabBar::tab:focus {
    border-top: 1px dashed $focus_ring;
}

/* ===== Полосы прокрутки: тонкие, ненавязчивые ===== */
QScrollBar:vertical {
    background-color: transparent;
    width: 10px;
    margin: 2px;
}
QScrollBar:horizontal {
    background-color: transparent;
    height: 10px;
    margin: 2px;
}
QScrollBar::handle:vertical {
    background-color: $border_input;
    border-radius: 4px;
    min-height: 24px;
}
QScrollBar::handle:horizontal {
    background-color: $border_input;
    border-radius: 4px;
    min-width: 24px;
}
QScrollBar::handle:hover {
    background-color: $muted;
}
QScrollBar::add-line, QScrollBar::sub-line {
    width: 0px;
    height: 0px;
    background: transparent;
    border: none;
}
QScrollBar::add-page, QScrollBar::sub-page {
    background-color: transparent;
}
""")


def build_stylesheet(name: str | None = None) -> str:
    """Собирает QSS из токенов темы (по умолчанию светлой). Только локальные значения, без url()."""
    key = _normalize_theme(DEFAULT_THEME if name is None else name)
    tokens = LIGHT_COLORS if key == "light" else DARK_COLORS
    return _QSS_TEMPLATE.substitute(tokens, base_pt=BASE_POINT_SIZE).strip()


# ===== Предпочтение пользователя (QSettings уровня приложения) =====


def _settings():
    """QSettings приложения; Qt импортируется внутри, как и в остальном модуле."""
    from PySide6.QtCore import QSettings

    return QSettings(SETTINGS_ORGANIZATION, SETTINGS_APPLICATION)


def load_preference() -> str:
    """Сохранённое предпочтение темы; при отсутствии — светлая тема."""
    try:
        value = _settings().value(PREFERENCE_KEY, DEFAULT_THEME)
    except Exception:  # noqa: BLE001 — настройки недоступны: работаем на теме по умолчанию
        return DEFAULT_THEME
    try:
        return _normalize_theme(value if isinstance(value, str) else DEFAULT_THEME)
    except ValueError:
        return DEFAULT_THEME


def has_preference() -> bool:
    """Есть ли уже явное предпочтение темы (отличает первый запуск)."""
    try:
        return bool(_settings().contains(PREFERENCE_KEY))
    except Exception:  # noqa: BLE001
        return False


def save_preference(name: str) -> str:
    """Явно сохраняет предпочтение темы; возвращает каноническое имя."""
    key = _normalize_theme(name)
    try:
        settings = _settings()
        settings.setValue(PREFERENCE_KEY, key)
        settings.sync()
    except Exception:  # noqa: BLE001 — недоступные настройки не ломают интерфейс
        pass
    return key


# ===== Применение темы =====


def _build_palette(name: str) -> "object":
    """Собирает QPalette из токенов темы (вызывается внутри apply_theme)."""
    from PySide6.QtGui import QColor, QPalette

    c = colors(name)
    p = QPalette()
    disabled_text = QColor(c["disabled_text"])
    disabled_bg = QColor(c["disabled_surface"])

    p.setColor(QPalette.ColorRole.Window, QColor(c["background"]))
    p.setColor(QPalette.ColorRole.WindowText, QColor(c["text"]))
    p.setColor(QPalette.ColorRole.Base, QColor(c["surface"]))
    p.setColor(QPalette.ColorRole.AlternateBase, QColor(c["surface_alt"]))
    p.setColor(QPalette.ColorRole.Text, QColor(c["text"]))
    p.setColor(QPalette.ColorRole.PlaceholderText, QColor(c["muted"]))
    p.setColor(QPalette.ColorRole.Button, QColor(c["background"]))
    p.setColor(QPalette.ColorRole.ButtonText, QColor(c["text"]))
    p.setColor(QPalette.ColorRole.ToolTipBase, QColor(c["surface"]))
    p.setColor(QPalette.ColorRole.ToolTipText, QColor(c["text"]))
    p.setColor(QPalette.ColorRole.Highlight, QColor(c["accent"]))
    p.setColor(QPalette.ColorRole.HighlightedText, QColor(c["on_accent"]))
    p.setColor(QPalette.ColorRole.Light, QColor(c["surface"]))
    p.setColor(QPalette.ColorRole.Midlight, QColor(c["surface_hover"]))
    p.setColor(QPalette.ColorRole.Dark, QColor(c["border_input"]))
    p.setColor(QPalette.ColorRole.Mid, QColor(c["border_input"]))
    p.setColor(QPalette.ColorRole.Shadow, QColor(c["muted"]))
    p.setColor(QPalette.ColorRole.BrightText, QColor(c["negative"]))
    p.setColor(QPalette.ColorRole.Link, QColor(c["accent"]))
    if hasattr(QPalette.ColorRole, "LinkVisited"):
        p.setColor(QPalette.ColorRole.LinkVisited, QColor(c["accent_hover"]))

    disabled = QPalette.ColorGroup.Disabled
    for role in (
        QPalette.ColorRole.WindowText,
        QPalette.ColorRole.Text,
        QPalette.ColorRole.ButtonText,
    ):
        p.setColor(disabled, role, disabled_text)
    p.setColor(disabled, QPalette.ColorRole.Highlight, QColor(c["accent_dim"]))
    p.setColor(disabled, QPalette.ColorRole.HighlightedText, QColor(c["muted"]))
    for role in (QPalette.ColorRole.Window, QPalette.ColorRole.Base):
        p.setColor(disabled, role, disabled_bg)
    return p


def _build_font() -> "object":
    """Системный sans-serif с кириллицей; сетевые шрифты не используются."""
    from PySide6.QtGui import QFont

    font = QFont(FONT_FAMILIES[0])
    try:  # Qt >= 6.4: полная цепочка запасных семейств
        font.setFamilies(list(FONT_FAMILIES))
    except AttributeError:  # pragma: no cover - старая Qt
        pass
    font.setPointSize(BASE_POINT_SIZE)
    return font


def _repaint_all(app) -> None:
    """Перерисовывает уже открытые виджеты, включая собственные QPainter-холсты.

    Вызов идёт черезQWidget.update(widget): у части Qt-классов PySide6
    переопределяет update() без версии без аргументов (например QHeaderView).
    Смена палитры сама по себе виджеты не перерисовывает, поэтому обход нужен.
    """
    from PySide6.QtWidgets import QWidget

    for widget in app.allWidgets():
        try:
            QWidget.update(widget)
        except RuntimeError:  # pragma: no cover - виджет удалён из C++ в ходе обхода
            continue


#: Классы стиля, при которых базовый Fusion уже активен: QStyleSheetStyle —
#: обёртка Qt над базовым стилем, появляющаяся после setStyleSheet. Наивная
#: проверка ``className() != "QFusionStyle"`` при активной QSS всегда истинна,
#: и повторный apply_theme переустанавливал стиль/шрифт/QSS с переполировкой
#: всех виджетов (приёмка VL-SA-009: полная выборка переставала укладываться
#: в тайм-ауты, faulthandler показывал app.setStyleSheet).
_BASE_STYLE_CLASSES: tuple[str, ...] = ("QFusionStyle", "QStyleSheetStyle")


def _ensure_base_style(app) -> None:
    """Устанавливает базовый стиль Fusion только когда его действительно нет."""
    from PySide6.QtWidgets import QStyleFactory

    if app.style().metaObject().className() in _BASE_STYLE_CLASSES:
        return
    if "Fusion" in QStyleFactory.keys():
        app.setStyle("Fusion")


def _ensure_font(app) -> None:
    """Ставит шрифт дизайн-системы только если он ещё не применён (от темы не зависит)."""
    font = app.font()
    try:
        families = list(font.families())
    except AttributeError:  # pragma: no cover - старая Qt
        families = [font.family()]
    if families == list(FONT_FAMILIES) and font.pointSize() == BASE_POINT_SIZE:
        return
    app.setFont(_build_font())


def apply_theme(app, name: str | None = None) -> None:
    """Применяет дизайн-систему к существующему QApplication.

    name=None — сохранённое предпочтение приложения (первый запуск: светлая
    тема, она же фиксируется в настройках как явное). Тема применяется к уже
    открытым окнам сразу: палитра, QSS и перерисовка холстов без перезапуска.
    Новый QApplication не создаёт: приложение обязан передать вызывающий код.
    Повторный вызов для уже применённой темы ничего не переустанавливает
    (см. _BASE_STYLE_CLASSES): переполировка всех виджетов — главная цена
    применения темы, при той же теме она не нужна.
    """
    if app is None:
        raise ValueError("apply_theme(app) требует существующий QApplication")
    from PySide6.QtWidgets import QApplication

    if not isinstance(app, QApplication):
        raise TypeError(f"apply_theme ожидает QApplication, получен {type(app).__name__}")
    resolved = _normalize_theme(name) if name is not None else load_preference()
    if name is None and not has_preference():
        # Первый запуск: существующая светлая тема сохраняется как явное
        # предпочтение, тёмную пользователь выбирает сам.
        save_preference(resolved)
    tokens = colors(resolved)
    global _applied_theme
    _ensure_base_style(app)
    _ensure_font(app)
    stylesheet = build_stylesheet(resolved)
    palette = _build_palette(resolved)
    if resolved == _applied_theme and app.styleSheet() == stylesheet and app.palette() == palette:
        return  # тема уже применена: не переустанавливаем стиль, шрифт и QSS
    app.setPalette(palette)
    _applied_theme = resolved
    try:  # Qt >= 6.7: системный акцент (полезно на macOS)
        from PySide6.QtGui import QColor

        app.setAccentColor(QColor(tokens["accent"]))
    except Exception:
        pass
    app.setStyleSheet(stylesheet)
    _repaint_all(app)


def set_theme(app, name: str) -> str:
    """Меняет тему немедленно, сохраняет предпочтение и возвращает имя темы."""
    if app is None:
        raise ValueError("set_theme(app, name) требует существующий QApplication")
    resolved = _normalize_theme(name)
    apply_theme(app, resolved)
    save_preference(resolved)
    return resolved
