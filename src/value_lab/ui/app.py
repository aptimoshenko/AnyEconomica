"""Точка запуска оболочки Value Lab."""
from __future__ import annotations

import os
import sys
from typing import Optional

from PySide6.QtCore import QTimer

from value_lab.ui.main_window import MainWindow, get_application


def run(argv: Optional[list] = None) -> int:
    argv = list(sys.argv if argv is None else argv)
    smoke = "--smoke" in argv or os.environ.get("VALUE_LAB_SMOKE") == "1"
    app = get_application([a for a in argv if a != "--smoke"])
    window = MainWindow(on_open=None)  # открытие проекта ещё не подключено
    window.show()
    if smoke:
        QTimer.singleShot(200, window.close)
        QTimer.singleShot(300, app.quit)
    return app.exec()
