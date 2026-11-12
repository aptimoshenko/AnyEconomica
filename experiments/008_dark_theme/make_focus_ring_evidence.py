"""Доказательный монтаж «было/стало» по фокусу пункта навигации (VL-SA-010).

Решение пользователя 2026-11-12: убрать собственную пунктирную обводку текущего
пункта дерева — достаточно подсветки фона. Монтаж собирает увеличенную полосу
светлой строки «Денежные потоки» (light_05_navigation_focus_1024x768.png):

  * было — партия до правки (before_20261112_ring, пунктир цвета focus_ring);
  * стало — действующая партия (screenshots, только фон accent_soft).

Полоса берётся из геометрии row_rect_on_shot действующего checks.json и
расширяется влево до левого края кадра (видно и branch-отступ, и строку).
Запуск из корня репозитория (те же env, что и capture_dark_theme.py):

    LD_LIBRARY_PATH=.cache/qt-runtime/sysroot/lib/x86_64-linux-gnu:.cache/qt-runtime/sysroot/usr/lib/x86_64-linux-gnu \
    FONTCONFIG_FILE=.cache/qt-runtime/fonts.conf \
    QT_QPA_PLATFORM=offscreen \
    .venv/bin/python experiments/008_dark_theme/make_focus_ring_evidence.py

Кадр пересоздаётся, исходные снимки не изменяются. Только PySide6.
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["XDG_CONFIG_HOME"] = str(Path(tempfile.mkdtemp(prefix="vl010-evidence-")))

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "src"))

from PySide6.QtCore import QPoint, QRect, Qt  # noqa: E402
from PySide6.QtGui import QColor, QFont, QGuiApplication, QImage, QPainter, QPen  # noqa: E402

from value_lab.ui import theme  # noqa: E402

OUT = HERE / "focus_ring_before_after.png"
BEFORE = HERE / "before_20261112_ring"
AFTER = HERE / "screenshots"
CHECKS = HERE / "checks.json"
SHOT = "light_05_navigation_focus_1024x768.png"
ZOOM = 3
PADDING = 4
TOLERANCE = 3


def _rgb(hex_color: str) -> tuple[int, int, int]:
    color = QColor(hex_color)
    return color.red(), color.green(), color.blue()


def _close(pixel, want, tolerance: int = TOLERANCE) -> bool:
    return all(abs(pixel[k] - want[k]) <= tolerance for k in range(3))


def row_counters(image, rect, tokens) -> tuple[int, int]:
    """(ring, soft) — пиксели focus_ring и точного accent_soft в полосе строки."""
    x, y, w, h = rect
    ring, soft = _rgb(tokens["focus_ring"]), _rgb(tokens["accent_soft"])
    ring_px = soft_px = 0
    for yy in range(max(0, y), min(image.height(), y + h)):
        for xx in range(max(0, x), min(image.width(), x + w)):
            color = image.pixelColor(xx, yy)
            pixel = (color.red(), color.green(), color.blue())
            ring_px += int(_close(pixel, ring))
            soft_px += int(pixel == soft)
    return ring_px, soft_px


def crop_row_band(image, rect):
    """Увеличенная полоса строки от левого края кадра до конца строки + отступы."""
    x, y, w, h = rect
    rect_px = QRect(0, max(0, y - PADDING), min(image.width(), x + w + 8), h + 1 + 2 * PADDING)
    band = image.copy(rect_px)
    return band.scaled(band.width() * ZOOM, band.height() * ZOOM,
                       Qt.AspectRatioMode.IgnoreAspectRatio,
                       Qt.TransformationMode.FastTransformation)


def labelled(band: QImage, caption: str, note: str, tokens) -> QImage:
    font = QFont()
    font.setPointSize(9)
    label_width = 210
    tile = QImage(label_width + band.width(), band.height(), QImage.Format.Format_RGB32)
    painter = QPainter(tile)
    painter.fillRect(tile.rect(), QColor(tokens["background"]))
    painter.setPen(QPen(QColor(tokens["text"])))
    painter.setFont(font)
    painter.drawText(QRect(8, 0, label_width - 8, band.height()),
                     Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                     f"{caption}\n{note}")
    painter.drawImage(QPoint(label_width, 0), band)
    painter.setPen(QPen(QColor(tokens["border"])))
    painter.drawRect(tile.rect().adjusted(0, 0, -1, -1))
    painter.end()
    return tile


def main() -> int:
    application = QGuiApplication(sys.argv)
    application.setApplicationName("vl010-focus-ring-evidence")
    application.setApplicationDisplayName("VL-SA-010: фокус пункта навигации, было/стало")
    tokens = theme.colors("light")
    facts = json.loads(CHECKS.read_text(encoding="utf-8"))
    record = next(r for r in facts["screenshots"] if Path(r["file"]).name == SHOT)
    rect = record["nav_branch"]["row_rect_on_shot"]
    before = QImage(str(BEFORE / SHOT))
    after = QImage(str(AFTER / SHOT))
    if before.isNull() or after.isNull():
        raise SystemExit(f"нет кадра для монтажа: {SHOT}")
    ring_before, soft_before = row_counters(before, rect, tokens)
    ring_after, soft_after = row_counters(after, rect, tokens)
    tiles = [
        labelled(crop_row_band(before, rect),
                 "было: пунктир focus_ring", f"ring={ring_before} px, фон={soft_before} px", tokens),
        labelled(crop_row_band(after, rect),
                 "стало: только фон выделения", f"ring={ring_after} px, фон={soft_after} px", tokens),
    ]
    print(f"{SHOT}: до ring={ring_before} soft={soft_before}; после ring={ring_after} soft={soft_after}")
    if ring_before == 0:
        raise SystemExit("в прежнем кадре нет пунктира — монтаж не нужен (проверьте партию before)")
    if ring_after or soft_after == 0:
        raise SystemExit("действующий кадр не соответствует контракту VL-SA-010")

    width = max(tile.width() for tile in tiles)
    height = sum(tile.height() for tile in tiles) + 6
    canvas = QImage(width, height, QImage.Format.Format_RGB32)
    painter = QPainter(canvas)
    painter.fillRect(canvas.rect(), QColor("#808080"))
    y = 0
    for tile in tiles:
        painter.drawImage(QPoint(0, y), tile)
        y += tile.height() + 6
    painter.end()
    if not canvas.save(str(OUT)):  # bool обязателен: False = файл не записан
        raise SystemExit("QImage.save вернул False")
    data = OUT.read_bytes()
    decoded = QImage(str(OUT))
    if decoded.isNull():
        raise SystemExit("монтаж не декодируется")
    print(f"evidence: {OUT.relative_to(ROOT)} {len(data)} bytes "
          f"{decoded.width()}x{decoded.height()} sha256={hashlib.sha256(data).hexdigest()[:16]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
