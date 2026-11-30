# Implementation plan: any-glacier science profiles + Niya compatibility

## Implementation record (2026-11-30)

Implemented the `glacier_crf` profile path without editing either Niya science tree. Added a validated version-1 profile loader, generic T3-style CRF builder, profile hash in REGISTER, worker/launcher/coordinator wiring (Python and C++), commented PT and science templates, a frozen Stancomb T3 profile, user documentation, and an adapter startup check for the required `temperature` argument. The current bundled science already provides that argument. The existing `stancomb` builder remains its own path for backward compatibility; it was not refactored into a thin wrapper.

Validation: a tiny glacier fixture built and ran a batch; a two-worker PT launch completed and saved the cold bed; missing-column and missing-temperature guard tests passed. New glacier tests plus existing worker/coordinator regression tests passed (10 total across the two runs). The updated C++ coordinator compiled and passed its protocol round trip. The full 500×500 Stancomb profile build was started but has not yet completed, so exact Stancomb energy parity is not claimed. Optional notebook export helper was not implemented.

**Owner:** Justin Sobayo  
**Date:** 2026-11-30  
**Goal:** Let researchers point YAML at **any glacier / Niya CRF experiment** (Bakari-T3-style), turn PT knobs, and run the distributed runtime — while documenting and packaging the **required** changes to Niya’s MCMC (`temperature`) and other diffs that affect “stock Niya” users.

Related: `docs/pt_temperature_energy_investigation.md`, `docs/apptainer.md`, `adapters/stancomb_crf.py`, `adapters/topography_mcmc_adapter.py`, `workers/problem_factory.py`.

---

## 0. Executive summary

| Topic | Decision |
|-------|----------|
| Science model | Niya **`chain_crf` + `RandField`** (Bakari T3 large-scale path). T4 `chain_sgs` is **out of scope for PT v1**. |
| User UX | Notebook prepares data + science profile → YAML `data_dir` / `science.config` → launcher. No PT code in notebooks. |
| Multi-glacier | Generic **`glacier_crf`** problem + **science profile YAML** (not free-text “import .ipynb”). |
| Niya `temperature` | **Required** for real PT. Bundled fork defaults `T=1.0` so cold runs match untempered Metropolis. |
| Stock Niya without `T` | **Cannot** drive today’s adapter/PT path. Document clearly; ship vendored fork or a surgical overlay. |
| Spectral RNG | Keep **runtime overlay** (do not edit Niya’s `spectral_synthesis_field` body for PT). |

---

## 1. Background: what Bakari’s notebook is

`T3_LargeScaleChain.ipynb` is a **construction recipe**, not a glacier-specific kernel:

1. Load gridded CSV + init bed from a data directory  
2. Fit / freeze variogram → configure `RandField`  
3. Construct `MCMC.chain_crf(...)`, `set_loss_type`, `set_update_region`  
4. Call `run(n_iter, RF, ...)`

This platform already owns step 4 in batches (`TopographyMCMCAdapter.run_batch`) plus temperature exchange.  
**Any-glacier support** = make steps 1–3 driven by **user data path + science profile**, not frozen Stancomb constants.

### Minimal artifacts per glacier (under `data_dir`)

| Artifact | Role |
|----------|------|
| Gridded CSV | Same column contract as `StancombWillsDataGridded.csv` (`x,y,bed,dhdt,smb,velx,vely,bedmap_mask,bedmap_surf,bedmap_bed,highvel_mask,bedmachine_thickness`, …) |
| Init bed (`.txt`) | Starting topography, shape matching grid (usually T2-style SGS) |
| Science profile YAML | Variogram, `sigma_mc`, RF/block/logistic knobs, filenames, resolution |

---

## 2. Niya modifications inventory (affects how people use the app)

There are **two trees** in the repo. Only one is what the platform imports.

| Tree | Path | Role |
|------|------|------|
| **Live PT science** | `MCMC_implementation/gstatsMCMC/` | Imported by adapters/workers |
| **Reference / other Niya lineage** | `MCMC_implementation/geostatisticalMCMC/gstatsMCMC/` | Multiprocessing-oriented snapshot; **not** drop-in for current adapter |

### 2.1 Required for PT: `temperature` (Option A) — **your change**

In bundled `gstatsMCMC/MCMC.py`:

