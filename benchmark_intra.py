"""Benchmark intra-arquivo: batch_size e threads vs tempo e GPU.
Roda em processo isolado por config (mesmo isolamento do batch.py).
"""
import multiprocessing, os, sys, time, json, tempfile, subprocess

# Alvo grande: 528p
TARGET = r"C:\Eduardo\UFMT\materiais\20242 - AG1 - Fitopatologia\_anotacoes\Fitopatologia\Manual Fito 1.pdf"
# Fallback se encoding falhar: pega maior PDF automaticamente
if not os.path.isfile(TARGET):
    import pathlib
    root = r"C:\Eduardo\UFMT\materiais"
    biggest = None
    for dirpath, _, files in os.walk(root):
        for f in files:
            fp = os.path.join(dirpath, f)
            if f.lower().endswith(".pdf") and os.path.isfile(fp):
                sz = os.path.getsize(fp)
                if biggest is None or sz > biggest[1]:
                    biggest = (fp, sz)
    TARGET = biggest[0]
    print(f"Usando maior PDF: {TARGET} ({biggest[1]/1e6:.1f} MB)")

# Configs a testar — do seguro ao agressivo
CASES = [
    {"name": "baseline  b1_t8",  "layout_batch_size": 1, "table_batch_size": 1, "num_threads": 8, "chunk_size": 20, "images_scale": 2.0},
    {"name": "b2_t8",            "layout_batch_size": 2, "table_batch_size": 2, "num_threads": 8, "chunk_size": 20, "images_scale": 2.0},
    {"name": "b4_t8",            "layout_batch_size": 4, "table_batch_size": 4, "num_threads": 8, "chunk_size": 20, "images_scale": 2.0},
    {"name": "b4_t12",           "layout_batch_size": 4, "table_batch_size": 4, "num_threads": 12,"chunk_size": 20, "images_scale": 2.0},
    {"name": "b4_t8_c40",        "layout_batch_size": 4, "table_batch_size": 4, "num_threads": 8, "chunk_size": 40, "images_scale": 2.0},
]

def run_one(case):
    from engines.parser import parse_document
    import pypdfium2 as pdfium
    d = pdfium.PdfDocument(TARGET)
    pages = len(d); d.close()
    tmpdir = tempfile.mkdtemp(prefix="bench_")
    cfg = {"device": "gpu", "md_path": tmpdir, "formula_enrichment": True,
           **{k:v for k,v in case.items() if k!="name"}}
    # mede VRAM antes/depois via nvidia-smi se disponível
    def vram():
        try:
            out = subprocess.check_output(["nvidia-smi","--query-gpu=memory.used","--format=csv,noheader,nounits"], text=True, timeout=3)
            return int(out.strip().split("\n")[0])
        except: return None
    v0 = vram()
    t0 = time.time()
    # usa queue para isolar como batch faz, mas aqui direto é ok pois já estamos em subprocess
    res = parse_document(TARGET, config_override=cfg)
    dt = time.time() - t0
    v1 = vram()
    # limpa tmp
    import shutil; shutil.rmtree(tmpdir, ignore_errors=True)
    return {"name": case["name"], "pages": pages, "seconds": round(dt,1),
            "success": res.get("success"), "error": res.get("error"),
            "device_used": res.get("device_used"), "vram_before": v0, "vram_after": v1,
            "text_len": len(res.get("text") or "")}

def worker(case, q):
    try:
        q.put(run_one(case))
    except Exception as e:
        q.put({"name": case["name"], "success": False, "error": f"worker crash: {e}", "seconds": None})

if __name__ == "__main__":
    multiprocessing.freeze_support()
    print(f"Benchmark em: {TARGET}")
    try:
        import pypdfium2 as pdfium
        d = pdfium.PdfDocument(TARGET); print(f"Paginas: {len(d)}"); d.close()
    except Exception as e: print(f"pypdfium erro: {e}")
    # nvidia baseline
    try:
        print(subprocess.check_output(["nvidia-smi","--query-gpu=name,memory.total","--format=csv"], text=True, timeout=3).strip())
    except Exception as e: print(f"nvidia-smi: {e}")

    results = []
    for case in CASES:
        print(f"\n=== {case['name']} {case} ===")
        q = multiprocessing.Queue()
        p = multiprocessing.Process(target=worker, args=(case, q))
        p.start()
        # timeout 15 min por caso (528p pode demorar)
        p.join(timeout=900)
        if p.is_alive():
            p.terminate(); p.join(5)
            print(" TIMEOUT 900s")
            results.append({"name": case["name"], "success": False, "error": "timeout 900s"})
            continue
        try:
            r = q.get(timeout=2)
        except: r = {"name": case["name"], "success": False, "error": "sem resultado na queue"}
        print(json.dumps(r, ensure_ascii=False, indent=2))
        results.append(r)
        time.sleep(3)  # esfria GPU entre casos

    out = r"C:\Eduardo\UFMT\benchmark_intra.json"
    with open(out, "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)
    print(f"\nResultados salvos em {out}")
    # ranking
    ok = [r for r in results if r.get("success")]
    if ok:
        ok_sorted = sorted(ok, key=lambda x: x["seconds"])
        print("\nRanking (mais rapido primeiro):")
        for r in ok_sorted:
            print(f"  {r['name']:12} {r['seconds']:6.1f}s  {r['pages']}p  vram {r['vram_before']}->{r['vram_after']} MB")
        best = ok_sorted[0]
        print(f"\nMelhor: {best['name']} ({best['seconds']}s)")
    else:
        print("Nenhum caso com sucesso")
