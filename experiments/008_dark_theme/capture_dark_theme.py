"""Воспроизводимый снимок тёмной темы и навигации (VL-SA-009, VL-SA-010).

Снимает на 1024×768 с проектом Boeing 2005–2024:
  * тёмная тема: обзор, сценарии, прогноз, чувствительность;
  * светлая тема: панель навигации, текущий пункт подсвечен только спокойным
    фоном выделения — без рамок и без пунктирного кольца (VL-SA-010, решение
    пользователя 2026-11-12: кольцо focus_ring в дереве удалено).

Каждый PNG сохраняется с проверкой возвращаемого bool (QPixmap.save()
молча возвращает False при пустом пикмапе — 0-байтовые файлы недопустимы)
и проверяется обратным декодированием QImage (размер 1024×768).

Пиксельная самопроверка съёмки (третий раунд приёмки VL-SA-009 + контракт
VL-SA-010): для каждой строки дерева в полосе branch-отступа (x от левого края
viewport до начала строки) не должно быть пикселей цвета accent/focus_ring —
именно так выглядел дефект «пустая скруглённая коробка слева от выбранного
пункта». Разрешены только surface и accent_soft (выделение строки) и их
антиалиасинговые смеси; для строк с детьми дополнительно требуется наличие
стрелки раскрытия. В самой строке (контракт VL-SA-010) пикселей focus_ring не
бывает ни при фокусе, ни без него, а заливка accent_soft обязана покрывать не
менее трети площади строки.

После прогона пишется `checks.json` с фактами (размер, байты, sha256, геометрия
и результаты пиксельных проверок). Любая нарушенная проверка завершает скрипт
с ненулевым кодом возврата — молчаливый выпуск плохого кадра невозможен.

Запуск из корня репозитория (Linux, настройки изолируются во временный
каталог, HOME пользователя не трогается):

    LD_LIBRARY_PATH=.cache/qt-runtime/sysroot/lib/x86_64-linux-gnu:.cache/qt-runtime/sysroot/usr/lib/x86_64-linux-gnu \
    FONTCONFIG_FILE=.cache/qt-runtime/fonts.conf \
    QT_QPA_PLATFORM=offscreen \
    .venv/bin/python experiments/008_dark_theme/capture_dark_theme.py

Интерактивный запуск на хосте (тот же сценарий без offscreen):

    PYTHONPATH=src .venv/bin/python -m value_lab \
        --project experiments/003_full_pipeline/boeing_2005_2024.valuelab.json
    # далее Вид → Тёмная и переходы по разделам дерева.
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
# Настройки изолируются во временный каталог: съёмка доказательств не должна
# менять реальные пользовательские предпочтения (XDG_CONFIG_HOME в окружении
# может указывать на ~/.config).
os.environ["XDG_CONFIG_HOME"] = str(Path(tempfile.mkdtemp(prefix="vl008-settings-")))

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "src"))

from PySide6.QtCore import QPoint, Qt  # noqa: E402

from value_lab.ui import theme  # noqa: E402
from value_lab.ui.main_window import MainWindow, get_application  # noqa: E402

PROJECT = ROOT / "experiments" / "003_full_pipeline" / "boeing_2005_2024.valuelab.json"
OUT = HERE / "screenshots"
SIZE = (1024, 768)
DARK_SHOTS = (
    ("overview", "dark_01_overview_1024x768.png"),
    ("scenarios", "dark_02_scenarios_1024x768.png"),
    ("forecast_view", "dark_03_forecast_1024x768.png"),
    ("sensitivity", "dark_04_sensitivity_1024x768.png"),
)
#: Снимок светлой темы и узел, на котором стоит клавиатурный фокус.
LIGHT_ROUTE = "performance"
LIGHT_ITEM = "cashflow"
#: Допуск при сравнении пикселя со смесью двух разрешённых цветовполосы.
MIX_TOLERANCE = 6
#: Допуск точного совпадения с «запрещённым» цветом (рамка/кольцо).
EXACT_TOLERANCE = 3
#: Порог насыщенности (max-min по каналам): у стрелки раскрытия он ≤36,
#: у прежней синей рамки дефекта — 134..198, поэтому 60 надёжно разделяет.
CHROMATIC_LIMIT = 60


def settle(window, app, limit: int = 200) -> None:
    """Прокручивает события, пока фоновые пересчёты окна не завершатся."""
    for _ in range(limit):
        app.processEvents()
        if not window.busy:
            break
    app.processEvents()


def _rgb(hex_color: str) -> tuple[int, int, int]:
    from PySide6.QtGui import QColor

    color = QColor(hex_color)
    return color.red(), color.green(), color.blue()


def _is_mix(pixel, first, second, tolerance: int = MIX_TOLERANCE) -> bool:
    """Пиксель — смесь двух разрешённых цветов полосы (антиалиасинг границы)."""
    for step in range(65):
        ratio = step / 64
        if all(
            abs(first[k] + (second[k] - first[k]) * ratio - pixel[k]) <= tolerance
            for k in range(3)
        ):
            return True
    return False


def _is_close(pixel, want, tolerance: int = EXACT_TOLERANCE) -> bool:
    return all(abs(pixel[k] - want[k]) <= tolerance for k in range(3))


def branch_strip_report(image, window, item, tokens: dict) -> dict:
    """Пиксельная проверка branch-отступа выбранной строки на снимке окна.

    Полоса — x от левого края viewport дерева до начала строки (visualItemRect),
    y — сама строка. Разрешены только surface и accent_soft (спокойное выделение)
    и их смеси. Пиксели accent/focus_ring в этой полосе = прежний дефект.
    """
    tree = window.navigation_tree
    origin = tree.viewport().mapTo(window, QPoint(0, 0))
    row = tree.visualItemRect(item)
    surface = _rgb(tokens["surface"])
    soft = _rgb(tokens["accent_soft"])
    accent = _rgb(tokens["accent"])
    ring = _rgb(tokens["focus_ring"])
    x0, x1 = origin.x(), origin.x() + row.left() - 1
    y0, y1 = origin.y() + row.top(), origin.y() + row.bottom()
    unmatched = accent_px = ring_px = chromatic_px = 0
    for y in range(y0, y1 + 1):
        for x in range(x0, x1 + 1):
            color = image.pixelColor(x, y)
            pixel = (color.red(), color.green(), color.blue())
            if pixel in (surface, soft) or _is_mix(pixel, surface, soft):
                continue
            unmatched += 1
            accent_px += int(_is_close(pixel, accent))
            ring_px += int(_is_close(pixel, ring))
            chromatic_px += int(max(pixel) - min(pixel) > CHROMATIC_LIMIT)
    has_children = item.childCount() > 0
    # Контракт VL-SA-010 по самой строке: focus_ring не рисуется нигде (пунктир
    # удалён), ориентир — спокойная заливка accent_soft на всю ширину строки.
    row_x0, row_x1 = origin.x() + row.left(), origin.x() + row.right()
    row_ring_px = row_soft_px = 0
    for y in range(y0, min(y1, image.height() - 1) + 1):
        for x in range(max(0, row_x0), min(row_x1, image.width() - 1) + 1):
            color = image.pixelColor(x, y)
            pixel = (color.red(), color.green(), color.blue())
            row_ring_px += int(_is_close(pixel, ring))
            row_soft_px += int(pixel == soft)
    return {
        "row": " › ".join(
            [item.parent().text(0), item.text(0)] if item.parent() else [item.text(0)]
        ),
        "row_rect_on_shot": [origin.x() + row.left(), origin.y() + row.top(), row.width(), row.height()],
        "branch_strip": [x0, y0, x1, y1],
        "branch_pixels": max(0, (x1 - x0 + 1) * (y1 - y0 + 1)),
        "branch_foreign_px": unmatched,      # всё, что не surface/accent_soft
        "branch_accent_px": accent_px,       # рамка прежнего дефекта
        "branch_ring_px": ring_px,           # кольцо фокуса в отступе не нужно
        "branch_chromatic_px": chromatic_px,  # любая насыщенно-цветная рамка
        "branch_arrow_px": unmatched if has_children else 0,
        "has_children": has_children,
        "row_ring_px": row_ring_px,          # VL-SA-010: пунктира в строке нет
        "row_soft_px": row_soft_px,          # VL-SA-010: фон выделения есть
        "branch_indent_clean": (
            accent_px == 0 and ring_px == 0 and chromatic_px == 0
            and (unmatched == 0 or has_children)
        ),
    }


def save_shot(pixmap, name: str, window, item, tokens: dict) -> dict:
    """Сохраняет кадр с проверкой bool, обратным декодированием и полосой ветки."""
    path = OUT / name
    if not pixmap.save(str(path)):  # bool обязателен: False = файл не записан
        raise RuntimeError(f"QPixmap.save вернул False: {name} не сохранён")
    data = path.read_bytes()
    if not data:
        raise RuntimeError(f"{name} сохранён пустым (0 байт)")
    from PySide6.QtGui import QImage

    decoded = QImage(str(path))
    if decoded.isNull():
        raise RuntimeError(f"{name} не декодируется после сохранения")
    if (decoded.width(), decoded.height()) != SIZE:
        raise RuntimeError(f"{name}: декодирован размер {decoded.width()}x{decoded.height()}, ждали 1024x768")
    report = branch_strip_report(pixmap.toImage(), window, item, tokens)
    return {
        "file": str(path.relative_to(ROOT)),
        "saved": True,
        "bytes": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
        "size": f"{pixmap.width()}x{pixmap.height()}",
        "decoded_size": f"{decoded.width()}x{decoded.height()}",
        "nav_branch": report,
    }


def print_shot(record: dict) -> None:
    """Строка отчёта по кадру: байты, счётчики branch-полосы и строки (VL-SA-010)."""
    strip = record["nav_branch"]
    print(
        f"saved {record['file']} {record['bytes']} bytes | ветка {strip['branch_strip']}: "
        f"foreign={strip['branch_foreign_px']} accent={strip['branch_accent_px']} "
        f"ring={strip['branch_ring_px']} chromatic={strip['branch_chromatic_px']} "
        f"arrow={strip['branch_arrow_px']} children={strip['has_children']} | "
        f"строка: ring={strip['row_ring_px']} soft_fill={strip['row_soft_px']}"
    )


def verify_records(records: list[dict]) -> list[str]:
    """Нарушения приёмки кадров: пустой/недекодируемый файл, коробка в ветке
    или отступление от контракта VL-SA-010 (кольца focus_ring в строке нет,
    фон выделения accent_soft покрывает не менее трети строки)."""
    problems: list[str] = []
    for record in records:
        label = Path(record["file"]).name
        strip = record["nav_branch"]
        if not record["saved"] or record["decoded_size"] != record["size"]:
            problems.append(f"{label}: кадр не сохранён или не декодируется")
        if strip["branch_accent_px"] or strip["branch_ring_px"] or strip["branch_chromatic_px"]:
            problems.append(
                f"{label}: в branch-отступе пиксели рамки "
                f"(accent={strip['branch_accent_px']}, ring={strip['branch_ring_px']}, "
                f"chromatic={strip['branch_chromatic_px']})"
            )
        elif strip["branch_foreign_px"] and not strip["has_children"]:
            problems.append(f"{label}: в branch-отступе {strip['branch_foreign_px']} посторонних пикселей")
        if strip["has_children"] and not strip["branch_arrow_px"]:
            problems.append(f"{label}: у строки с детьми нет стрелки раскрытия в отступе")
        if strip["row_ring_px"]:
            problems.append(
                f"{label}: в строке {strip['row_ring_px']} пикселей focus_ring "
                f"(пунктирное кольцо удалено, VL-SA-010)"
            )
        rx, ry, rw, rh = strip["row_rect_on_shot"]
        if strip["row_soft_px"] * 3 < rw * rh:
            problems.append(
                f"{label}: фон выделения accent_soft покрывает строку лишь на "
                f"{strip['row_soft_px']} px (< {rw * rh // 3})"
            )
    return problems


def previous_batch() -> dict:
    """SHA-256 предыдущей партии кадров — чтобы история съёмок не терялась."""
    if not (HERE / "checks.json").is_file():
        return {}
    try:
        old = json.loads((HERE / "checks.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {
        "note": "sha256 партии, которая была в screenshots/ до этого прогона; "
                "совпадение с новыми sha256 означает детерминированную пересъёмку",
        "sha256": {
            Path(record["file"]).name: record.get("sha256")
            for record in old.get("screenshots", [])
            if record.get("sha256")
        },
    }


def main() -> int:
    if not PROJECT.is_file():
        raise SystemExit(f"нет учебного проекта: {PROJECT}")
    OUT.mkdir(parents=True, exist_ok=True)
    replaced = previous_batch()
    app = get_application([])
    window = MainWindow(on_open=lambda: None)
    window.resize(*SIZE)
    window.show()
    window.open_project_file(PROJECT)
    settle(window, app)
    records: list[dict] = []

    window.set_ui_theme("dark")
    settle(window, app)
    for route, name in DARK_SHOTS:
        window.navigate(route)
        settle(window, app)
        tokens = theme.colors("dark")
        record = save_shot(window.grab(), name, window, window.nav_items[route], tokens)
        record["theme"], record["route"] = "dark", route
        records.append(record)
        print_shot(record)

    window.set_ui_theme("light")
    window.navigate(LIGHT_ROUTE)
    settle(window, app)
    tree = window.navigation_tree
    light_item = window.nav_items[LIGHT_ITEM]
    tree.setCurrentItem(light_item, 0)
    tree.setFocus(Qt.FocusReason.TabFocusReason)  # клавиатурный фокус: только фон выделения
    app.processEvents()
    record = save_shot(
        window.grab(), "light_05_navigation_focus_1024x768.png", window, light_item, theme.colors("light")
    )
    record["theme"], record["route"] = "light", f"{LIGHT_ROUTE} (фокус на «Денежные потоки»)"
    records.append(record)
    print_shot(record)

    problems = verify_records(records)
    window.close()
    window.deleteLater()
    checks = {
        "project": str(PROJECT.relative_to(ROOT)),
        "project_sha256": hashlib.sha256(PROJECT.read_bytes()).hexdigest(),
        "platform": os.environ.get("QT_QPA_PLATFORM"),
        "viewport": f"{SIZE[0]}x{SIZE[1]}",
        "theme_engine": "value_lab.ui.theme (LIGHT_COLORS/DARK_COLORS)",
        "screenshots": records,
        "all_saved": all(r["saved"] for r in records),
        "all_decoded": all(r["decoded_size"] == r["size"] for r in records),
        "branch_indent_clean": all(r["nav_branch"]["branch_indent_clean"] for r in records),
        "expand_arrows_visible": all(
            r["nav_branch"]["branch_arrow_px"] > 0 for r in records if r["nav_branch"]["has_children"]
        ),
        "violations": problems,
        "replaced_batch": replaced,
    }
    (HERE / "checks.json").write_text(
        json.dumps(checks, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print("checks:", HERE / "checks.json", "| all_saved =", checks["all_saved"],
          "| all_decoded =", checks["all_decoded"],
          "| branch_indent_clean =", checks["branch_indent_clean"],
          "| expand_arrows_visible =", checks["expand_arrows_visible"])
    for problem in problems:
        print("VIOLATION:", problem)
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