- `chain_crf.run(..., temperature=1.0)`
- `chain_sgs.run(..., temperature=1.0)`
- `chain_sgs.run_newsgs(..., temperature=1.0)`
- Accept rule: `min(1, exp((loss_prev - loss_next) / temperature))`

**Directions for users:**

- Using the **bundled** package: omit `temperature` → `T=1` → same accept as original untempered Metropolis. Notebooks keep working.  
- Using **stock Niya without the kwarg**: `TopographyMCMCAdapter` **always** passes `temperature=...` → **TypeError**. Real PT (`T≠1`) is impossible without this patch (or an equivalent overlay).  
- Temperature **exchange** (swapping which replica holds which `T`) is done by the **coordinator**; science only needs local Metropolis to honor `T`.

### 2.2 Adapter always passes kwargs stock Niya may lack

`TopographyMCMCAdapter.run_batch` calls:

```text
chain.run(n_iterations, self.rf, rng_seed=..., only_save_last_bed=True,
          plot=False, progress_bar=False, temperature=self._temperature)
```

| Kwarg | Bundled Bakari-lineage | Geo / some stock trees |
|-------|------------------------|-------------------------|
| `temperature` | Yes (your patch) | Often **missing** |
| `rng_seed` | Yes (per-call RNG) | Often uses `set_random_generator` / `self.rng` instead |

**Implication:** “Bring original MCMC.py with no T” ≠ plug into this app without either (a) using the vendored fork, or (b) an adapter compatibility layer.

### 2.3 Other science/API diffs that break stock geo on this platform

These are **not** all your PT commits; they are lineage differences between bundled Bakari-style `gstatsMCMC` and `geostatisticalMCMC`:

| Area | Bundled (platform) | Geo reference | User impact |
|------|--------------------|---------------|-------------|
| `set_loss_type` | Supports `map_func`, `sigma_data`, … | Narrower signature | Builders calling `map_func="sumsquare"` fail on geo |
| Spectral noise | Global `np.random` in `spectral_synthesis_field` | Often already `RF.rng` | Platform installs `spectral_rng_overlay` for resume safety |
| Loss / data term | Configurable MC + data misfit | Geo may zero data term | Science results differ if trees are swapped blindly |
| T4 / `run_newsgs` | Present on bundled `chain_sgs` | May be absent | Irrelevant until SGS PT exists |

### 2.4 Runtime overlay (not a Niya source edit)

`adapters/spectral_rng_overlay.py` monkeypatches `spectral_synthesis_field` so proposals can resume with `RF.rng`.  
**User direction:** do not remove this when running the platform; it is required for batched PT correctness on the bundled spectral path.

### 2.5 Packaging strategy (locked for this plan)

1. **Ship and pin** `MCMC_implementation/gstatsMCMC/` as the PT science package (includes `temperature=1.0` default).  
2. Keep `geostatisticalMCMC/` as **reference only** until a deliberate port.  
3. Document in README: *This runtime requires the bundled (tempered) Niya copy; stock upstream without `temperature` is unsupported for PT.*  
4. Optional later: `adapters/tempered_run_overlay.py` that wraps `run` for pristine upstream — only if Niya cannot take the 3-site patch.

**Compatibility matrix (user-facing):**

| Goal | Bundled + platform | Stock Niya, no `T` |
|------|--------------------|--------------------|
| Notebook single-chain, no PT | OK (`T=1` default) | OK in their own env |
| Platform cold / baseline (`T=1`) | OK | **No** (API) |
| Platform PT (`T≠1` + swaps) | OK | **No** |
| Swap in their `MCMC.py` over bundled | Breaks unless it has `temperature` (+ `rng_seed` contract) | — |

---

## 3. Target architecture: science profile + PT YAML

### 3.1 Two YAML layers

```text
science_profile.yaml     ← glacier / Niya experiment (from notebook)
pt_run.yaml              ← replicas, temperatures, exchange, output_dir
         │
         └─ science.data_dir + science.config → builder → TopographyMCMCAdapter
```

### 3.2 Proposed `science.problem` values

| `problem` | Meaning |
|-----------|---------|
| `synthetic` | Keep (dev / smoke) |
| `stancomb` | Keep as **alias** of stock Stancomb profile (backward compatible) |
| `glacier_crf` | **New** generic T3-style builder driven by `science.config` + `data_dir` |

### 3.3–3.4 Fully commented YAML templates (ship these for users)

