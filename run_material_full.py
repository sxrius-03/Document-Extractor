"""Lote de producao: materiais/ inteiro -> Material/, exceto a pasta que ja
foi convertida como teste. Ordem de pasta e determinada pelo dirs.sort() de
expand_inputs (mesma ordem de uma listagem alfabetica).
"""
import json
import sys

from batch import expand_inputs, convert_batch

SRC = r"C:\Eduardo\UFMT\materiais"
DEST = r"C:\Eduardo\UFMT\Material"
ALREADY_DONE = "20222 - AG - Gêneros Acadêmico-Profissionais"
PROGRESS_FILE = r"C:\Eduardo\UFMT\material_progress.ndjson"
RESULT_FILE = r"C:\Eduardo\UFMT\material_result.json"

def main():
    pairs = expand_inputs([SRC])
    pairs = [p for p in pairs if ALREADY_DONE not in p[0]]
    print(f"convertendo {len(pairs)} arquivos", flush=True)

    progress = open(PROGRESS_FILE, "w", encoding="utf-8")

    def on_event(event):
        print(json.dumps(event, ensure_ascii=False), file=progress, flush=True)

    results = convert_batch(
        pairs, md_dir=DEST, on_event=on_event,
        overrides={"formula_enrichment": "auto", "ocr": "auto"},
        workers=2)

    progress.close()
    with open(RESULT_FILE, "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)

    ok = sum(1 for r in results if r["success"])
    print(f"fim: {ok}/{len(results)} sucesso", flush=True)


if __name__ == "__main__":
    # sem isto o spawn do Windows reexecuta este script inteiro dentro de
    # cada processo filho, que chama convert_batch de novo e trava tentando
    # spawnar sub-workers no meio do proprio bootstrap (RuntimeError)
    import multiprocessing
    multiprocessing.freeze_support()
    main()
