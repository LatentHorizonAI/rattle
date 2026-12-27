# M7 silicon conformance harness (sm_75: GTX 1650 / GTX 1660 SUPER)

Part M7 of the cc-gpu-machine-model suite. It checks the PTX/SIMT machine model of modules m1-m6 against
real Turing (sm_75) silicon in one short GPU window.

**Status (2026-12-27): prepared and tested on geth only. No kernel from this folder has run on a GPU yet,
so nothing here is evidence about silicon until a GPU run has been checked with `check_results.py`.**

## Scope
* One device, one driver and sampled executions. A passing run is conformance evidence: the model and the
  silicon agree on every tested input and every sampled execution. It is never a proof.
* For the litmus tests (T5), seeing no weak outcome in N runs does not show that the outcome is impossible.
  An observed outcome that the model forbids is a finding about the model or the hardware, and the checker
  reports it loudly (`FINDINGS`). Allowed weak outcomes are fine whether or not they are observed, and both
  cases are reported.
* The PTX interpreter (`ptx_interp.py`), the synthetic results and the stub libcuda used by `selftest.py` only
  test the harness. They are **not** conformance evidence, and the checker labels such inputs as non-silicon.
* NVIDIA's RTL is proprietary. What is tested is the PTX programming model as implemented by this hardware,
  driver JIT and driver. The SASS that the driver JIT emits is not visible to us; `validate_ptx.py` and the
  optional offline-SASS step record what the toolkit `ptxas` produces for comparison.

## Files
| file | role |
|---|---|
| `run_gpu.py` | GPU-host runner: CUDA driver API via ctypes on `libcuda.so.1` (cuInit, cuDeviceGet, cuCtxCreate_v2, cuModuleLoadDataEx with JIT info/error logs, cuModuleGetFunction, cuMemAlloc/HtoD/DtoH/Memset, cuLaunchKernel, event polling). Uses the stdlib only (no numpy). Written for Python 3.8 or later, but tested only with 3.12 on geth (the GPU hosts have 3.12 and 3.11). Writes a new results folder and the transfer pack. |
| `kernels.py` | PTX text of every kernel (`.version 7.5`, `.target sm_75`, `.address_size 64`), including the T5 litmus kernels generated from the catalogue and the T6 AST-to-PTX compiler. |
| `silicon_ref.py` | Deterministic configuration generators (a splitmix64 PRNG that does not depend on the Python version), profiles, and the codec predictor for the pack. |
| `check_results.py` | geth-side checker with its own independent references plus the proved oracles through ctypes. |
| `selftest.py` | Shows that the checker accepts correct data and rejects every kind of corruption (stages A-D). |
| `ptx_interp.py` | Interpreter for the PTX subset in use. For harness testing only. |
| `validate_ptx.py` | Offline `ptxas -arch=sm_75` and SASS check (no GPU). |
| `make_bundle.py` | Builds `bundle/m7_silicon_bundle_<sha12>.tar.gz` for the GPU host. |
| `stub/libcuda_stub.c` | Fake libcuda for `selftest.py` stage D. It is never used on a GPU host. |
| `litmus_catalogue.json` | Byte-identical copy of `shared/litmus_catalogue.json`. `make_bundle.py` and the checker verify this. |

## Tests (profile `full`, the sizes used on the GPU)
* **T1 shfl.sync.{up,down,bfly,idx}.b32 d|p.** Every combination of mode, b (0..31), cval (0..31) and segmask
  (0..31), with c = cval | segmask<<8 and one full warp (membermask 0xffffffff) per configuration. That is
  32768 warps per mode, plus 64 warps with random 32-bit b and c (unused bits set) and 64 warps with a
  different random b in every lane: 4 x 32896 warps = 4,210,688 lanes. Each lane's source value encodes
  (mode, warp, lane), so its `d` identifies the source lane. Every lane records d and p. The check compares
  (source lane, p) with the SHFL_SPEC rule (`check_results.ref_shfl`, an independent transcription) and with
  the m2 oracle `gpu_mm_warp_shfl_src` for every lane.