**Deliverable:** copy these into the repo as commented templates when implementing:

- `MCMC_implementation/configs/glacier_crf_pt_template.yaml` — PT / runtime knobs  
- `MCMC_implementation/configs/profiles/science_profile_template.yaml` — Niya / glacier science knobs  

Every user-modifiable knob is explained in-line below. Implementation must **preserve comments** in the shipped templates (validators load YAML; comments are for humans editing the file).

---

#### A. PT run config — every knob

```yaml
# =============================================================================
# PT RUN CONFIG (copy → edit → pass to run_two_replica_pt.py / apptainer_run_pt.sh)
# =============================================================================
# What you define HERE: parallel tempering + job plumbing.
# What you define in science_profile.yaml: Niya chain construction for YOUR glacier.
# Requirement: use the bundled tempered gstatsMCMC (temperature T in Metropolis).
# =============================================================================

experiment:
  # Human-readable run name (appears in summary.json).
  name: my_glacier_pt

  # Base integer seed. If rng_seed / rf_seed / coordinator_seed are omitted,
  # they default to seed, seed+1, and seed+99.
  seed: 20251019

  # Per-replica MCMC proposal RNG offset base (worker i uses rng_seed + i).
  rng_seed: 20251019

  # Per-replica RandField seed base (worker i uses rf_seed + i).
  rf_seed: 20251020

  # Coordinator RNG for Metropolis swap decisions (accept/reject swaps).
  coordinator_seed: 20251118

science:
  # Which science builder to use:
  #   synthetic   — tiny toy CRF (laptop smoke; uses rows/cols/resolution below)
  #   stancomb    — frozen Bakari T3 Stancomb paths (CSV + sgs_bed.txt in data_dir)
  #   glacier_crf — YOUR glacier via data_dir + science.config profile (target)
  problem: glacier_crf

  # Compute backend. Only "cpu" is supported today ("cuda" is rejected).
  backend: cpu

  # Path to science_profile.yaml (Niya/glacier knobs). Required for glacier_crf.
  # Today (pre-WP2): must be null for synthetic/stancomb. After WP2: set this.
  # Example: MCMC_implementation/data/my_glacier/science_profile.yaml
  config: MCMC_implementation/data/my_glacier/science_profile.yaml

  # Directory that holds glacier inputs (gridded CSV, init bed, …).
  # Absolute path OR path relative to the repo root.
  # THIS is how you point the platform at the data your notebook prepared.
  data_dir: MCMC_implementation/data/my_glacier

  # Mass-conservation loss weight (Niya set_loss_type sigma_mc).
  # For glacier_crf: if the science profile also sets loss.sigma_mc, PROFILE WINS.
  # Still required as a positive finite number at the top level for validation.
  sigma_mc: 3.0

  # --- synthetic-only grid (ignored for stancomb / glacier_crf) ---
  rows: 24              # synthetic bed rows (>= 8)
  cols: 24              # synthetic bed cols (>= 8)
  resolution: 500.0     # synthetic cell size (meters); must be > 0

sampling:
  # Number of replica worker PROCESSES. Must equal len(temperatures). >= 2.
  replicas: 4

  # Temperature ladder, one value per replica.
  # - Exactly ONE entry must be 1.0 when exchange.enabled is true (the "cold" rung).
  # - Local Metropolis uses exp((E_prev - E_next) / T) in bundled Niya.
  # - Denser spacing near 1.0 usually improves neighbor swap rates.
  # - For a matched no-PT baseline: set ALL to 1.0 and exchange.enabled: false.
  temperatures: [1.0, 1.01, 1.025, 1.05]

  # Niya run(n) length per round. Proposals per round per worker = n - 1
  # (index 0 is the starting state). Use >= 2. Stancomb campaigns often use 101
  # → 100 proposals/round/worker.
  batch_n_iterations: 101

  # Number of PT rounds (batch → barrier → neighbor swap attempt → continue).
  rounds: 2000

  # Rounds treated as warmup for metrics/plots (0 = none). Cannot exceed rounds.
  # Does not change the sampler; diagnostics only unless a plot script uses it.
  warmup_rounds: 0

exchange:
  # true  = parallel tempering (swap temperature assignments between neighbors)
  # false = no swaps (use for equal-resource N-cold baseline; typically all T=1)
  enabled: true

  # How replicas are paired for swap attempts each round:
  #   neighbor_odd_even — odd/even adjacent pairs on the ladder (N >= 2)
  #   two_replica       — only legal when replicas == 2
  pairing: neighbor_odd_even

logging:
  # Print round summaries to the terminal.
  terminal: true

  # Print every N rounds (and always the last round).
  log_every_rounds: 20

  # After the last round, ask each worker to write beds under output_dir/beds/
  # (cold_bed.npy + replica_*_bed.npy). Needed for topography poster panels.
  save_beds: true

runtime:
  # Address the coordinator listens on. Workers dial out to this host:port.
  # On a single node, 127.0.0.1 is correct.
  coordinator_host: 127.0.0.1

  # TCP port. 0 = ephemeral (launcher picks a free port) — recommended.
  coordinator_port: 0

  # Max seconds for one round (all workers' run_batch + swaps).
  # Raise for large Stancomb/glacier batches.
  round_timeout_seconds: 3600

  # Max seconds to wait for all workers to REGISTER after listen.
  # Stancomb/glacier chain build can be slow; 1800–3600 is common.
  register_timeout_seconds: 3600

  # Where summary.json, round_metrics.*, and beds/ are written.
  # Relative paths are resolved from the repo root.
  output_dir: results/my_glacier_pt
```

