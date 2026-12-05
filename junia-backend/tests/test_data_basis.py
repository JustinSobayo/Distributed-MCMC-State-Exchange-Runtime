import io
import unittest
import numpy as np
import xarray as xr
from app.data_basis import describe_data_basis, annotate_output


class DataBasisTests(unittest.TestCase):
    def source(self):
        ds = xr.Dataset({"bed": (("y","x"), [[10.,np.nan],[30.,40.]]),
                         "highvel_mask": (("y","x"), [[1,1],[0,1]])},
                        coords={"x":[500,1000],"y":[500,1000]})
        for name in ["bedmap_surf","velx","vely","dhdt","smb"]:
            ds[name] = (("y","x"), np.ones((2,2)))
        ds["dhdt"].values[0,1] = np.nan
        ds.attrs.update(source_file="StancombWillsDataGridded.csv", source_sha256="a"*64)
        return ds

    def test_sgs_reports_observations_and_source(self):
        source = self.source()
        basis = describe_data_basis(source, "sgs")
        self.assertEqual(basis["radar_derived_bed_cells"], 3)
        self.assertEqual(basis["source_csv_sha256"], "a"*64)
        self.assertNotIn("update_domain_cells", basis)

    def test_missing_rate_is_reported_without_imputation(self):
        source = self.source()
        basis = describe_data_basis(source, "mcmc")
        self.assertEqual(basis["update_domain_cells"], 3)
        self.assertEqual(basis["complete_input_cells_in_update_domain"], 2)
        self.assertEqual(basis["missing_cells_in_update_domain"]["dhdt"], 1)
        self.assertTrue(np.isnan(source.dhdt.values[0,1]))

    def test_observations_and_masks_survive_netcdf(self):
        source = self.source()
        output = xr.Dataset({"bed": (("y","x"), [[10.,22.],[30.,40.]])}, coords=source.coords)
        annotate_output(output,source,"mcmc")
        raw = output.to_netcdf(engine="scipy")
        with xr.open_dataset(io.BytesIO(bytes(raw)), engine="scipy") as restored:
            np.testing.assert_array_equal(restored.observation_mask, [[1,0],[1,1]])
            np.testing.assert_array_equal(restored.complete_input_mask, [[1,0],[0,1]])
            self.assertTrue(np.isnan(restored.observed_bed.values[0,1]))
            self.assertEqual(restored.attrs["source_csv_sha256"],"a"*64)

    def test_alignment_uses_coordinates_not_row_order(self):
        source = self.source()
        output = xr.Dataset({"bed": (("y","x"), np.zeros((2,2)))}, coords={"x":source.x,"y":source.y[::-1]})
        annotate_output(output,source,"sgs")
        np.testing.assert_array_equal(output.observation_mask, [[1,1],[1,0]])

    def test_incomplete_mcmc_coverage_inputs_fail_explicitly(self):
        source = self.source().drop_vars("dhdt")
        with self.assertRaisesRegex(ValueError,"dhdt"):
            describe_data_basis(source,"mcmc")
