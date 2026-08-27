"""Orquestracao da extracao em processo isolado."""

import queue as queue_mod
from multiprocessing import Process, Queue

from PyQt6.QtCore import QObject, QTimer, pyqtSignal

from engines.parser import parser_worker

POLL_INTERVAL_MS = 100


class ExtractionRunner(QObject):
    """Roda a extracao num processo isolado e drena a fila sem bloquear a GUI.

    Sem QThread de proposito: um QTimer na thread principal lendo get_nowait()
    entrega o mesmo resultado, nao toca widget fora da thread certa e nao tem
    join() para travar o event loop.
    """

    event_received = pyqtSignal(dict)
    finished = pyqtSignal(dict)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._process = None
        self._queue = None
        self._timer = QTimer(self)
        self._timer.setInterval(POLL_INTERVAL_MS)
        self._timer.timeout.connect(self._drain)

    def is_running(self):
        return self._process is not None and self._process.is_alive()

    def start(self, file_path, config_override=None):
        if self.is_running():
            raise RuntimeError("Ja existe uma extracao em andamento")
        self._queue = Queue()
        self._process = Process(
            target=parser_worker,
            args=(file_path, self._queue, config_override), daemon=True)
        self._process.start()
        self._timer.start()

    def cancel(self):
        """Mata o processo e libera a VRAM. Seguro se nada estiver rodando."""
        self._timer.stop()
        if self._process is not None and self._process.is_alive():
            self._process.terminate()
        self._process = None
        self._queue = None

    def _drain(self):
        """Esvazia o que chegou. Fila vazia e o caso normal, nao erro."""
        if self._queue is None:
            return
        while True:
            try:
                event = self._queue.get_nowait()
            except queue_mod.Empty:
                return
            if event.get("type") == "result":
                self._timer.stop()
                self._process = None
                self.finished.emit(event)
                return
            self.event_received.emit(event)
