"""Сквозной демонстрационный проход (docs/ACCEPTANCE.md) в offscreen-режиме."""
import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw" / "boeing" / "Отчеты Боинг Метт"

try:
    from value_lab.ui.main_window import MainWindow, get_application
    HAS_QT = True
except ImportError:
    HAS_QT = False


@unittest.skipUnless(HAS_QT and RAW.exists(), "PySide6 или корпус Boeing недоступны")
class EndToEndWorkflowTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = get_application()

    def test_full_demo_path(self):
        w = MainWindow(on_open=lambda: None)
        w.show()
        self.assertFalse(w.save_action.isEnabled())
        # 1. импорт
        st = w.import_boeing_corpus_action(RAW)
        self.assertEqual(len(st.coverage), 20)
        self.assertEqual(w.coverage_table.rowCount(), 20)
        self.assertTrue(all(not c.missing_core_metrics for c in st.coverage))
        self.assertTrue(w.save_action.isEnabled() and w.export_action.isEnabled())
        self.assertEqual(w.navigation_tree.topLevelItemCount(), 1)
        w.navigate("performance")
        self.assertIs(w.pages.currentWidget(), w.analysis_page)
        self.assertFalse(hasattr(w, "report_preview"))
        # 2. режимы истории и источник
        for mode in ("as_of", "latest"):
            w.history_mode_combo.setCurrentIndex(w.history_mode_combo.findData(mode))
            w.recalculate()
            self.assertEqual(w.state.history_mode, mode)
        card = w.inspect_observation("revenue", 2024)
        for token in ("2024.xls", "INCOME_STATEMENT", "66517"):
            self.assertIn(token, card)
        self.assertRegex(card, r"SHA-256: [0-9a-f]{64}")
        self.assertIn("66517", w.provenance_box.toPlainText())
        # 3. WACC
        def ep_2024():
            return w.state.diagnostics[-1].economic_profit.value
        ep_before = ep_2024()
        w.wacc_spin.setValue(8.5)
        w.recalc_button.click()
        from PySide6.QtTest import QTest
        import time
        deadline = time.monotonic() + 15
        while w.busy and time.monotonic() < deadline:
            QTest.qWait(20)
        self.assertFalse(w.busy)
        self.assertAlmostEqual(w.state.wacc, 0.085)
        self.assertNotEqual(ep_before, ep_2024())
        # 4. сценарии
        self.assertEqual(len(w.state.scenario_bundles), 3)
        before = w.state.scenario_bundles[0].dcf.value_operations
        w.update_scenario_driver(0, "operating_margin", 4, 0.11)
        w.update_scenario_driver(0, "capex_ratio", 0, 0.04)
        b = w.state.scenario_bundles[0]
        self.assertNotEqual(before, b.dcf.value_operations)
        self.assertAlmostEqual(b.dcf.value_operations, b.ep_valuation, delta=1e-6)
        for b in w.state.scenario_bundles:
            self.assertAlmostEqual(b.dcf.value_operations, b.ep_valuation, delta=1e-6)
        # 5. сохранение, повторное открытие, экспорт
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "demo.valuelab.json"
            w.save_project_file(p)
            ref = [x.dcf.value_operations for x in w.state.scenario_bundles]
            ep_ref = ep_2024()
            w.close()
            w.deleteLater()  # close() не освобождает C++ окно: не копим мусор до конца прогона
            w2 = MainWindow(on_open=lambda: None)
            w2.open_project_file(p)
            self.assertEqual([x.dcf.value_operations for x in w2.state.scenario_bundles], ref)
            self.assertEqual(w2.state.diagnostics[-1].economic_profit.value, ep_ref)
            self.assertAlmostEqual(w2.state.wacc, 0.085)
            files = w2.export_bundle(Path(td) / "export")
            self.assertTrue(files)
            for f in files.values():
                self.assertTrue(Path(f).is_file() and Path(f).stat().st_size > 0, f)
            w2.close()
            w2.deleteLater()
            from conftest import drain_deferred_deletions

            drain_deferred_deletions(self.app)


if __name__ == "__main__":
    unittest.main()
