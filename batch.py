"""Conversao em lote, sem GUI.

Existe para um agente despachar lotes por script. Nao importa PyQt6 em ponto
nenhum: um processo headless nao pode depender de Qt nem de display.

Uso como biblioteca:

    from batch import convert_batch
    resultados = convert_batch(["a.pdf", "b.docx"], md_dir="C:/saida")

Uso como CLI:

    python -m batch "C:/docs/*.pdf" --out C:/saida --json
"""

import argparse
import glob
import json
import os
import queue as queue_mod
import sys
from multiprocessing import Process, Queue

import config_schema
from config_schema import FLOW_DOCX, FLOW_MD, flow_accepts
from engines.to_docx import unique_docx_path

# Teto por arquivo. Um documento que trava nao pode segurar o lote inteiro.
DEFAULT_TIMEOUT_S = 1800

# sentinela: "decide por arquivo" em vez de True/False fixo pro lote inteiro
FORMULA_AUTO = "auto"
OCR_AUTO = "auto"

# nome fixo na raiz do destino: um lote espelhando dezenas de subpastas usa
# UM log so, nao um por subpasta -- e o jeito de responder "o que falta" pra
# arvore inteira numa leitura so
RESUME_LOG_NAME = ".conversion_log.ndjson"


def _resume_log_path(target_dir):
    return os.path.join(target_dir, RESUME_LOG_NAME) if target_dir else None


