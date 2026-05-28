import os
import json
import subprocess
import sys

# Lazy loading utilities
_DOCLING_AVAILABLE = None
_TORCH_AVAILABLE = None

def check_docling():
    global _DOCLING_AVAILABLE
    if _DOCLING_AVAILABLE is None:
        try:
            from docling.document_converter import DocumentConverter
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

_CUDA_STATUS_CACHE = None

def _probe_cuda_subprocess(timeout=180):
    """Probe CUDA availability in an isolated subprocess with a timeout.
    Returns a dict with cuda_available, gpu_name, vram_total_gb, vram_free_gb, cuda_error.
    Safe against GPU driver hangs (e.g., Blackwell + incompatible PyTorch build)."""
    probe_code = (
        "import json, torch;"
        "r={'cuda_available':False,'gpu_name':None,'vram_total_gb':None,'vram_free_gb':None,'cuda_error':None};"
        "r['cuda_available']=torch.cuda.is_available();"
        "r['gpu_name']=torch.cuda.get_device_name(0) if r['cuda_available'] else None;"
        "props=torch.cuda.get_device_properties(0) if r['cuda_available'] else None;"
        "r['vram_total_gb']=round(props.total_memory/(1024**3),1) if props else None;"
        "r['vram_free_gb']=round((props.total_memory-torch.cuda.memory_reserved(0))/(1024**3),1) if props else None;"
        "print(json.dumps(r))"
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
            
    return {
        "cuda_available": cuda_result["cuda_available"],
        "gpu_name": cuda_result["gpu_name"],
        "vram_total_gb": cuda_result["vram_total_gb"],
        "vram_free_gb": cuda_result["vram_free_gb"],
        "cuda_error": cuda_result["cuda_error"],
        "docling_available": check_docling(),
        "torch_available": check_torch()
    }

def parse_document(file_path):
    config = load_config()
    device_setting = config.get("device", "auto")
    
    hw_status = get_hardware_status()
    cuda_available = hw_status["cuda_available"]
    
    # Resolve physical device
    resolved_device = "cpu"
    warning = None
    
    if device_setting == "gpu" or device_setting == "cuda":
        if cuda_available:
            resolved_device = "cuda"
        else:
            resolved_device = "cpu"
            warning = "Requested GPU processing, but NVIDIA CUDA is not available on this system. Fell back to CPU."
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
        return {
            "success": True,
            "text": mock_markdown,
            "device_used": resolved_device,
            "warning": warning or "Docling is not installed. Running in simulation mode."
        }
        
    try:
        from docling.datamodel.accelerator_options import AcceleratorDevice, AcceleratorOptions
        from docling.document_converter import DocumentConverter, PdfFormatOption
        from docling.datamodel.base_models import InputFormat
        from docling.datamodel.pipeline_options import PdfPipelineOptions
        
        acc_device = AcceleratorDevice.CUDA if resolved_device == "cuda" else AcceleratorDevice.CPU
        
        num_threads = config.get("num_threads", 4)
        
        pipeline_opts = PdfPipelineOptions()
        pipeline_opts.accelerator_options = AcceleratorOptions(device=acc_device, num_threads=num_threads)
        pipeline_opts.layout_batch_size = 1
        pipeline_opts.table_batch_size = 1
        pipeline_opts.ocr_batch_size = 1
        
        converter = DocumentConverter(
            format_options={
                InputFormat.PDF: PdfFormatOption(pipeline_options=pipeline_opts)
            }
        )
        
        is_pdf = file_path.lower().endswith('.pdf')
        
        if is_pdf:
            import pypdfium2 as pdfium
            import gc
            import torch
            
            pdf_doc = pdfium.PdfDocument(file_path)
            total_pages = len(pdf_doc)
            pdf_doc.close()
            
            # Use chunked page extraction for large PDFs (> 20 pages) to avoid std::bad_alloc OOM
            if total_pages > 20:
                chunk_size = 20
                markdown_chunks = []
                for start in range(1, total_pages + 1, chunk_size):
                    end = min(start + chunk_size - 1, total_pages)
                    chunk_res = converter.convert(file_path, page_range=(start, end))
                    markdown_chunks.append(chunk_res.document.export_to_markdown())
                    gc.collect()
                    if torch.cuda.is_available():
                        torch.cuda.empty_cache()
                extracted_markdown = "\n\n".join(markdown_chunks)
            else:
                result = converter.convert(file_path)
                extracted_markdown = result.document.export_to_markdown()
        else:
            result = converter.convert(file_path)
            extracted_markdown = result.document.export_to_markdown()
        
        return {
            "success": True,
            "text": extracted_markdown,
            "device_used": resolved_device,
            "warning": warning
        }
    except RuntimeError as e:
        err_str = str(e)
        if "no kernel image is available for execution on the device" in err_str:
            return {
                "success": False,
                "error": "Sua placa de vídeo foi detectada, mas não é compatível com a versão do PyTorch instalada (no kernel image is available). Por favor, abra a janela de 'Configuration' no topo e mude a aceleração de hardware para 'CPU'.",
                "device_used": resolved_device
            }
        return {
            "success": False,
            "error": err_str,
            "device_used": resolved_device
        }
    except Exception as e:
        return {
            "success": False,
            "error": str(e),
            "device_used": resolved_device
        }

def parser_worker(file_path, queue):
    """Worker function for multiprocessing that parses and places result in queue."""
    try:
        res = parse_document(file_path)
        queue.put(res)
    except Exception as e:
        queue.put({"success": False, "error": f"Worker crashed: {str(e)}", "device_used": "unknown"})
