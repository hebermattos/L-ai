import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]


class ProjectConfigurationTests(unittest.TestCase):
    def test_required_files_exist(self):
        for path in [
            "compose.yaml",
            "Dockerfile",
            ".env.example",
            "config/Modelfile",
            "scripts/setup.sh",
            "scripts/check.sh",
        ]:
            with self.subTest(path=path):
                self.assertTrue((ROOT / path).is_file())

    def test_services_are_loopback_bound(self):
        compose = (ROOT / "compose.yaml").read_text(encoding="utf-8")
        self.assertIn("http://ollama:11434", compose)
        self.assertIn('"127.0.0.1:11434:11434"', compose)
        self.assertIn('"127.0.0.1:3000:3000"', compose)
        self.assertIn("L_AI_HOST: 0.0.0.0", compose)
        self.assertNotIn("open-webui", compose)

    def test_knowledge_directory_ignored(self):
        ignored = (ROOT / ".gitignore").read_text(encoding="utf-8")
        self.assertIn("knowledge/**", ignored)
        self.assertIn(".env", ignored)
        self.assertTrue((ROOT / "knowledge/.gitkeep").is_file())

    def test_model_is_instruction_quantized(self):
        modelfile = (ROOT / "config/Modelfile").read_text(encoding="utf-8")
        self.assertIn("FROM qwen3:4b-instruct", modelfile)
        self.assertIn("PARAMETER num_ctx 8192", modelfile)

    def test_setup_starts_local_models_and_web_app(self):
        setup = (ROOT / "scripts/setup.sh").read_text(encoding="utf-8")
        self.assertIn("ollama create lai", setup)
        self.assertIn('ollama pull "$embed_model"', setup)
        self.assertIn("L_AI_MODEL", setup)
        self.assertIn("L_AI_CONTEXT_LENGTH", setup)
        self.assertIn("OLLAMA_NUM_PARALLEL", setup)
        self.assertIn("OLLAMA_MAX_LOADED_MODELS", setup)


if __name__ == "__main__":
    unittest.main()
