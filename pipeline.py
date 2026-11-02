"""Orquestracao da extracao em processo isolado."""

import os
import queue as queue_mod
from multiprocessing import Process, Queue

from PyQt6.QtCore import QObject, QTimer, pyqtSignal

from batch import _pool_worker, _resolve_formula_flag, _resolve_ocr_flag
from config_schema import FLOW_DOCX, FLOW_MD, flow_accepts

POLL_INTERVAL_MS = 100


class ExtractionRunner(QObject):
    """Roda a extracao num worker persistente e drena a fila sem bloquear a GUI.

    Um processo so, vivo enquanto a janela estiver aberta (nao um por
    arquivo): o `DocumentConverter` fica cacheado dentro dele (`batch.
    _pool_worker`), entao o modelo de formula so carrega na primeira vez que
    um arquivo da fila precisa dele, e os seguintes reusam -- em vez de
    recarregar o peso do zero a cada linha, como o subprocesso-por-arquivo
    fazia.

    Sem QThread de proposito: um QTimer na thread principal lendo get_nowait()
    entrega o mesmo resultado, nao toca widget fora da thread certa e nao tem
    join() para travar o event loop.
    """

    event_received = pyqtSignal(dict)
    finished = pyqtSignal(dict)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._proc = None
        self._task_queue = None
        # nome mantido por compatibilidade com os testes de unidade
        # (test_pipeline.py, test_e2e_flow.py), que injetam eventos direto
        # em `runner._queue` e chamam `_drain()` sem passar por processo
        # nenhum -- so o formato do evento importa para eles.
        self._queue = None
        self._next_index = 0
        self._busy = False
        self._timer = QTimer(self)
        self._timer.setInterval(POLL_INTERVAL_MS)
        self._timer.timeout.connect(self._drain)

    def is_running(self):
        return self._busy

    def _ensure_worker(self):
        if self._proc is not None and self._proc.is_alive():
            return
        self._task_queue = Queue()
        self._queue = Queue()
        self._proc = Process(
            target=_pool_worker,
            args=(self._task_queue, self._queue, 0), daemon=True)
        self._proc.start()

    def start(self, file_path, config_override=None, flow=FLOW_MD):
        """Valida ANTES de tocar no worker: um caminho ruim nao pode pagar o
        custo de resolver device/CUDA que `_pool_worker` faz na primeira vez
        que constroi um `DocumentConverter` novo (mesmo custo que o lote
        headless so paga depois de `convert_batch` validar isfile/formato).

        No fluxo docx o destino (`docx_target`) ja vem pronto em
        `config_override`: quem decide o nome e a GUI, nao o runner."""
        if self._busy:
            raise RuntimeError("Ja existe uma extracao em andamento")
        if not os.path.isfile(file_path):
            self._busy = False
            self.finished.emit({"success": False,
                                "error": f"Arquivo nao encontrado: {file_path}"})
            return
        if not flow_accepts(flow, file_path):
            extension = os.path.splitext(file_path)[1].lower()
            scope = " neste fluxo" if flow == FLOW_DOCX else ""
            self._busy = False
            self.finished.emit({"success": False,
                                "error": f"Formato nao suportado{scope}: "
                                         f"{extension or '(sem extensao)'}"})
            return
        self._ensure_worker()
        cfg = config_override or {}
        # o pool decide o converter pela combinacao (formula, ocr) resolvida
        # -- "auto" cru chegaria como string truthy e ligaria os dois sempre.
        # docx usa sempre o converter OCR do Docling (mesma regra do lote).
        file_cfg = dict(cfg, flow=flow,
                        formula_enrichment=_resolve_formula_flag(cfg, file_path),
                        ocr=True if flow == FLOW_DOCX
                        else _resolve_ocr_flag(cfg, file_path))
        self._next_index += 1
        self._busy = True
        self._task_queue.put((file_path, self._next_index, None, file_cfg))
        if not self._timer.isActive():
            self._timer.start()

    def cancel(self):
        """Mata o worker e libera a VRAM. Seguro se nada estiver rodando.

        Derruba o processo inteiro (perde o cache de converters): cancelar e
        raro, e um worker preso no meio da extracao nao teria como devolver
        controle sem terminate().
        """
        self._timer.stop()
        if self._proc is not None and self._proc.is_alive():
            self._proc.terminate()
            self._proc.join(5)
        self._proc = None
        self._task_queue = None
        self._queue = None
        self._busy = False

    def shutdown(self):
        """Chamado no fechamento da janela: sem isto o worker persistente
        fica orfao, travando VRAM/porta depois do app fechar."""
        self.cancel()

    def _drain(self):
        """Esvazia o que chegou. Fila vazia e o caso normal, nao erro.

        `file_result` (worker de pool de verdade) e `result` (evento cru,
        como um teste injeta ou como o worker legado emitia) terminam o
        mesmo jeito: `success"`/`text`/`error` direto no dict emitido por
        `finished`, pra quem escuta nao precisar saber qual dos dois path
        gerou o evento.
        """
        if self._queue is None:
            return
        while True:
            try:
                event = self._queue.get_nowait()
            except queue_mod.Empty:
                return
            kind = event.get("type")
            if kind == "file_taken":
                continue  # so serve pra o pool acompanhar quem esta ocupado
            if kind == "file_result":
                self._busy = False
                self.finished.emit({"type": "result", **event["outcome"]})
                return
            if kind == "result":
                self._busy = False
                self.finished.emit(event)
                return
            self.event_received.emit(event)
