"""Describe the actual prepared inputs; never replace or impute measurements."""
import numpy as np


def describe_data_basis(source, method):
    observed = np.isfinite(source.bed.values)
    report = {
        "input_type": str(source.attrs.get("input_type", "prepared_repository_data")),
        "source_file": str(source.attrs.get("source_file", "StancombWillsDataGridded.csv")),
        "source_csv_sha256": str(source.attrs.get("source_sha256", "unavailable")),
        "grid_cells": int(observed.size),
        "radar_derived_bed_cells": int(observed.sum()),
        "bed_derivation": str(source.attrs.get("bed_derivation", "Repository preparation notebook: Bedmap surface minus compiled radar thickness")),
        "raw_source_metadata_status": "partially verified; elevation reference and SMB interpretation remain provisional",
        "method": method,
        "interpretation": "Uses repository Antarctic data; this does not establish predictive accuracy or independent validation.",
    }
    for key in ["observation_source_url", "vertical_reference_status"]:
        if key in source.attrs:
            report[key] = str(source.attrs[key])
    if method == "sgs":
        report["conditioning_description"] = str(source.attrs.get("conditioning_description", "Finite radar-derived bed values in the selected preparation; remaining cells simulated by SGS"))
    elif "highvel_mask" in source:
        active = source.highvel_mask.values == 1
        fields = ["bedmap_surf", "velx", "vely", "dhdt", "smb"]
        missing = [name for name in fields if name not in source]
        if missing:
            raise ValueError("Cannot audit MCMC inputs: missing " + ", ".join(missing))
        valid = np.logical_and.reduce([np.isfinite(source[name].values) for name in fields])
        report.update(
            update_domain_cells=int(active.sum()),
            complete_input_cells_in_update_domain=int((active & valid).sum()),
            missing_cells_in_update_domain={name: int((active & ~np.isfinite(source[name].values)).sum()) for name in fields},
            conditioning_description="Justin's runtime uses radar-derived bed on grounded ice and Bedmap bed elsewhere, with an SGS starting field",
            coverage_note="Counts report finite input coverage, not independent observations. Missing height-change values are not replaced by zero; the upstream loss ignores NaN residuals.",
        )
    return report


def annotate_output(output, source, method):
    """Preserve original observations and their mask alongside simulated bed."""
    aligned = source.sel(x=output.x, y=output.y)
    output["observed_bed"] = aligned.bed
    output.observed_bed.attrs.update(units="m", long_name="Input bed observations; source and vertical reference described in dataset attributes")
    output["observation_mask"] = np.isfinite(aligned.bed).astype("int8")
    output.observation_mask.attrs.update(long_name="Finite radar-derived input bed cells", flag_values=np.array([0,1],dtype="int8"), flag_meanings="unobserved observed")
    if method != "sgs" and "highvel_mask" in aligned:
        output["update_mask"] = (aligned.highvel_mask == 1).astype("int8")
        valid = np.logical_and.reduce([np.isfinite(aligned[name].values) for name in ["bedmap_surf","velx","vely","dhdt","smb"]])
        output["complete_input_mask"] = (("y","x"), (valid & (aligned.highvel_mask.values == 1)).astype("int8"))
        output.complete_input_mask.attrs["long_name"] = "Update-domain cells with finite surface, velocity, height-change, and SMB inputs"
    output.attrs.update(source_file=str(source.attrs.get("source_file", "StancombWillsDataGridded.csv")),
                        source_csv_sha256=str(source.attrs.get("source_sha256", "unavailable")),
                        data_basis=str(source.attrs.get("conditioning_description", "Prepared Antarctic repository inputs; observations exported alongside simulation")),
                        vertical_reference_status=str(source.attrs.get("vertical_reference_status", "provisional; original source values retained")))
    return output
