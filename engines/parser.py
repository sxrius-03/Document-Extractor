import logging
import os
import json
import subprocess
import sys
import warnings

# Vars de ambiente ANTES de qualquer import pesado: e a forma oficial do HF
# de suprimir avisos "advisory" (o de tied weights e um deles) -- setLevel
# depois que a lib ja importou perde pra configuracao interna dela.
os.environ.setdefault("TRANSFORMERS_VERBOSITY", "error")
os.environ.setdefault("TRANSFORMERS_NO_ADVISORY_WARNINGS", "1")
# transformers 5.27 liga use_kernels por padrao: os kernels do hub
# importam triton, que nao existe neste Windows, e o load do modelo morre
os.environ.setdefault("USE_HUB_KERNELS", "0")


def silence_third_party_noise():
    """Avisos cosmeticos de transformers/torch: o modelo de formula
    (CodeFormula) do Docling chama generate() internamente, e essas
    mensagens nao apontam bug nosso.

    Chamada duas vezes de proposito -- aqui no import do modulo E de novo
    logo antes de construir o `DocumentConverter` (`build_vlm_options`
    e `batch._pool_worker.get_converter`): bibliotecas de ML costumam
    resetar o proprio nivel de log quando terminam de importar, o que
    apagaria uma configuracao feita so uma vez no topo do arquivo.
    """
    logging.getLogger("transformers").setLevel(logging.ERROR)
    logging.getLogger("torch").setLevel(logging.ERROR)
    warnings.filterwarnings("ignore", message=r".*triton not found.*")
    warnings.filterwarnings(
        "ignore",
        message=r".*generation_config.*together with generation-related arguments.*")
    warnings.filterwarnings("ignore", message=r".*tie_word_embeddings.*")


silence_third_party_noise()

# Lazy loading utilities
_DOCLING_AVAILABLE = None
_TORCH_AVAILABLE = None

def check_docling():
    global _DOCLING_AVAILABLE
    if _DOCLING_AVAILABLE is None:
        try:
            from docling.document_converter import DocumentConverter
            from docling_core.types.doc.document import ImageRefMode
            _DOCLING_AVAILABLE = True
        except ImportError:
            _DOCLING_AVAILABLE = False
    return _DOCLING_AVAILABLE

def check_torch():
    global _TORCH_AVAILABLE
    if _TORCH_AVAILABLE is None:
        try:
            import torch
            _TORCH_AVAILABLE = True
        except ImportError:
            _TORCH_AVAILABLE = False
    return _TORCH_AVAILABLE

CONFIG_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "config.json")

def load_config():
    if os.path.exists(CONFIG_PATH):
        try:
            with open(CONFIG_PATH, "r") as f:
                return json.load(f)
        except Exception:
            pass
    return {"device": "auto"}

def save_config(config_data):
    try:
        with open(CONFIG_PATH, "w") as f:
            json.dump(config_data, f, indent=2)
        return True
    except Exception:
        return False

_CUDA_STATUS_CACHE = None

