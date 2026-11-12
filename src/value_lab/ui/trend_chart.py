"""Native Qt time-series canvas. Linear segments, explicit gaps, keyboard inspection."""

from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QSizePolicy, QWidget

from . import theme
from .analysis_model import format_value


class TrendChart(QWidget):
    yearSelected = Signal(int)
    pointActivated = Signal(int)

    def __init__(self, parent=None, *, compact=False):
        super().__init__(parent)
        self.points = ()
        self.series = ()
        self.kind = "money"
        self.color = theme.LIGHT_COLORS["accent"]
        self.selected_year = None
        self.compact = compact
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setMinimumHeight(48 if compact else 190)
        self.setAccessibleName("Динамика показателя")
        self.setAccessibleDescription("Стрелки влево и вправо выбирают год. Enter открывает объяснение значения. Пропуски не соединяются линией.")

    def set_series(self, points, *, kind="money", color=None):
        self.series = ()
        self.points = tuple((year, value if value is None or math.isfinite(value) else None) for year, value in points)
        self.kind = kind
        self.color = theme.LIGHT_COLORS["accent"] if color is None else color
        if self.selected_year not in [p[0] for p in self.points]:
            self.selected_year = self.points[-1][0] if self.points else None
        self.update()

    def set_multiple(self, series, *, kind="money"):
        series = tuple(series)
        years = sorted({x for s in series for x, _ in s.points})
        first = dict(series[0].points) if series else {}
        self.set_series(tuple((x, first.get(x)) for x in years), kind=kind)
        self.series = series
        self.update()

    def select_year(self, year):
        if year != self.selected_year:
            self.selected_year = year
            self.update()

    def _plot_rect(self):
        return QRectF(4, 6, max(1, self.width() - 8), max(1, self.height() - 12)) if self.compact else QRectF(84, 20, max(1, self.width() - 108), max(1, self.height() - 54))

    def paintEvent(self, event):
        tokens = theme.colors()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = self._plot_rect()
        finite = [v for s in self.series for _, v in s.points if v is not None and math.isfinite(v)] if self.series else [v for _, v in self.points if v is not None]
        if not finite:
            painter.setPen(QColor(tokens["muted"]))
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "Нет доступных значений")
            return
        lo, hi = min(finite), max(finite)
        if not self.compact:
            lo, hi = min(lo, 0), max(hi, 0)
        span = hi - lo or max(abs(hi) * 0.1, 1)
        lo = lo - span * 0.10 if lo < 0 or self.compact else 0
        hi = hi + span * 0.10 if hi > 0 or self.compact else 0
        if lo == hi:
            hi = lo + 1
        min_year, max_year = self.points[0][0], self.points[-1][0]

        def coord(year, value):
            return QPointF(rect.left() + (year - min_year) / max(max_year - min_year, 1) * rect.width(), rect.bottom() - (value - lo) / (hi - lo) * rect.height())

        if not self.compact:
            painter.setFont(QFont(self.font().family(), 9))
            ticks = [lo + (hi - lo) * i / 3 for i in range(4)]
            if lo < 0 < hi:
                zero_y = coord(min_year, 0).y()
                ticks = [v for v in ticks if abs(coord(min_year, v).y() - zero_y) > 24]
                ticks.append(0)
            for value in sorted(ticks):
                y = coord(min_year, value).y()
                painter.setPen(QPen(QColor(tokens["grid"]), 1))
                painter.drawLine(QPointF(rect.left(), y), QPointF(rect.right(), y))
                painter.setPen(QColor(tokens["muted"]))
                label = format_value(value, self.kind)
                if self.kind == "money" and abs(value) >= 1000:
                    label = f"{value / 1000:.1f} тыс."
                painter.drawText(QRectF(0, y - 10, 76, 20), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, label)
            for year in sorted({min_year, max_year, *range(min_year, max_year + 1, max(1, (max_year - min_year) // 4))}):
                # Endpoints already label nearby years; avoid overlapping ticks.
                if year not in (min_year, max_year) and (year - min_year < 2 or max_year - year < 2):
                    continue
                x = coord(year, lo).x()
                painter.drawText(QRectF(x - 25, rect.bottom() + 8, 50, 20), Qt.AlignmentFlag.AlignCenter, str(year))
            if lo <= 0 <= hi:
                y = coord(min_year, 0).y()
                painter.setPen(QPen(QColor(tokens["zero_line"]), 1, Qt.PenStyle.DashLine))
                painter.drawLine(QPointF(rect.left(), y), QPointF(rect.right(), y))

        # Preserve gaps and distinguish models/scenarios by pattern, not hue only.
        data = [(s.points, s.color, s.style) for s in self.series] if self.series else [(self.points, self.color, "solid")]
        styles = {"solid": Qt.PenStyle.SolidLine, "dash": Qt.PenStyle.DashLine, "dot": Qt.PenStyle.DotLine, "dashdot": Qt.PenStyle.DashDotLine}
        for points, color, style in data:
            paint_color = theme.series_paint_color(color)
            path = QPainterPath()
            connected = False
            for year, value in points:
                if value is None or not math.isfinite(value):
                    connected = False
                    continue
                point = coord(year, value)
                if connected:
                    path.lineTo(point)
                else:
                    path.moveTo(point)
                connected = True
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor(paint_color), 2.5, styles.get(style, Qt.PenStyle.SolidLine), Qt.PenCapStyle.RoundCap))
            painter.drawPath(path)
            painter.setBrush(QColor(paint_color))
            for year, value in points:
                if value is not None and math.isfinite(value):
                    painter.drawEllipse(coord(year, value), 2.2, 2.2)

        selected = next(((year, value) for year, value in self.points if year == self.selected_year), None)
        if selected and not self.compact:
            year, value = selected
            x = coord(year, lo).x()
            painter.setPen(QPen(QColor(tokens["cursor"]), 1, Qt.PenStyle.DotLine))
            painter.drawLine(QPointF(x, rect.top()), QPointF(x, rect.bottom()))
            if value is not None:
                p = coord(year, value)
                painter.setPen(QPen(QColor(theme.series_paint_color(self.color)), 2))
                painter.setBrush(QColor(tokens["canvas"]))
                painter.drawEllipse(p, 5, 5)
        if self.hasFocus():
            # Рамка клавиатурного фокуса: без сглаживания, чтобы 1 px пунктир
            # оставался пиксельно точным и не превращался в размытое пятно.
            painter.save()
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor(tokens["focus_ring"]), 1, Qt.PenStyle.DashLine))
            painter.drawRect(self.rect().adjusted(0, 0, -1, -1))
            painter.restore()

    def _select_at(self, x):
        if not self.points:
            return
        rect = self._plot_rect()
        fraction = max(0, min(1, (x - rect.left()) / rect.width()))
        target = self.points[0][0] + fraction * (self.points[-1][0] - self.points[0][0])
        year = min(self.points, key=lambda p: abs(p[0] - target))[0]
        self.select_year(year)
        self.yearSelected.emit(year)

    def mouseMoveEvent(self, event):
        self._select_at(event.position().x())

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.setFocus()
            self._select_at(event.position().x())
            if self.selected_year is not None:
                self.pointActivated.emit(self.selected_year)

    def keyPressEvent(self, event):
        if not self.points:
            return super().keyPressEvent(event)
        years = [p[0] for p in self.points]
        index = years.index(self.selected_year) if self.selected_year in years else len(years) - 1
        if event.key() in (Qt.Key.Key_Left, Qt.Key.Key_Right, Qt.Key.Key_Home, Qt.Key.Key_End):
            if event.key() == Qt.Key.Key_Home:
                index = 0
            elif event.key() == Qt.Key.Key_End:
                index = len(years) - 1
            else:
                index = max(0, min(len(years) - 1, index + (1 if event.key() == Qt.Key.Key_Right else -1)))
            self.select_year(years[index])
            self.yearSelected.emit(years[index])
            event.accept()
        elif event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.pointActivated.emit(years[index])
            event.accept()
        else:
            super().keyPressEvent(event)

    def focusInEvent(self, event):
        super().focusInEvent(event)
        self.update()

    def focusOutEvent(self, event):
        super().focusOutEvent(event)
        self.update()
