"""Inspect published RACMO source without changing prepared measurements."""
import hashlib
import json
from pathlib import Path
import numpy as np
import xarray as xr

ROOT = Path(__file__).resolve().parents[1]
source = ROOT / "generated/source_audit/SMB_RACMO2.3p2_yearly_ANT27_1979_2016.nc"
with xr.open_dataset(source, engine="h5netcdf") as ds:
    selections = []
    for year in [2014,2015,2016]:
        index = year - 2016 - 1
        date = str(ds.time.values[index])
        if not date.startswith(str(year)):
            raise ValueError(f"Year mismatch for {year}: {date}")
        selections.append({"requested_year":year,"legacy_index":index,"actual_time":date})
    report = {"source_url":"https://www.projects.science.uu.nl/iceclimate/publications/data/2018/vwessem2018_tc/RACMO_Yearly/SMB_RACMO2.3p2_yearly_ANT27_1979_2016.nc",
              "sha256":hashlib.sha256(source.read_bytes()).hexdigest(),
              "declared_units":ds.smb.attrs.get("units"),
              "declared_cell_methods":ds.smb.attrs.get("cell_methods"),
              "history":ds.attrs.get("history"), "time_selection":selections,
              "time_selection_verified":True,
              "unit_conversion_verified":False,
              "reason":"Published metadata declares mass flux per second, whereas annual aggregation history and value magnitudes warrant publisher clarification. Division by 920 alone is not documented here as a verified annual conversion.",
              "measurements_modified":False}
path = source.parent / "racmo_metadata_audit.json"
path.write_text(json.dumps(report, indent=2))
print(json.dumps(report, indent=2))
