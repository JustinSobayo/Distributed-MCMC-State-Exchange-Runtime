import unittest
from uuid import uuid4
from pydantic import ValidationError
from app.experiment_schemas import ExperimentRequest, PTParameters
from app.mcmc_runner import build_pt_config

class PTConfigurationTests(unittest.TestCase):
    def test_valid_pt(self):
        p = PTParameters(n_iterations=3, rounds=2, temperatures=[1, 1.01])
        self.assertEqual(p.rounds, 2)

    def test_bad_ladders(self):
        for ladder in ([1], [1,1], [1.01,2], [1,0.9], [1,float('inf')]):
            with self.subTest(ladder=ladder), self.assertRaises(ValidationError):
                PTParameters(n_iterations=3, rounds=2, temperatures=ladder)

    def test_bad_budget(self):
        for values in ({'n_iterations':1,'rounds':2}, {'n_iterations':3,'rounds':0}, {'n_iterations':True,'rounds':2}):
            with self.subTest(values=values), self.assertRaises(ValidationError):
                PTParameters(**values, temperatures=[1,1.01])

    def test_method_mismatch(self):
        with self.assertRaises(ValidationError):
            ExperimentRequest(preparation_id=uuid4(), method='pt', name='test', random_seed=42, parameters={'n_iterations':3,'num_batches':2})

    def test_seed_overflow(self):
        with self.assertRaises(ValidationError):
            ExperimentRequest(preparation_id=uuid4(), method='pt', name='test', random_seed=4294967295, parameters={'n_iterations':3,'rounds':2,'temperatures':[1,1.01]})

    def test_runtime_mapping(self):
        template = {k:{} for k in ['experiment','science','sampling','exchange','logging','runtime']}
        exp = {'name':'PT test','random_seed':42,'parameters':{'n_iterations':3,'rounds':2,'temperatures':[1,1.01]}}
        config = build_pt_config(exp, template, '/data', '/out')
        self.assertEqual(config['sampling']['replicas'], 2)
        self.assertTrue(config['exchange']['enabled'])
        self.assertEqual(config['exchange']['pairing'], 'two_replica')
        self.assertEqual(config['experiment']['rf_seed'], 43)
        self.assertEqual(template['sampling'], {})