* **T2 vote / ballot / any / all / uni / activemask / match.** 2048 warps. Part A (1536 warps) has no exited
  lanes; part B (512 warps) has lanes that `exit` first while the remaining lanes use membermasks that still
  name them (PTX: non-exited threads only). In each warp a per-lane predicate splits the lanes into THEN, ELSE,
  idle and exited lanes; THEN and ELSE run vote.sync (ballot of p and of !p, any, all, uni, any(!p), all(!p)),
  activemask (after an optional bar.warp.sync), match.any.sync.b32 and match.all.sync.b32 (d and p) with
  patterned values (constant, distinct, lane%2, lane%3, lane>>3, top-bit-only difference, a 4-value alphabet,
  one odd lane). Every lane's 8-word record is compared with the definitions over the participating set
  S = membermask minus exited lanes. activemask must contain the lane itself and only lanes of S (otherwise
  FAIL); a proper subset of S is reported as WARN (the PTX wording allows it, the reconverged SIMT-stack
  expectation does not). The ballot words are also compared with the m2 oracle `gpu_mm_warp_ballot(S, P)`.
* **T3 bar.sync / bar.arrive with shared memory.** Each kernel is launched 3 times:
  `t3_prodcons` (32 CTAs x 256 threads: warps 0-3 write 512 words per round, then `bar.arrive 1,256`;
  warps 4-7 `bar.sync 1,256`, check all 512 words against the expected hash values, then `bar.arrive 2,256`
  for the producers' `bar.sync 2,256`; 64 rounds), `t3_named` (two groups of 4 warps on named barriers 3 and 4
  with thread count 128, 64 iterations), `t3_loop` (`bar.sync 0` twice per iteration, 32 iterations, CTAs of
  256 and 1024 threads) and `t3_scan` (race-free Hillis-Steele scan plus tree reduction). Every record must
  equal the reference, with the device-side mismatch counters at 0 and the checksums matching, and every
  output must be bit-identical over the 3 launches.
* **T4 atomics.** Each kernel is launched 3 times. `atom.add 1` by 16384 threads in 64 CTAs on one word: the
  final value must be 16384 and the returned tickets a permutation of 0..16383. `red.add 1` must also reach
  16384. `atom.add` of 2048 random values from 0xE0000000 (wrapping mod 2^32): the final value must equal the
  sum, the returned old values must form one linearisation chain, and the sum is folded through the m5
  oracle `gpu_mm_atomics_add`. `atom.max/min` in .u32 and .s32 over 4096 threads: the finals must be correct,
  and every returned value must be a prior value that does not exceed the final (m5 max/min fold).
  `atom.cas` on 64 words x 256 contenders: exactly one winner per word, and every other contender sees the
  winner (m5 cas). A CAS spinlock (`atom.acquire.gpu.cas` / `st.release.gpu`) protects a weak, non-atomic
  counter, run by lane 0 of 512 warps (16 acquisitions each) and by all 32 lanes of 16 warps (4 each; this
  exercises independent thread scheduling). Retries are bounded at 2^18 with nanosleep backoff. The counter
  must equal the number of acquisitions, there must be no mutual-exclusion violation (a volatile owner word)
  and the lock must be released. Timeouts are reported as WARN.
* **T5 litmus.** All 15 tests of `shared/litmus_catalogue.json`, inter-CTA, one generated kernel per test.
  Each launch runs 128 x floor(4*nSM/R) instances (3584 for 2-thread tests on the 14-SM GTX 1650), and each
  instance has its own x and y in separate 128-byte lines. The R roles of an instance are placed in R distinct
  CTAs at randomized (CTA, thread) slots, with a new placement on every launch. A bounded soft start barrier
  (4096 polls) lines the roles up. Stress threads (the other half of every CTA, plus the CTAs left over by
  the role layout) hammer a 4 MB scratch buffer with volatile loads and stores for 512 iterations. There are
  128 launches per test, and the outcome histogram is kept per launch. Verdicts come from the m6 oracle
  `gpu_mm_memmodel_allowed(test, code)` for every code. The checker's own reference is an SC enumeration of
  the test plus the catalogue verdict for the named weak outcome.
* **T6 SIMT divergence.** 20 programs: 4 hand-written and 16 generated. They use nested if/else and bounded
  while loops with break and continue over 6 per-lane variables, written as an AST and compiled to PTX by
  `kernels.T6Compiler`. A generated candidate is kept only if its lanes take different paths in at least half
  of the probe warps, and all 20 diverge in every probe warp. Each program runs 2048 threads (half with random
  inputs, half with lane-structured inputs). Every lane's v0..v5 and a post-reconvergence ballot
  (`bar.warp.sync` plus a full-mask `vote.ballot`) are compared with a per-thread Python interpreter, which is
  implemented a second time, independently, in `check_results.py`.
