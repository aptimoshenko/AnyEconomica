"""Тесты переключателя темы и синхронной перерисовки (VL-SA-009).

Зона ответственности этих тестов: меню «Вид → Тема», немедленное применение
темы к уже открытому окну (палитра, QSS, собственные QPainter-график, PNG
экспорт, всплывающие окна), сохранение пользовательского состояния при
переключении, хранение предпочтения в QSettings уровня приложения (изоляция
настроек тестов) и исправление «синего ореола» строк навигации.

Статический отчёт (Matplotlib/HTML) намеренно остаётся светлым и тему не
отражает; снимки тёмной темы рабочего стола — в
experiments/008_dark_theme/screenshots/ (скрипт capture там же).
"""
from __future__ import annotations

import os
import re
import tempfile
import unittest
from collections import Counter
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from conftest import drain_deferred_deletions
from value_lab.application.visuals import PALETTE, heatmap_color
from value_lab.ui import theme

ROOT = Path(__file__).resolve().parents[1]
PROJECT = ROOT / "experiments" / "003_full_pipeline" / "boeing_2005_2024.valuelab.json"

_HEX_RE = re.compile(r"#[0-9A-Fa-f]{6}\b")


def _contrast(a: str, b: str) -> float:
    def luminance(color: str) -> float:
        channels = [int(color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        linear = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
        return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]

    first, second = luminance(a), luminance(b)
    if first < second:
        first, second = second, first
    return (first + 0.05) / (second + 0.05)


# ---------------------------------------------------------------- пиксельные правила
#: Порог насыщенности (max-min по каналам): у нейтральной стрелки раскрытия он
#: ≤36, у синей рамки прежнего дефекта ветки — 134..198.
CHROMATIC_LIMIT = 60
#: Допуск совпадения пикселя с цветом токена и со смесью двух токенов.
COLOR_TOLERANCE = 3
MIX_TOLERANCE = 6


def _rgb_of(hex_color: str) -> tuple[int, int, int]:
    return tuple(int(hex_color[i:i + 2], 16) for i in (1, 3, 5))  # type: ignore[return-value]


def _pixel_close(pixel, want, tolerance: int = COLOR_TOLERANCE) -> bool:
    return all(abs(pixel[k] - want[k]) <= tolerance for k in range(3))


def _pixel_mix(pixel, first, second, tolerance: int = MIX_TOLERANCE) -> bool:
    """Пиксель — смесь двух разрешённых цветов (антиалиасинг границы выделения)."""
    for step in range(65):
        ratio = step / 64
        if all(
            abs(first[k] + (second[k] - first[k]) * ratio - pixel[k]) <= tolerance
            for k in range(3)
        ):
            return True
    return False


def _row_pixels(image, row):
    """Пиксели всей полосы строки на всю ширину изображения: (x, y, rgb)."""
    for y in range(max(0, row.top()), min(image.height(), row.bottom() + 1)):
        for x in range(0, min(image.width(), row.right() + 1)):
            color = image.pixelColor(x, y)
            yield x, y, (color.red(), color.green(), color.blue())


def _strip_report(image, box, tokens) -> dict:
    """Счётчики пикселей branch-полосы (x0, y0, x1, y1) против токенов темы.

    Разрешены только surface и accent_soft (спокойное выделение) и их смеси.
    foreign — всё остальное; accent/ring — точные попадания в цвет рамки и цвет
    кольца фокуса; chromatic — любая насыщенно-цветная краска (подпись дефекта).
    """
    x0, y0, x1, y1 = box
    surface = _rgb_of(tokens["surface"])
    soft = _rgb_of(tokens["accent_soft"])
    accent = _rgb_of(tokens["accent"])
    ring = _rgb_of(tokens["focus_ring"])
    foreign = accent_px = ring_px = chromatic = 0
    samples: list[tuple[int, int, tuple[int, int, int]]] = []
    for y in range(max(0, y0), min(image.height(), y1 + 1)):
        for x in range(max(0, x0), min(image.width(), x1 + 1)):
            color = image.pixelColor(x, y)
            pixel = (color.red(), color.green(), color.blue())
            if pixel in (surface, soft) or _pixel_mix(pixel, surface, soft):
                continue
            foreign += 1
            accent_px += int(_pixel_close(pixel, accent))
            ring_px += int(_pixel_close(pixel, ring))
            chromatic += int(max(pixel) - min(pixel) > CHROMATIC_LIMIT)
            if len(samples) < 6:
                samples.append((x, y, pixel))
    return {
        "foreign": foreign,
        "accent": accent_px,
        "ring": ring_px,
        "chromatic": chromatic,
        "pixels": max(0, (x1 - x0 + 1) * (y1 - y0 + 1)),
        "samples": samples,
    }


def _band_left_edge(image, row, tokens) -> int | None:
    """x первой колонки заливки выделения в середине строки.

    0 — спокойное выделение доходит до левого края viewport (так Qt рисует
    выбранную строку стилизованного дерева на всю ширину). None — залики нет.
    """
    y = (row.top() + row.bottom()) // 2
    soft = _rgb_of(tokens["accent_soft"])
    for x in range(0, min(image.width(), row.left())):
        color = image.pixelColor(x, y)
        if (color.red(), color.green(), color.blue()) == soft:
            return x
    return None


class TokenContractTest(unittest.TestCase):
    """Структурный контракт токенов: обе темы описаны одними и теми же именами."""

    def test_same_token_names_in_both_themes(self):
        self.assertEqual(set(theme.LIGHT_COLORS), set(theme.DARK_COLORS))
        for name in theme.THEME_NAMES:
            tokens = theme.colors(name)
            self.assertEqual(set(tokens), set(theme.LIGHT_COLORS))
            for value in tokens.values():
                self.assertRegex(value, r"^#[0-9A-F]{6}$")

    def test_colors_alias_is_light_palette(self):
        self.assertIs(theme.COLORS, theme.LIGHT_COLORS)
        self.assertEqual(theme.current_theme(), theme.DEFAULT_THEME)

    def test_dark_palette_is_not_a_copy_of_light(self):
        same = [key for key, value in theme.LIGHT_COLORS.items() if theme.DARK_COLORS[key] == value]
        allowed_shared = {"heat_high"}  # единственные намеренно совпадающие значения
        self.assertLessEqual(set(same), allowed_shared, f"темы совпадают в токенах: {same}")

    def test_normal_text_contrast_holds_in_both_themes(self):
        for name in theme.THEME_NAMES:
            tokens = theme.colors(name)
            for foreground, background in (
                ("text", "surface"),
                ("text", "background"),
                ("muted", "surface"),
            ):
                ratio = _contrast(tokens[foreground], tokens[background])
                self.assertGreaterEqual(ratio, theme.MIN_TEXT_CONTRAST, f"{name}: {foreground}/{background} = {ratio:.2f}")

    def test_series_colors_stay_readable_on_dark_canvas(self):
        canvas = theme.DARK_COLORS["canvas"]
        raw = (*PALETTE, theme.LIGHT_COLORS["text"], theme.LIGHT_COLORS["accent"])
        for source in raw:
            self.assertEqual(theme.series_paint_color(source, name="light"), source,
                             "в светлой теме цвет серии не меняется")
            adapted = theme.series_paint_color(source, name="dark")
            ratio = _contrast(adapted, canvas)
            self.assertGreaterEqual(ratio, theme.MIN_SERIES_CONTRAST, f"{source} → {adapted} = {ratio:.2f}")
            self.assertRegex(adapted, r"^#[0-9A-F]{6}$")

    def test_light_heatmap_scale_matches_report(self):
        for index in range(0, 101, 7):
            ratio = index / 100
            self.assertEqual(theme.heatmap_cell_color(ratio, False, name="light"), heatmap_color(ratio, False))
            self.assertEqual(theme.heatmap_cell_color(ratio, True, name="light"), heatmap_color(ratio, True))

    def test_dark_heatmap_labels_keep_contrast(self):
        for index in range(101):
            fill, foreground = theme.heatmap_cell_color(index / 100, False, name="dark")
            self.assertGreaterEqual(_contrast(foreground, fill), theme.MIN_TEXT_CONTRAST)
        fill, foreground = theme.heatmap_cell_color(0.5, True, name="dark")
        self.assertEqual(fill, theme.DARK_COLORS["heat_missing"])
        self.assertGreaterEqual(_contrast(foreground, fill), theme.MIN_TEXT_CONTRAST)

    def test_unknown_theme_is_rejected(self):
        for call in (lambda: theme.colors("grayscale"), lambda: theme.build_stylesheet("night")):
            with self.assertRaises(ValueError):
                call()


class StylesheetContractTest(unittest.TestCase):
    """QSS: один шаблон на две темы, без сетевых ресурсов и без outline-ореолов."""

    def test_light_stylesheet_is_the_default_and_is_deterministic(self):
        self.assertEqual(theme.build_stylesheet(), theme.build_stylesheet("light"))

    def test_both_stylesheets_use_only_own_palette(self):
        for name in theme.THEME_NAMES:
            qss = theme.build_stylesheet(name)
            allowed = {value.upper() for value in theme.colors(name).values()}
            used = {value.upper() for value in _HEX_RE.findall(qss)}
            self.assertTrue(used)
            self.assertLessEqual(used, allowed, f"{name}: цвета вне палитры {used - allowed}")

    def test_no_outline_declarations_left(self):
        for name in theme.THEME_NAMES:
            qss = theme.build_stylesheet(name)
            offenders = [rule for rule in re.findall(r"outline\s*:[^;}]*", qss) if "none" not in rule]
            self.assertEqual(offenders, [], f"{name}: outline создаёт ореол вокруг строки: {offenders}")

    def test_focus_rules_visible_in_both_themes(self):
        for name in theme.THEME_NAMES:
            tokens = theme.colors(name)
            qss = theme.build_stylesheet(name)
            blocks = re.findall(r"([^{}]+)\{([^{}]*)\}", qss)
            visible = [
                body
                for selector, body in blocks
                if ":focus" in selector and re.search(r"(outline|border)\s*:", body) and tokens["accent"] in body
            ]
            self.assertGreaterEqual(len(visible), 2, f"{name}: нет видимого акцентного фокуса")

    def test_no_remote_resources_and_no_shadows(self):
        for name in theme.THEME_NAMES:
            lowered = theme.build_stylesheet(name).lower()
            for forbidden in ("http://", "https://", "@import", "@font-face", "url(", "box-shadow", "qlineargradient"):
                self.assertNotIn(forbidden, lowered, f"{name}: в QSS появилось {forbidden}")

    def test_widget_level_focus_border_replaces_item_outline(self):
        qss = theme.build_stylesheet()
        self.assertRegex(qss, r"QTreeView:focus[^{]*\{[^}]*border\s*:\s*1px solid")
        code = re.sub(r"/\*.*?\*/", "", qss, flags=re.DOTALL)  # комментарии не считаются правилами
        self.assertNotIn("item:focused", code)


try:
    from PySide6.QtCore import QSettings, Qt, qInstallMessageHandler
    from PySide6.QtGui import QColor, QImage
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QComboBox, QDialog, QMenu, QTableWidget, QWidget

    HAS_QT = True
except ImportError:  # pragma: no cover - окружение без PySide6
    HAS_QT = False


@unittest.skipUnless(HAS_QT, "PySide6 не установлен")
class ThemeSwitchQtTest(unittest.TestCase):
    """Переключение темы на уже открытом окне: состояние, графики, PNG, настройки."""

    @classmethod
    def setUpClass(cls):
        from value_lab.ui.main_window import get_application

        cls.app = get_application([])
        if not PROJECT.is_file():  # pragma: no cover - корпус не на месте
            raise unittest.SkipTest(f"нет учебного проекта: {PROJECT}")

    def setUp(self):
        from value_lab.ui.main_window import MainWindow

        self.window = MainWindow(on_open=lambda: None)
        self.window.open_project_file(PROJECT)
        self.window.resize(1024, 768)
        self.window.show()
        self.app.processEvents()

    def tearDown(self):
        # close() не удаляет окно: без deleteLater+DeferredDelete закрытые
        # MainWindow накапливаются, и каждая смена темы переполирует их все
        # (деградация времени прогона, приёмка VL-SA-009).
        from conftest import drain_deferred_deletions

        drain_deferred_deletions(self.app)
        self.window.close()
        self.window.deleteLater()
        drain_deferred_deletions(self.app)
        theme.apply_theme(self.app, "light")
        self.app.processEvents()

    # ------------------------------------------------------------- переключение
    def _facts(self):
        state = self.window.state
        return {
            "company": state.company_name,
            "years": len(state.diagnostics),
            "wacc": state.wacc,
            "tax": state.tax_rate,
            "history_mode": state.history_mode,
            "route": self.window.current_route,
            "node": self.window.navigation_tree.currentItem().text(0),
            "year": self.window.analysis_page.cards[0].chart.selected_year,
            "metric": self.window.analysis_page.metric_combo.currentIndex(),
        }

    def test_menu_switch_repaints_open_window_without_restart(self):
        self.window.navigate("performance")
        self.app.processEvents()
        card = self.window.analysis_page.cards[0]
        canvas = card.chart
        light = theme.colors("light")
        dark = theme.colors("dark")
        raw_series = self._rgb(light["accent"])
        dark_series = self._rgb(theme.series_paint_color(light["accent"], name="dark"))
        before = self._count(canvas.grab().toImage())
        self.assertGreater(before[raw_series], 50, "в светлой теме линия не нарисована")

        action = self.window.theme_actions["dark"]
        self.assertTrue(action.isCheckable())
        action.trigger()
        self.app.processEvents()

        self.assertEqual(theme.current_theme(), "dark")
        self.assertTrue(self.window.theme_actions["dark"].isChecked())
        self.assertFalse(self.window.theme_actions["light"].isChecked())
        self.assertEqual(self.app.styleSheet(), theme.build_stylesheet("dark"))
        # тот же самый виджет перерисован под тёмную тему — окно не пересоздавалось
        self.assertIs(card.chart, canvas)
        after = self._count(canvas.grab().toImage())
        self.assertEqual(after[raw_series], 0, "старый светлый цвет серии остался на холсте")
        self.assertGreater(after[dark_series], 50, "тёмная серия не перерисована")
        card_colors = self._count(card.grab().toImage())
        self.assertGreater(card_colors[self._rgb(dark["surface"])], 500, "карточка не перекрашена в тему")
        from PySide6.QtGui import QPalette

        self.assertEqual(self.app.palette().color(QPalette.ColorRole.Base), QColor(dark["surface"]))

    def test_switch_preserves_project_and_selection(self):
        self.window.navigate("sensitivity")
        self.app.processEvents()
        before = self._facts()
        self.window.set_ui_theme("dark")
        self.app.processEvents()
        self.window.set_ui_theme("light")
        self.app.processEvents()
        self.assertEqual(self._facts(), before)

    def test_switch_updates_dialogs_menus_and_tables(self):
        from PySide6.QtGui import QPalette

        dialog = self.window.parameters_dialog
        table = self.window.diagnostics_table
        combo = self.window.analysis_page.metric_combo
        popup = QComboBox(None)
        # LIFO: сначала deleteLater, затем доставка DeferredDelete.
        self.addCleanup(drain_deferred_deletions, self.app)
        self.addCleanup(popup.deleteLater)
        popup.addItems(["один", "два"])
        self.window.set_ui_theme("dark")
        self.app.processEvents()
        tokens = theme.colors("dark")
        # QSS задаёт фон виджетам, поэтому Window роль отражает именно тему:
        # QDialog — фон окна, списки и поля — поверхность (как в светлой теме).
        for widget, token in ((dialog, tokens["background"]), (table, tokens["surface"]), (combo, tokens["surface"])):
            self.assertEqual(widget.palette().color(QPalette.ColorRole.Window), QColor(token))
        self.assertEqual(table.palette().color(QPalette.ColorRole.Base), QColor(tokens["surface"]))
        self.assertEqual(table.palette().color(QPalette.ColorRole.Highlight), QColor(tokens["accent"]))
        self.assertEqual(table.palette().color(QPalette.ColorRole.HighlightedText), QColor(tokens["on_accent"]))

    def test_png_export_follows_active_theme(self):
        card = self.window.analysis_page.cards[0]
        with tempfile.TemporaryDirectory() as folder:
            light_path = Path(folder) / "light.png"
            dark_path = Path(folder) / "dark.png"
            self.assertTrue(card.save_png(light_path))
            self.window.set_ui_theme("dark")
            self.app.processEvents()
            self.assertTrue(card.save_png(dark_path))
            self.assertEqual(theme.current_theme(), "dark")
            light_image = QImage(str(light_path))
            dark_image = QImage(str(dark_path))
            light_corner = light_image.pixelColor(4, 4)
            dark_corner = dark_image.pixelColor(4, 4)
            self.assertEqual(QColor(light_corner).getRgb()[:3], self._rgb(theme.LIGHT_COLORS["canvas"]))
            self.assertEqual(QColor(dark_corner).getRgb()[:3], self._rgb(theme.DARK_COLORS["canvas"]))
            self.assertNotEqual(light_path.read_bytes(), dark_path.read_bytes())

    def test_theme_change_is_immediate_for_every_route(self):
        routes = ("overview", "performance", "scenarios", "sensitivity", "forecast_view", "backtest", "sources")
        dark_canvas = self._rgb(theme.DARK_COLORS["canvas"])
        for route in routes:
            self.window.navigate(route)
            self.app.processEvents()
            self.window.set_ui_theme("dark")
            self.app.processEvents()
            frame = self.window.grab().toImage()
            self.assertFalse(frame.isNull(), route)
            light_share = self._bright_share(frame)
            self.assertLess(light_share, 0.02, f"{route}: в тёмной теме осталось {light_share:.1%} светлых пикселей")
            self.assertIn(dark_canvas, self._palette_of(frame), f"{route}: фон темы не применён")
            self.window.set_ui_theme("light")
            self.app.processEvents()

    # --------------------------------------------------------------- фокус дерева
    def test_branch_indent_stays_clean_for_mouse_and_keyboard(self):
        """Вся полоса строки навигации: branch-отступ, выделение, кольцо фокуса.

        Regression VL-SA-009 (второй и третий раунды приёмки). border правила
        `::item` Qt переносит на cell-подобласти ветки: слева от текста выбранного
        пункта рисовалась пустая скруглённая рамка цвета accent. Прежняя регрессия
        искала «синеву» эвристикой и только вдоль visualItemRect, поэтому сейчас
        проверяются строгие правила для ВСЕЙ строки на всю ширину viewport:
          * в отступе строки без детей — только surface и accent_soft и их смеси;
          * в отступе строки с детьми — только нейтральная стрелка раскрытия;
          * нигде в полосе строки нет пикселей цвета accent (двойного выделения);
          * выделение — одна спокойная заливка accent_soft на всю ширину строки;
          * пикселей focus_ring в строке нет ни при мыши, ни при клавиатурном
            фокусе: с VL-SA-010 (решение пользователя 2026-11-12) собственное
            пунктирное кольцо удалено, фон выделения — единственный признак.
        Мышь (выбор без фокуса) и клавиатура, обе темы.
        """
        for name in theme.THEME_NAMES:
            with self.subTest(theme=name):
                self.window.set_ui_theme(name)
                self.window.navigate("performance")
                self.app.processEvents()
                tokens = theme.colors(name)
                tree = self.window.navigation_tree
                item = self.window.nav_items["cashflow"]
                self.assertEqual(item.childCount(), 0, "нужен лист: у него пустой branch-отступ")
                for mode, give_focus in (("выбор мышью", False), ("клавиатурный фокус", True)):
                    tree.setCurrentItem(item, 0)
                    if give_focus:
                        tree.setFocus(Qt.FocusReason.TabFocusReason)
                    else:
                        self.window.analysis_page.metric_combo.setFocus(Qt.FocusReason.OtherFocusReason)
                    self.app.processEvents()
                    image = tree.viewport().grab().toImage()
                    row = tree.visualItemRect(item)
                    label = f"{name}/{mode}"
                    strip = _strip_report(image, (0, row.top(), row.left() - 1, row.bottom()), tokens)
                    row_pixels = list(_row_pixels(image, row))
                    accent_any = sum(
                        1 for _, _, px in row_pixels if _pixel_close(px, _rgb_of(tokens["accent"]))
                    )
                    ring_any = sum(
                        1 for _, _, px in row_pixels if _pixel_close(px, _rgb_of(tokens["focus_ring"]))
                    )
                    soft_any = sum(1 for _, _, px in row_pixels if px == _rgb_of(tokens["accent_soft"]))
                    # 1) branch-отступ: никаких рамок и фона ветки.
                    self.assertEqual(strip["foreign"], 0, f"{label}: постороннее в branch-отступе: {strip['samples']}")
                    self.assertEqual(strip["accent"], 0, f"{label}: рамка accent в branch-отступе")
                    self.assertEqual(strip["ring"], 0, f"{label}: кольцо фокуса ушло в branch-отступ")
                    self.assertEqual(strip["chromatic"], 0, f"{label}: цветная рамка в branch-отступе")
                    # 2) одно спокойное выделение — заливка на всю ширину строки.
                    self.assertGreater(soft_any, row.width() * row.height() // 3,
                                       f"{label}: заливка выделения не покрывает строку")
                    self.assertEqual(_band_left_edge(image, row, tokens), 0,
                                     f"{label}: выделение не доходит до левого края viewport")
                    self.assertEqual(accent_any, 0, f"{label}: второе (accent) выделение строки")
                    # 3) ни при фокусе, ни без фокуса кольцо focus_ring не рисуется
                    #    (VL-SA-010): достаточно спокойного фона выделения выше.
                    self.assertEqual(ring_any, 0, f"{label}: пунктирное кольцо фокуса рисуется")

    def test_branch_indent_keeps_expand_arrows(self):
        """Стрелки раскрытия остаются видимыми, а отступ не заливается акцентом.

        Правила `::branch` в теме сознательно не вводятся: с ними QStyleSheetStyle
        забирает отрисовку веток и заливает отступ выбранной строки сплошным
        акцентом. Проверяем обратную сторону договорённости: у строки с детьми в
        отступе обязана остаться нейтральная стрелка раскрытия и не должно быть
        заливки площади. Пустой отступ строки без детей проверяет соседний тест
        `test_branch_indent_stays_clean_for_mouse_and_keyboard`.
        """
        parent = self.window.nav_items["forecast"]
        self.assertGreater(parent.childCount(), 0, "нужен родитель с детьми: у него есть стрелка")
        for name in theme.THEME_NAMES:
            with self.subTest(theme=name):
                self.window.set_ui_theme(name)
                self.window.navigate("forecast_view")
                self.app.processEvents()
                tokens = theme.colors(name)
                tree = self.window.navigation_tree
                tree.setCurrentItem(parent, 0)
                tree.expandItem(parent)
                self.app.processEvents()
                image = tree.viewport().grab().toImage()
                row = tree.visualItemRect(parent)
                strip = _strip_report(image, (0, row.top(), row.left() - 1, row.bottom()), tokens)
                label = f"{name}/{parent.text(0)}"
                self.assertGreater(strip["foreign"], 0, f"{label}: стрелка раскрытия пропала из отступа")
                self.assertLessEqual(strip["foreign"], (row.left() * row.height()) // 2,
                                     f"{label}: отступ залит фоном ветки ({strip['foreign']} px)")
                self.assertEqual(strip["chromatic"], 0, f"{label}: акцентная заливка branch-отступа")
                self.assertEqual(strip["accent"], 0, f"{label}: accent-рамка в branch-отступе")

    def test_navigation_tree_focus_has_no_accent_halo(self):
        """Ни accent-ореола, ни пунктирного кольца: фон выделения — единственный признак.

        VL-SA-010 (решение пользователя 2026-11-12): собственная пунктирная
        обводка строки с клавиатурным фокусом удалена; и в focused, и в blurred
        строке пикселей focus_ring не бывает, спокойный фон accent_soft остаётся.
        """
        for name in theme.THEME_NAMES:
            with self.subTest(theme=name):
                self.window.set_ui_theme(name)
                self.window.navigate("performance")
                self.app.processEvents()
                tokens = theme.colors(name)
                tree = self.window.navigation_tree
                item = self.window.nav_items["cashflow"]
                tree.setCurrentItem(item, 0)
                tree.setFocus(Qt.FocusReason.TabFocusReason)
                self.app.processEvents()
                focused = self._near_item(tree, item)
                accent = focused[self._rgb(tokens["accent"])]
                ring = focused[self._rgb(tokens["focus_ring"])]
                height = tree.visualItemRect(item).height()
                self.assertEqual(tree.focusPolicy() != Qt.FocusPolicy.NoFocus, True)
                # Акцентная обводка строки запрещена (см. branch regression);
                # допуск — только на случайных артефактах AA в пределах метки.
                self.assertLessEqual(accent, height * 2 + 8, f"{name}: акцентный ореол {accent} px")
                self.assertEqual(ring, 0, f"{name}: пунктирное кольцо фокуса рисуется")
                self.assertGreater(focused[self._rgb(tokens["accent_soft"])], 0,
                                   f"{name}: нет фона выделения при фокусе")

                self.window.analysis_page.metric_combo.setFocus(Qt.FocusReason.TabFocusReason)
                self.app.processEvents()
                blurred = self._near_item(tree, item)
                self.assertEqual(blurred[self._rgb(tokens["focus_ring"])], 0, f"{name}: рамка осталась без фокуса")
                self.assertGreater(blurred[self._rgb(tokens["accent_soft"])], 0, f"{name}: выделение пропало")

    def test_tree_arrow_and_tab_navigation_work_without_ring(self):
        """Клавиатурная навигация живёт: StrongFocus, стрелки и Tab работают,
        но кольцо focus_ring не рисуется ни на текущей строке, ни после ухода
        фокуса (VL-SA-010) — ориентир даёт только спокойный фон accent_soft.
        """
        self.window.set_ui_theme("light")
        self.window.navigate("performance")
        self.app.processEvents()
        tokens = theme.colors("light")
        soft = self._rgb(tokens["accent_soft"])
        ring = self._rgb(tokens["focus_ring"])
        tree = self.window.navigation_tree
        self.assertEqual(tree.focusPolicy(), Qt.FocusPolicy.StrongFocus)
        item = self.window.nav_items["cashflow"]
        tree.setCurrentItem(item, 0)
        tree.setFocus(Qt.FocusReason.TabFocusReason)
        self.app.processEvents()
        self.assertTrue(tree.hasFocus(), "Tab-фокус не вошёл в дерево")

        def row_counters(target) -> tuple[int, int]:
            image = tree.viewport().grab().toImage()
            rect = tree.visualItemRect(target)
            ring_px = sum(1 for _, _, px in _row_pixels(image, rect) if _pixel_close(px, ring))
            soft_px = sum(1 for _, _, px in _row_pixels(image, rect) if px == soft)
            return ring_px, soft_px

        ring_px, soft_px = row_counters(item)
        self.assertEqual(ring_px, 0, "кольцо фокуса рисуется на текущей строке")
        self.assertGreater(soft_px, 0, "нет фона выделения на текущей строке")

        QTest.keyClick(tree, Qt.Key.Key_Down)
        self.app.processEvents()
        moved = tree.currentItem()
        self.assertIsNotNone(moved)
        self.assertIsNot(moved, item, "стрелка вниз не передвинула текущий пункт")
        ring_px, soft_px = row_counters(moved)
        self.assertEqual(ring_px, 0, "кольцо фокуса рисуется после стрелки")
        self.assertGreater(soft_px, 0, "фон выделения не следует за текущим пунктом")

        QTest.keyClick(tree, Qt.Key.Key_Tab)
        self.app.processEvents()
        self.assertFalse(tree.hasFocus(), "Tab не увёл фокус из дерева")
        ring_px, soft_px = row_counters(moved)
        self.assertEqual(ring_px, 0, "кольцо фокуса осталось после ухода фокуса")
        self.assertGreater(soft_px, 0, "выделение пропало после ухода фокуса")

    def test_chart_focus_uses_theme_ring_color(self):
        self.window.navigate("performance")
        self.window.set_ui_theme("dark")
        self.app.processEvents()
        chart = self.window.analysis_page.cards[0].chart
        chart.setFocus(Qt.FocusReason.TabFocusReason)
        self.app.processEvents()
        image = chart.grab().toImage()
        counter = self._count(image)
        self.assertGreater(counter[self._rgb(theme.DARK_COLORS["focus_ring"])], 0)
        self.assertEqual(counter[self._rgb(theme.LIGHT_COLORS["accent"])], 0)

    # ------------------------------------------------------------- предпочтение
    def test_preference_saved_per_application_not_project(self):
        settings = QSettings(theme.SETTINGS_ORGANIZATION, theme.SETTINGS_APPLICATION)
        self.addCleanup(settings.clear)
        isolated_home = os.environ.get("VALUE_LAB_TEST_SETTINGS_HOME")
        if isolated_home:  # прогон вне pytest не имеет изоляции — проверка пропускается
            self.assertTrue(settings.fileName().startswith(isolated_home), settings.fileName())
        self.window.set_ui_theme("dark")
        self.app.processEvents()
        self.assertEqual(theme.load_preference(), "dark")
        self.assertEqual(settings.value(theme.PREFERENCE_KEY), "dark")
        # имитация перезапуска: apply_theme без имени берёт сохранённое предпочтение
        theme.apply_theme(self.app)
        self.assertEqual(theme.current_theme(), "dark")
        self.assertEqual(self.app.styleSheet(), theme.build_stylesheet("dark"))

    def test_first_run_saves_existing_light_theme(self):
        settings = QSettings(theme.SETTINGS_ORGANIZATION, theme.SETTINGS_APPLICATION)
        settings.clear()
        settings.sync()
        self.assertFalse(settings.contains(theme.PREFERENCE_KEY))
        theme.apply_theme(self.app)
        self.assertEqual(theme.load_preference(), "light")
        self.assertEqual(settings.value(theme.PREFERENCE_KEY), "light")
        settings.clear()

    # ------------------------------------------------------------------ QSS/GUI
    def test_widgets_polish_without_stylesheet_warnings(self):
        for name in theme.THEME_NAMES:
            with self.subTest(theme=name):
                theme.apply_theme(self.app, name)
                messages: list[str] = []
                previous = qInstallMessageHandler(lambda mode, context, text: messages.append(text))
                try:
                    widgets = [QDialog(), QComboBox(), QTableWidget(2, 2), QMenu(), QWidget()]
                    widgets[0].setObjectName("parameters_probe")
                    for widget in widgets:
                        widget.ensurePolished()
                        widget.adjustSize()
                        widget.grab()
                        widget.deleteLater()
                    self.window.ensurePolished()
                    self.app.processEvents()
                finally:
                    qInstallMessageHandler(previous)
                problems = [
                    text for text in messages
                    if "could not parse" in text.lower() or "unknown property" in text.lower()
                ]
                self.assertEqual(problems, [], f"{name}: Qt не разобрал QSS: {problems}")

    # ------------------------------------------------------------------ помощники
    @staticmethod
    def _rgb(hex_color: str) -> tuple[int, int, int]:
        return _rgb_of(hex_color)

    @staticmethod
    def _sample(widget) -> tuple[int, int, int]:
        image = widget.grab().toImage()
        color = image.pixelColor(max(1, image.width() // 2), max(1, image.height() - 6))
        return color.red(), color.green(), color.blue()

    @staticmethod
    def _count(image) -> Counter:
        counter: Counter = Counter()
        for y in range(image.height()):
            for x in range(image.width()):
                color = image.pixelColor(x, y)
                counter[(color.red(), color.green(), color.blue())] += 1
        return counter

    @classmethod
    def _near_item(cls, tree, item) -> Counter:
        image = tree.viewport().grab().toImage()
        rect = tree.visualItemRect(item)
        counter: Counter = Counter()
        for y in range(max(0, rect.top() - 3), min(image.height(), rect.bottom() + 4)):
            for x in range(max(0, rect.left() - 3), min(image.width(), rect.right() + 4)):
                color = image.pixelColor(x, y)
                counter[(color.red(), color.green(), color.blue())] += 1
        return counter

    @classmethod
    def _bright_share(cls, image) -> float:
        bright = 0
        total = 0
        for y in range(0, image.height(), 3):
            for x in range(0, image.width(), 3):
                color = image.pixelColor(x, y)
                values = [color.red() / 255, color.green() / 255, color.blue() / 255]
                linear = [v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in values]
                if 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2] > 0.85:
                    bright += 1
                total += 1
        return bright / max(total, 1)

    @classmethod
    def _palette_of(cls, image) -> set:
        seen = set()
        for y in range(0, image.height(), 5):
            for x in range(0, image.width(), 5):
                color = image.pixelColor(x, y)
                seen.add((color.red(), color.green(), color.blue()))
        return seen


@unittest.skipUnless(HAS_QT, "PySide6 не установлен")
class CapturedScreenshotTest(unittest.TestCase):
    """Артефакты съёмки: кадры 1024×768 декодируются, без рамки в ветке и без
    фокусного кольца в строке; выделение — спокойный фон.

    Регрессия на саму партию снимков experiments/008_dark_theme/screenshots/:
    проверяется, что кадр, его sha256 и пиксельные факты в checks.json
    согласованы, branch-отступ выбранной строки чист, а в самой строке нет
    пикселей focus_ring (VL-SA-010: собственное пунктирное кольцо удалено,
    ориентир — только заливка accent_soft). Правила здесь свои (не из скрипта
    съёмки), чтобы проверка была независимой.
    """

    CHECKS = ROOT / "experiments" / "008_dark_theme" / "checks.json"

    def test_captured_shots_decode_and_keep_branch_indent_clean(self):
        import hashlib
        import json

        from PySide6.QtGui import QImage

        if not self.CHECKS.is_file():  # pragma: no cover - артефакты не на месте
            self.skipTest(f"нет журнала съёмки: {self.CHECKS}")
        facts = json.loads(self.CHECKS.read_text(encoding="utf-8"))
        self.assertTrue(facts["all_saved"], "съёмка сообщила о несохранённых кадрах")
        self.assertTrue(facts["all_decoded"], "съёмка сообщила о недекодируемых кадрах")
        self.assertTrue(facts["branch_indent_clean"], "съёмка зафиксировала рамку в branch-отступе")
        self.assertTrue(facts["expand_arrows_visible"], "съёмка зафиксировала исчезновение стрелок")
        self.assertEqual(facts["violations"], [])
        self.assertEqual(len(facts["screenshots"]), 5, "ожидаются пять кадров: 4 тёмных + светлая навигация")
        checked_leaf = checked_parent = 0
        for record in facts["screenshots"]:
            path = ROOT / record["file"]
            name = path.name
            self.assertTrue(path.is_file(), f"нет кадра {name}")
            data = path.read_bytes()
            self.assertEqual(hashlib.sha256(data).hexdigest(), record["sha256"],
                             f"{name}: байты кадра не совпадают с sha256 из checks.json")
            image = QImage(str(path))
            self.assertFalse(image.isNull(), f"{name}: кадр не декодируется")
            self.assertEqual((image.width(), image.height()), (1024, 768), f"{name}: размер кадра")
            self.assertEqual(record["decoded_size"], record["size"], f"{name}: размер после декодирования")
            tokens = theme.colors(record["theme"])
            strip = _strip_report(image, record["nav_branch"]["branch_strip"], tokens)
            label = f"{name} ({record['nav_branch']['row']})"
            self.assertEqual(strip["accent"], 0, f"{label}: accent-рамка в branch-отступе кадра")
            self.assertEqual(strip["ring"], 0, f"{label}: кольцо фокуса в branch-отступе кадра")
            self.assertEqual(strip["chromatic"], 0, f"{label}: цветная рамка в branch-отступе кадра")
            # VL-SA-010: в самой строке тоже не бывает пикселей focus_ring
            # (пунктирное кольцо удалено), а спокойный фон выделения обязателен.
            rx, ry, rw, rh = record["nav_branch"]["row_rect_on_shot"]
            ring_px = soft_px = 0
            for y in range(max(0, ry), min(image.height(), ry + rh)):
                for x in range(max(0, rx), min(image.width(), rx + rw)):
                    color = image.pixelColor(x, y)
                    pixel = (color.red(), color.green(), color.blue())
                    ring_px += int(_pixel_close(pixel, _rgb_of(tokens["focus_ring"])))
                    soft_px += int(pixel == _rgb_of(tokens["accent_soft"]))
            self.assertEqual(ring_px, 0, f"{label}: пунктирное кольцо фокуса на кадре")
            self.assertGreater(soft_px, (rw * rh) // 3,
                               f"{label}: фон выделения не покрывает строку ({soft_px} px)")
            if record["nav_branch"]["has_children"]:
                checked_parent += 1
                self.assertEqual(strip["foreign"], record["nav_branch"]["branch_arrow_px"],
                                 f"{label}: пиксели стрелки раскрытия изменились")
                self.assertGreater(strip["foreign"], 0, f"{label}: у строки с детьми нет стрелки")
            else:
                checked_leaf += 1
                self.assertEqual(strip["foreign"], 0, f"{label}: постороннее в branch-отступе кадра: {strip['samples']}")
        self.assertGreaterEqual(checked_leaf, 4, "нужны листья: именно они показывали пустую коробку")
        self.assertEqual(checked_parent, 1, "нужен родитель со стрелкой раскрытия")


if __name__ == "__main__":
    unittest.main()
