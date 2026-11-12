"""Тесты дизайн-системы value_lab.ui.theme (VL-SA-006).

Основные проверки — чистый Python: структура COLORS, контраст WCAG,
состав QSS, отсутствие сетевых шрифтов, отложенный импорт Qt.
Класс с суффиксом QtTest требует PySide6 и пропускается без него.
"""
from __future__ import annotations

import ast
import os
import re
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from value_lab.ui import theme
from value_lab.ui.theme import COLORS, build_stylesheet

REQUIRED_KEYS = (
    "background",
    "surface",
    "text",
    "muted",
    "border",
    "accent",
    "positive",
    "negative",
)

NAMED_SELECTORS = (
    "navigation_tree",
    "page_heading",
    "page_subtitle",
    "metric_card",
    "metric_name",
    "metric_value",
    "metric_detail",
    "chart_card",
    "chart_title",
    "context_panel",
)

GENERIC_SELECTORS = (
    "QTreeWidget",
    "QPushButton",
    "QTableWidget",
    "QHeaderView",
    "QMenuBar",
    "QMenu",
)

_RULE_RE = re.compile(r"([^{}]+)\{([^{}]*)\}")
_HEX_RE = re.compile(r"#[0-9A-Fa-f]{6}\b")


def _relative_luminance(hex_color: str) -> float:
    h = hex_color.lstrip("#")
    channels = []
    for i in (0, 2, 4):
        c = int(h[i : i + 2], 16) / 255.0
        channels.append(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4)
    r, g, b = channels
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _contrast(a: str, b: str) -> float:
    la, lb = _relative_luminance(a), _relative_luminance(b)
    if la < lb:
        la, lb = lb, la
    return (la + 0.05) / (lb + 0.05)


def _rules(qss: str) -> list[tuple[str, str]]:
    """Список (селектор, тело_правила) без комментариев."""
    stripped = re.sub(r"/\*.*?\*/", "", qss, flags=re.S)
    out = []
    for selector, body in _RULE_RE.findall(stripped):
        out.append((" ".join(selector.split()), " ".join(body.split())))
    return out


class ColorsTest(unittest.TestCase):
    def test_plain_str_dict(self):
        self.assertIsInstance(COLORS, dict)
        for key, value in COLORS.items():
            self.assertIsInstance(key, str)
            self.assertIsInstance(value, str)

    def test_required_keys_present(self):
        for key in REQUIRED_KEYS:
            self.assertIn(key, COLORS, f"COLORS обязан содержать ключ {key!r}")

    def test_hex_format(self):
        for key, value in COLORS.items():
            self.assertRegex(value, r"^#[0-9A-F]{6}$")

    def test_text_on_surface_contrast(self):
        ratio = _contrast(COLORS["text"], COLORS["surface"])
        self.assertGreaterEqual(ratio, 4.5, f"text/surface = {ratio:.2f}")

    def test_secondary_and_semantic_contrast(self):
        for key in ("muted", "accent", "positive", "negative"):
            ratio = _contrast(COLORS[key], COLORS["surface"])
            self.assertGreaterEqual(ratio, 4.5, f"{key}/surface = {ratio:.2f}")
        ratio = _contrast(COLORS["muted"], COLORS["background"])
        self.assertGreaterEqual(ratio, 4.5, f"muted/background = {ratio:.2f}")
        on_accent = COLORS.get("on_accent", "#FFFFFF")
        ratio = _contrast(on_accent, COLORS["accent"])
        self.assertGreaterEqual(ratio, 4.5, f"on_accent/accent = {ratio:.2f}")


class StylesheetTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.qss = build_stylesheet()
        cls.rules = _rules(cls.qss)

    def test_returns_nonempty_str_and_deterministic(self):
        self.assertIsInstance(self.qss, str)
        self.assertTrue(self.qss.strip())
        self.assertEqual(self.qss, build_stylesheet())

    def test_named_selectors_present(self):
        for name in NAMED_SELECTORS:
            self.assertIn(
                f"#{name}",
                self.qss,
                f"QSS обязан содержать правило по objectName #{name}",
            )

    def test_generic_widget_selectors_present(self):
        selectors = " ".join(sel for sel, _ in self.rules)
        for widget in GENERIC_SELECTORS:
            self.assertRegex(selectors, rf"\b{widget}\b")

    def test_focus_rules_use_accent_and_are_visible(self):
        focus_rules = [(sel, body) for sel, body in self.rules if ":focus" in sel]
        self.assertGreaterEqual(len(focus_rules), 2, "нужны правила клавиатурного фокуса")
        accent = COLORS["accent"]
        visible = [
            body
            for _, body in focus_rules
            if accent in body and re.search(r"(outline|border)\s*:", body)
        ]
        self.assertTrue(visible, f"фокус-правила должны рисовать рамку/обводку цветом {accent}")

    def test_selection_and_disabled_states_defined(self):
        selectors = " ".join(sel for sel, _ in self.rules)
        self.assertRegex(selectors, r":selected")
        self.assertRegex(selectors, r":disabled")
        disabled_bodies = [body for sel, body in self.rules if ":disabled" in sel]
        self.assertTrue(all("color" in body for body in disabled_bodies))

    def test_base_font_size_in_range(self):
        self.assertIn(theme.BASE_POINT_SIZE, (10, 11))
        self.assertRegex(self.qss, rf"font-size:\s*{theme.BASE_POINT_SIZE}pt")

    def test_no_remote_fonts_or_external_resources(self):
        lowered = self.qss.lower()
        for forbidden in ("http://", "https://", "@import", "@font-face", "url("):
            self.assertNotIn(forbidden, lowered, f"QSS не должен содержать {forbidden}")

    def test_only_palette_colors_used(self):
        allowed = {v.upper() for v in COLORS.values()}
        used = {h.upper() for h in _HEX_RE.findall(self.qss)}
        self.assertTrue(used, "в QSS ожидаются цвета из COLORS")
        self.assertLessEqual(used, allowed, f"цвета вне палитры: {used - allowed}")

    def test_no_fixed_sizes_on_controls_and_cards(self):
        size_re = re.compile(r"(?<![-\w])(min-|max-)?(width|height)\s*:")
        for sel, body in self.rules:
            if "QScrollBar" in sel:
                continue  # узкие полосы прокрутки — допустимое исключение
            if re.search(r"QPushButton|QLineEdit|QComboBox|#metric_card|#chart_card", sel):
                self.assertFalse(size_re.search(body), f"фиксированный размер в правиле: {sel}")

    def test_no_shadows_or_gradients(self):
        lowered = self.qss.lower()
        for forbidden in ("box-shadow", "qlineargradient", "qradialgradient", "text-shadow"):
            self.assertNotIn(forbidden, lowered)