* **T7 special registers.** 13 launch configurations with odd 3D grids and blocks (3x5x7 x 5x7x3,
  5x3x2 x 31x1x33, 1x2x65 x 3x3x3, 70000x1x1, 1x1x1000, 2x2x2 x 32x32x1, ...), about 133K threads in all.
  Every thread stores tid, ntid, ctaid, nctaid, laneid, warpid, smid and nsmid/nwarpid in the slot given by
  its own linearisation. Every slot must be filled exactly once, by the thread whose (ctaid, tid)
  linearises to it (the bijection check). ntid and nctaid must be correct, laneid must equal linear tid % 32,
  and %smid must be uniform within each CTA. The records are also compared with the m1 oracles
  `gpu_mm_grid_thread_linear`, `_lane` and `_warp`.

## Safety (no hang, < 10 GPU-minutes, < 1 GB)
* There are no divergent barriers. Barrier roles are per warp, and the thread counts are consistent
  (128 + 128 = 256 on each phase). Warp collectives use a membermask equal to the lanes that execute them,
  plus already-exited lanes in T2 part B, which PTX defines as non-blocking.
* Every loop has a fixed bound: T3 rounds and iterations, the T4 spinlock (2^18 tries, after which the thread
  records a timeout and stops), the T5 soft barrier (4096 polls, timeouts counted) and stress loop (512
  iterations), and the T6 per-loop guards (at most 16).
* The interpreter raises `divergent barrier` when a partial warp reaches bar.sync or bar.arrive, raises
  `Deadlock` when no thread can progress, and raises on any out-of-bounds or misaligned access, any
  uninitialised register, and any collective by a lane outside its membermask. All kernels ran under it
  without any of these errors (selftest stage B).
* On the host, every test runs in its own worker process with a hard timeout. Killing a worker destroys its
  CUDA context. Each launch is polled with a deadline (30 s; 10 s for T5; 60 s for the T4 lock). Per-test
  timeouts are clipped to a 9-minute global budget for the GPU phase, and an outer `timeout 900` wraps the
  command. An INFO/smoke kernel runs first, and the run aborts if it fails.
* Device memory peaks at about 15 MB (T1). With ptxas 12.8 every kernel uses at most 25 registers (ptxas
  receipt), so the T5 CTAs (4 x 256 threads per SM) are all co-resident on an idle GPU.

## GPU window: commands
Run these on the GTX 1650 (Vast 67907896, python `/usr/bin/python3`) or on the GTX 1660 SUPER (Vast 59491631,
python `/opt/conda/bin/python3`). Each command is one SG call; `<...>` marks a value returned by the previous step.
1. geth: the current bundle is `bundle/m7_silicon_bundle_b9b5585c779e.tar.gz`
   (sha256 `b9b5585c779ed47d3b05e38089f1cebe201d70646ba0fc2c3ec4ef7348243097`; rebuild with
   `python3 -I make_bundle.py` if any file changes). Call SG
   `file_export(server=geth, path=/mnt/geth-vol1/cc-gpu-machine-model-20261227/silicon/bundle/m7_silicon_bundle_b9b5585c779e.tar.gz)`
   to get `<URL1>`.
2. GPU host: `mkdir -p /tmp/cc-gpu-mm-silicon && cd /tmp/cc-gpu-mm-silicon && curl -fsSL -o bundle.tgz '<URL1>' && echo 'b9b5585c779ed47d3b05e38089f1cebe201d70646ba0fc2c3ec4ef7348243097  bundle.tgz' | sha256sum -c - && mkdir -p b && tar xzf bundle.tgz -C b && cd b && sha256sum -c MANIFEST.sha256`
3. GPU host (pre-check that the GPU is idle): `nvidia-smi --query-gpu=name,driver_version,compute_cap,memory.used,utilization.gpu --format=csv; nvidia-smi --query-compute-apps=pid,process_name,used_memory --format=csv`
4. GPU host (the run): `cd /tmp/cc-gpu-mm-silicon/b && nohup timeout 900 /usr/bin/python3 -I -B run_gpu.py --root /tmp/cc-gpu-mm-silicon/results > /tmp/cc-gpu-mm-silicon/run.log 2>&1 &`
5. GPU host (poll until `[m7] all requested tests completed` appears): `tail -n 15 /tmp/cc-gpu-mm-silicon/run.log`
   The second-to-last line prints `<run_dir>/transfer.tar.xz`, its size and its sha256.
