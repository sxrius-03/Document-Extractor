"""Granite Docling V2 wiring: preset por device, guarda de repo, engine pinado."""

import os
import sys
import types
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

REPO_BY_PRESET = {
    "granite_docling_v2_2b": "ibm-granite/granite-docling-v2-2b",
    "granite_docling_v2_500m": "ibm-granite/granite-docling-v2-500m",
    "granite_docling": "ibm-granite/granite-docling-258M",
}


class FakeSpec:
    def __init__(self, repo_id):
        self.default_repo_id = repo_id
        self.extra_generation_config = {}


class FakeVlmConvertOptions:
    @classmethod
    def from_preset(cls, preset, engine_options=None):
        inst = cls()
        inst.model_spec = FakeSpec(REPO_BY_PRESET[preset])
        inst.engine_options = engine_options
        return inst


class FakeAcceleratorOptions:
    def __init__(self, device=None, num_threads=None):
        self.device = device
        self.num_threads = num_threads


class FakeVlmPipelineOptions:
    def __init__(self, vlm_options=None, accelerator_options=None,
                 generate_page_images=False, generate_picture_images=False,
                 images_scale=1.0):
        self.vlm_options = vlm_options
        self.accelerator_options = accelerator_options
        self.generate_page_images = generate_page_images
        self.generate_picture_images = generate_picture_images
        self.images_scale = images_scale


class FakeTransformersVlmEngineOptions:
    pass


def _fake_docling_modules(repo_overrides=None):
    acc = types.ModuleType("docling.datamodel.accelerator_options")
    acc.AcceleratorDevice = types.SimpleNamespace(CUDA="cuda", CPU="cpu")
    acc.AcceleratorOptions = FakeAcceleratorOptions
    po = types.ModuleType("docling.datamodel.pipeline_options")
    opts_cls = FakeVlmConvertOptions
    if repo_overrides:
        class WrongRepoOptions(FakeVlmConvertOptions):
            @classmethod
            def from_preset(cls, preset, engine_options=None):
                inst = super().from_preset(preset, engine_options)
                if preset in repo_overrides:
                    inst.model_spec.default_repo_id = repo_overrides[preset]
                return inst

        opts_cls = WrongRepoOptions
    po.VlmConvertOptions = opts_cls
    po.VlmPipelineOptions = FakeVlmPipelineOptions
    eo = types.ModuleType("docling.datamodel.vlm_engine_options")
    eo.TransformersVlmEngineOptions = FakeTransformersVlmEngineOptions
    return {
        "docling.datamodel.accelerator_options": acc,
        "docling.datamodel.pipeline_options": po,
        "docling.datamodel.vlm_engine_options": eo,
    }


class TestBuildVlmOptions(unittest.TestCase):
    def _build(self, config, device, repo_overrides=None):
        from engines.parser import build_vlm_options
        with patch.dict(sys.modules,
                        _fake_docling_modules(repo_overrides)):
            return build_vlm_options(config, device)

    def test_cuda_picks_2b_repo(self):
        from engines.parser import vlm_model_label
        opts = self._build({}, "cuda")
        self.assertEqual(vlm_model_label(opts),
                         "ibm-granite/granite-docling-v2-2b")

    def test_cpu_picks_500m_repo(self):
        from engines.parser import vlm_model_label
        opts = self._build({}, "cpu")
        self.assertEqual(vlm_model_label(opts),
                         "ibm-granite/granite-docling-v2-500m")

    def test_config_override_wins_over_device(self):
        from engines.parser import vlm_model_label
        opts = self._build({"vlm_model": "granite_docling_v2_500m"}, "cuda")
        self.assertEqual(vlm_model_label(opts),
                         "ibm-granite/granite-docling-v2-500m")

    def test_non_v2_preset_fails_closed(self):
        with self.assertRaises(ValueError):
            self._build({"vlm_model": "granite_docling"}, "cuda")

    def test_unknown_preset_fails_closed_with_value_error(self):
        with self.assertRaises(ValueError):
            self._build({"vlm_model": "granite_docling_v99_bogus"}, "cuda")

    def test_repo_mismatch_on_v2_preset_fails_closed(self):
        with self.assertRaises(ValueError):
            self._build({}, "cuda", repo_overrides={
                "granite_docling_v2_2b": "ibm-granite/granite-docling-258M"})

    def test_engine_is_pinned_to_transformers(self):
        opts = self._build({}, "cpu")
        self.assertIsInstance(opts.vlm_options.engine_options,
                              FakeTransformersVlmEngineOptions)

    def test_schema_default_vlm_model_is_empty(self):
        import config_schema
        self.assertEqual(config_schema.DEFAULT_CONFIG["vlm_model"], "")

    def test_threads_and_device_reach_the_accelerator(self):
        opts = self._build({"num_threads": 3}, "cpu")
        self.assertEqual(opts.accelerator_options.num_threads, 3)
        self.assertEqual(opts.accelerator_options.device, "cpu")

    def test_page_images_generated_for_figure_crops(self):
        opts = self._build({}, "cuda")
        self.assertTrue(opts.generate_page_images)

    def test_picture_images_generated_with_default_scale(self):
        opts = self._build({}, "cuda")
        self.assertIs(opts.generate_picture_images, True)
        self.assertEqual(opts.images_scale, 2.0)

    def test_images_scale_config_override_honored(self):
        opts = self._build({"images_scale": 3.0}, "cuda")
        self.assertEqual(opts.images_scale, 3.0)

    def test_500m_stays_on_coarse_route(self):
        # "auto" quebra paginas densas no engine Transformers (tokens
        # 1792 vs features 448 no BL12); default do modelo e o grosso
        opts = self._build({}, "cpu")
        extra = opts.vlm_options.model_spec.extra_generation_config
        self.assertNotIn("extra_processor_kwargs", extra)

    def test_2b_does_not_get_density_router(self):
        opts = self._build({}, "cuda")
        extra = opts.vlm_options.model_spec.extra_generation_config
        self.assertNotIn("extra_processor_kwargs", extra)


class TestPanelHasNoFormulaToggle(unittest.TestCase):
    """O toggle de formula morre com o pipeline modular: o VLM sempre
    decodifica formulas, nao ha o que desligar."""

    def setUp(self):
        import os, shutil, tempfile
        from unittest.mock import patch
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PyQt6.QtWidgets import QApplication
        self.app = QApplication.instance() or QApplication([])

        tmp = tempfile.mkdtemp(prefix="de_panel_")
        self.addCleanup(shutil.rmtree, tmp, True)
        import config_schema, engines.parser as parser
        for target in (patch.object(config_schema, "CONFIG_PATH",
                                    os.path.join(tmp, "config.json")),
                       patch.object(parser, "CONFIG_PATH",
                                    os.path.join(tmp, "config.json"))):
            target.start()
            self.addCleanup(target.stop)

        from settings_panel import SettingsPanel
        self.panel = SettingsPanel()

    def test_panel_has_no_formula_checkbox(self):
        self.assertFalse(hasattr(self.panel, "chk_formula"))

    def test_collected_config_has_no_formula_key(self):
        self.assertNotIn("formula_enrichment",
                         self.panel._collect_config())


if __name__ == "__main__":
    unittest.main()
