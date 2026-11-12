"""Точка запуска Any Economica."""
from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QTimer

from value_lab.ui.main_window import MainWindow, get_application


def _opt(argv: list, name: str) -> Optional[str]:
    if name in argv:
        i = argv.index(name)
        if i + 1 < len(argv):
            return argv[i + 1]
    return None


def run(argv: Optional[list] = None) -> int:
    argv = list(sys.argv if argv is None else argv)
    smoke = "--smoke" in argv or os.environ.get("VALUE_LAB_SMOKE") == "1"
    project = _opt(argv, "--project")
    boeing = _opt(argv, "--import-boeing")
    app = get_application(argv[:1])
    holder: dict = {}
    window = MainWindow(on_open=lambda: holder["w"].open_project_dialog())
    holder["w"] = window
    window.show()
    if project:
        window._safe(lambda: window.open_project_file(Path(project)))
    elif boeing:
        window._safe(lambda: window.import_boeing_corpus_action(Path(boeing)))
    if smoke:
        QTimer.singleShot(200, window.close)
        QTimer.singleShot(300, app.quit)
    return app.exec()