6. Copy back: call SG `file_export(instance_id=<id>, path=<run_dir>/transfer.tar.xz)` to get `<URL2>`. Then on
   geth: `mkdir -p /mnt/geth-vol1/cc-gpu-machine-model-20261227/silicon/results && cd /mnt/geth-vol1/cc-gpu-machine-model-20261227/silicon/results && curl -fsSL -o <run_id>.transfer.tar.xz '<URL2>' && sha256sum <run_id>.transfer.tar.xz`
   Compare the sha256 with the one in step 5.
7. Check on geth: `python3 -I /mnt/geth-vol1/cc-gpu-machine-model-20261227/silicon/check_results.py /mnt/geth-vol1/cc-gpu-machine-model-20261227/silicon/results/<run_id>.transfer.tar.xz --out /mnt/geth-vol1/cc-gpu-machine-model-20261227/silicon/results/<run_id>.check_report.json`
   The exit status is 0 for PASS (or PASS_SUBSET when only some tests were requested), 1 for FAIL,
   2 for FINDINGS and 3 for an incomplete or integrity problem.

Fallback when `file_export` is unavailable: run `base64 -w 6000 <file> > <file>.b64` on the source host and
print one line per call with `sed -n '<k>p' <file>.b64`. On the destination, append each line with
`printf '%s\n' '<line>' >> <file>.b64`, then run `base64 -d <file>.b64 > <file>` and compare the sha256.
The bundle is about 57 KB, and the synthetic full-profile transfer is about 96 KB (real data is usually more
compressible).
Expected time (an estimate from kernel sizes, not yet measured on silicon): about 1-3 minutes for the GPU phase (JIT of 7 modules, about 2000 launches, mostly T5),
followed by 30-60 s of CPU-only offline SASS and packing. The GPU phase is hard-capped at 9 minutes.
The raw device outputs (`raw/*.bin.z`, a few MB) stay on the GPU host in `<run_dir>` for spot checks; any of
them can be fetched later with `file_export`.

## Receipts (every claim above points here)
* Environment probes of both GPU hosts (read-only; no CUDA context): `receipts/env_probe_20261227.txt`.
* All 7 PTX modules assemble for sm_75 with ptxas 12.8, with resource usage and SASS checks (litmus fences,
  acquire L1 invalidation, release barriers, barrier ids and counts, spinlock acquire/release):
  `receipts/ptxas_sm75_20261227T020914Z/ptxas_receipt.json` (SASS in `*.sass.txt` next to it).
* Checker acceptance and rejection, the interpreter end-to-end run, oracle cross-checks, and the ctypes path
  against the stub: `receipts/selftest_20261227T021903Z.json` (summary `receipts/selftest_20261227T021903Z.txt`).
* GPU bundle: `receipts/bundle_b9b5585c779e.txt`.
* Superseded: `receipts/selftest_20261227T020928Z.*`, `receipts/bundle_d8d5e3864868.txt` and
  `receipts/bundle_6decd4178f42.txt`, together with the bundles `c936f88975f6`, `d8d5e3864868` and `6decd4178f42`
  in `bundle/`, were produced by earlier versions of the same code. `scratch/` holds trial runs only.

## Open issues / limits
* No silicon result exists yet. The GPU run, the copy-back and `check_results.py` remain to be done.
* activemask on silicon may legitimately be a proper subset of the participating set. That is reported as
  WARN, not as a model failure.
* T5 depends on co-residency of the CTAs for its soft barrier. If another tenant occupies SMs (the 1660 SUPER
  had a 1.4 GB job at probe time), the soft-barrier timeouts are counted and reported, and the test still
  terminates.
* The driver JIT (driver 595 or 615) may compile the PTX differently from the ptxas 12.8 used on geth. The
  optional offline-SASS step records the host toolkit's ptxas output, which is still not the driver's own.
