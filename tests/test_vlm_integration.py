"""Integracao do pipeline VLM com modelo real. Lenta (baixa os pesos do
Granite Docling V2 na primeira vez). So roda com RUN_SLOW=1:

    $env:RUN_SLOW="1"; python -m unittest tests.test_vlm_integration -v

Probes do spec (2026-12-09): pictures com pil_image, placeholder de
imagem no markdown, pagina parcial sem quebra.
"""

import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

SAMPLE_PDF = os.path.join(os.path.dirname(__file__),
                          "Present Perfect x Present Perfect Continuous.pdf")


@unittest.skipUnless(os.environ.get("RUN_SLOW") == "1", "lenta: defina RUN_SLOW=1")
class TestVlmMarkdownIntegration(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="de_vlm_")
        self.addCleanup(shutil.rmtree, self.dir, True)

    def test_pdf_to_markdown_text(self):
        from engines.parser import parse_document

        result = parse_document(SAMPLE_PDF, config_override={
            "device": "auto", "md_path": self.dir})
        self.assertTrue(result["success"], result.get("error"))
        self.assertIn("present perfect", result["text"].lower())
        self.assertIn("choose the correct", result["text"].lower())
        self.assertNotIn("<!-- image -->", result["text"])

    def test_pictures_carry_images_when_present(self):
        # probe 1 do spec: figura do DoclingDocument precisa de pil_image
        # para o recorte em disco; o fixture pode nao ter figura, entao a
        # assercao e condicional ao documento ter pictures
        from docling.datamodel.base_models import InputFormat
        from docling.document_converter import DocumentConverter, PdfFormatOption
        from docling.pipeline.vlm_pipeline import VlmPipeline
        from engines.parser import build_vlm_options, get_hardware_status

        cuda = get_hardware_status(use_cache=True)["cuda_available"]
        device = "cuda" if cuda else "cpu"
        converter = DocumentConverter(format_options={
            InputFormat.PDF: PdfFormatOption(
                pipeline_cls=VlmPipeline,
                pipeline_options=build_vlm_options({}, device))})
        doc = converter.convert(SAMPLE_PDF).document
        for pic in doc.pictures:
            self.assertIsNotNone(pic.image.pil_image)


if __name__ == "__main__":
    unittest.main()