---

#### B. Science profile — every knob (Niya / glacier experiment)

```yaml
# =============================================================================
# SCIENCE PROFILE (lives next to your glacier data; pointed to by science.config)
# =============================================================================
# Fill this from your Niya/Bakari notebook AFTER you can build chain_crf locally.
# The PT run YAML does NOT replace these knobs — it only points here via data_dir.
# =============================================================================

# Profile format version (bump when the schema changes).
schema_version: 1

# Must match a registered builder (glacier_crf for any-glacier T3-style CRF).
builder: glacier_crf

files:
  # Gridded CSV filename INSIDE science.data_dir (not a full path).
  # Must provide the same column contract as StancombWillsDataGridded.csv
  # (x, y, bed, dhdt, smb, velx, vely, bedmap_mask, bedmap_surf, bedmap_bed,
  #  highvel_mask, bedmachine_thickness, … — see docs when WP0 lands).
  gridded_csv: MyGlacierGridded.csv

  # Initial bed topography filename INSIDE data_dir (2D array, same shape as grid).
  # Usually your notebook's SGS / prior bed (Bakari: sgs_bed.txt).
  init_bed: init_bed.txt

grid:
  # Cell size in meters; must be consistent with how the CSV was built.
  resolution: 500.0

loss:
  # Niya set_loss_type(sigma_mc=...). Positive finite. Profile overrides
  # top-level science.sigma_mc when both are set.
  sigma_mc: 3.0

  # Loss map function passed to set_loss_type (Bakari T3 uses sumsquare).
  map_func: sumsquare

  # If true, mass-conservation term is evaluated inside the update region.
  mass_conv_in_region: true

variogram:
  # Matern-style vector [range, sill, smoothness, nugget] from your notebook fit
  # (Bakari T3 freezes V1_p). range → RF max_dist; smoothness → Matern nu.
  params: [135866.77, 2.245, 3.038, 0.0]

rand_field:
  # Spectral CRF proposal length-scale bounds (meters) — notebook RF setup.
  range_min: 10000.0
  range_max: 50000.0

  # Proposal amplitude / scale bounds.
  scale_min: 1.0
  scale_max: 1500.0

  # Block update size bounds (cells) for CRF_weight updates.
  block_min: 50
  block_max: 80

  # Logistic transform knobs for CRF weights (Bakari T3 defaults shown).
  logistic:
    L: 2.0
    x0: 0.0
    k: 6.0
    offset: 1.0

  # true → spectral_synthesis_field proposals (platform installs RNG overlay).
  spectral: true

  # Niya set_update_type: typically CRF_weight for T3 large-scale.
  update_type: CRF_weight

region:
  # true → set_update_region(True, highvel_mask) using CSV highvel_mask column.
  # false → full-domain updates (only if your experiment intends that).
  use_highvel_mask: true
```

---

#### C. Knob checklist (what the user must decide)

