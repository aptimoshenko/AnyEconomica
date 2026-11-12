"""One-shot background jobs; workers never touch widgets."""

from PySide6.QtCore import QObject, QRunnable, Signal, Slot


class JobSignals(QObject):
    succeeded = Signal(object)
    failed = Signal(str)


class FunctionJob(QRunnable):
    def __init__(self, function):
        super().__init__()
        self.function = function
        self.signals = JobSignals()

    @Slot()
    def run(self):
        try:
            result = self.function()
        except Exception as exc:
            self.signals.failed.emit(f"{type(exc).__name__}: {exc}")
        else:
            self.signals.succeeded.emit(result)
