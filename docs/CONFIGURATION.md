# Configuration Reference — Document Extractor


Configuration is stored in `config.json` at the project root. The file is read by `engines/parser.py::load_config()` at extraction time and written by `save_config()`.

---

## config.json Schema

```json
{
  "device": "auto",
  "md_path": "",
  "img_path": "",
  "num_threads": 4
}
```

### `device`

Controls hardware acceleration target for Docling's layout analysis pipeline.

| Value | Behavior |
|-------|----------|
| `"auto"` | Use CUDA if available, fall back to CPU silently |
| `"gpu"` | Require CUDA; fall back to CPU with a warning if unavailable |
| `"cpu"` | Always use CPU regardless of GPU availability |

**Default:** `"auto"`

> [!NOTE]
> CUDA availability is probed in an isolated subprocess with a 180-second timeout to protect the GUI from GPU driver hangs.

---

### `md_path`

Absolute path to the directory where extracted Markdown files are saved.

- If empty (`""`), files are saved in the **same directory as the source file**.
- The UI settings panel (Phase 4) will expose a folder picker for this field.

**Default:** `""` (source file's directory)

---

### `img_path`

Absolute path to the directory where extracted figure images are saved.

- If empty (`""`), images are saved to `<md_path>/_imagens/`.
- A per-file subdirectory is created: `<img_path>/<sanitized_filename>_extracted/`.

**Default:** `""` (auto-derived from `md_path`)

---

### `formula_enrichment`

Liga o enriquecimento de fórmula do Docling (`do_formula_enrichment`). Com ele
desligado, **toda equação vira `<!-- formula-not-decoded -->` no Markdown** —
material de matemática perde exatamente a parte que importa. Ligado (padrão),
as equações saem como LaTeX entre `$$`.

Custo: baixa um modelo (`CodeFormulaV2`) na primeira execução e deixa a
conversão mais lenta. O painel expõe a opção como "Formulas em LaTeX".

### `num_threads`

Number of CPU threads allocated to the Docling pipeline.

- Applies to `PdfPipelineOptions.accelerator_options.num_threads`.
- Higher values speed up CPU-mode extraction at the cost of more RAM usage.

**Default:** `4`

---

## Loading & Saving Config Programmatically

```python
from engines.parser import load_config, save_config

# Load
config = load_config()
print(config["device"])   # "auto"

# Save
config["device"] = "cpu"
config["num_threads"] = 2
save_config(config)
```

`load_config()` returns `{"device": "auto"}` as a safe fallback if `config.json` is missing or corrupt.

---

## OCR Engine Configuration

OCR engine paths are hardcoded in `engines/utils.py` and are not currently stored in `config.json`.

| Constant | Default Value | Description |
|----------|---------------|-------------|
| `TESSERACT_CMD` | `C:\Program Files\Tesseract-OCR\tesseract.exe` | Path to Tesseract binary |
| `TESSDATA_PREFIX` | `~/.tessdata` | Path to Tesseract language data |
| `OCR_LANG` | `"por"` | Tesseract OCR language (Portuguese) |

> [!NOTE]
> <!-- VERIFY: Tesseract path is hardcoded in utils.py. If the user installs Tesseract elsewhere, the path must be changed manually in source until a UI settings field is added in Phase 4. -->

---

## Environment Variables

No environment variables are currently used by the application. The `.env` / `python-dotenv` package in `requirements.txt` is a transitive dependency of Docling; the app itself does not read any `.env` files.
