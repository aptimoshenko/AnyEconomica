"""Общие условия прогона тестов.

1. Статический отчёт рисуется Matplotlib на backend Agg независимо от того,
   какой Qt-платформенный плагин выбран для GUI-тестов.
2. Тема приложения сохраняется в QSettings уровня приложения (не в файле
   финансового проекта). Тесты не должны читать и портить реальные
   предпочтения пользователя, поэтому до импорта Qt процессу устанавливается
   project-local XDG_CONFIG_HOME во временный каталог: именно оттуда Qt берёт
   ConfigLocation для IniFormat. (QSettings.setPath на переносимых сборках
   PySide6 путь явных org/app не переносит — проверено на 6.8.3.)
   Настройки ОС не изменяются: переменная живёт только в процессе тестов.
"""
from __future__ import annotations

import os
import tempfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["MPLBACKEND"] = "Agg"

# Изоляция настроек должна появиться до первого обращения Qt к QStandardPaths.
if not os.environ.get("VALUE_LAB_TEST_SETTINGS_HOME"):
    _isolated_home = tempfile.mkdtemp(prefix="value-lab-qt-settings-")
    os.environ["XDG_CONFIG_HOME"] = _isolated_home
    os.environ["VALUE_LAB_TEST_SETTINGS_HOME"] = _isolated_home

import pytest  # noqa: E402

try:
    from PySide6.QtCore import QSettings

    from value_lab.ui import theme
    HAS_QT = True
except ImportError:  # pragma: no cover - окружение без PySide6
    HAS_QT = False


@pytest.fixture(scope="session", autouse=True)
def isolated_qsettings():
    """Каталог настроек прогона: XDG_CONFIG_HOME вместо домашнего каталога пользователя."""
    if not HAS_QT:  # pragma: no cover - окружение без PySide6
        yield None
        return
    from PySide6.QtCore import QStandardPaths

    location = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.ConfigLocation)
    expected = os.environ["VALUE_LAB_TEST_SETTINGS_HOME"]
    assert location.startswith(expected), (
        f"Qt пишет настройки вне изоляции тестов: {location} != {expected}"
    )
    yield expected


@pytest.fixture(autouse=True)
def clean_theme_preferences(isolated_qsettings):
    """Каждый тест стартует без предпочтения темы и не оставляет его после себя."""
    if not HAS_QT:  # pragma: no cover - окружение без PySide6
        yield None
        return
    settings = QSettings(theme.SETTINGS_ORGANIZATION, theme.SETTINGS_APPLICATION)
    settings.clear()
    settings.sync()
    yield settings.fileName()
    settings.clear()
    settings.sync()


def drain_deferred_deletions(app) -> None:
    """Доставляет DeferredDelete-события от deleteLater().

    Вне запущенного event loop их больше никто не обрабатывает: закрытые через
    close() окна оставались живыми, и каждая последующая смена темы/QSS
    переполировывала все накопленные окна (деградация времени прогона,
    приёмка VL-SA-009). Вызывать из tearDown после deleteLater().
    """
    from PySide6.QtCore import QCoreApplication, QEvent

    app.processEvents()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