| Goal | Set these |
|------|-----------|
| Point at my glacier data | `science.data_dir`, profile `files.*` |
| Use my notebook science settings | profile `loss`, `variogram`, `rand_field`, `region`, `grid.resolution` |
| Enable PT | `exchange.enabled: true`, ladder with **one** `1.0` in `sampling.temperatures` |
| Matched no-PT baseline | `exchange.enabled: false`, all temperatures `1.0`, same `replicas`/rounds |
| Compute budget | `sampling.rounds`, `batch_n_iterations`, `replicas` |
| Save beds for maps | `logging.save_beds: true` |
| Where outputs go | `runtime.output_dir` |
| Reproducibility | `experiment.seed` / `rng_seed` / `rf_seed` / `coordinator_seed` |

**User-selectable inputs (explicit):**

- Glacier **data directory** (`science.data_dir`)  
- **Science profile** path (`science.config`) and all profile knobs above  
- All PT / runtime knobs in the run YAML  

---

## 4. User workflow (directions — put in README when implemented)

### 4.1 From a Bakari/Niya notebook to PT

1. In the notebook, finish **setup only** (T1→T2→T3 construction): CSV, init bed, variogram, `sigma_mc`, RF settings.  
2. Export into a folder:
   - gridded CSV + init bed  
   - fill `science_profile.yaml` (or use a helper script that writes it from notebook variables)  
3. Copy `configs/glacier_crf_pt_template.yaml`, set `data_dir` / `config`, set PT ladder.  
4. Run with **bundled** science env (conda or Apptainer image that includes tempered `gstatsMCMC`):

```bash
python MCMC_implementation/scripts/run_two_replica_pt.py --config my_glacier_pt.yaml
# or
bash scripts/apptainer_run_pt.sh my_glacier_pt.yaml
```

5. Analyze beds/metrics; notebooks remain for plotting / science post-processing.

### 4.2 Mandatory disclaimer (Niya)

> Parallel tempering on this platform uses a **small, documented fork** of Niya’s MCMC: Metropolis accept divides by replica temperature `T` (`temperature=1.0` preserves original cold behavior). Replacing `MCMC_implementation/gstatsMCMC` with an unmodified upstream copy **will break** the PT launcher. Do not expect stock Niya without `T` to accept temperature exchange.

### 4.3 Matched baseline without PT

Same science profile; `exchange.enabled: false` and all temperatures `1.0` (N-cold equal-resource control).

---

## 5. Implementation work packages

### WP0 — Docs & contracts (short)

- [ ] README section: Niya fork requirement + temperature semantics  
- [ ] Document CSV column schema + artifact checklist  
- [ ] Compatibility matrix (bundled vs stock) from §2.5  
- [ ] Clarify `geostatisticalMCMC/` is reference, not live import  
- [ ] Point README at the **commented** templates in §3.3–3.4 (every YAML knob explained)  

**Exit:** A new user understands they must use bundled Niya and how `T` works.

### WP0b — Ship commented templates (can land with WP2–WP3)

- [ ] Write `MCMC_implementation/configs/glacier_crf_pt_template.yaml` with the full PT-run comments from §3.3–A  
- [ ] Write `MCMC_implementation/configs/profiles/science_profile_template.yaml` with the full science comments from §3.3–B  
- [ ] Keep comments in-repo so users edit-by-example; do not strip comments in docs-only copies  

**Exit:** A researcher can copy two files and know what every field means without reading the plan.

### WP1 — Parameterize glacier CRF builder

- [ ] Refactor `stancomb_crf.py` → shared loader/builder (`glacier_crf.py` or generalize in place)  
- [ ] Parameters: CSV/bed filenames, resolution, variogram, RF knobs, loss, region flags  
- [ ] Keep `build_stancomb_crf_pair()` as thin wrapper with today’s T3 defaults (no break)  

**Exit:** Unit test builds Stancomb from defaults **and** from an explicit profile dict.

### WP2 — Science profile YAML

- [ ] Schema + loader (`adapters/science_profile.py`) with validation errors that cite missing files/columns  
- [ ] Allow `science.config` non-null in `pt_coordinator.validate_pt_config`  
- [ ] Precedence rule: profile `loss.sigma_mc` vs top-level `science.sigma_mc` (recommend: profile wins if present)  
- [ ] Fingerprint: include profile hash or key fields in REGISTER metadata  

**Exit:** YAML-only Stancomb clone via `problem: glacier_crf` + profile that matches T3.

### WP3 — Wire factory / CLI / launcher

