"""Export options only: no report preview in the analytical workspace."""

from PySide6.QtWidgets import QDialog, QVBoxLayout, QCheckBox, QLabel, QDialogButtonBox, QComboBox, QHBoxLayout


class ReportDialog(QDialog):
    def __init__(self, parent=None, years=()):
        super().__init__(parent)
        self.setWindowTitle("Состав аналитического отчёта")
        layout = QVBoxLayout(self)
        note = QLabel("Сводная таблица, допущения и происхождение чисел включаются всегда. Выберите разделы графиков. Отчёт и папку *_assets нужно хранить вместе.")
        note.setWordWrap(True); layout.addWidget(note)
        row = QHBoxLayout(); row.addWidget(QLabel("История с"))
        self.start_combo = QComboBox(); self.end_combo = QComboBox()
        for year in years:
            self.start_combo.addItem(str(year), year); self.end_combo.addItem(str(year), year)
        self.end_combo.setCurrentIndex(len(years) - 1)
        row.addWidget(self.start_combo); row.addWidget(QLabel("по")); row.addWidget(self.end_combo); layout.addLayout(row)
        self.sections = {}
        for key, text in (("history", "Операционный анализ · все показатели"), ("scenarios", "Сценарии, оценка и чувствительность"), ("forecast", "Прогнозы и ретроспективные проверки")):
            check = QCheckBox(text); check.setChecked(True); layout.addWidget(check); self.sections[key] = check
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept); buttons.rejected.connect(self.reject); layout.addWidget(buttons)

    def selected_sections(self):
        return tuple(key for key, check in self.sections.items() if check.isChecked())

    def selected_period(self):
        start, end = self.start_combo.currentData(), self.end_combo.currentData()
        return (start, end) if start is not None and end is not None else None
