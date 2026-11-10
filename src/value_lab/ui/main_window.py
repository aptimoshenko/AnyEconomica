"""Главное окно-оболочка Value Lab. Без бизнес-логики и без данных."""
from __future__ import annotations

from typing import Callable, Optional

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QApplication, QLabel, QMainWindow

OpenCallback = Callable[[], None]


class MainWindow(QMainWindow):
    """Честная оболочка: заголовок, пустое состояние, «Открыть…» и «Выход»."""

    def __init__(self, on_open: Optional[OpenCallback] = None, parent=None) -> None:
        super().__init__(parent)
        self._on_open = on_open
        self.setObjectName("main_window")
        self.setWindowTitle("Value Lab")
        self.resize(900, 600)

        self.empty_label = QLabel("Проект не открыт", self)
        self.empty_label.setObjectName("empty_state_label")
        self.empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setCentralWidget(self.empty_label)

        menu = self.menuBar().addMenu("Файл")
        self.open_action = QAction("Открыть…", self)
        self.open_action.setObjectName("action_open")
        self.open_action.setEnabled(on_open is not None)
        self.open_action.triggered.connect(self._handle_open)
        menu.addAction(self.open_action)

        # Нереализованные функции — честно отключены.
        self.disabled_actions = []
        for name, oid in (("Сохранить", "action_save"), ("Экспорт…", "action_export")):
            act = QAction(name, self)
            act.setObjectName(oid)
            act.setEnabled(False)
            menu.addAction(act)
            self.disabled_actions.append(act)

        menu.addSeparator()
        self.exit_action = QAction("Выход", self)
        self.exit_action.setObjectName("action_exit")
        self.exit_action.triggered.connect(self.close)
        menu.addAction(self.exit_action)

        self.statusBar().showMessage("Проект не открыт")

    def _handle_open(self) -> None:
        if self._on_open is not None:
            self._on_open()


def get_application(argv: Optional[list] = None) -> QApplication:
    """Возвращает существующий QApplication или создаёт единственный."""
    app = QApplication.instance()
    if app is None:
        app = QApplication(argv if argv is not None else [])
    return app
