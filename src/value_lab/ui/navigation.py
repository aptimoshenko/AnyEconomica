"""Делегат панели навигации: спокойная индикация клавиатурного фокуса фоном.

Причина появления модуля (VL-SA-009): в Qt 6 QSS не применяет псевдосостояние
``::item:focused`` к строкам item-view (проверено на PySide6 6.8.3 — рамка не
рисуется вообще), а нативная focus-рамка рисуется цветом выделения и выглядит
как «синий ореол» вокруг пункта. Делегат снимает ``State_HasFocus`` с копии
option, чтобы стиль не рисовал нативную рамку.

Собственная отрисовка кольца удалена (VL-SA-010, решение пользователя
2026-11-12): пунктирная обводка избыточна, достаточно подсветки фона пункта —
текущая строка показана спокойной заливкой ``accent_soft`` (QSS
``::item:selected`` без рамок: border у ::item в дереве Qt переносит рамку и
на branch-подобласти — «пустая коробка» в отступе, проверка 2026-11-12).
Фокус остаётся доступным (StrongFocus и клавиатурная навигация сохранены),
фокус графиков и полей (QSS-рамка ``focus_ring``) не затрагивается.
"""
from __future__ import annotations

from PySide6.QtWidgets import QStyledItemDelegate, QStyle, QStyleOptionViewItem


class NavigationDelegate(QStyledItemDelegate):
    """Штатная отрисовка строк без нативной focus-рамки (фон — единственный признак)."""

    def paint(self, painter, option, index) -> None:  # noqa: ANN001 - Qt-сигнатура
        plain = QStyleOptionViewItem(option)
        # Нативный State_HasFocus снимаем с копии: базовый стиль не должен
        # дорисовывать рамку цветом выделения («синий ореол»); подсветка фона
        # выбранной строки остаётся и служит индикацией текущей позиции.
        plain.state = QStyle.State(plain.state.value & ~QStyle.State.State_HasFocus.value)
        super().paint(painter, plain, index)
