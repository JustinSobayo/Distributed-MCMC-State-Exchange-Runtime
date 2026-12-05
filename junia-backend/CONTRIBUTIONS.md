# Contribution boundaries

This document describes the `junia-development` branch. It does not assign authorship of every inherited file to the branch owner.

## Junia's platform work

The platform additions since baseline commit `a8524f7` are contained in `junia-backend/`. They include the FastAPI service, HTML/CSS/JavaScript interface, input validation and NetCDF export, execution/configuration adapters, Dockerfiles, provenance handling, tests, SGS evaluation tools, and presentation/result documentation.

The new root README presents this branch's platform contribution and credits its dependencies. Figures in `figures/` are outputs generated for this project; they are not claims that Junia authored the underlying scientific algorithms. MCMC output is attributed to the existing runtime.

## Inherited/shared work

`MCMC_implementation/`, `cpp_runtime/`, `containers/`, root `scripts/`, root `slurm/`, and existing root `docs/` were inherited with the shared project. Scientific code includes upstream geostatisticalMCMC/TopographyMCMC contributions as well as Justin's adapter/runtime work. Preserve their original notices, licenses and Git history; do not relabel the entire scientific tree as solely Justin's or Junia's work.

The platform invokes a separate reviewed runtime checkout read-only. Launching that runtime is Junia's integration contribution; the runtime's MCMC acceptance logic and scientific algorithms are not reimplemented here. `junia-backend/slurm/` is a platform handoff template, distinct from inherited root `slurm/`, and is not a verified cluster deployment.

## Branch history and cleanup

At the time of review, the eight platform commits from `3f652ef` through `fe4e13e` added or changed only `junia-backend/` relative to `a8524f7`. A comparison directly against a newer `main` can include inherited divergence and does not by itself identify who authored each difference.

Remote branch heads were checked on 2026-12-05: `main` at `8d260d6f3ecc6e9632efc124ab9058f0753da761`, `dev` at `78d66fc18b57ef9b9f2921f55db826102a3fd2ba`, and `junia-development` at `fe4e13ed65357e53ab0bf263531fe5e8c95795f7`. The current `main` and `dev` both contain the shared scientific/runtime folders. A tracked-file comparison found 16 differing inherited file blobs and five older paths absent from both upstream heads (two placeholder files and three documentation files). The branches therefore are not identical backups; shared content was not deleted or overwritten. Remote tracking refs were refreshed after filesystem access was granted. No merge, reset, force-push or upstream deletion was performed.

Deleting inherited files on this branch would become deletion changes in a future merge. If a project containing only the platform is required, create a separate repository/export with the scientific runtime and shared data documented as external dependencies rather than deleting them from the shared integration branch.

The pre-existing local edit to `MCMC_implementation/geostatisticalMCMC/cropStudyArea.ipynb` is outside this cleanup and has been left untouched.