def _get_physical_gpus():
    """Query physical GPU details on Windows using WMIC or nvidia-smi as a fallback."""
    gpus = []
    
    # 1. Try nvidia-smi (quick check for NVIDIA GPU and driver)
    try:
        import shutil
        if shutil.which("nvidia-smi"):
            res = subprocess.run(["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=3)
            if res.returncode == 0 and res.stdout.strip():
                for line in res.stdout.strip().split("\n"):
                    parts = line.split(",")
                    if len(parts) >= 2:
                        name = parts[0].strip()
                        try:
                            vram_mb = float(parts[1].strip())
                            vram_gb = round(vram_mb / 1024.0, 1)
                        except Exception:
                            vram_gb = None
                        gpus.append({"gpu_name": name, "vram_total_gb": vram_gb, "type": "NVIDIA"})
    except Exception:
        pass

    if gpus:
        return gpus

    # 2. Try WMIC fallback (general Windows GPU detection)
    try:
        res = subprocess.run(["wmic", "path", "win32_VideoController", "get", "name,AdapterRAM"], capture_output=True, text=True, timeout=3)
        if res.returncode == 0 and res.stdout.strip():
            import re
            lines = res.stdout.strip().split("\n")
            for line in lines[1:]:
                line = line.strip()
                if not line:
                    continue
                # Look for memory bytes (typically a long string of digits)
                ram_match = re.search(r'\b\d{8,}\b', line)
                ram_bytes = int(ram_match.group(0)) if ram_match else None
                
                # The name is the rest of the line
                name = line
                if ram_match:
                    name = name.replace(ram_match.group(0), "").strip()
                name = " ".join(name.split())
                
                # Filter out virtual/basic display drivers
                if name and "microsoft basic display adapter" not in name.lower() and "citrix" not in name.lower():
                    vram_gb = round(ram_bytes / (1024**3), 1) if ram_bytes else None
                    gpus.append({"gpu_name": name, "vram_total_gb": vram_gb, "type": "WMI"})
    except Exception:
        pass
        
    return gpus

def _probe_cuda_subprocess(timeout=180):
    """Probe CUDA availability in an isolated subprocess with a timeout.
    Returns a dict with cuda_available, gpu_name, vram_total_gb, vram_free_gb, cuda_error.
    Safe against GPU driver hangs (e.g., Blackwell + incompatible PyTorch build)."""
    probe_code = (
        "import json\n"
        "r = {'cuda_available': False, 'gpu_name': None, 'vram_total_gb': None, 'vram_free_gb': None, 'cuda_error': None}\n"
        "try:\n"
        "    import torch\n"
        "    try:\n"
        "        r['cuda_available'] = torch.cuda.is_available()\n"
        "        if r['cuda_available']:\n"
        "            try:\n"
        "                r['gpu_name'] = torch.cuda.get_device_name(0)\n"
        "            except Exception as e:\n"
        "                r['cuda_error'] = 'Failed to get GPU name: ' + str(e)\n"
        "            try:\n"
        "                props = torch.cuda.get_device_properties(0)\n"
        "                if props:\n"
        "                    r['vram_total_gb'] = round(props.total_memory / (1024**3), 1)\n"
        "                    r['vram_free_gb'] = round((props.total_memory - torch.cuda.memory_reserved(0)) / (1024**3), 1)\n"
        "            except Exception as e:\n"
        "                if not r['cuda_error']:\n"
        "                    r['cuda_error'] = 'Failed to get GPU properties: ' + str(e)\n"
        "                else:\n"
        "                    r['cuda_error'] += ' | Failed to get properties: ' + str(e)\n"
        "    except Exception as e:\n"
        "        r['cuda_error'] = 'CUDA check failed: ' + str(e)\n"
        "except Exception as e:\n"
        "    r['cuda_error'] = 'Torch import failed: ' + str(e)\n"
        "print(json.dumps(r))\n"
    )
    try:
        result = subprocess.run(
            [sys.executable, "-c", probe_code],
            capture_output=True, text=True, timeout=timeout
        )
        if result.returncode == 0 and result.stdout.strip():
            return json.loads(result.stdout.strip())
        err = (result.stderr or "").strip()
        return {
            "cuda_available": False, "gpu_name": None,
            "vram_total_gb": None, "vram_free_gb": None,
            "cuda_error": err or "CUDA probe exited with non-zero code"
        }
    except subprocess.TimeoutExpired:
        return {
            "cuda_available": False, "gpu_name": None,
            "vram_total_gb": None, "vram_free_gb": None,
            "cuda_error": "CUDA detection timed out — GPU driver may be incompatible with the installed PyTorch build (e.g., Blackwell GPU with cu128 stable). Install PyTorch nightly cu128 to fix."
        }
    except Exception as e:
        return {
            "cuda_available": False, "gpu_name": None,
            "vram_total_gb": None, "vram_free_gb": None,
            "cuda_error": str(e)
        }

def get_hardware_status(use_cache=False):
    global _CUDA_STATUS_CACHE
    
    cuda_result = {"cuda_available": False, "gpu_name": None,
                   "vram_total_gb": None, "vram_free_gb": None, "cuda_error": None}
    
    if check_torch():
        if use_cache and _CUDA_STATUS_CACHE is not None:
            cuda_result = _CUDA_STATUS_CACHE
        else:
            cuda_result = _probe_cuda_subprocess()
            _CUDA_STATUS_CACHE = cuda_result
            
    # Fallback physical GPU check if PyTorch reports CUDA is unavailable or is not installed
    if not cuda_result["cuda_available"] or not cuda_result["gpu_name"]:
        physical_gpus = _get_physical_gpus()
        if physical_gpus:
            first_gpu = physical_gpus[0]
            # Retain any error from the PyTorch probe if it was run, but enhance details
            orig_error = cuda_result.get("cuda_error")
            cuda_result["gpu_name"] = first_gpu["gpu_name"]
            cuda_result["vram_total_gb"] = first_gpu["vram_total_gb"]
            
            # If the system has an NVIDIA GPU but PyTorch isn't running CUDA, provide the helpful guide
            if "nvidia" in first_gpu["gpu_name"].lower():
                guide = (
                    f"Detected NVIDIA GPU ({first_gpu['gpu_name']}), but PyTorch is not configured for CUDA.\n"
                    "To unlock high-speed layout analysis and OCR extraction, install the CUDA enabled PyTorch build:\n"
                    "pip install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu128"
                )
                if orig_error:
                    cuda_result["cuda_error"] = f"{guide}\n\n[Technical Error Log]:\n{orig_error}"
                else:
                    cuda_result["cuda_error"] = guide
            
    return {
        "cuda_available": cuda_result["cuda_available"],
        "gpu_name": cuda_result["gpu_name"],
        "vram_total_gb": cuda_result["vram_total_gb"],
        "vram_free_gb": cuda_result["vram_free_gb"],
        "cuda_error": cuda_result["cuda_error"],
        "docling_available": check_docling(),
        "torch_available": check_torch()
    }

def _resolve_md_dir(config, file_path, output_base=None):
    """Pasta de destino do Markdown (e, por tabela, das imagens).

    `md_path` do config vence. `output_base` e o fallback de quem chama —
    existe para a recursao no PDF embutido de uma nota Samsung: o PDF sai
    para um arquivo temporario, e sem isto as figuras recortadas iriam para
    a pasta temporaria e os links relativos quebrariam.
    """
    configured = (config or {}).get("md_path", "")
    if configured:
        return os.path.abspath(configured)
    if output_base:
        return os.path.abspath(output_base)
    return os.path.dirname(file_path)


def _parse_samsung_note(file_path, config, emit, output_base):
    """Samsung Notes (.sdocx/.spd): texto digitado + marcador de desenho.

    O PDF embutido, quando existe, volta para este mesmo `parse_document` —
    e o pipeline Docling que ja da texto, tabela e recorte de figura. Traco
    de caneta nunca passa por OCR: decisao do Eduardo.
    """
    import shutil
    import tempfile

    from engines.samsung_notes import (
        SamsungNotesError, note_to_markdown, read_note,
    )

    warnings_list = []
    try:
        note = read_note(file_path)
    except SamsungNotesError as error:
        # falha fechada, com a mensagem real: um container recusado por
        # guarda de seguranca nao pode virar "documento vazio"
        return {"success": False, "error": str(error), "device_used": "cpu",
                "warnings": [str(error)]}

    md_dir = _resolve_md_dir(config, file_path, output_base)
    parts = []
    device_used = "cpu"

    if note["pdfs"]:
        stem = os.path.splitext(os.path.basename(file_path))[0]
        workdir = tempfile.mkdtemp(prefix="samsung_notes_")
        try:
            for index, (name, blob) in enumerate(note["pdfs"], start=1):
                # o temporario herda o nome da nota: e dele que sai o nome da
                # subpasta de imagens
                suffix = "" if len(note["pdfs"]) == 1 else "_%d" % index
                temp_pdf = os.path.join(workdir, "%s%s.pdf" % (stem, suffix))
                with open(temp_pdf, "wb") as handle:
                    handle.write(blob)
                emit(type="log", level="info",
                     message="PDF embutido em %s: %s" % (
                         os.path.basename(file_path), name))
                # on_event repassado: sem isto a etapa Docling da nota roda
                # muda — nem "OCR ativo", nem progresso por bloco, nem aviso
                # de queda para CPU chegam a quem esta olhando.
                inner = parse_document(temp_pdf, on_event=lambda ev: emit(**ev),
                                       config_override=config,
                                       output_base=md_dir)
                warnings_list.extend(inner.get("warnings") or [])
                # texto vazio nao conta como conteudo: o Docling devolve
                # sucesso com zero caractere num PDF escaneado, e sem isto a
                # nota saia so com o marcador e nenhum aviso
                if inner.get("success") and (inner.get("text") or "").strip():
                    parts.append(inner["text"])
                    device_used = inner.get("device_used", device_used)
                elif inner.get("success"):
                    message = ("O PDF embutido (%s) nao produziu texto." % name)
                    warnings_list.append(message)
                    emit(type="log", level="warn", message=message)
                else:
                    message = ("Falha ao converter o PDF embutido (%s): %s"
                               % (name, inner.get("error")))
                    warnings_list.append(message)
                    emit(type="log", level="warn", message=message)
        finally:
            shutil.rmtree(workdir, ignore_errors=True)

    # marcador nao e conteudo: se so ele saiu, o .md de 17 bytes precisa se
    # distinguir de uma conversao que deu certo
    tem_texto = bool(parts) or any(
        kind == "text" for kind, _ in note["blocks"])

    annotations = note_to_markdown(note)
    if annotations:
        parts.append(annotations)
    if not tem_texto:
        warnings_list.append(
            "A nota nao tem texto digitado nem PDF com texto; so traco de "
            "caneta, que nao e convertido.")
        emit(type="log", level="warn", message=warnings_list[-1])

    emit(type="progress", current=1, total=1)
    return {"success": True, "text": "\n\n".join(p for p in parts if p),
            "device_used": device_used, "warning": None,
            "warnings": warnings_list}


def _restore_negations_from_pdf(markdown, pdf_path, emit):
    """Le o texto cru do PDF e devolve o "!=" as igualdades certas.

    Falha fechada: PDF ilegivel aqui nao pode derrubar uma conversao que ja
    deu certo, entao o erro vira aviso e o Markdown segue como estava.
    """
    from engines.markdown_repairs import restore_negations

    try:
        import pypdfium2 as pdfium

        document = pdfium.PdfDocument(pdf_path)
        try:
            raw = chr(10).join(page.get_textpage().get_text_range()
                                for page in document)
        finally:
            document.close()
    except Exception as error:
        emit(type="log", level="warn",
             message=f"Nao foi possivel conferir os sinais de diferente: {error}")
        return markdown
    return restore_negations(markdown, raw)


VLM_PRESETS = {
    "cuda": "granite_docling_v2_2b",
    "cpu": "granite_docling_v2_500m",
}
VLM_REPOS = {
    "granite_docling_v2_2b": "ibm-granite/granite-docling-v2-2b",
    "granite_docling_v2_500m": "ibm-granite/granite-docling-v2-500m",
}


def vlm_model_label(opts):
    """Repo id do modelo VLM resolvido: prova no log de qual modelo rodou."""
    return opts.vlm_options.model_spec.default_repo_id


def _warn_if_partial(result, emit, warnings_list):
    """Pagina que estourou o limite de tokens sai parcial no pipeline VLM:
    o documento volta, mas o fim da pagina pode faltar. Aviso com o status
    real, nunca silencio."""
    status = getattr(result, "status", None)
    if status is not None and "partial" in str(status).lower():
        message = f"Conversao parcial (status {status}): alguma pagina pode estar truncada."
        warnings_list.append(message)
        emit(type="log", level="warn", message=message)


def build_vlm_options(config, resolved_device):
    """Monta as opcoes do pipeline VLM (Granite Docling V2) a partir do config.

    Preset explicito sempre: o default do SDK continua o granite_docling
    258M (v1), e rodar o modelo errado em silencio e o erro que esta
    funcao existe para impedir. Repo divergente levanta antes de qualquer
    conversao. Tamanho segue o device resolvido; `vlm_model` no config
    vence os dois.
    """
    silence_third_party_noise()
    from docling.datamodel.accelerator_options import (
        AcceleratorDevice, AcceleratorOptions,
    )
    from docling.datamodel.pipeline_options import (
        VlmConvertOptions, VlmPipelineOptions,
    )
    from docling.datamodel.vlm_engine_options import (
        TransformersVlmEngineOptions,
    )
    from config_schema import DEFAULT_CONFIG as _SCHEMA

    config = config or {}
    preset = (config.get("vlm_model")
              or VLM_PRESETS.get(resolved_device, "granite_docling_v2_500m"))
    expected_repo = VLM_REPOS.get(preset)
    if expected_repo is None:
        raise ValueError(
            f"Preset VLM {preset!r} nao e Granite Docling V2. Recusado: "
            f"so granite_docling_v2_2b e granite_docling_v2_500m rodam aqui.")
    engine_kind = config.get("vlm_engine", _SCHEMA["vlm_engine"])
    if engine_kind == "api":
        from docling.datamodel.vlm_engine_options import (
            ApiVlmEngineOptions, VlmEngineType,
        )
        engine_options = ApiVlmEngineOptions(
            engine_type=VlmEngineType.API,
            url=config.get("vlm_api_url", _SCHEMA["vlm_api_url"]),
            concurrency=int(config.get(
                "vlm_concurrency", _SCHEMA["vlm_concurrency"])),
            timeout=600.0)
    elif engine_kind == "transformers":
        engine_options = TransformersVlmEngineOptions()
    else:
        raise ValueError(
            f"vlm_engine {engine_kind!r} desconhecido. "
            f"Use 'transformers' ou 'api'.")
    vlm_options = VlmConvertOptions.from_preset(
        preset, engine_options=engine_options)
    repo_id = vlm_options.model_spec.default_repo_id
    if repo_id != expected_repo:
        raise ValueError(
            f"Preset VLM {preset!r} resolveu para {repo_id!r}, esperado "
            f"{expected_repo!r}. Recusado: so Granite Docling V2 roda aqui.")
    # 500M fica no caminho grosso (default do modelo, sem kwargs): o
    # roteador "auto" quebra no engine Transformers do docling 2.157 em
    # pagina densa (tokens 1792 vs features 448, medido no BL12).
    # ponytail: reativar fine_route quando o mismatch for corrigido upstream.
    acc_device = (AcceleratorDevice.CUDA if resolved_device == "cuda"
                  else AcceleratorDevice.CPU)
    return VlmPipelineOptions(
        vlm_options=vlm_options,
        accelerator_options=AcceleratorOptions(
            device=acc_device,
            num_threads=int(config.get("num_threads",
                                       _SCHEMA["num_threads"]))),
        generate_page_images=True,
        generate_picture_images=True,
        images_scale=float(config.get("images_scale", 2.0)),
        enable_remote_services=(engine_kind == "api"),
    )


def parse_document(file_path, on_event=None, config_override=None,
                   output_base=None, converter=None):
    """Converte o documento. Com on_event, transmite log e progresso ao longo
    da execucao; sem ele, o comportamento e identico ao de antes.

    `output_base` so entra quando o config nao tem `md_path`: e por onde a
    recursao num PDF extraido para arquivo temporario aponta as imagens para
    o destino de verdade.

    `converter` permite reusar um DocumentConverter ja construido (pool de
    workers persistentes): carregar layout/tabela/formula do zero custa
    ~10s so de import+CUDA por arquivo, e um lote de centenas de arquivos
    paga isso centenas de vezes a toa. Sem ele, constroi um novo (comportamento
    de sempre, usado pela GUI que roda 1 arquivo por processo)."""
    def emit(**event):
        if on_event is not None:
            on_event(event)

    emit(type="log", level="info",
         message=f"Iniciando {os.path.basename(file_path)}")
    emit(type="progress", current=0, total=1)

    # config_override permite a um lote rodar com outra configuracao sem
    # gravar nada em disco: rodar em lote e uso, nao reconfiguracao.
    config = dict(config_override) if config_override else load_config()

    # Samsung Notes sai antes da sondagem de hardware: nota so com texto
    # digitado nao toca no Docling nem na GPU.
    from config_schema import KIND_BY_EXTENSION, detect_kind

    # conteudo manda; o nome so entra quando o conteudo nao diz nada, para o
    # leitor especializado poder explicar por que o arquivo esta quebrado
    kind = (detect_kind(file_path)
            or KIND_BY_EXTENSION.get(os.path.splitext(file_path)[1].lower()))
    if kind == "samsung":
        return _parse_samsung_note(file_path, config, emit, output_base)

    device_setting = config.get("device", "auto")

    # use_cache=True: sem isto, cada chamada sondava CUDA num subprocesso
    # novo (ate 3s) mesmo dentro do mesmo processo worker que ja sabia a
    # resposta — descoberto rodando o pool de workers persistentes.
    hw_status = get_hardware_status(use_cache=True)
    cuda_available = hw_status["cuda_available"]
    
    # Resolve physical device
    resolved_device = "cpu"
    warning = None
    warnings_list = []
    
    if device_setting == "gpu" or device_setting == "cuda":
        if cuda_available:
            resolved_device = "cuda"
        else:
            resolved_device = "cpu"
            warning = "Requested GPU processing, but NVIDIA CUDA is not available on this system. Fell back to CPU."
            warnings_list.append(warning)
            emit(type="log", level="warn", message=warning)
    elif device_setting == "auto":
        resolved_device = "cuda" if cuda_available else "cpu"
    else:
        resolved_device = "cpu"
        
    if not check_docling():
        # Graceful fallback: return mock document structure so application remains functional and testable
        filename = os.path.basename(file_path)
        mock_markdown = f"""# Document Extraction: {filename}

> [!WARNING]
> **Docling Library Not Detected:** Processing was completed using the lightweight simulated engine.

## Metadata
- **File Name:** {filename}
- **Target Device Setting:** `{device_setting.upper()}`
- **Resolved Run Device:** `{resolved_device.upper()}`
- **CUDA Capability Detected:** `{cuda_available}`
- **PyTorch Installed:** `{check_torch()}`

---

## Simulated Extraction Output
Lorem ipsum dolor sit amet, consectetur adipiscing elit. Sed do eiusmod tempor incididunt ut labore et dolore magna aliqua. 
Ut enim ad minim veniam, quis nostrud exercitation ullamco laboris nisi ut aliquip ex ea commodo consequat.

### System Configuration Instructions
To enable full-fidelity layout extraction using IBM's Docling engine on your selected hardware (`{resolved_device}`):
1. Install PyTorch with CUDA (if using GPU):
   ```bash
   pip install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu128
   ```
2. Install Docling:
   ```bash
   pip install docling
   ```
"""
        sim_warnings = warnings_list + ["Docling is not installed. Running in simulation mode."]
        emit(type="progress", current=1, total=1)
        return {
            "success": True,
            "text": mock_markdown,
            "device_used": resolved_device,
            "warning": warning or "Docling is not installed. Running in simulation mode.",
            "warnings": sim_warnings
        }
        
    try:
        from docling.document_converter import DocumentConverter, PdfFormatOption
        from docling.datamodel.base_models import InputFormat
        from docling.pipeline.vlm_pipeline import VlmPipeline
        
        # Shared utilities and sanitization
        from engines.utils import (
            sanitize_filename,
            extract_figures,
            inject_figures,
            clean_markdown,
        )
        from engines.formula_fallback import (
            collect_formulas, replace_unrenderable_formulas,
        )
        
        # Path configuration resolution. As imagens nao tem seletor proprio:
        # nascem sempre numa subpasta do destino do Markdown.
        from config_schema import image_dir_for

        md_path_dir = _resolve_md_dir(config, file_path, output_base)

        img_path_dir = image_dir_for(md_path_dir)

        # o stem, sem extensao: a pasta de imagens espelha o nome do
        # documento, e "...pdf_extracted" nao e o nome de arquivo nenhum
        safe_name = sanitize_filename(
            os.path.splitext(os.path.basename(file_path))[0])
        img_subdir = os.path.join(img_path_dir, f"{safe_name}_extracted")
        
        # Compute portable relative Markdown link directory
        rel_img_dir = os.path.relpath(img_subdir, md_path_dir).replace("\\", "/")
        
        if converter is None:
            pipeline_opts = build_vlm_options(config, resolved_device)
            emit(type="log", level="info",
                 message=f"Modelo VLM: {vlm_model_label(pipeline_opts)}")
            converter = DocumentConverter(
                format_options={
                    InputFormat.PDF: PdfFormatOption(
                        pipeline_cls=VlmPipeline,
                        pipeline_options=pipeline_opts)
                }
            )
        # de novo, agora com docling/transformers ja importados de verdade:
        # o import completo da lib e que costuma resetar o nivel de log dela
        # mesma, apagando o que setamos antes dela existir
        silence_third_party_noise()

        # pelo tipo detectado, nao pela extensao: PDF sem ".pdf" no nome
        # cairia no caminho generico, sem recorte de figura, sem reposicionar
        # o "diferente" e sem o fallback de formula
        is_pdf = kind == "pdf"
        
        if is_pdf:
            import pypdfium2 as pdfium
            import gc
            
            pdf_doc = pdfium.PdfDocument(file_path)
            total_pages = len(pdf_doc)
            pdf_doc.close()
            
            # Use chunked page extraction for large PDFs (> 20 pages) to avoid std::bad_alloc OOM
            # as formulas de todos os pedacos entram numa lista so: o
            # fallback roda no fim, sobre o Markdown ja reparado e inteiro
            page_formulas = []

            if total_pages > 20:
                chunk_size = int(config.get("chunk_size", 20))
                markdown_chunks = []
                running_figure_index = 1
                for start in range(1, total_pages + 1, chunk_size):
                    end = min(start + chunk_size - 1, total_pages)
                    emit(type="progress", current=end, total=total_pages)
                    emit(type="log", level="info",
                         message=f"Paginas {start}-{end} de {total_pages}")
                    chunk_res = converter.convert(file_path, page_range=(start, end))
                    _warn_if_partial(chunk_res, emit, warnings_list)
                    doc_chunk = chunk_res.document
                    
                    # Extract crops & OCR for this chunk
                    fig_count, figures = extract_figures(
                        doc=doc_chunk,
                        img_subdir=img_subdir,
                        safe_name=safe_name,
                        start_index=running_figure_index,
                        rel_img_dir=rel_img_dir
                    )
                    running_figure_index += fig_count
                    
                    page_formulas.extend(collect_formulas(doc_chunk))
                    chunk_md = doc_chunk.export_to_markdown()
                    chunk_md = inject_figures(chunk_md, figures)
                    markdown_chunks.append(chunk_md)
                    
                    gc.collect()
                    if check_torch():
                        import torch
                        if torch.cuda.is_available():
                            torch.cuda.empty_cache()
                extracted_markdown = "\n\n".join(markdown_chunks)
            else:
                result = converter.convert(file_path)
                _warn_if_partial(result, emit, warnings_list)
                doc = result.document
                
                # Extract crops & OCR
                fig_count, figures = extract_figures(
                    doc=doc,
                    img_subdir=img_subdir,
                    safe_name=safe_name,
                    start_index=1,
                    rel_img_dir=rel_img_dir
                )
                
                page_formulas.extend(collect_formulas(doc))
                extracted_markdown = doc.export_to_markdown()
                extracted_markdown = inject_figures(extracted_markdown, figures)

            extracted_markdown = clean_markdown(extracted_markdown)
            # o "diferente" so pode ser reposicionado com o PDF na mao: o
            # Docling separa a barra do "=" e o texto passa a afirmar o
            # contrario ("a = 1" onde o documento diz "a != 1")
            extracted_markdown = _restore_negations_from_pdf(
                extracted_markdown, file_path, emit)
            # ultimo recurso, depois dos reparos: o que ainda nao valida vira
            # imagem da propria pagina, porque LaTeX invalido no .md so
            # entrega um erro de KaTeX a quem le
            extracted_markdown = replace_unrenderable_formulas(
                extracted_markdown, page_formulas, pdf_path=file_path,
                img_subdir=img_subdir, rel_img_dir=rel_img_dir, emit=emit)
        else:
            from docling_core.types.doc.document import ImageRefMode
            result = converter.convert(file_path)
            _warn_if_partial(result, emit, warnings_list)
            extracted_markdown = result.document.export_to_markdown(image_mode=ImageRefMode.EMBEDDED)
            extracted_markdown = clean_markdown(extracted_markdown)

        if not (extracted_markdown or "").strip():
            # pagina em branco ou truncada no pipeline VLM sai com zero
            # caractere. Sem dizer isto, o .md vazio e o "Done" na fila passam
            # por conversao bem sucedida.
            warnings_list.append(
                "A conversao nao produziu nenhum texto: o modelo VLM nao "
                "leu conteudo destas paginas.")
            emit(type="log", level="warn", message=warnings_list[-1])

        emit(type="progress", current=1, total=1)
        return {
            "success": True,
            "text": extracted_markdown,
            "device_used": resolved_device,
            "warning": warning,
            "warnings": warnings_list
        }
    except RuntimeError as e:
        err_str = str(e)
        if "no kernel image is available for execution on the device" in err_str:
            return {
                "success": False,
                "error": "Sua placa de vídeo foi detectada, mas não é compatível com a versão do PyTorch instalada (no kernel image is available). Por favor, abra a janela de 'Configuration' no topo e mude a aceleração de hardware para 'CPU'.",
                "device_used": resolved_device,
                "warnings": warnings_list + [err_str]
            }
        return {
            "success": False,
            "error": err_str,
            "device_used": resolved_device,
            "warnings": warnings_list + [err_str]
        }
    except Exception as e:
        return {
            "success": False,
            "error": str(e),
            "device_used": resolved_device,
            "warnings": warnings_list + [str(e)]
        }

def parser_worker(file_path, queue, config_override=None):
    """Roda a extracao e transmite log, progresso e resultado pela fila.

    queue.put serve direto de on_event: os eventos ja sao dicts de primitivos,
    picklaveis. {"type": "result"} e o unico terminador.
    """
    try:
        res = parse_document(file_path, on_event=queue.put,
                             config_override=config_override)
    except Exception as e:
        res = {"success": False, "error": f"Worker crashed: {str(e)}",
               "device_used": "unknown"}
    queue.put({"type": "result", **res})
