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
from config_schema import SUPPORTED_EXTENSIONS

# Teto por arquivo. Um documento que trava nao pode segurar o lote inteiro.
DEFAULT_TIMEOUT_S = 1800


def _run_one(path, on_event=None, config_override=None,
             timeout=DEFAULT_TIMEOUT_S):
    """Roda a extracao num processo isolado e devolve o dict de resultado.

    Mesma pilha da GUI (`parser_worker` + fila), sem Qt. O isolamento nao e
    luxo: os modelos do Docling derrubam o processo com segfault e OOM, e um
    lote de centenas de arquivos vai encontrar isso.
    """
    from engines.parser import parser_worker

    result_queue = Queue()
    proc = Process(target=parser_worker,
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


def convert_batch(paths, md_dir=None, on_event=None, overrides=None,
                  timeout=DEFAULT_TIMEOUT_S):
    """Converte cada caminho para Markdown. Devolve uma lista de dicts com
    `input`, `success`, `output` e `error`.

    Cada item de `paths` e um caminho, ou o par `(caminho, raiz)` que
    `_expand` produz para entradas que eram pastas.

    Falha de um arquivo nao interrompe os demais: num lote grande, um
    bad_alloc na pagina 300 de um documento nao pode custar o resto.
    """
    cfg = config_schema.load_config()
    if overrides:
        cfg.update({k: v for k, v in overrides.items() if v is not None})
    if md_dir:
        cfg["md_path"] = os.path.abspath(md_dir)
    # de proposito NAO grava: um lote com --out nao pode repontar a pasta
    # padrao da GUI
    target_dir = cfg["md_path"]
    if target_dir:
        os.makedirs(target_dir, exist_ok=True)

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
              "output": entry["output"], "error": entry["error"]})

    for index, (path, root) in enumerate(entries, start=1):
        emit({"type": "file_start", "file": path, "index": index,
              "batch_total": total})

        if not os.path.isfile(path):
            finish(path, index, {
                "input": path, "success": False, "output": None,
                "error": f"Arquivo nao encontrado: {path}"})
            continue

        extension = os.path.splitext(path)[1].lower()
        if extension not in SUPPORTED_EXTENSIONS:
            finish(path, index, {
                "input": path, "success": False, "output": None,
                "error": f"Formato nao suportado: {extension or '(sem extensao)'}"})
            continue

        def tag(event, _path=path, _index=index):
            """Carimba de quem e o evento: um progresso 20/60 no meio de um
            lote de 40 arquivos, sozinho, nao diz nada.

            A posicao no lote usa chaves proprias. Reaproveitar "total" aqui
            destruia o total de PAGINAS que o worker manda no progress.
            """
            emit({**event, "file": _path, "index": _index,
                  "batch_total": total})

        # o destino precisa existir ANTES da conversao: o worker deriva de
        # md_path a pasta onde grava as imagens recortadas
        destination = _destination(path, root, target_dir)
        os.makedirs(destination, exist_ok=True)
        file_cfg = dict(cfg, md_path=destination)

        outcome = _run_one(path, on_event=tag, config_override=file_cfg,
                           timeout=timeout)
        if not outcome.get("success"):
            finish(path, index, {
                "input": path, "success": False, "output": None,
                "error": outcome.get("error") or "Falha sem mensagem"})
            continue

        target = os.path.join(
            destination, os.path.splitext(os.path.basename(path))[0] + ".md")
        try:
            with open(target, "w", encoding="utf-8") as handle:
                handle.write(outcome.get("text") or "")
        except OSError as error:
            # preserva a mensagem real do sistema de arquivos
            finish(path, index, {
                "input": path, "success": False, "output": None,
                "error": f"Erro ao salvar {target}: {error}"})
            continue

        finish(path, index, {"input": path, "success": True,
                             "output": target, "error": None})
    return results


def expand_inputs(patterns):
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
            for folder, _dirs, files in os.walk(root):
                for name in sorted(files):
                    if os.path.splitext(name)[1].lower() in SUPPORTED_EXTENSIONS:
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
    parser.add_argument("--lang", help='idioma do OCR, ou "auto"')
    parser.add_argument("--ocr", dest="ocr", action="store_true", default=None)
    parser.add_argument("--no-ocr", dest="ocr", action="store_false")
    parser.add_argument("--json", action="store_true",
                        help="saida legivel por maquina")
    parser.add_argument("--progress", action="store_true",
                        help="transmite eventos NDJSON no stderr enquanto roda")
    parser.add_argument("--progress-file", dest="progress_file",
                        help="grava os eventos NDJSON neste arquivo; fluxo "
                             "limpo, sem a barra do Docling no meio")
    parser.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT_S)
    args = parser.parse_args(argv)

    paths = expand_inputs(args.inputs)
    if not paths:
        # falha fechada: lote vazio e erro, nao sucesso silencioso
        print("Nenhum arquivo de entrada encontrado.", file=stderr)
        return 2

    overrides = {
        "device": args.device,
        "num_threads": args.threads,
        "ocr_enabled": args.ocr,
        "ocr_language": args.lang,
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
                                overrides=overrides, timeout=args.timeout)
    finally:
        if progress_handle is not None:
            progress_handle.close()

    if args.json:
        json.dump(results, stdout, ensure_ascii=False, indent=2)
    else:
        for item in results:
            mark = "OK  " if item["success"] else "FALHA"
            print(f"{mark} {item['input']} -> "
                  f"{item['output'] or item['error']}", file=stdout)

    return 0 if all(item["success"] for item in results) else 1


if __name__ == "__main__":
    import multiprocessing
    # sem isto o filho spawn reimporta este modulo e reexecuta o lote
    multiprocessing.freeze_support()
    sys.exit(main())
