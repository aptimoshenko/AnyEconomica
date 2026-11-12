"""Native chart cards using the same immutable specs as exported reports."""

from __future__ import annotations

from PySide6.QtCore import QPoint, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen, QPixmap, QRegion
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget, QFileDialog

from value_lab.application.metric_catalog import format_value
from value_lab.application.visuals import ChartSpec
from . import theme
from .trend_chart import TrendChart


class SpecCanvas(TrendChart):
    cellSelected = Signal(int, int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.spec = ChartSpec("empty", "")
        self.selected_cell = (0, 0)
        self._scatter_positions = []
        self.setMinimumHeight(250)

    def set_spec(self, spec):
        self.spec = spec
        self.selected_cell = (0, 0)
        if spec.chart_type == "line":
            self.set_multiple(spec.series, kind=spec.kind)
        else:
            self.set_series(tuple((i, v) for i, (_, v) in enumerate(spec.series[0].points)) if spec.series else (), kind=spec.kind)
        self.setAccessibleName(spec.title)
        self.update()

    def paintEvent(self, event):
        spec = self.spec
        if spec.chart_type == "line":
            return super().paintEvent(event)
        tokens = theme.colors()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if spec.chart_type == "heatmap":
            self._paint_heatmap(p)
        elif spec.chart_type == "scatter":
            self._paint_scatter(p)
        else:
            self._paint_bars(p)
        if self.hasFocus():
            p.save()
            p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
            p.setPen(QPen(QColor(tokens["focus_ring"]), 1, Qt.PenStyle.DashLine))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRect(self.rect().adjusted(0, 0, -1, -1))
            p.restore()

    def _paint_heatmap(self, p):
        tokens = theme.colors()
        spec = self.spec
        rows, cols = len(spec.matrix), len(spec.labels)
        if not rows or not cols:
            return
        rect = QRectF(100, 32, max(1, self.width() - 116), max(1, self.height() - 48))
        w, h = rect.width() / cols, rect.height() / rows
        values = [v for row in spec.matrix for v in row if v is not None]
        low, high = (min(values), max(values)) if values else (0, 1)
        for col, text in enumerate(spec.labels):
            p.setPen(QColor(tokens["muted"]))
            p.drawText(QRectF(rect.x() + col * w, 2, w, 24), Qt.AlignmentFlag.AlignCenter, text)
        for row in range(rows):
            p.setPen(QColor(tokens["muted"]))
            p.drawText(QRectF(0, rect.y() + row * h, 92, h), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, spec.row_labels[row])
            for col in range(cols):
                value = spec.matrix[row][col]
                ratio = (value - low) / (high - low or 1) if value is not None else 0
                fill, foreground = theme.heatmap_cell_color(ratio, value is None)
                color = QColor(fill)
                cell = QRectF(rect.x() + col * w + 2, rect.y() + row * h + 2, w - 4, h - 4)
                p.fillRect(cell, color)
                p.setPen(QColor(foreground))
                p.drawText(cell, Qt.AlignmentFlag.AlignCenter, format_value(value))
                if (row, col) == self.selected_cell:
                    p.setPen(QPen(QColor(tokens["marker"]), 2))
                    p.drawRect(cell)

    def _paint_bars(self, p):
        tokens = theme.colors()
        spec = self.spec
        values = [v for _, v in spec.series[0].points] if spec.series else []
        if not values or (spec.chart_type == "waterfall" and (values[0] is None or values[-1] is None)):
            p.setPen(QColor(tokens["muted"]))
            p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "Оценка недоступна · смотрите ограничения")
            return
        tops, bottoms = [], []
        running = 0
        for i, value in enumerate(values):
            if value is None:
                bottoms.append(0); tops.append(None)
            elif spec.chart_type == "waterfall" and i not in (0, len(values) - 1):
                bottoms.append(running); running += value; tops.append(running)
            else:
                bottoms.append(0); tops.append(value); running = value
        extent = [0, *bottoms, *(v for v in tops if v is not None)]
        lo, hi = min(extent), max(extent)
        span = hi - lo or 1
        lo, hi = lo - span * .15, hi + span * .2
        rect = QRectF(24, 26, max(1, self.width() - 48), max(1, self.height() - 90))
        def y(v): return rect.bottom() - (v - lo) / (hi - lo) * rect.height()
        p.setPen(QPen(QColor(tokens["zero_line"]), 1))
        p.drawLine(QPointF(rect.left(), y(0)), QPointF(rect.right(), y(0)))
        step = rect.width() / len(values)
        for i, value in enumerate(values):
            x = rect.left() + i * step + step * .2
            top = tops[i]
            base_color = "#2563EB" if i in (0, len(values) - 1) or spec.chart_type == "bar" else ("#147D64" if value is not None and value >= 0 else "#C2414B")
            color = theme.series_paint_color(base_color)
            if top is not None:
                p.fillRect(QRectF(x, min(y(top), y(bottoms[i])), step * .6, max(1, abs(y(top) - y(bottoms[i])))), QColor(color))
            p.setPen(QColor(tokens["text"]))
            p.drawText(QRectF(x - step * .18, (y(top) if top is not None else y(0)) - 25, step * .96, 24), Qt.AlignmentFlag.AlignCenter, format_value(value, spec.kind))
            label = spec.labels[i] if i < len(spec.labels) else str(i + 1)
            p.drawText(QRectF(rect.left() + i * step, rect.bottom() + 12, step, 44), Qt.AlignmentFlag.AlignHCenter | Qt.TextFlag.TextWordWrap, label)

    def _paint_scatter(self, p):
        tokens = theme.colors()
        spec = self.spec
        points = spec.series[0].points if spec.series else ()
        finite = [(x, y) for x, y in points if y is not None]
        if not finite:
            p.setPen(QColor(tokens["muted"]))
            p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "Нет допустимых точек роста и спреда")
            return
        xs, ys = zip(*finite)
        xmin, xmax = min(0, *xs), max(0, *xs)
        ymin, ymax = min(0, *ys), max(0, *ys)
        dx, dy = xmax - xmin or 1, ymax - ymin or 1
        xmin -= dx * .1; xmax += dx * .1; ymin -= dy * .1; ymax += dy * .1
        rect = QRectF(78, 20, max(1, self.width() - 110), max(1, self.height() - 65))
        def pos(x, y): return QPointF(rect.left() + (x - xmin) / (xmax - xmin) * rect.width(), rect.bottom() - (y - ymin) / (ymax - ymin) * rect.height())
        p.setPen(QPen(QColor(tokens["zero_line"]), 1, Qt.PenStyle.DashLine))
        p.drawLine(pos(xmin, 0), pos(xmax, 0)); p.drawLine(pos(0, ymin), pos(0, ymax))
        for i in range(4):
            x, y = xmin + (xmax - xmin) * i / 3, ymin + (ymax - ymin) * i / 3
            p.setPen(QColor(tokens["muted"]))
            p.drawText(QRectF(pos(x, ymin).x() - 28, rect.bottom() + 8, 56, 22), Qt.AlignmentFlag.AlignCenter, f"{x:.1f}%")
            p.drawText(QRectF(0, pos(xmin, y).y() - 10, 70, 20), Qt.AlignmentFlag.AlignRight, f"{y:.1f}")
        self._scatter_positions = []
        dot = QColor(theme.series_paint_color(theme.LIGHT_COLORS["accent"]))
        for i, (x, y) in enumerate(points):
            if y is None: continue
            self._scatter_positions.append((i, pos(x, y)))
            p.setPen(QPen(dot, 1)); p.setBrush(dot)
            p.drawEllipse(pos(x, y), 4, 4)
            if self.selected_year == i:
                p.setPen(QColor(tokens["marker"]))
                p.drawText(pos(x, y) + QPointF(8, -8), spec.labels[i] if i < len(spec.labels) else str(i))

    def mousePressEvent(self, event):
        if self.spec.chart_type == "heatmap" and self.spec.matrix:
            rect = QRectF(100, 32, max(1, self.width() - 116), max(1, self.height() - 48))
            if rect.contains(event.position()):
                row = min(len(self.spec.matrix) - 1, int((event.position().y() - rect.y()) / rect.height() * len(self.spec.matrix)))
                col = min(len(self.spec.labels) - 1, int((event.position().x() - rect.x()) / rect.width() * len(self.spec.labels)))
                self.selected_cell = row, col
                self.cellSelected.emit(row, col); self.setFocus(); self.update()
        elif self.spec.chart_type == "scatter":
            self._select_scatter(event.position()); self.setFocus()
        else:
            super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self.spec.chart_type == "scatter": self._select_scatter(event.position())
        elif self.spec.chart_type != "heatmap": super().mouseMoveEvent(event)

    def _select_scatter(self, position):
        if not self._scatter_positions: return
        index, _ = min(self._scatter_positions, key=lambda item: (item[1].x() - position.x()) ** 2 + (item[1].y() - position.y()) ** 2)
        self.select_year(index); self.yearSelected.emit(index)

    def keyPressEvent(self, event):
        if self.spec.chart_type != "heatmap":
            return super().keyPressEvent(event)
        row, col = self.selected_cell
        if event.key() == Qt.Key.Key_Left: col -= 1
        elif event.key() == Qt.Key.Key_Right: col += 1
        elif event.key() == Qt.Key.Key_Up: row -= 1
        elif event.key() == Qt.Key.Key_Down: row += 1
        self.selected_cell = max(0, min(len(self.spec.matrix) - 1, row)), max(0, min(len(self.spec.labels) - 1, col))
        self.cellSelected.emit(*self.selected_cell); self.update()


