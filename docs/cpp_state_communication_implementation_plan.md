# Agent handoff: C++ state-communication / PT coordinator

## Implementation status (2026-11-30)

Phase A source and launcher integration are implemented. The CMake build, Python golden-frame test, and a two-worker protocol round trip passed in a Linux container. Two real synthetic Python workers in the `gstatsMCMC` conda environment completed two rounds against the Linux coordinator over localhost TCP; the summary recorded two swap attempts and two accepted swaps. The automated science integration test is present but was not run as a pytest case in a single Linux science environment. Phase B remains deferred.

Files: `cpp_runtime/include/mcmc_runtime/{protocol,coordinator}.hpp`, `cpp_runtime/src/{protocol,coordinator,main}.cpp`, `cpp_runtime/tests/{protocol_test.cpp,integration_mock.py}`, `MCMC_implementation/scripts/run_two_replica_pt.py` (`--coordinator cpp`), `MCMC_implementation/tests/test_cpp_coordinator_integration.py`, and `docs/cpp_runtime.md`. Niya's MCMC source was not changed. The existing Python coordinator remains the launcher's default.

The C++ coordinator uses POSIX sockets and `std::mt19937_64`. It accepts matching REGISTER science fingerprints, assigns initial temperatures, sends RUN_BATCH to every worker before collecting STATUS, attempts neighbor swaps, sends SET_TEMPERATURE on accepted swaps, optionally sends `SAVE_BED` (worker-local `.npy` dump under `output_dir/beds/`), sends SHUTDOWN, and writes `summary.json` plus `round_metrics.json`. The C++ and NumPy RNG streams differ for equal seeds, so exact swap decision parity is not expected.

**Owner:** Justin Sobayo  
**Repo:** `Distributed-MCMC-State-Exchange-Runtime`  
**Date:** 2026-11-30  
**Goal:** Implement the C++ TCP control plane under `cpp_runtime/` so it can replace (or sit beside) the Python coordinator while **existing Python workers keep working**.

Give this file to another agent and ask them to **implement Phase A first**, then Phase B only if Phase A is green. Do **not** rewrite Niya’s MCMC science code. Do **not** change the Python worker wire protocol unless you also update workers + tests in the same PR.

---

## 1. Current architecture (locked)

```text
Python/C++ COORDINATOR  <──TCP dial──  Python replica workers (N processes)
   listens on host:port                   outbound connect + REGISTER
```

| Piece | Today | Role |
|-------|--------|------|
| Workers | Python `workers/replica_worker.py` | Build local chain, run batches, report `E`/`T`/`a_local` |
| Coordinator | Python `workers/pt_coordinator.py` | Barrier, Metropolis temperature swap, metrics |
| Framing | `workers/protocol.py` | **4-byte big-endian length + UTF-8 JSON object** |
| Launcher | `scripts/run_two_replica_pt.py` | Spawns coord + N workers; port `0` = ephemeral |

**On the wire today (MVP):** control JSON only — `replica_id`, temperatures, energies, batch metrics, commands.  
**Not on the wire today:** bed arrays, RNG state, full checkpoints.

**Topology:** coordinator **listens**; workers **dial out** (HiPerGator-friendly). Do not invert this.

Reference docs:
- `notes/decisions/networking_stack_and_application_protocol.md`
- `docs/python_pt_coordinator.md`
- `docs/replica_worker_implementation_plan.md`
- `docs/parallel_tempering_implementation_plan.md`
- Smoke: `scripts/net_smoke/` (line HELLO/ACK only — **not** production framing)

---

## 2. Protocol contract (must stay byte-compatible)

### Framing

```text
| uint32_be length | UTF-8 JSON object (exactly `length` bytes) |
```

- Max payload: `1_048_576` bytes  
- Payload **must** be a JSON **object**  
- Python reference: `MCMC_implementation/workers/protocol.py`

### Message types (worker ↔ coordinator)

| Direction | `type` | Key fields |
|-----------|--------|------------|
| Worker → Coord | `REGISTER` | `replica_id`, `temperature`, science fingerprint (`problem`, `bed_shape`, `data_dir`, `sigma_mc`, …) |
| Coord → Worker | `REGISTER_ACK` | `ok: true` |
| Coord → Worker | `RUN_BATCH` | `n_iterations`, `round` |
| Worker → Coord | `STATUS` | `energy`, `temperature`, `a_local`, accept counters, timing fields as today |
| Coord → Worker | `SET_TEMPERATURE` | `temperature` |
| Coord → Worker | `GET_STATUS` | (optional) |
| Coord → Worker | `SHUTDOWN` | |

Science fingerprint on REGISTER must match across workers (same rules as Python coordinator).

### Swap math (coordinator)

For a paired edge \((A,B)\):

\[
P=\min\!\big(1,\exp[(1/T_A-1/T_B)(E_A-E_B)]\big)
\]

Accept if \(u\sim U[0,1) < P\). On accept, exchange **temperatures only** (Phase A). Pairing: `neighbor_odd_even` for \(N\ge 2\) (and legacy `two_replica` for \(N=2\)).

---

## 3. Phased deliverables

### Phase A — C++ temperature-exchange coordinator (do this first)

**Scope:** Drop-in coordinator that speaks the protocol above; Python workers unchanged.

1. **CMake target** under `cpp_runtime/` (replace the TODO in `CMakeLists.txt`).
   - C++17 or newer; link a JSON library (prefer **nlohmann/json** via FetchContent) and use POSIX/BSD sockets or Asio.
   - Prefer **Asio** (standalone or Boost) *or* plain `socket`/`poll`/`epoll` — pick one and document it.
