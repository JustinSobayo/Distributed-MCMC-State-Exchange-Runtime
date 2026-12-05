import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
from app.main import app


class PlatformTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)
        self.addCleanup(self.client.close)

    def test_interface_and_assets(self):
        for path in ["/platform", "/platform/"]:
            response = self.client.get(path)
            self.assertEqual(response.status_code, 200)
            self.assertIn("text/html", response.headers["content-type"])
            self.assertIn("Prepare your data", response.text)
        for asset in ["app.js", "style.css"]:
            self.assertEqual(self.client.get("/platform/assets/" + asset).status_code, 200)

    def test_saved_work_lists_and_skips_invalid_json(self):
        with tempfile.TemporaryDirectory() as tmp, patch("app.main.BACKEND", Path(tmp)):
            prep = Path(tmp) / "generated/preparations/one/status.json"
            exp = Path(tmp) / "generated/experiments/two/configuration.json"
            for path, record in [(prep, {"id":"one","cells":400}), (exp,{"id":"two","method":"sgs"})]:
                path.parent.mkdir(parents=True)
                path.write_text(json.dumps(record))
            bad = prep.parent.parent / "bad/status.json"
            bad.parent.mkdir()
            bad.write_text("invalid JSON")
            self.assertEqual(self.client.get("/preparations").json()["preparations"], [{"id":"one","cells":400}])
            self.assertEqual(self.client.get("/experiments").json()["experiments"], [{"id":"two","method":"sgs"}])

    def test_execution_disabled_without_runtime(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict("os.environ", {"MCMC_RUNTIME_DIR":tmp}):
            result = self.client.get("/capabilities").json()
            self.assertFalse(result["scientific_execution"])
            self.assertEqual(result["methods"], [])

    def test_execution_enabled_with_runtime_and_dependencies(self):
        with tempfile.TemporaryDirectory() as tmp:
            script = Path(tmp) / "MCMC_implementation/scripts/run_single_chain_baseline.py"
            script.parent.mkdir(parents=True)
            script.touch()
            with patch.dict("os.environ", {"MCMC_RUNTIME_DIR":tmp}), patch("app.main.importlib.util.find_spec", return_value=object()):
                result = self.client.get("/capabilities").json()
            self.assertTrue(result["scientific_execution"])
            self.assertEqual(result["methods"], ["sgs","mcmc","pt"])