class SpecChartCard(QFrame):
    def __init__(self, spec=None, parent=None):
        super().__init__(parent)
        self.setObjectName("chart_card")
        self.spec = spec or ChartSpec("empty", "Диаграмма")
        layout = QVBoxLayout(self)
        row = QHBoxLayout()
        self.title = QLabel(); self.title.setObjectName("chart_title"); self.title.setWordWrap(True)
        row.addWidget(self.title, 1)
        button = QPushButton("PNG"); button.clicked.connect(self._save)
        row.addWidget(button); layout.addLayout(row)
        self.legend = QLabel(); self.legend.setWordWrap(True); layout.addWidget(self.legend)
        self.plot = SpecCanvas(); layout.addWidget(self.plot, 1)
        self.selection_label = QLabel(); self.selection_label.setWordWrap(True); layout.addWidget(self.selection_label)
        self.note = QLabel(); self.note.setObjectName("page_subtitle"); self.note.setWordWrap(True); layout.addWidget(self.note)
        self.plot.yearSelected.connect(self._select)
        self.plot.cellSelected.connect(self._cell)
        self.setMinimumHeight(410)
        self.set_spec(self.spec)

    def set_spec(self, spec):
        self.spec = spec
        self.title.setText(f"{spec.title} · {spec.unit}")
        patterns = {"solid": "━", "dash": "┄", "dot": "···", "dashdot": "┄·"}
        self.legend.setText("    ".join(f"{patterns.get(s.style, '━')} {s.name}" for s in spec.series))
        self.note.setText(spec.note)
        self.plot.set_spec(spec)
        self.selection_label.clear()
        if spec.chart_type == "heatmap" and spec.matrix:
            self._cell(0, 0)
        elif self.plot.selected_year is not None:
            self._select(self.plot.selected_year)

    def _select(self, year):
        if self.spec.chart_type == "scatter" and self.spec.series:
            index = int(year)
            if 0 <= index < len(self.spec.series[0].points):
                x, y = self.spec.series[0].points[index]
                self.selection_label.setText(f"{self.spec.labels[index]} · рост {x:.1f}% · спред {y:.1f} п.п.")
            return
        parts = []
        for series in self.spec.series:
            values = dict(series.points)
            if year not in values: continue
            value = values[year]
            parts.append(f"{series.name}: {format_value(value, self.spec.kind)}")
        label = self.spec.labels[int(year)] if self.spec.labels and 0 <= int(year) < len(self.spec.labels) else str(year)
        self.selection_label.setText(f"{label}: " + " · ".join(parts))

    def _cell(self, row, col):
        spec = self.spec
        if not spec.matrix: return
        value = spec.matrix[row][col]
        self.selection_label.setText(f"{spec.row_labels[row]}, {spec.labels[col]}: {format_value(value)} {spec.unit}")

    def _save(self):
        path, _ = QFileDialog.getSaveFileName(self, "Сохранить диаграмму", f"{self.spec.chart_id}.png", "PNG (*.png)")
        if path: self.save_png(path)

    def save_png(self, path):
        tokens = theme.colors()
        image = QPixmap(self.plot.width() * 2, (self.plot.height() + 110) * 2)
        image.setDevicePixelRatio(2); image.fill(QColor(tokens["canvas"]))
        painter = QPainter(image)
        try:
            painter.setPen(QColor(tokens["text"])); painter.setFont(self.font())
            painter.drawText(12, 24, self.title.text())
            painter.drawText(QRectF(12, 34, self.plot.width() - 24, 60), Qt.TextFlag.TextWordWrap, self.legend.text())
            painter.translate(0, 96)
            self.plot.render(painter, QPoint(), QRegion(), QWidget.RenderFlag.DrawChildren)
        finally:
            painter.end()
        return image.save(str(path))
