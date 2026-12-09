import unittest
from unittest.mock import patch, MagicMock
import os
import sys
import tempfile
from PIL import Image as PILImage

# Mock docling modules before any imports to prevent missing package errors headlessly
class MockAcceleratorDevice:
    CPU = "cpu"
    CUDA = "cuda"

class MockAcceleratorOptions:
    def __init__(self, device=None, num_threads=None):
        self.device = device
        self.num_threads = num_threads

class MockVlmConvertOptions:
    REPOS = {
        "granite_docling_v2_2b": "ibm-granite/granite-docling-v2-2b",
        "granite_docling_v2_500m": "ibm-granite/granite-docling-v2-500m",
    }

    @classmethod
    def from_preset(cls, preset, engine_options=None):
        inst = cls()
        inst.model_spec = type("Spec", (), {
            "default_repo_id": cls.REPOS[preset],
            "extra_generation_config": {},
        })()
        return inst


class MockVlmPipelineOptions:
    def __init__(self, vlm_options=None, accelerator_options=None,
                 generate_page_images=False, generate_picture_images=False,
                 images_scale=1.0, enable_remote_services=False):
        self.vlm_options = vlm_options
        self.accelerator_options = accelerator_options
        self.generate_page_images = generate_page_images
        self.generate_picture_images = generate_picture_images
        self.images_scale = images_scale
        self.enable_remote_services = enable_remote_services

class MockInputFormat:
    PDF = "pdf"

class MockPdfFormatOption:
    def __init__(self, pipeline_options=None, pipeline_cls=None):
        self.pipeline_options = pipeline_options
        self.pipeline_cls = pipeline_cls

sys.modules['docling'] = MagicMock()
sys.modules['docling.datamodel'] = MagicMock()
sys.modules['docling.datamodel.accelerator_options'] = MagicMock()
sys.modules['docling.datamodel.accelerator_options'].AcceleratorDevice = MockAcceleratorDevice
sys.modules['docling.datamodel.accelerator_options'].AcceleratorOptions = MockAcceleratorOptions
sys.modules['docling.datamodel.pipeline_options'] = MagicMock()
sys.modules['docling.datamodel.pipeline_options'].VlmConvertOptions = MockVlmConvertOptions
sys.modules['docling.datamodel.pipeline_options'].VlmPipelineOptions = MockVlmPipelineOptions
sys.modules['docling.datamodel.vlm_engine_options'] = MagicMock()
sys.modules['docling.datamodel.vlm_engine_options'].TransformersVlmEngineOptions = object
sys.modules['docling.datamodel.base_models'] = MagicMock()
sys.modules['docling.datamodel.base_models'].InputFormat = MockInputFormat
sys.modules['docling.document_converter'] = MagicMock()
sys.modules['docling.document_converter'].PdfFormatOption = MockPdfFormatOption
sys.modules['docling.pipeline'] = MagicMock()
sys.modules['docling.pipeline.vlm_pipeline'] = MagicMock()
sys.modules['docling.pipeline.vlm_pipeline'].VlmPipeline = object

# Add parent path to sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

# Now import engines.parser
import engines.parser as parser
from engines.parser import parse_document, load_config, get_hardware_status

# ──────────────────────────────────────────────
# MOCK STRUCTS FOR LAYOUT PICTURES AND DOCUMENTS
# ──────────────────────────────────────────────
class MockProv:
    def __init__(self, page_no):
        self.page_no = page_no

class MockImage:
    def __init__(self, size=(100, 100), mimetype="image/png"):
        self.pil_image = PILImage.new("RGB", size, color="blue")
        self.mimetype = mimetype

class MockPicture:
    def __init__(self, size, page_no):
        self.image = MockImage(size)
        self.prov = [MockProv(page_no)]

class MockDoclingDocument:
    def __init__(self, text="Markdown content <!-- image --> here.", num_pictures=1):
        self.text = text
        self.pictures = [MockPicture((120, 120), i + 1) for i in range(num_pictures)]
        
    def export_to_markdown(self):
        return self.text

class MockConversionResult:
    def __init__(self, doc):
        self.document = doc

class MockDocumentConverter:
    def __init__(self, format_options=None):
        self.format_options = format_options
        
    def convert(self, file_path, page_range=None):
        # We can detect pictures based on context or return a standard doc
        num_pics = 1
        if page_range:
            # chunk conversion simulates pictures per chunk
            num_pics = 2
        return MockConversionResult(MockDoclingDocument(num_pictures=num_pics))


