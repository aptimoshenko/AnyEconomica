"""Доказательный монтаж «было/стало» по branch-отступу навигации (VL-SA-009).

Собирает из кадров одной и той же сцены увеличенные полосы branch-отступа:
прежняя партия (before_20261112_focusfix, с «пустой синей коробкой») и
действующая партия (screenshots/). Плюс строка с детьми — чтобы было видно,
что стрелка раскрытия осталась.

Запуск из корня репозитория:

    LD_LIBRARY_PATH=.cache/qt-runtime/sysroot/lib/x86_64-linux-gnu:.cache/qt-runtime/sysroot/usr/lib/x86_64-linux-gnu \
    FONTCONFIG_FILE=.cache/qt-runtime/fonts.conf \
    QT_QPA_PLATFORM=offscreen \
    .venv/bin/python experiments/008_dark_theme/make_branch_strip_evidence.py

Кадр сохраняется с проверкой bool; файл пересоздаётся, исходные снимки не
изменяются. Только PySide6 (QImage/QPainter), без новых зависимостей.
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["XDG_CONFIG_HOME"] = str(Path(tempfile.mkdtemp(prefix="vl008-evidence-")))

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "src"))

from PySide6.QtCore import QPoint, QRect, Qt  # noqa: E402
from PySide6.QtGui import QColor, QFont, QGuiApplication, QImage, QPainter, QPen  # noqa: E402

from value_lab.ui import theme  # noqa: E402

OUT = HERE / "branch_strip_before_after.png"
BEFORE = HERE / "before_20261112_focusfix"
AFTER = HERE / "screenshots"
CHECKS = HERE / "checks.json"
ZOOM = 3
X_LIMIT = 60          # branch-отступ строки листа: x 6..53
CROP_WIDTH = 190
PADDING = 4
GAP = 6
#: Кадры, в которых сравнивается строка без детей (именно она показывала коробку).
COMPARE = (
    ("light_05_navigation_focus_1024x768.png", "light"),
    ("dark_03_forecast_1024x768.png", "dark"),
)
#: Кадр строки с детьми: контролируем стрелку раскрытия (после правки).
ARROW_SHOT = ("dark_01_overview_1024x768.png", "dark")


def chromatic_box(image, x_limit: int, tokens) -> tuple[int, int] | None:
    """y-диапазон строки, в полосе ветки которой есть насыщенно-цветная краска."""
    surface = QColor(tokens["surface"])
    soft = QColor(tokens["accent_soft"])
    ys = []
    for y in range(image.height()):
        for x in range(0, x_limit):
            color = image.pixelColor(x, y)
            pixel = (color.red(), color.green(), color.blue())
            allowed = (
                (surface.red(), surface.green(), surface.blue()),
                (soft.red(), soft.green(), soft.blue()),
            )
            if pixel in allowed:
                continue
            if max(pixel) - min(pixel) > 60:
                ys.append(y)
                break
    if not ys:
        return None
    return min(ys), max(ys)


def crop_band(image, y0: int, y1: int) -> QImage:
    """Полоса branch-отступа с увеличением ZOOM (x 0..CROP_WIDTH)."""
    rect = QRect(0, max(0, y0 - PADDING), min(image.width(), CROP_WIDTH), (y1 - y0) + 1 + 2 * PADDING)
    band = image.copy(rect)
    scaled = band.scaled(band.width() * ZOOM, band.height() * ZOOM,
                         Qt.AspectRatioMode.IgnoreAspectRatio,
                         Qt.TransformationMode.FastTransformation)
    return scaled


def labelled(band: QImage, caption: str, tokens) -> QImage:
    """Слева — подпись состояния, справа — увеличенная полоса."""
    font = QFont()
    font.setPointSize(9)
    label_width = 120
    tile = QImage(label_width + band.width(), band.height(), QImage.Format.Format_RGB32)
    painter = QPainter(tile)
    painter.fillRect(tile.rect(), QColor(tokens["background"]))
    painter.setPen(QPen(QColor(tokens["text"])))
    painter.setFont(font)
    painter.drawText(QRect(8, 0, label_width - 8, band.height()),
                     Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, caption)
    painter.drawImage(QPoint(label_width, 0), band)
    painter.setPen(QPen(QColor(tokens["border"])))
    painter.drawRect(tile.rect().adjusted(0, 0, -1, -1))
    painter.end()
    return tile


def main() -> int:
    # QGuiApplication нужен до создания QFont/QImage с текстом; окно не показывается.
    application = QGuiApplication(sys.argv)
    application.setApplicationName("vl008-branch-strip-evidence")
    application.setApplicationDisplayName("VL-SA-009: branch-отступ навигации, было/стало")
    facts = json.loads(CHECKS.read_text(encoding="utf-8"))
    strips = {Path(record["file"]).name: record for record in facts["screenshots"]}
    tiles: list[QImage] = []
    for name, theme_name in COMPARE:
        tokens = theme.colors(theme_name)
        before = QImage(str(BEFORE / name))
        after = QImage(str(AFTER / name))
        if before.isNull() or after.isNull():
            raise SystemExit(f"нет кадра для монтажа: {name}")
        record = strips[name]
        x0, y0, _x1, y1 = record["nav_branch"]["branch_strip"]
        box = chromatic_box(before, X_LIMIT, tokens)
        if box is None:
            raise SystemExit(f"{name}: в прежнем кадре не найдена цветная рамка — монтаж не нужен")
        tiles.append(labelled(crop_band(before, box[0], box[1]), f"было: {theme_name}", tokens))
        tiles.append(labelled(crop_band(after, y0, y1), f"стало: {theme_name}", tokens))
        print(f"{name}: прежняя рамка y {box[0]}..{box[1]}, строка после правки y {y0}..{y1}, "
              f"x полосы {x0}..{_x1}")
    arrow_name, arrow_theme = ARROW_SHOT
    tokens = theme.colors(arrow_theme)
    record = strips[arrow_name]
    _x0, y0, _x1, y1 = record["nav_branch"]["branch_strip"]
    tiles.append(labelled(crop_band(QImage(str(AFTER / arrow_name)), y0, y1), "стрелка цела", tokens))
    print(f"{arrow_name}: строка с детьми y {y0}..{y1}, стрелка {record['nav_branch']['branch_arrow_px']} px")

    width = max(tile.width() for tile in tiles)
    height = sum(tile.height() for tile in tiles) + GAP * (len(tiles) - 1)
    canvas = QImage(width, height, QImage.Format.Format_RGB32)
    painter = QPainter(canvas)
    painter.fillRect(canvas.rect(), QColor("#808080"))
    y = 0
    for tile in tiles:
        painter.drawImage(QPoint(0, y), tile)
        y += tile.height() + GAP
    painter.end()

    if not canvas.save(str(OUT)):  # bool обязателен: False = файл не записан
        raise SystemExit("QPixmap/QImage.save вернул False")
    data = OUT.read_bytes()
    decoded = QImage(str(OUT))
    print(f"evidence: {OUT.relative_to(ROOT)} {len(data)} bytes "
          f"{decoded.width()}x{decoded.height()} sha256={hashlib.sha256(data).hexdigest()[:16]}")
    if decoded.isNull():
        raise SystemExit("монтаж не декодируется")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
