import unittest
import numpy as np
from scipy.ndimage import binary_dilation
from data_pipeline.validate_sgs_transfer import holdout_blocks, overlaps


class TransferValidationTests(unittest.TestCase):
    def test_holdout_removes_whole_blocks_and_guard(self):
        bed=np.arange(400,dtype=float).reshape(20,20)
        train,test=holdout_blocks(bed,seed=25)
        self.assertFalse((train & test).any())
        self.assertFalse((train & binary_dilation(test)).any())
        self.assertGreaterEqual(train.sum(),30)
        self.assertGreaterEqual(test.sum(),15)
        np.testing.assert_array_equal(train,holdout_blocks(bed,seed=25)[0])
        np.testing.assert_array_equal(test,holdout_blocks(bed,seed=25)[1])

    def test_missing_bed_never_becomes_target(self):
        bed=np.arange(400,dtype=float).reshape(20,20)
        bed[::2,::3]=np.nan
        for mask in holdout_blocks(bed,seed=25):
            self.assertTrue(np.isfinite(bed[mask]).all())

    def test_old_window_and_margin_are_excluded(self):
        old=[0,0,1000,1000]
        self.assertTrue(overlaps([10500,0,11000,500],old))
        self.assertFalse(overlaps([12000,0,12500,500],old))
        self.assertTrue(overlaps([500,500,1500,1500],old,margin=0))
