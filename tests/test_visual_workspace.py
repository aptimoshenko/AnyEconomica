"""Native Qt navigation, chart interaction and report regression checks."""

import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
try:
    from PySide6.QtWidgets import QApplication
    HAS_QT = True
except ImportError:
    HAS_QT = False

ROOT = Path(__file__).resolve().parents[1]
PROJECT = ROOT / "experiments/003_full_pipeline/boeing_2005_2024.valuelab.json"


@unittest.skipUnless(HAS_QT, "Qt runtime unavailable")
class VisualWorkspaceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Do not hide errors in the new UI as missing-PySide skips.
        from value_lab.ui.main_window import get_application
        cls.app = get_application([])

    def setUp(self):
        from value_lab.ui.main_window import MainWindow
        self.window = MainWindow(on_open=lambda: None)
        self.window.resize(1400, 900)
        self.window.open_project_file(PROJECT)
        self.window.show()
        self.app.processEvents()

    def tearDown(self):
        from conftest import drain_deferred_deletions

        self.window.close()
        self.window.deleteLater()
        drain_deferred_deletions(self.app)

    def test_company_tree_and_overview_default(self):
        w = self.window
        self.assertEqual(w.navigation_tree.topLevelItemCount(), 1)
        self.assertIs(w.pages.currentWidget(), w.overview_scroll)
        self.assertFalse(w.source_dock.isVisible())
        self.assertFalse(hasattr(w, "report_preview"))
        self.assertFalse(w.parameters_dialog.isVisible())

    def test_all_metric_groups_and_table_remain_accessible(self):
        from value_lab.ui.analysis_model import GROUPS
        w = self.window
        for key, (_, metrics) in GROUPS.items():
            with self.subTest(group=key):
                w.navigate(key)
                self.app.processEvents()
                self.assertEqual([c.key for c in w.analysis_page.cards], list(metrics))
                self.assertTrue(all(c.chart.points for c in w.analysis_page.cards))
        w.navigate("diagnostics")
        self.assertGreater(w.diagnostics_table.rowCount(), 0)

    def test_selected_year_is_synchronized_and_source_is_contextual(self):
        from PySide6.QtCore import Qt
        from PySide6.QtTest import QTest
        w = self.window
        w.navigate("performance")
        self.app.processEvents()
        card = w.analysis_page.cards[0]
        card.chart.setFocus()
        QTest.keyClick(card.chart, Qt.Key.Key_Home)
        self.assertTrue(all(c.chart.selected_year == 2005 for c in w.analysis_page.cards))
        QTest.keyClick(card.chart, Qt.Key.Key_Enter)
        self.app.processEvents()
        self.assertTrue(w.source_dock.isVisible())
        self.assertIn("2005", w.provenance_box.toPlainText())
        self.assertIn("SHA-256", w.provenance_box.toPlainText())

    def test_single_metric_and_small_window(self):
        w = self.window
        w.navigate("value")
        w.analysis_page.metric_combo.setCurrentIndex(2)
        self.assertEqual(len(w.analysis_page.cards), 1)
        w.resize(1024, 768)
        self.app.processEvents()
        self.assertLessEqual(w.width(), 1024)
        self.assertEqual(w.analysis_page._columns, 1)
        self.assertGreaterEqual(w.analysis_page.cards[0].chart.width(), 100)

    def test_export_report_without_preview_preserves_comment(self):
        w = self.window
        w.analyst_comment_edit.setPlainText("Комментарий визуального анализа")
        with tempfile.TemporaryDirectory() as td:
            path = w.export_report(Path(td) / "report.md", sections=())
            self.assertIn("Комментарий визуального анализа", path.read_text(encoding="utf-8"))
        self.assertIs(w.pages.currentWidget(), w.overview_scroll)

    def test_chart_png_export(self):
        w = self.window
        w.navigate("performance")
        self.app.processEvents()
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "revenue.png"
            self.assertTrue(w.analysis_page.cards[0].save_png(path))
            self.assertTrue(path.read_bytes().startswith(b"\x89PNG\r\n\x1a\n"))

    def test_source_panel_stays_readable_on_small_window(self):
        w = self.window
        w.resize(1024, 768)
        self.app.processEvents()
        w._inspect_chart_metric("revenue", 2024)
        self.app.processEvents()
        self.assertTrue(w.source_dock.isFloating())
        self.assertGreaterEqual(w.provenance_box.width(), 320)
        self.assertLessEqual(w.width(), 1024)

    def test_missing_metric_can_be_inspected_and_rendered(self):
        import dataclasses
        from value_lab.domain.results import Issue, Metric
        w = self.window
        first = dataclasses.replace(w.state.diagnostics[0], roic=Metric(None, (Issue("missing_opening", "Нет капитала на начало года"),)))
        w.state = dataclasses.replace(w.state, diagnostics=(first, *w.state.diagnostics[1:]))
        w.analysis_page.set_rows(w.state.diagnostics)
        w.navigate("value")
        w._inspect_chart_metric("roic", 2005)
        self.assertIn("N/A", w.provenance_box.toPlainText())
        self.assertIn("начал", w.provenance_box.toPlainText().lower())
        self.assertFalse(w.grab().isNull())