2. **Modules (suggested layout):**
   ```text
   cpp_runtime/
     CMakeLists.txt
     include/mcmc_runtime/protocol.hpp
     include/mcmc_runtime/coordinator.hpp
     src/protocol.cpp
     src/coordinator.cpp
     src/main.cpp
     tests/...
   ```
3. **CLI** (example):
   ```bash
   ./pt_coordinator --host 127.0.0.1 --port 0 \
     --replicas 2 --temperatures 1.0,2.0 \
     --rounds 5 --batch-n 11 \
     --exchange --pairing neighbor_odd_even \
     --output-dir results/cpp_coord_synthetic
   ```
   Print the **bound port** clearly so a launcher can start workers.
4. **Behavior parity with Python coordinator:**
   - Accept N REGISTERs (timeout configurable)
   - Per round: `RUN_BATCH` all → barrier on STATUS → optional swaps → `SET_TEMPERATURE` → log
   - End: `SHUTDOWN` all
   - Write `summary.json` + `round_metrics.json` (same field names as Python where practical)
5. **Launcher hook (minimal):** either
   - document how to start C++ coord + existing Python workers by hand, **or**
   - add `--coordinator cpp` / env `PT_COORDINATOR=cpp` to `run_two_replica_pt.py` that execs the binary instead of `run_pt_coordinator.py`.
6. **Tests:**
   - Unit: encode/decode length-prefixed frames vs golden bytes from Python
   - Integration: C++ coord + 2 Python synthetic workers (`two_replica_pt_synthetic.yaml` budget)
   - Optional: cross-check swap accept/reject against Python `workers/exchange.py` on fixed \((E,T,u)\)

**Phase A done when:** synthetic 2-replica PT completes with C++ coordinator and Python workers; `a_swap` / round count match a Python-coord control run within RNG seeding expectations (document seed handling).

### Phase B — Optional “state communication” (beds / checkpoints)

Only after Phase A is merged and green.

1. Extend protocol with a new message type, e.g. `STATE_BLOB` or `EXCHANGE_STATE`, **still length-prefixed**.
   - Prefer: JSON control header + binary payload **or** base64 in JSON for small prototypes (document size limits).
2. Define what “state” means: bed array (`float32/64`, shape), optional RNG checkpoint fields from adapter `export_state` / `import_state`.
3. Swap policy: Metropolis may still use energies; on accept, exchange beds **or** temperatures (do not invent a hybrid without Justin confirming).
4. Keep HiPerGator constraint: workers dial out; no worker listen ports.
5. Benchmark: wall time of state swap vs temperature-only for 24×24 then 500×500 if data available.

**Phase B non-goals:** rewriting MCMC in C++; GPU kernels; changing science accept rule.

### Phase C — Hardening (later)

- Multi-node SLURM launch examples
- Timeouts / reconnect policy
- Structured logging
- Feature-flag Python vs C++ coordinator in campaign scripts

---

## 4. Explicit non-goals

- Do not modify `MCMC_implementation/gstatsMCMC/MCMC.py` science loop.
- Do not require a GUI.
- Do not put coordinator on the HiPerGator login node.
- Do not break Python coordinator path (keep it as reference / fallback).
- Do not use pickle / newline-JSON for production framing.

---

## 5. Implementation order (checklist)

- [x] CMake project builds `pt_coordinator` binary
- [x] `protocol` encode/decode matches Python golden tests
- [x] Listen/accept N worker TCP connections
- [x] REGISTER / REGISTER_ACK + science fingerprint check
- [x] Round loop: RUN_BATCH → STATUS barrier → neighbor swaps → SET_TEMPERATURE
- [x] SHUTDOWN + metrics files
- [x] Integration smoke with two synthetic Python workers (two rounds, batch size 3)
- [x] Short doc: how to run C++ coord locally (`docs/cpp_runtime.md`)
- [ ] (Optional Phase B) state blob exchange design + prototype

---

## 6. Suggested commands for the implementing agent

```bash
# build (example)
cmake -S cpp_runtime -B cpp_runtime/build -DCMAKE_BUILD_TYPE=Release
cmake --build cpp_runtime/build -j

# parity reference (Python)
export PYTHONPATH=$PWD/MCMC_implementation
python MCMC_implementation/scripts/run_two_replica_pt.py \
  --config MCMC_implementation/configs/two_replica_pt_synthetic.yaml
```

Local env setup for workers: `bash scripts/setup_local.sh` (or `scripts/setup_local.ps1`).

---

## 7. Success criteria for Justin / course demo

1. One command (or short script) runs **C++ coordinator + Python workers** on localhost.
2. Protocol is the same length-prefixed JSON as today.
3. Temperature-exchange PT completes; metrics land under `results/`.
4. Python coordinator still works as fallback.
5. Clear README/docs note: “C++ runtime Phase A = control plane; science stays in Python workers.”

---

## 8. Files the agent should read first

| File | Why |
|------|-----|
| `MCMC_implementation/workers/protocol.py` | Framing ground truth |
| `MCMC_implementation/workers/pt_coordinator.py` | Round loop / swap / metrics |
| `MCMC_implementation/workers/exchange.py` | Swap acceptance |
| `MCMC_implementation/workers/pairing.py` | Neighbor odd/even |
| `MCMC_implementation/workers/replica_worker.py` | Worker command dispatch |
| `notes/decisions/networking_stack_and_application_protocol.md` | Why TCP + dial-out |
| `cpp_runtime/CMakeLists.txt` | Empty scaffold to fill |
