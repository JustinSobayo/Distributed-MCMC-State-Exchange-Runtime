import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient

from app.main import app


class ExperimentTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)

        storage = patch(
            "app.experiment_services.BACKEND",
            Path(temporary.name),
        )
        storage.start()
        self.addCleanup(storage.stop)

        preparation = patch(
            "app.experiment_services.get_preparation",
            return_value={"status": "completed"},
        )
        self.preparation = preparation.start()
        self.addCleanup(preparation.stop)

        self.client = TestClient(app)
        self.addCleanup(self.client.close)

        self.request = {
            "preparation_id": str(uuid4()),
            "method": "sgs",
            "random_seed": 42,
            "name": "Test experiment",
            "parameters": {
                "radius": 100000,
                "num_points": 20,
                "variogram": {
                    "major_range": 10000,
                    "minor_range": 10000,
                    "azimuth": 0,
                    "sill": 1,
                    "nugget": 0,
                    "vtype": "exponential",
                },
            },
        }

    def test_create_and_retrieve(self):
        response = self.client.post("/experiments", json=self.request)
        self.assertEqual(response.status_code, 201, response.text)
        record = response.json()

        retrieved = self.client.get(f"/experiments/{record['id']}")
        self.assertEqual(retrieved.status_code, 200)
        self.assertEqual(retrieved.json(), record)
        self.assertEqual(record["status"], "configured")
        self.assertFalse(record["execution_supported"])

    def test_missing_preparation(self):
        self.preparation.side_effect = FileNotFoundError()
        response = self.client.post("/experiments", json=self.request)
        self.assertEqual(response.status_code, 404)

    def test_incomplete_preparation(self):
        self.preparation.return_value = {"status": "failed"}
        response = self.client.post("/experiments", json=self.request)
        self.assertEqual(response.status_code, 422)

    def test_invalid_configuration(self):
        for changes in (
            {"method": "unsupported"},
            {"random_seed": -1},
            {"random_seed": True},
            {"name": ""},
            {"unexpected_field": 1},
            {"parameters": {**self.request["parameters"], "radius": -1}},
            {"parameters": {**self.request["parameters"], "num_points": 0}},
            {"parameters": {"n_iterations": 10}},

        ):
            with self.subTest(changes=changes):
                response = self.client.post(
                    "/experiments",
                    json={**self.request, **changes},
                )
                self.assertEqual(response.status_code, 422)

    def test_missing_experiment(self):
        response = self.client.get(f"/experiments/{uuid4()}")
        self.assertEqual(response.status_code, 404)

    def test_mcmc_configuration(self):
        request = {
            **self.request,
            "method": "mcmc",
            "parameters": {"n_iterations": 10},
        }
        response = self.client.post("/experiments", json=request)
        self.assertEqual(response.status_code, 201, response.text)

        record = response.json()
        self.assertEqual(record["parameters"],{"n_iterations": 10, "num_batches": 1}, )
        self.assertFalse(record["execution_supported"])

        retrieved = self.client.get(f"/experiments/{record['id']}")
        self.assertEqual(retrieved.status_code, 200)
        self.assertEqual(retrieved.json(), record)

    def test_invalid_mcmc_parameters(self):
        for parameters in (
            {"n_iterations": 1},
            {"n_iterations": True},
            {"radius": 100000, "num_points": 20},
        ):
            with self.subTest(parameters=parameters):
                response = self.client.post("/experiments", json={
                    **self.request,
                    "method": "mcmc",
                    "parameters": parameters,
                })
                self.assertEqual(response.status_code, 422)
    def test_invalid_variograms(self):
        valid = self.request["parameters"]["variogram"]

        for changes in (
            {"major_range": 0},
            {"minor_range": -1},
            {"azimuth": 360},
            {"sill": 0},
            {"nugget": -1},
            {"vtype": "unsupported"},
            {"vtype": "matern"},  # Missing required smoothness
            {"s": 1},            # Not allowed for exponential
        ):
            with self.subTest(changes=changes):
                parameters = {
                    **self.request["parameters"],
                    "variogram": {**valid, **changes},
                }
                response = self.client.post("/experiments", json={
                    **self.request,
                    "parameters": parameters,
                })
                self.assertEqual(response.status_code, 422)

    def test_matern_configuration(self):
        parameters = {
            **self.request["parameters"],
            "variogram": {
                **self.request["parameters"]["variogram"],
                "vtype": "matern",
                "s": 1.5,
            },
        }
        response = self.client.post("/experiments", json={
            **self.request,
            "parameters": parameters,
        })
        self.assertEqual(response.status_code, 201, response.text)
        self.assertEqual(
            response.json()["parameters"]["variogram"],
            parameters["variogram"],
        )