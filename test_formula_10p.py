"""Teste isolado: formula_enrichment True vs False, 10 paginas, mesmo doc.
Roda cada caso em subprocesso isolado (mesmo padrao do benchmark_intra.py).
Escreve resultado incremental em JSON (nao so no fim) para nao perder tudo
se travar/estourar timeout.
"""
import multiprocessing, os, sys, time, json, tempfile, subprocess

TARGET = r"C:\Eduardo\UFMT\materiais\20242 - AG - Hidrologia E Manejo de Bacias Hidrográficas\_meus arquivos\Hidrologia\P2\Estudos e PDF\Curva_Permanencia.pdf"
PAGES = (1, 8)
OUT = r"C:\Eduardo\UFMT\formula_test_curva.json"
TIMEOUT_S = 600  # 10 min por caso: se estourar isso com so 10p, confirma sozinho

CASES = [
    {"name": "formula_ON",  "formula_enrichment": True},
    {"name": "formula_OFF", "formula_enrichment": False},
]


def run_one(case):
    from docling.document_converter import DocumentConverter, PdfFormatOption
    from docling.datamodel.base_models import InputFormat
    from engines.parser import build_pipeline_options

    def vram():
        try:
            out = subprocess.check_output(
                ["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
                text=True, timeout=3)
            return int(out.strip().split("\n")[0])
        except Exception:
            return None

    cfg = {"device": "gpu", "layout_batch_size": 1, "table_batch_size": 1,
           "num_threads": 8, "formula_enrichment": case["formula_enrichment"]}
    opts = build_pipeline_options(cfg, "cuda")
    converter = DocumentConverter(
        format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=opts)})

    v0 = vram()
    t0 = time.time()
    result = converter.convert(TARGET, page_range=PAGES)
    doc = result.document
    md = doc.export_to_markdown()
    dt = time.time() - t0
    v1 = vram()

    return {"name": case["name"], "pages": PAGES[1] - PAGES[0] + 1,
            "seconds": round(dt, 1), "success": True,
            "vram_before_mb": v0, "vram_after_mb": v1,
            "text_len": len(md or "")}


def worker(case, q):
    try:
        q.put(run_one(case))
    except Exception as e:
        import traceback
        q.put({"name": case["name"], "success": False,
               "error": f"{e}\n{traceback.format_exc()}"})


def _save(results):
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    multiprocessing.freeze_support()
    print(f"Alvo: {TARGET} paginas {PAGES}", flush=True)
    results = []
    _save(results)  # arquivo existe desde o inicio, mesmo vazio
    for case in CASES:
        print(f"\n=== {case['name']} ===", flush=True)
        q = multiprocessing.Queue()
        p = multiprocessing.Process(target=worker, args=(case, q))
        p.start()
        p.join(timeout=TIMEOUT_S)
        if p.is_alive():
            p.terminate()
            p.join(5)
            r = {"name": case["name"], "success": False,
                 "error": f"timeout {TIMEOUT_S}s"}
        else:
            try:
                r = q.get(timeout=2)
            except Exception:
                r = {"name": case["name"], "success": False,
                     "error": "sem resultado na queue"}
        print(json.dumps(r, ensure_ascii=False, indent=2), flush=True)
        results.append(r)
        _save(results)
        time.sleep(3)
    print(f"\nResultados em {OUT}", flush=True)
