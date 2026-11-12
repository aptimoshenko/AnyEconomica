"""Smoke-тест Qt-оболочки. Пропускается, если PySide6 не установлен."""
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    from PySide6.QtCore import QTimer
    from value_lab.ui.main_window import MainWindow, get_application
    HAS_QT = True
except ImportError:
    HAS_QT = False


@unittest.skipUnless(HAS_QT, "PySide6 не установлен")
class MainWindowSmokeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = get_application()

    def setUp(self):
        self.opened = []
        self.window = MainWindow(on_open=lambda: self.opened.append(True))
        self.window.show()

    def tearDown(self):
        from conftest import drain_deferred_deletions

        self.window.close()
        self.window.deleteLater()
        drain_deferred_deletions(self.app)

    def test_single_application(self):
        self.assertIs(get_application(), self.app)

    def test_title_and_object_name(self):
        self.assertEqual(self.window.windowTitle(), "Any Economica")
        self.assertEqual(self.window.objectName(), "main_window")
        self.assertTrue(self.window.isVisible())

    def test_empty_state(self):
        self.assertEqual(self.window.empty_label.text(), "Проект не открыт")

    def test_actions(self):
        self.assertEqual(self.window.open_action.text(), "Открыть…")
        self.assertEqual(self.window.exit_action.text(), "Выход")
        for act in self.window.disabled_actions:
            self.assertFalse(act.isEnabled())

    def test_open_callback_injected(self):
        self.window.open_action.trigger()
        self.assertEqual(self.opened, [True])

    def test_open_disabled_without_callback(self):
        w = MainWindow()
        self.assertFalse(w.open_action.isEnabled())
        w.close()

    def test_exit_closes_via_timer(self):
        QTimer.singleShot(50, self.window.exit_action.trigger)
        QTimer.singleShot(150, self.app.quit)
        self.app.exec()
        self.assertFalse(self.window.isVisible())


if __name__ == "__main__":
    unittest.main()