- [ ] `problem_factory`: register `glacier_crf`  
- [ ] `replica_worker` / launcher: pass `--science-config` (or embed path in resolved YAML workers already get via science section)  
- [ ] Coordinator allowlist: `synthetic | stancomb | glacier_crf`  
- [ ] Template configs: commented `glacier_crf_pt_template.yaml` (§3.3–A), commented `profiles/science_profile_template.yaml` (§3.3–B), plus example `profiles/stancomb_t3.yaml`  

**Exit:** One command runs PT on a non-Stancomb folder that follows the schema (synthetic mini-glacier fixture OK).

### WP4 — Notebook helper (optional but high UX)

- [ ] Small script or notebook cell: `export_science_profile(...)` writing YAML + verifying CSV/bed exist  
- [ ] Document cell next to T3 construction in docs (do not require editing Bakari notebooks in-tree)  

**Exit:** Researcher can generate a valid profile without hand-editing YAML from scratch.

### WP5 — Niya packaging & guardrails

- [ ] Startup check: `chain_crf.run` signature accepts `temperature` (fail fast with clear message if user overwrote bundled MCMC)  
- [ ] Document Apptainer image **pins** tempered `gstatsMCMC`  
- [ ] Optional: CI test that accept at `T=1` matches untempered formula on a tiny synthetic step  
- [ ] Explicitly **do not** auto-import user’s site-packages Niya over vendored copy (`PYTHONPATH` order documented)  

**Exit:** Mis-installed stock Niya fails with actionable error, not a mid-run TypeError.

### WP6 — Out of scope / later

- T4 `chain_sgs` / `run_newsgs` PT adapter  
- Free-form `module:callable` plugins without fingerprinting  
- Auto-parsing `.ipynb` as config  
- Porting adapter to geo-lineage `set_random_generator` API  
- Physical bed-swap exchange (Phase B)

---

## 6. Testing plan

| Test | Intent |
|------|--------|
| Profile load validation | Missing CSV/bed/columns → clear error |
| Stancomb parity | `glacier_crf` + T3 profile ≈ current `stancomb` builder fingerprint / first-batch energy smoke |
| `temperature` guard | Mock/run without kwarg support → fail at init |
| `T=1` vs omit | Same accept probability formula in unit test |
| PT smoke | Synthetic or tiny glacier fixture, 2 replicas, `SAVE_BED` works |
| Equal-resource baseline | `exchange.enabled: false`, all `T=1` |

---

## 7. Documentation deliverables

| Doc | Content |
|-----|---------|
| README | User workflow §4; Niya fork warning; `data_dir` + profile |
| `docs/glacier_science_profile.md` | Schema reference + CSV contract (extract from this plan when WP2 lands) |
| `docs/pt_temperature_energy_investigation.md` | Keep as design record; link from README |
| Apptainer docs | Image includes tempered science pin |

---

## 8. Suggested implementation order

```text
WP0 (docs/contracts)
  → WP1 (parameterized builder)
  → WP2 (profile schema)
  → WP3 (wire problem + templates)
  → WP5 (Niya guardrails)   # can parallelize early
  → WP4 (notebook export helper)
```

Do **not** block poster bed dumps on this plan; those use existing `stancomb` configs.

---

## 9. Acceptance criteria (platform “any glacier” MVP)

1. User supplies only: **data directory**, **science profile**, **PT YAML knobs**.  
2. Same launcher / Apptainer path as today.  
3. Stock Stancomb configs still run unchanged (`problem: stancomb`).  
4. README states clearly: **bundled Niya with `temperature` is required**; stock no-`T` MCMC is unsupported for this app.  
5. Fail-fast if `temperature` kwarg missing.  
6. At `T=1`, local accept matches classic Metropolis; PT swaps change which replica runs at which `T`.

---

## 10. Open decisions (resolve during WP1–WP2)

1. Exact CSV schema: require full Stancomb column set, or allow a reduced core + optional masks?  
2. Profile-only vs allow overriding RF knobs from PT YAML? (Recommend: profile is source of truth for science.)  
3. Is `stancomb` forever an alias, or eventually deprecated in favor of `glacier_crf` + shipped `profiles/stancomb_t3.yaml`?  
4. Should Apptainer **vendor** `gstatsMCMC` inside the image only, or always bind-mount repo science? (Bind-mount matches current code-iteration UX; document pin either way.)
