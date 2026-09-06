"""Retoma lote filtrando só faltantes — preserva espelho via pares (caminho, raiz)."""
import multiprocessing
import os, json
from batch import expand_inputs, convert_batch

origem = r"C:\Eduardo\UFMT\materiais"
destino = r"C:\Eduardo\UFMT\Material"
faltantes_txt = r"C:\Eduardo\UFMT\faltantes.txt"
progress_file = r"C:\Eduardo\UFMT\Material_eventos_faltantes.ndjson"
resultado_json = r"C:\Eduardo\UFMT\Material_resultado_faltantes.json"

pares = expand_inputs([origem])
faltantes_pares = []
for path, root in pares:
    rel_dir = os.path.relpath(os.path.dirname(os.path.abspath(path)), os.path.abspath(root))
    dest_dir = os.path.join(destino, rel_dir) if rel_dir != "." else destino
    md = os.path.join(dest_dir, os.path.splitext(os.path.basename(path))[0] + ".md")
    if not os.path.isfile(md):
        faltantes_pares.append((path, root))

print(f"Total conversível: {len(pares)}")
print(f"Já convertidos:    {len(pares) - len(faltantes_pares)}")
print(f"Faltantes:         {len(faltantes_pares)}")

with open(faltantes_txt, "w", encoding="utf-8") as f:
    for p, _ in faltantes_pares:
        f.write(p + "\n")
print(f"Lista salva em: {faltantes_txt}")

if not faltantes_pares:
    print("Nada a converter.")
    raise SystemExit(0)

# NDJSON limpo — BATCH-API.md:192-196 (usar --progress-file evita barra do Docling)
prog = open(progress_file, "w", encoding="utf-8")

def on_event(ev):
    print(json.dumps(ev, ensure_ascii=False), file=prog, flush=True)
    # eco mínimo no stderr/stdout
    if ev["type"] == "file_start":
        print(f"[{ev['index']}/{ev['batch_total']}] {ev['file']}")
    elif ev["type"] == "file_done":
        mark = "OK" if ev["success"] else f"FALHA: {ev['error']}"
        print(f"  -> {mark} | {ev['output'] or ''}")
    elif ev["type"] == "log" and ev.get("level") != "info":
        print(f"  [{ev['level']}] {ev['message']}")

def main():
    try:
        resultados = convert_batch(faltantes_pares, md_dir=destino, on_event=on_event, timeout=1800)
    finally:
        prog.close()
        print(f"Eventos em: {progress_file}")

    with open(resultado_json, "w", encoding="utf-8") as f:
        json.dump(resultados, f, ensure_ascii=False, indent=2)
    print(f"Resultado em: {resultado_json}")

    falhas = [r for r in resultados if not r["success"]]
    print(f"\n{len(resultados)-len(falhas)} de {len(resultados)} converteram (faltantes).")
    if falhas:
        print(f"{len(falhas)} falhas:")
        for fl in falhas[:20]:
            print(f"  FALHA {fl['input']} -> {fl['error']}")
        if len(falhas) > 20:
            print(f"  ... e mais {len(falhas)-20}")

if __name__ == "__main__":
    multiprocessing.freeze_support()
    main()