class TestParserIntegration(unittest.TestCase):

    def setUp(self):
        self.docling_patcher = patch("engines.parser.check_docling", return_value=True)
        self.torch_patcher = patch("engines.parser.check_torch", return_value=False)
        self.mock_check_docling = self.docling_patcher.start()
        self.mock_check_torch = self.torch_patcher.start()

        # Directly mock DocumentConverter in the docling module
        sys.modules['docling.document_converter'].DocumentConverter = MockDocumentConverter

    def tearDown(self):
        self.docling_patcher.stop()
        self.torch_patcher.stop()

    @patch("engines.parser.load_config")
    @patch("engines.parser.get_hardware_status")
    @patch("pypdfium2.PdfDocument")
    def test_relative_path_resolution_and_formatting(self, mock_pdf_doc, mock_hw_status, mock_load_config):
        """Verify calling parse_document() resolves relative path strings correctly with forward slashes."""
        mock_hw_status.return_value = {
            "cuda_available": False, "gpu_name": None, "vram_total_gb": None,
            "vram_free_gb": None, "cuda_error": None, "docling_available": True, "torch_available": False
        }
        
        # Simulated PDF length
        mock_pdf = MagicMock()
        mock_pdf.__len__.return_value = 5
        mock_pdf_doc.return_value = mock_pdf

        with tempfile.TemporaryDirectory() as temp_dir:
            md_path = os.path.join(temp_dir, "md_out")
            os.makedirs(md_path)

            # img_path saiu do schema: as imagens nascem numa subpasta do
            # destino do Markdown, sem seletor proprio
            mock_load_config.return_value = {
                "device": "cpu",
                "md_path": md_path,
            }

            test_pdf = os.path.join(temp_dir, "academic_test_doc.pdf")
            with open(test_pdf, "wb") as f:
                f.write(b"%PDF-1.4 mock content")

            # Perform parsing
            result = parse_document(test_pdf)
            self.assertTrue(result["success"])
            
            # img_subdir = md_out/imagens/academic_test_doc_extracted/
            # md_path_dir = md_out/
            # relpath -> imagens/academic_test_doc_extracted, com barras normais.
            # O link nao escapa mais da pasta com "../": mover o .md junto com
            # a subpasta de imagens preserva as figuras.
            self.assertIn("](imagens/academic_test_doc_extracted/p1_fig1.png)", result["text"])
            self.assertNotIn("../", result["text"])
            self.assertNotIn("\\", result["text"])  # Must use forward slashes

    @patch("engines.parser.check_docling", return_value=False)
    def test_simulation_fallback_when_docling_absent(self, mock_check_docling):
        """Simulation mode defaults back gracefully when Docling packages are mocked as absent."""
        result = parse_document("mock_missing_docling.pdf")
        self.assertTrue(result["success"])
        self.assertIn("Simulated Extraction Output", result["text"])
        self.assertIn("warnings", result)
        self.assertIn("Docling is not installed. Running in simulation mode.", result["warnings"])

    @patch("engines.parser.load_config")
    @patch("engines.parser.get_hardware_status")
    @patch("pypdfium2.PdfDocument")
    def test_chunked_conversions_sequential_indices(self, mock_pdf_doc, mock_hw_status, mock_load_config):
        """Verify sequential figure indices are tracked and incremented correctly in chunked loop."""
        mock_hw_status.return_value = {
            "cuda_available": False, "gpu_name": None, "vram_total_gb": None,
            "vram_free_gb": None, "cuda_error": None, "docling_available": True, "torch_available": False
        }
        
        # 25 pages -> trigger chunked parser (chunk 1: pages 1-20, chunk 2: pages 21-25)
        mock_pdf = MagicMock()
        mock_pdf.__len__.return_value = 25
        mock_pdf_doc.return_value = mock_pdf

        with tempfile.TemporaryDirectory() as temp_dir:
            mock_load_config.return_value = {
                "device": "cpu",
                "md_path": temp_dir,
            }

            test_pdf = os.path.join(temp_dir, "large_academic_doc.pdf")
            with open(test_pdf, "wb") as f:
                f.write(b"%PDF-1.4 mock content")

            # Parse document
            result = parse_document(test_pdf)
            self.assertTrue(result["success"])
            
            # Chunk 1 (start_index=1) -> figures: p1_fig1.png is injected (p2_fig2.png is skipped due to 1 placeholder).
            # Chunk 2 (start_index=3) -> figures: p1_fig3.png is injected (p2_fig4.png is skipped due to 1 placeholder).
            # Verify they exist as portable links with consecutive index increments
            self.assertIn("](imagens/large_academic_doc_extracted/p1_fig1.png)", result["text"])
            self.assertIn("](imagens/large_academic_doc_extracted/p1_fig3.png)", result["text"])

    @patch("engines.parser.load_config")
    @patch("engines.parser.get_hardware_status")
    @patch("pypdfium2.PdfDocument")
    def test_warnings_propagation_when_libraries_fail(self, mock_pdf_doc, mock_hw_status, mock_load_config):
        """Verify dynamic fallback structures and warnings are returned correctly when simulated libraries fail."""
        mock_hw_status.return_value = {
            "cuda_available": False, "gpu_name": None, "vram_total_gb": None,
            "vram_free_gb": None, "cuda_error": None, "docling_available": True, "torch_available": False
        }
        
        mock_pdf = MagicMock()
        mock_pdf.__len__.return_value = 2
        mock_pdf_doc.return_value = mock_pdf

        with tempfile.TemporaryDirectory() as temp_dir:
            mock_load_config.return_value = {
                "device": "cpu",
                "md_path": temp_dir,
            }

            test_pdf = os.path.join(temp_dir, "warnings_test_doc.pdf")
            with open(test_pdf, "wb") as f:
                f.write(b"%PDF-1.4 mock content")

            # Parse document
            result = parse_document(test_pdf)
            self.assertTrue(result["success"])
            
            # O OCR saiu inteiro: nenhum aviso sobre ele sobrevive
            self.assertIn("warnings", result)
            self.assertFalse(any("OCR" in w for w in result["warnings"]),
                             result["warnings"])

    @patch("engines.parser.load_config")
    @patch("engines.parser.get_hardware_status")
    @patch("pypdfium2.PdfDocument")
    @patch("engines.utils.clean_markdown", lambda text: "")
    def test_extraction_with_no_text_says_so_instead_of_going_quiet(
            self, mock_pdf_doc, mock_hw_status, mock_load_config):
        """PDF so de imagem com OCR desligado sai com zero caractere. Sem um
        aviso, o .md vazio e o "Done" na fila parecem conversao bem sucedida:
        e o silencio que faz alguem achar que funcionou."""
        mock_hw_status.return_value = {
            "cuda_available": False, "gpu_name": None, "vram_total_gb": None,
            "vram_free_gb": None, "cuda_error": None,
            "docling_available": True, "torch_available": False
        }
        mock_pdf = MagicMock()
        mock_pdf.__len__.return_value = 2
        mock_pdf_doc.return_value = mock_pdf

        with tempfile.TemporaryDirectory() as temp_dir:
            mock_load_config.return_value = {
                "device": "cpu", "md_path": temp_dir, "ocr_enabled": False,
            }
            test_pdf = os.path.join(temp_dir, "escaneado.pdf")
            with open(test_pdf, "wb") as f:
                f.write(b"%PDF-1.4 mock content")

            events = []
            result = parse_document(test_pdf, on_event=events.append)

        self.assertTrue(
            any("nenhum texto" in w.lower() for w in result["warnings"]),
            result["warnings"])
        self.assertTrue(
            any(e["type"] == "log" and e["level"] == "warn"
                and "nenhum texto" in e["message"].lower() for e in events),
            events)

    def test_partial_status_becomes_a_warning(self):
        # converter mock devolve status parcial: o aviso carrega o status
        # real e a conversao continua com sucesso
        import engines.parser as parser_module
        seen = []
        warnings_list = []
        parser_module._warn_if_partial(
            type("R", (), {"status": "ConversionStatus.PARTIAL_SUCCESS"})(),
            lambda **event: seen.append(event), warnings_list)
        self.assertEqual(seen[0]["level"], "warn")
        self.assertIn("PARTIAL_SUCCESS", seen[0]["message"])
        self.assertEqual(len(warnings_list), 1)
        self.assertIn("PARTIAL_SUCCESS", warnings_list[0])
        # sem status (mock antigo): no-op, nenhum evento e lista intocada
        seen.clear()
        warnings_list.clear()
        parser_module._warn_if_partial(
            type("R", (), {})(),
            lambda **event: seen.append(event), warnings_list)
        self.assertEqual(seen, [])
        self.assertEqual(warnings_list, [])

    def test_non_pdf_partial_status_becomes_a_warning(self):
        """Ramo nao-PDF tambem passava batido: parcial so avisava no PDF."""
        with tempfile.TemporaryDirectory() as temp_dir:
            png = os.path.join(temp_dir, "pagina.png")
            PILImage.new("RGB", (10, 10), "white").save(png)

            class FakeDoc:
                def export_to_markdown(self, image_mode=None):
                    return "texto da imagem"

            class FakeConverter:
                def convert(self, path):
                    return type("R", (), {
                        "status": "ConversionStatus.PARTIAL_SUCCESS",
                        "document": FakeDoc(),
                    })()

            events = []
            with patch("engines.parser.get_hardware_status",
                       return_value={"cuda_available": False}):
                result = parse_document(
                    png, on_event=events.append,
                    config_override={"device": "cpu", "md_path": temp_dir},
                    converter=FakeConverter())
        self.assertTrue(result["success"], result)
        self.assertTrue(any("PARTIAL_SUCCESS" in w
                            for w in result["warnings"]), result["warnings"])

if __name__ == "__main__":
    unittest.main()
