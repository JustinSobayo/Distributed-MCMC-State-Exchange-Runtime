import json
import os
import shutil
import subprocess
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch
from uuid import uuid4

from app.mcmc_runner import execute_mcmc
from app.provenance import atomic_json, runtime_revision, sha256

class ExecutionFailureTests(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root = Path("\\\\?\\" + t.name) if os.name == "nt" else Path(t.name)
        self.addCleanup(lambda: shutil.rmtree(self.root, ignore_errors=True))
        self.runtime = self.root / 'runtime'
        data = self.runtime / 'MCMC_implementation/data'
        data.mkdir(parents=True)
        (data / 'sgs_bed.txt').write_text('test initialization')
        config = self.runtime / 'MCMC_implementation/configs'
        config.mkdir()
        template = {k:{} for k in ['experiment','science','sampling','runtime']}
        (config / 'single_chain_stancomb_crf_baseline.yaml').write_text(json.dumps(template))
        self.prepared = self.root / 'prepared.nc'
        self.prepared.write_bytes(b'test fixture')
        self.experiment_id = uuid4()
        self.experiment = {'method':'mcmc','random_seed':42,'name':'failure test','preparation_id':str(uuid4()),'parameters':{'n_iterations':3,'num_batches':2}}
        replacements = [
            patch('data_pipeline.preprocessing.BACKEND', self.root),
            patch.dict(os.environ, {'MCMC_RUNTIME_DIR':str(self.runtime)}),
            patch('app.experiment_services.get_experiment', return_value=self.experiment),
            patch('app.services.get_preparation_output', return_value=self.prepared),
            patch('app.mcmc_runner.verify_prepared_input', return_value=data),
            patch('app.mcmc_runner.capture_provenance', return_value={'test_fixture':True}),
            patch.dict('sys.modules', {'yaml':types.SimpleNamespace(safe_load=json.loads, safe_dump=json.dumps)}),
        ]
        for replacement in replacements:
            replacement.start()
            self.addCleanup(replacement.stop)
        self.process = MagicMock()
        self.process.__enter__.return_value = self.process
        self.process.wait.return_value = 1
        launch = patch('app.mcmc_runner.subprocess.Popen', return_value=self.process)
        self.launch = launch.start()
        self.addCleanup(launch.stop)

    def saved(self, record):
        path = self.root / 'generated/experiments' / str(self.experiment_id) / record['run_id'] / 'execution.json'
        return json.loads(path.read_text())

    def test_nonzero_exit_saved(self):
        result = execute_mcmc(self.experiment_id)
        self.assertEqual(result['status'], 'failed')
        self.assertEqual(result['return_code'], 1)
        self.assertEqual(self.saved(result), result)
        self.assertIn('finished_utc', result)

    def test_timeout_saved_and_process_stopped(self):
        self.process.wait.side_effect = [subprocess.TimeoutExpired('test', 600), 0]
        if os.name != 'nt':
            with patch('os.killpg'):
                result = execute_mcmc(self.experiment_id)
        else:
            result = execute_mcmc(self.experiment_id)
            self.process.kill.assert_called_once()
        self.assertEqual(self.saved(result)['status'], 'failed')
        self.assertIn('error', result)

    def test_launch_failure_saved(self):
        self.launch.side_effect = OSError('test launch failure')
        result = execute_mcmc(self.experiment_id)
        self.assertEqual(self.saved(result)['status'], 'failed')
        self.assertIn('test launch failure', result['error'])

    def test_missing_summary_is_failure(self):
        self.process.wait.return_value = 0
        result = execute_mcmc(self.experiment_id)
        self.assertEqual(result['status'], 'failed')

    def test_unknown_revision_explicit(self):
        self.assertEqual(runtime_revision(self.runtime), 'unavailable')

    def test_packed_revision(self):
        git = self.runtime / '.git'
        git.mkdir()
        (git / 'HEAD').write_text('ref: refs/heads/main')
        (git / 'packed-refs').write_text('abc123 refs/heads/main\n')
        self.assertEqual(runtime_revision(self.runtime), 'abc123')

    def test_atomic_write_and_hash(self):
        path = self.root / 'record.json'
        atomic_json(path, {'status':'running'})
        original = sha256(path)
        atomic_json(path, {'status':'failed'})
        self.assertNotEqual(original, sha256(path))
        self.assertFalse(path.with_suffix('.json.tmp').exists())
