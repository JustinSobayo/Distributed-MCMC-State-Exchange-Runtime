import unittest
import tempfile
import json
from pathlib import Path
import numpy as np
import pandas as pd
import xarray as xr
from data_pipeline.validate_radar_tracks import field_from_records, track_fields, grid_records, enrich_source_report
from app.data_basis import describe_data_basis, annotate_output


class RadarTrackTests(unittest.TestCase):
    def records(self):
        return pd.DataFrame({"trajectory_id":["A","B","A","B"],"row_grid":[2,2,7,7],"col":[2,2,6,7],"sum":[20.,60.,10.,50.],"count":[2,3,1,1]})

    def test_cell_mean_is_weighted_by_record_counts(self):
        field=field_from_records(self.records(),(10,10))
        self.assertEqual(field[2,2],16.)

    def test_whole_track_and_shared_cell_are_removed(self):
        train,test=track_fields(self.records(),{"A"},(10,10))
        self.assertEqual(test[2,2],10.)
        self.assertEqual(test[7,6],10.)
        self.assertTrue(np.isnan(train[2,2]))
        self.assertTrue(np.isnan(train[7,7]))

    def test_invalid_measurements_are_not_gridded(self):
        frame=pd.DataFrame({"trajectory_id":["A","B","C"],"x":[0.,500.,1000.],"y":[0.,0.,0.],"surface_m":[100.,100.,100.],"thickness_m":[200.,-9999.,200.],"bed_m":[-100.,-100.,0.]})
        records=grid_records(frame,np.arange(4)*500,np.arange(4)*500)
        self.assertEqual(records.trajectory_id.tolist(),["A"])

    def test_raw_source_attribution_overrides_repository_description(self):
        ds=xr.Dataset({"bed":(("y","x"),[[1.,np.nan]])},coords={"x":[0,500],"y":[0]},attrs={"source_file":"radar.csv","input_type":"raw_radar_track_data","bed_derivation":"Raw track cell means","conditioning_description":"Training tracks only","vertical_reference_status":"Source convention"})
        basis=describe_data_basis(ds,"sgs")
        self.assertEqual(basis["input_type"],"raw_radar_track_data")
        self.assertEqual(basis["bed_derivation"],"Raw track cell means")
        output=xr.Dataset({"bed":(("y","x"),[[1.,2.]])},coords=ds.coords)
        annotate_output(output,ds,"sgs")
        self.assertEqual(output.attrs["data_basis"],"Training tracks only")
        self.assertEqual(output.attrs["vertical_reference_status"],"Source convention")

    def test_source_enrichment_preserves_scientific_result_and_backups(self):
        with tempfile.TemporaryDirectory() as temp:
            folder=Path(temp)
            source=xr.Dataset({"bed":(("y","x"),[[1.,np.nan]])},coords={"x":[0,500],"y":[0]},attrs={"input_type":"raw_radar_track_data","bed_derivation":"Raw track means"})
            output=xr.Dataset({"bed":(("y","x"),[[1.,2.]])},coords=source.coords)
            output.to_netcdf(folder/'result.nc',engine='scipy')
            summary={"score":99.1,"data_basis":{}}
            (folder/'summary.json').write_text(json.dumps(summary))
            (folder/'execution.json').write_text(json.dumps({"status":"completed","summary":summary}))
            (folder/'data_basis.json').write_text('{}')
            enrich_source_report(folder,source,{"heldout_trajectories":["A"]})
            with xr.open_dataset(folder/'result.nc',engine='scipy') as restored:
                np.testing.assert_array_equal(restored.bed.values,output.bed.values)
            self.assertEqual(json.loads((folder/'summary.json').read_text())["score"],99.1)
            self.assertEqual(json.loads((folder/'summary0.json').read_text()),summary)
            self.assertEqual(json.loads((folder/'data_basis.json').read_text())["input_type"],"raw_radar_track_data")