class DeferredQtImportTest(unittest.TestCase):
    def test_module_has_no_top_level_qt_import(self):
        path = Path(theme.__file__)
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in tree.body:
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                names = [node.module or ""]
            else:
                continue
            for name in names:
                self.assertFalse(
                    name.split(".")[0] in ("PySide6", "PySide2", "PyQt6", "PyQt5"),
                    f"Qt импортируется на уровне модуля: import {name}",
                )

    def test_apply_theme_rejects_none_without_creating_app(self):
        with self.assertRaises(ValueError):
            theme.apply_theme(None)


try:
    from PySide6.QtCore import qInstallMessageHandler
    from PySide6.QtGui import QColor, QFont
    from PySide6.QtWidgets import QApplication, QLabel

    HAS_QT = True
except ImportError:  # pragma: no cover - окружение без PySide6
    HAS_QT = False


@unittest.skipUnless(HAS_QT, "PySide6 не установлен")
class ApplyThemeQtTest(unittest.TestCase):
    """Реальное применение темы: палитра, шрифт, разбор QSS без предупреждений."""

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.saved = (
            cls.app.styleSheet(),
            cls.app.palette(),
            cls.app.font(),
            cls.app.style().objectName(),
        )
        cls.result = theme.apply_theme(cls.app)

    @classmethod
    def tearDownClass(cls):
        sheet, palette, font, style_name = cls.saved
        cls.app.setStyle(style_name)
        cls.app.setPalette(palette)
        cls.app.setFont(font)
        cls.app.setStyleSheet(sheet)

    def test_returns_none_and_keeps_same_app(self):
        self.assertIsNone(self.result)
        self.assertIs(QApplication.instance(), self.app)

    def test_stylesheet_applied(self):
        self.assertEqual(self.app.styleSheet(), build_stylesheet())

    def test_palette_colors(self):
        from PySide6.QtGui import QPalette

        pal = self.app.palette()
        self.assertEqual(pal.color(QPalette.ColorRole.Window), QColor(theme.COLORS["background"]))
        self.assertEqual(pal.color(QPalette.ColorRole.Base), QColor(theme.COLORS["surface"]))
        self.assertEqual(pal.color(QPalette.ColorRole.WindowText), QColor(theme.COLORS["text"]))
        self.assertEqual(pal.color(QPalette.ColorRole.Highlight), QColor(theme.COLORS["accent"]))
        self.assertEqual(
            pal.color(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Text),
            QColor(theme.COLORS.get("disabled_text", "#8A99AD")),
        )

    def test_font_is_local_sans_with_cyrillic_fallbacks(self):
        font = self.app.font()
        self.assertIn(font.pointSize(), (10, 11))
        families = font.families() if hasattr(font, "families") else [font.family()]
        self.assertTrue(families)
        for family in families:
            self.assertNotIn("http", family.lower())
        # запрашиваемые семейства — только системные кандидаты из темы
        for family in families:
            self.assertIn(family, theme.FONT_FAMILIES)
        self.assertIsInstance(font, QFont)

    def test_stylesheet_parses_without_qss_errors(self):
        messages: list[str] = []
        previous = qInstallMessageHandler(
            lambda mode, context, text: messages.append(text)
        )
        try:
            widget = QLabel("Проверка разборки QSS")
            widget.ensurePolished()
            widget.adjustSize()
        finally:
            qInstallMessageHandler(previous)
        problems = [
            m
            for m in messages
            if "could not parse" in m.lower() or "unknown property" in m.lower()
        ]
        self.assertEqual(problems, [], f"Qt не смог разобрать QSS: {problems}")


if __name__ == "__main__":
    unittest.main()
