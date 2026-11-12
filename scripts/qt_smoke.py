"""Минимальная проверка Qt runtime/packaging, не главное приложение Any Economica."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QLabel, QVBoxLayout, QWidget


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--screenshot", type=Path)
    args = parser.parse_args()

    app = QApplication.instance() or QApplication(sys.argv[:1])
    window = QWidget()
    window.setObjectName("qtSmokeWindow")
    window.setWindowTitle("Any Economica — проверка Qt")
    layout = QVBoxLayout(window)
    layout.addWidget(QLabel("Qt запущен. Это проверка среды, не готовое приложение."))
    window.resize(520, 100)
    window.show()

    def capture_and_quit() -> None:
        if args.screenshot:
            args.screenshot.parent.mkdir(parents=True, exist_ok=True)
            if not window.grab().save(str(args.screenshot)):
                app.exit(2)
                return
        app.quit()

    QTimer.singleShot(150, capture_and_quit)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