def _load_resume_log(log_path, flow=FLOW_MD):
    """Ultimo sucesso por caminho de origem: mtime da fonte na hora em que
    deu certo. Fonte editada depois disso volta a converter -- resumir nao
    e "arquivo existe", e "arquivo nao mudou desde que funcionou".

    Registro sem campo `flow` e do fluxo md (log anterior ao fluxo docx).
    """
    done = {}
    if not log_path or not os.path.isfile(log_path):
        return done
    with open(log_path, encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            try:
                entry = json.loads(line)
            except ValueError:
                continue
            if entry.get("flow", FLOW_MD) != flow:
                continue
            done[entry["input"]] = entry["mtime"]
    return done


def _record_conversion(log_path, source_path, flow=FLOW_MD):
    """Acrescenta uma linha. Nunca reescreve o arquivo inteiro -- um lote de
    milhares de itens nao pode reler+regravar tudo a cada conversao.

    Fonte sumida entre o sucesso e o registro (raro, mas um lote longo pode
    ver isso) nao pode derrubar o pipeline por causa de um log que so serve
    de atalho -- sem entrada, o proximo run so reconverte esse arquivo.
    """
    try:
        mtime = os.path.getmtime(source_path)
    except OSError:
        return
    entry = {"input": os.path.abspath(source_path), "mtime": mtime, "flow": flow}
    with open(log_path, "a", encoding="utf-8") as handle:
        handle.write(json.dumps(entry, ensure_ascii=False) + "\n")


def _already_converted(done_log, source_path):
    logged = done_log.get(os.path.abspath(source_path))
    return logged is not None and logged >= os.path.getmtime(source_path)


def _docx_worker(file_path, queue, config_override=None):
    """Fluxo docx no processo isolado: mesmo contrato do parser_worker
    (eventos ate um {"type": "result"} terminador)."""
    from engines.to_docx import convert_to_docx

    res = convert_to_docx(file_path, config_override["docx_target"],
                          config_override, lambda **event: queue.put(event))
    queue.put({"type": "result", **res})


def _run_one(path, on_event=None, config_override=None,
             timeout=DEFAULT_TIMEOUT_S):
    """Roda a extracao num processo isolado e devolve o dict de resultado.

    Mesma pilha da GUI (`parser_worker` + fila), sem Qt. O isolamento nao e
    luxo: os modelos do Docling derrubam o processo com segfault e OOM, e um
    lote de centenas de arquivos vai encontrar isso.
    """
    if (config_override or {}).get("flow") == FLOW_DOCX:
        worker = _docx_worker
    else:
        from engines.parser import parser_worker
        worker = parser_worker

    result_queue = Queue()
    proc = Process(target=worker,
                   args=(path, result_queue, config_override), daemon=True)
    proc.start()

    import time
    deadline = time.time() + timeout
    try:
        while time.time() < deadline:
            try:
                event = result_queue.get(timeout=1.0)
            except queue_mod.Empty:
                if not proc.is_alive():
                    return {"success": False,
                            "error": f"Worker morreu sem resultado "
                                     f"(exitcode {proc.exitcode})"}
                continue
            if event.get("type") == "result":
                return event
            if on_event is not None:
                on_event(event)
        return {"success": False,
                "error": f"Tempo esgotado apos {timeout}s"}
    finally:
        if proc.is_alive():
            proc.terminate()
        proc.join(timeout=5)


def _destination(path, root, target_dir):
    """Pasta de saida de um arquivo, espelhando a arvore de origem.

    Sem raiz (arquivo solto), nada a espelhar. Com raiz, o subcaminho da
    origem se repete no destino, e as imagens vao junto porque o parser deriva
    a pasta delas do `md_path` que recebe aqui.
    """
    base = target_dir or os.path.dirname(os.path.abspath(path))
    if not root:
        return base
    relative = os.path.relpath(os.path.dirname(os.path.abspath(path)),
                               os.path.abspath(root))
    if relative == os.curdir:
        return base
    return os.path.join(base, relative)


def _resolve_formula_flag(cfg, path):
    """`formula_enrichment` do cfg vira bool por arquivo. FORMULA_AUTO chama
    a heuristica; qualquer outra coisa (True/False explicito, ou ausente)
    passa direto — comportamento de sempre para quem nao pediu auto."""
    value = cfg.get("formula_enrichment", FORMULA_AUTO)
    if value != FORMULA_AUTO:
        return value
    from engines.formula_fallback import likely_has_formulas
    return likely_has_formulas(path)


def _resolve_ocr_flag(cfg, path):
    """`ocr` do cfg vira bool por arquivo. OCR_AUTO liga so pra doc sem
    camada de texto (scan puro) -- ligar num PDF que ja tem texto DESTROI o
    documento (comentario em engines/parser.py:build_pipeline_options)."""
    value = cfg.get("ocr", OCR_AUTO)
    if value != OCR_AUTO:
        return value
    from engines.formula_fallback import likely_is_scanned
    return likely_is_scanned(path)


def convert_batch(paths, md_dir=None, on_event=None, overrides=None,
                  timeout=DEFAULT_TIMEOUT_S, workers=None, resume=False,
                  flow=FLOW_MD):
    """Converte cada caminho para Markdown (`flow="md"`) ou DOCX
    (`flow="docx"`, PDF/imagem). Devolve uma lista de dicts com
    `input`, `success`, `output` e `error`.

    No fluxo docx a pasta de saida e `docx_path` (ou `md_dir`, se vier), e o
    nome do arquivo sai de `unique_docx_path`.

    Cada item de `paths` e um caminho, ou o par `(caminho, raiz)` que
    `_expand` produz para entradas que eram pastas.

    Falha de um arquivo nao interrompe os demais: num lote grande, um
    bad_alloc na pagina 300 de um documento nao pode custar o resto.

    `workers=None` (default) mantem o comportamento de sempre: um subprocesso
    novo por arquivo (`_run_one`), maximo isolamento, maximo cold-start. Com
    `workers=N`, usa `_convert_pooled`: N processos persistentes que reusam os
    modelos ja carregados entre arquivos — troca isolamento por-arquivo por
    isolamento por-worker (ainda sobrevive a crash, so perde o arquivo que
    estava em voo, nao o lote inteiro).

    `resume=True` pula arquivo cuja conversao ja deu certo nesta pasta de
    destino e cuja fonte nao mudou desde entao, e grava cada sucesso no log
    (`<destino>/.conversion_log.ndjson`) pra a proxima chamada poder pular de
    novo. `resume=False` (default) nao le nem grava nada -- comportamento
    de sempre, sem arquivo extra no destino.
    """
    cfg = config_schema.load_config()
    if overrides:
        cfg.update({k: v for k, v in overrides.items() if v is not None})
    output_key = "md_path" if flow == FLOW_MD else "docx_path"
    if md_dir:
        cfg[output_key] = os.path.abspath(md_dir)
    # de proposito NAO grava: um lote com --out nao pode repontar a pasta
    # padrao da GUI
    target_dir = cfg[output_key]
    if target_dir:
        os.makedirs(target_dir, exist_ok=True)

    log_path = _resume_log_path(target_dir) if resume else None
    done_log = _load_resume_log(log_path, flow) if resume else {}
    claimed = {}  # alvo DOCX -> origem, so para esta chamada

    # aceita caminho solto e par (caminho, raiz) na mesma lista
    entries = [item if isinstance(item, tuple) else (item, None)
               for item in paths]

    total = len(entries)
    results = []

    def emit(event):
        if on_event is not None:
            on_event(event)

    def finish(path, index, entry):
        """Todo arquivo termina com file_done, inclusive os recusados: o
        agente conta eventos para saber que o lote andou."""
        results.append(entry)
        emit({"type": "file_done", "file": path, "index": index,
              "batch_total": total, "success": entry["success"],
              "output": entry["output"], "error": entry["error"],
              "skipped": entry.get("skipped", False)})
        if log_path and entry["success"] and not entry.get("skipped"):
            _record_conversion(log_path, path, flow)

    def write_output(path, index, destination, outcome):
        """.md em disco a partir do outcome de um worker; devolve o entry
        pronto pra `finish`. Compartilhado pelos dois caminhos (legado e
        pool) pra nao duplicar a logica de escrita.

        No fluxo docx o worker ja gravou o arquivo: aqui so repassa.
        """
        if flow == FLOW_DOCX:
            success = bool(outcome.get("success"))
            return {"input": path, "success": success,
                    "output": outcome.get("output") if success else None,
                    "error": None if success
                    else outcome.get("error") or "Falha sem mensagem"}
        if not outcome.get("success"):
            return {"input": path, "success": False, "output": None,
                   "error": outcome.get("error") or "Falha sem mensagem"}
        target = os.path.join(
            destination, os.path.splitext(os.path.basename(path))[0] + ".md")
        try:
            with open(target, "w", encoding="utf-8") as handle:
                handle.write(outcome.get("text") or "")
        except OSError as error:
            return {"input": path, "success": False, "output": None,
                   "error": f"Erro ao salvar {target}: {error}"}
        return {"input": path, "success": True, "output": target, "error": None}

    # valida e resolve destino ANTES de decidir o caminho de execucao: o pool
    # so quer receber arquivo que ja se sabe que vai rodar
    runnable = []
    for index, (path, root) in enumerate(entries, start=1):
        emit({"type": "file_start", "file": path, "index": index,
              "batch_total": total})

        if not os.path.isfile(path):
            finish(path, index, {
                "input": path, "success": False, "output": None,
                "error": f"Arquivo nao encontrado: {path}"})
            continue

        if not flow_accepts(flow, path):
            extension = os.path.splitext(path)[1].lower()
            scope = " neste fluxo" if flow == FLOW_DOCX else ""
            finish(path, index, {
                "input": path, "success": False, "output": None,
                "error": f"Formato nao suportado{scope}: "
                         f"{extension or '(sem extensao)'}"})
            continue

        if flow == FLOW_DOCX and not target_dir:
            # fail closed: sem pasta configurada, nao grava DOCX ao lado da origem
            finish(path, index, {
                "input": path, "success": False, "output": None,
                "error": "Pasta de destino do DOCX nao configurada: "
                         "defina docx_path no config ou use --out"})
            continue

        # o destino precisa existir ANTES da conversao: o worker deriva de
        # md_path a pasta onde grava as imagens recortadas
        destination = _destination(path, root, target_dir)
        if flow == FLOW_DOCX:
            target = unique_docx_path(destination, path, claimed)
        else:
            target = os.path.join(
                destination, os.path.splitext(os.path.basename(path))[0] + ".md")

        if done_log and _already_converted(done_log, path):
            finish(path, index, {"input": path, "success": True,
                                 "output": target, "error": None,
                                 "skipped": True})
            continue

        os.makedirs(destination, exist_ok=True)
        if flow == FLOW_DOCX:
            # ocr=True: o fluxo docx usa sempre o converter OCR do Docling
            # (o layout do pdf2docx nao usa modelo)
            file_cfg = dict(cfg, flow=flow, docx_target=target, ocr=True,
                            formula_enrichment=_resolve_formula_flag(cfg, path))
        else:
            file_cfg = dict(cfg, flow=flow, md_path=destination,
                            formula_enrichment=_resolve_formula_flag(cfg, path),
                            ocr=_resolve_ocr_flag(cfg, path))
        runnable.append((path, index, destination, file_cfg))

    if not runnable:
        return results

    if workers:
        pooled = _convert_pooled(runnable, workers=workers, timeout=timeout,
                                 emit=emit, total=total)
        for path, index, destination, outcome in pooled:
            finish(path, index, write_output(path, index, destination, outcome))
        return results

    for path, index, destination, file_cfg in runnable:
        def tag(event, _path=path, _index=index):
            """Carimba de quem e o evento: um progresso 20/60 no meio de um
            lote de 40 arquivos, sozinho, nao diz nada.

            A posicao no lote usa chaves proprias. Reaproveitar "total" aqui
            destruia o total de PAGINAS que o worker manda no progress.
            """
            emit({**event, "file": _path, "index": _index,
                  "batch_total": total})

        outcome = _run_one(path, on_event=tag, config_override=file_cfg,
                           timeout=timeout)
        finish(path, index, write_output(path, index, destination, outcome))
    return results


def _pool_worker(task_queue, result_queue, worker_id):
    """Processo persistente: consome (path, index, destination, file_cfg) da
    fila ate receber None (pilula de veneno). Mantem ate 4 DocumentConverter
    (combinacao formula/ocr on-off) vivos entre arquivos — e o que elimina o
    cold-start de ~10s por arquivo medido no benchmark."""
    import queue as _queue_mod

    from docling.datamodel.base_models import InputFormat
    from docling.document_converter import (
        DocumentConverter, ImageFormatOption, PdfFormatOption,
    )

    from engines.parser import build_pipeline_options, get_hardware_status, parse_document

    hw = get_hardware_status(use_cache=True)
    resolved_device = "cuda" if hw["cuda_available"] else "cpu"

    converters = {}

    def get_converter(use_formula, use_ocr):
        key = (bool(use_formula), bool(use_ocr))
        if key not in converters:
            opts = build_pipeline_options(
                dict(formula_enrichment=key[0], ocr=key[1]), resolved_device)
            converters[key] = DocumentConverter(
                format_options={
                    InputFormat.PDF: PdfFormatOption(pipeline_options=opts),
                    InputFormat.IMAGE: ImageFormatOption(pipeline_options=opts)})
            # de novo depois da construcao: e so agora que transformers/torch
            # terminam de importar de verdade, e o import completo costuma
            # resetar o proprio nivel de log da lib
            from engines.parser import silence_third_party_noise
            silence_third_party_noise()
        return converters[key]

    while True:
        try:
            task = task_queue.get()
        except (EOFError, OSError):
            return
        if task is None:
            return
        path, index, destination, file_cfg = task
        result_queue.put({"type": "file_taken", "index": index, "worker": worker_id})

        def tag(event, _index=index):
            result_queue.put({**event, "index": _index, "worker": worker_id})

        try:
            # ponytail: no fluxo docx o converter OCR e montado mesmo quando a
            # rota e layout; custo de uma vez por worker, pool ja reusa
            conv = get_converter(file_cfg.get("formula_enrichment"), file_cfg.get("ocr"))
            if file_cfg.get("flow") == FLOW_DOCX:
                from engines.to_docx import convert_to_docx
                outcome = convert_to_docx(path, file_cfg["docx_target"], file_cfg,
                                          lambda **event: tag(event), converter=conv)
            else:
                outcome = parse_document(path, on_event=tag,
                                         config_override=file_cfg, converter=conv)
        except Exception as error:
            outcome = {"success": False, "error": f"Worker crashed: {error}"}
        result_queue.put({"type": "file_result", "index": index,
                          "worker": worker_id, "outcome": outcome})


def _convert_pooled(runnable, workers, timeout, emit, total):
    """Distribui `runnable` entre N processos persistentes e devolve
    `(path, index, destination, outcome)` na ordem de conclusao.

    Sobrevive a worker morto: se o processo que estava com um arquivo em maos
    morre (segfault/OOM do Docling — o motivo original do isolamento), esse
    arquivo vira falha e um worker novo sobe pra continuar o resto da fila.
    Nao tenta de novo o arquivo que matou o worker: falha registrada e segue.
    """
    import queue as queue_mod
    import time
    from multiprocessing import Process, Queue

    by_index = {index: (path, index, destination, file_cfg)
               for path, index, destination, file_cfg in runnable}
    task_queue = Queue()
    for item in runnable:
        task_queue.put(item)

    result_queue = Queue()
    processes = {}
    in_flight = {}  # worker_id -> index atualmente em processamento

    def spawn(worker_id):
        proc = Process(target=_pool_worker, args=(task_queue, result_queue, worker_id),
                       daemon=True)
        proc.start()
        processes[worker_id] = proc

    for worker_id in range(workers):
        spawn(worker_id)
        task_queue.put(None)  # uma pilula por worker: para quando a fila esvaziar

    done = {}
    last_progress = time.time()
    while len(done) < len(by_index):
        try:
            event = result_queue.get(timeout=2.0)
        except queue_mod.Empty:
            # nenhum evento em 2s: confere se algum worker morreu. Cobre os
            # DOIS casos -- com arquivo em maos (crash de verdade) e parado
            # entre tarefas (sem isto esse segundo caso nunca era notado, e
            # a fila travava com o worker morto sem ninguem para substitui-lo)
            for worker_id, proc in list(processes.items()):
                if proc.is_alive():
                    continue
                index = in_flight.pop(worker_id, None)
                if index is not None:
                    path, idx, destination, _ = by_index[index]
                    done[index] = (path, idx, destination,
                                   {"success": False,
                                    "error": f"Worker morreu processando este arquivo "
                                             f"(exitcode {proc.exitcode})"})
                spawn(worker_id)  # resto da fila ainda precisa desse worker
            if time.time() - last_progress > timeout:
                # nenhum progresso durante um timeout inteiro: desiste de
                # tudo que ainda nao terminou (em voo ou nem comecado) sem
                # travar o chamador pra sempre
                for index in by_index:
                    if index not in done:
                        path, idx, destination, _ = by_index[index]
                        done[index] = (path, idx, destination,
                                       {"success": False,
                                        "error": f"Tempo esgotado apos {timeout}s"})
                break
            continue

        last_progress = time.time()
        kind = event.get("type")
        if kind == "file_taken":
            in_flight[event["worker"]] = event["index"]
        elif kind == "file_result":
            index = event["index"]
            path, idx, destination, _ = by_index[index]
            done[index] = (path, idx, destination, event["outcome"])
            in_flight.pop(event.get("worker"), None)
            in_flight = {w: i for w, i in in_flight.items() if i != index}
        else:
            index = event.get("index")
            path = by_index[index][0] if index in by_index else None
            emit({**event, "file": path, "batch_total": total})

    for proc in processes.values():
        if proc.is_alive():
            proc.terminate()
            proc.join(5)

    return [done[index] for index in sorted(done)]


def expand_inputs(patterns, flow=FLOW_MD):
    """Expande globs e pastas. Devolve pares `(caminho, raiz)`.

    A raiz e a pasta que o usuario mandou converter, e so existe quando a
    entrada foi uma pasta: e ela que define o caminho relativo do arquivo, e
    portanto a arvore espelhada na saida. Arquivo solto nao tem raiz e cai
    direto no destino, como sempre caiu.

    O shell do Windows nao expande glob por conta propria.
    """
    pairs = []
    for pattern in patterns:
        if os.path.isdir(pattern):
            root = os.path.abspath(pattern)
            for folder, dirs, files in os.walk(root):
                # sem isto a ordem das subpastas e a do sistema de arquivos
                # (Windows/NTFS nao garante alfabetica), e o dirs.sort() no
                # lugar e o jeito documentado do os.walk de controlar a
                # ordem de travessia
                dirs.sort()
                for name in sorted(files):
                    # o tipo vem do conteudo: PDF com o nome cortado (sem
                    # ".pdf") era ignorado em silencio na varredura
                    if flow_accepts(flow, os.path.join(folder, name)):
                        pairs.append((os.path.join(folder, name), root))
        elif any(ch in pattern for ch in "*?["):
            pairs.extend((path, None) for path in sorted(glob.glob(pattern)))
        else:
            # caminho literal segue adiante mesmo sem existir: convert_batch
            # reporta o arquivo que faltou, o que serve melhor a um agente do
            # que um exit code generico para o lote inteiro
            pairs.append((pattern, None))
    return pairs


def main(argv=None, stdout=None, stderr=None):
    stdout = stdout or sys.stdout
    stderr = stderr or sys.stderr
    parser = argparse.ArgumentParser(
        prog="batch",
        description="Converte documentos em Markdown, sem GUI.")
    parser.add_argument("inputs", nargs="*",
                        help="arquivos ou globs (.pdf, .docx, .pptx, .sdocx, .spd)")
    parser.add_argument("--out", dest="md_dir",
                        help="pasta de destino dos .md "
                             "(default: md_path do config.json)")
    parser.add_argument("--device", choices=["auto", "cpu", "gpu"])
    parser.add_argument("--threads", type=int)
    parser.add_argument("--to", choices=["md", "docx"], default=FLOW_MD,
                        help="md: documento -> Markdown (default). docx: "
                             "PDF/imagem -> DOCX editavel")
    parser.add_argument("--json", action="store_true",
                        help="saida legivel por maquina")
    parser.add_argument("--progress", action="store_true",
                        help="transmite eventos NDJSON no stderr enquanto roda")
    parser.add_argument("--progress-file", dest="progress_file",
                        help="grava os eventos NDJSON neste arquivo; fluxo "
                             "limpo, sem a barra do Docling no meio")
    parser.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT_S,
                        help="segundos sem progresso antes de desistir do "
                             "que sobrou (por arquivo sem --workers, do lote "
                             "todo com --workers)")
    parser.add_argument("--workers", type=int, default=2,
                        help="processos persistentes que reusam os modelos "
                             "carregados entre arquivos (elimina o cold-start "
                             "por arquivo). 0 volta ao subprocesso-por-arquivo "
                             "de sempre, maximo isolamento")
    parser.add_argument("--formula", choices=["auto", "on", "off"], default="auto",
                        help="enriquecimento de formula (LaTeX). 'auto' (default) "
                             "so ativa por arquivo quando o texto sugere formula "
                             "matematica; 'on'/'off' fixa pro lote inteiro")
    parser.add_argument("--resume", action="store_true",
                        help="pula arquivo cuja conversao ja deu certo nesta "
                             "pasta de destino e cuja fonte nao mudou desde "
                             "entao (log em .conversion_log.ndjson na raiz "
                             "do destino). Sem a flag, reconverte tudo, como "
                             "sempre -- mas o log e gravado do mesmo jeito")
    parser.add_argument("--ocr", choices=["auto", "on", "off"], default="auto",
                        help="OCR pra doc sem camada de texto (scan). 'auto' "
                             "(default) so liga por arquivo quando o PDF nao "
                             "tem texto nenhum -- ligar num PDF que ja tem "
                             "texto destroi o documento. 'on'/'off' fixa pro "
                             "lote inteiro")
    args = parser.parse_args(argv)

    paths = expand_inputs(args.inputs, flow=args.to)
    if not paths:
        # falha fechada: lote vazio e erro, nao sucesso silencioso
        print("Nenhum arquivo de entrada encontrado.", file=stderr)
        return 2

    overrides = {
        "device": args.device,
        "num_threads": args.threads,
        "formula_enrichment": {"auto": FORMULA_AUTO, "on": True,
                               "off": False}[args.formula],
        "ocr": {"auto": OCR_AUTO, "on": True, "off": False}[args.ocr],
    }

    def stream_ndjson(event):
        # uma linha por evento: o agente le incrementalmente, sem esperar o
        # lote inteiro fechar
        print(json.dumps(event, ensure_ascii=False), file=stderr, flush=True)

    def echo(event):
        if event.get("type") == "log":
            print(f"[{event.get('level')}] {event.get('message')}", file=stderr)
        elif event.get("type") == "file_start":
            # batch_total, nao total: "total" e o numero de PAGINAS que o
            # worker manda no progress, e ler a chave errada derrubava o CLI
            print(f"[{event['index']}/{event['batch_total']}] {event['file']}",
                  file=stderr)

    progress_handle = None
    if args.progress_file:
        progress_handle = open(args.progress_file, "w", encoding="utf-8")

        def write_ndjson(event):
            print(json.dumps(event, ensure_ascii=False),
                  file=progress_handle, flush=True)

        listener = write_ndjson
    elif args.progress:
        listener = stream_ndjson
    elif args.json:
        listener = None
    else:
        listener = echo

    try:
        results = convert_batch(paths, md_dir=args.md_dir, on_event=listener,
                                overrides=overrides, timeout=args.timeout,
                                workers=args.workers or None, resume=args.resume,
                                flow=args.to)
    finally:
        if progress_handle is not None:
            progress_handle.close()

    if args.json:
        json.dump(results, stdout, ensure_ascii=False, indent=2)
    else:
        for item in results:
            mark = ("PULA " if item.get("skipped")
                    else "OK   " if item["success"] else "FALHA")
            print(f"{mark} {item['input']} -> "
                  f"{item['output'] or item['error']}", file=stdout)

    return 0 if all(item["success"] for item in results) else 1


if __name__ == "__main__":
    import multiprocessing
    # sem isto o filho spawn reimporta este modulo e reexecuta o lote
    multiprocessing.freeze_support()
    sys.exit(main())
