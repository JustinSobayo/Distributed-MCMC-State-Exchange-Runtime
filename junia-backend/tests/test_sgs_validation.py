import unittest
import numpy as np
from scipy.ndimage import binary_dilation
from data_pipeline.validate_sgs import split_observations, metrics


class SGSValidationTests(unittest.TestCase):
    def test_spatial_holdout_is_disjoint_buffered_and_repeatable(self):
        bed = np.arange(400,dtype=float).reshape(20,20)
        train, validation, test = split_observations(bed)
        self.assertFalse((train & validation).any())
        self.assertFalse((train & test).any())
        self.assertFalse((validation & test).any())
        self.assertFalse((train & binary_dilation(validation | test)).any())
        self.assertGreaterEqual(train.sum(),20)
        for first, second in zip((train,validation,test),split_observations(bed)):
            np.testing.assert_array_equal(first,second)

    def test_missing_values_are_not_validation_targets(self):
        bed = np.arange(400,dtype=float).reshape(20,20)
        bed[::3,::2] = np.nan
        for mask in split_observations(bed):
            self.assertTrue(np.isfinite(bed[mask]).all())

    def test_sparse_data_rejected(self):
        bed = np.full((20,20),np.nan)
        bed[0,:] = 10
        with self.assertRaises(ValueError):split_observations(bed)

    def test_metrics_use_prediction_error(self):
        result = metrics([1,4],[2,2])
        self.assertEqual(result['mae_m'],1.5)
        self.assertAlmostEqual(result['rmse_m'],np.sqrt(2.5))
        self.assertEqual(result['bias_m'],0.5)
