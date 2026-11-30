import os
import shutil
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4
from fastapi.testclient import TestClient
from app.main import app
from app.mcmc_runner import build_runtime_config

class RunArtifactTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path("\\\\?\\" + self.temp.name) if os.name == "nt" else Path(self.temp.name)
        self.addCleanup(lambda: shutil.rmtree(self.root, ignore_errors=True))
        p = patch('data_pipeline.preprocessing.BACKEND', self.root)
        p.start()
        self.addCleanup(p.stop)
        self.client = TestClient(app)
        self.addCleanup(self.client.close)
        self.e, self.r = str(uuid4()), str(uuid4())
        folder = self.root / 'generated/experiments' / self.e / self.r
        folder.mkdir(parents=True)
        self.record = {'status': 'completed', 'run_id': self.r}
        (folder / 'execution.json').write_text(json.dumps(self.record))
        (folder / 'summary.json').write_text('{"attempted":4}')
        self.url = f'/experiments/{self.e}/runs/{self.r}'

    def test_saved_run(self):
        self.assertEqual(self.client.get(self.url).json(), self.record)

    def test_download(self):
        response = self.client.get(self.url + '/artifacts/summary.json')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {'attempted': 4})

    def test_unlisted_artifact_rejected(self):
        self.assertEqual(self.client.get(self.url + '/artifacts/configuration.json').status_code, 404)

    def test_missing_run(self):
        self.assertEqual(self.client.get(f'/experiments/{self.e}/runs/{uuid4()}').status_code, 404)

    def test_seed_and_budget_translation(self):
        template = {k: {} for k in ['experiment','science','sampling','runtime']}
        experiment = {'method':'mcmc','name':'test','random_seed':42,'parameters':{'n_iterations':3,'num_batches':2}}
        config = build_runtime_config(experiment, template, '/data', '/out')
        self.assertEqual(config['experiment']['rf_seed'], 43)
        self.assertEqual(config['sampling']['batch_n_iterations'], 3)
        self.assertEqual(config['sampling']['num_batches'], 2)
        self.assertEqual(template['sampling'], {})
