# Silicon review: M7 run `20261227T022848Z_cuda_a36477304b98_9f6d86` (GTX 1650, driver 595.91.07)

Reviewer `cc-opus55-gpu-mm-sr`, 2026-12-27. All work is on geth in this folder; nothing outside it was changed.
No GPU was used.

## Answers in brief
1. **Does PASS mean what the README says? Yes, with caveats.**
   * **T1-T4, T6, T7.** I re-derived every test from the transferred data with code of my own (`tools/rederive.py`, output `out/rederive_run1.json`). Every result agrees with the checker. I found no data compared with itself, no vacuous check, no skipped lane or instance, no silently missing oracle call in this run, and the sample sizes are as claimed.
   * **T5.** Its PASS is also literally correct: every instance is well-formed and no observed outcome is forbidden by m6.
   * **Checker gaps.** I list them below. None of them changed this run's verdict, and I verified each by hand.
2. **Was the litmus part strong enough to be informative? No.** The run's own outcome histograms show that the roles of an instance seldom ran at the same time. An outcome that *requires* the threads to interleave appeared in:
   * 3.0-5.7% of the instances of the unfenced 2-thread tests;
   * 0.36% of WRC;
   * 22 of 229,376 IRIW instances (0.0096%).

   Published GPU testing finds weak MP/SB/LB on Nvidia chips only under tuned stress and many concurrent instances, and at low rates even then. **"0 weak outcomes" here is evidence that the test was too weak to tell, not evidence that Turing is stronger than the model.** The same applies to the forbidden outcomes: never seeing them says little, because the racing that would expose them almost never happened.
3. **A stronger variant (T5v2)** is built, validated offline and ready to run: `t5v2/bundle/t5v2_bundle_d7b93bae577e.tar.gz`. Commands are in section 5 and in `t5v2/README.md`.

## 1. Inputs verified
* The transfer `silicon/results/20261227T022848Z_cuda_a36477304b98_9f6d86.transfer.tar.xz` has sha256 `89a147fc…3b1`, as stated. It is extracted read-only into `run1/`.
* Checker verdict: `check_results.py` reports PASS. All 4 oracles were loaded. Provenance passes: the regenerated PTX equals the JIT-compiled PTX, the scripts match, and the integrity check is clean.
* The oracle `.so` files on disk have the sha256 in their `build_receipt.json` (`library_sha256`, status `passed`, `unproved_option_used: false`) for m1, m2, m5 and m6. I checked this by hand; the checker does not (defect D8).
* The m6 verdict table is tied to the axioms by its theorems (`verdict-complete`, `table-all-meaning`; `m6-memmodel/README.md`). The oracle comparisons are therefore against a derived model, not a hand-written table.

## 2. Task 1: does each PASS mean what it says?
Method: `python3 -I -B tools/rederive.py run1/<run> out/rederive_run1.json` (35 s).
* **Decoding.** It decodes all 122 transferred arrays and accepts each only if its sha256 equals both GPU-side records (`pack/index.json` and `tests/<T>.json`).
* **What it reuses.** silicon_ref is used only for the configuration generators, which are verified against launch-time sha256s, and for undoing the XOR codec.
* **What is written afresh.** The shfl rule, vote/match, the T3 hash (read off the PTX), the atomics, litmus parsing, SC and sequential enumeration, a third T6 interpreter and the grid linearisation.

| test | README claim | my independent re-derivation | verdict |
|---|---|---|---|
| T1 shfl | 4 x 32,896 warps = 4,210,688 lanes, (source lane, p) vs rule and m2 | 4,210,688 lanes, **0 mismatches**, 0 foreign values. m2 oracle sampled on 102,700 lanes: 0 disagreements, 256 distinct outputs; it rejects a deliberately wrong expectation (0/32). Lanes whose source is another lane: up 104,350, down 104,565, bfly 522,424, idx 476,035. The exhaustive (b, cval, segmask) sweep clamps 88% of up/down lanes, which is expected and not a defect. | means what it says |
| T2 vote/ballot/match | 2048 warps; activemask subset rule | 65,536 lanes, 48,837 participating, **0 mismatches**, with activemask == participating set on all 48,837 (stricter than the checker). Non-trivial cases: 16,306 ballots that are neither 0 nor the full set, 40,358 match.any proper subsets. | means what it says |
| T3 barriers | records == reference, device counters 0, identical over 3 launches | Producer/consumer checksums recomputed from the PTX hash: 0 bad threads in all 3 launches. Scan and totals recomputed. Named/loop device mismatch counters 0, no sentinel left, identical over launches. A stale read would raise the device counter and change the checksum, so the test is non-vacuous. | means what it says |
| T4 atomics | add/red totals, ticket permutation, linearisation, min/max, CAS winners, spinlock | All re-derived in all 3 launches. 16,384 adds, the tickets a permutation, a 2048-value chain linearisable, min/max finals, one CAS winner for each of 64 words. Lock: 8,192 and 2,048 acquisitions equal the counters, 0 violations, 0 timeouts, 2.3 M and 0.54 M CAS attempts (heavily contended, so non-vacuous). | means what it says |
| T5 litmus | 15 tests, 458,752 / 229,376 / 294,912 instances; FINDING if m6 forbids an observed outcome | Counts exact. **hist == sum of per_launch for all 15**, which the checker does not test (D3). Raw launch 0 reproduces per_launch[0]. 0 invalid instances, 0 non-SC outcomes, 0 forbidden outcomes. My own m6 calls agree with the catalogue. 0 barrier timeouts, and every testing thread finished in every launch. | literally true, **but not informative** (section 3) |
| T6 SIMT divergence | per-lane v0..v5 + ballot vs interpreter | 40,960 threads, **0 mismatches** against a third interpreter (mine). Every warp of all 20 programs diverges by branch trace (64/64 each). | means what it says |
| T7 special registers | 13 configs, ~133K threads, bijection | 133,149 threads. Every slot filled exactly once by the thread that linearises to it. laneid, ntid and nctaid correct; %smid uniform per CTA; counters correct. | means what it says |

**The XOR codec does not hide errors, but note what it implies.** For T1, T2, T3 and T6 the residual is 0: the transferred bodies are all zero, and the decoded arrays are exactly the geth-side predictor output. The link to silicon is the GPU-side SHA-256 of the raw device bytes:
* `run_gpu.py:434` hashes the `d2h` bytes;
* `run_gpu.py:761` re-verifies the hash before encoding;
* `check_results.py:383` compares the decoded bytes with it.

This is sound, and I repeated it for all 122 arrays. For these four tests, however, no device bit travels to geth: the evidence is "SHA-256(device bytes) == SHA-256(prediction)". The README should say so.

## 3. Task 2: litmus strength
**What timing data exists.** The run kept only per-launch kernel times. Each T5 launch took 7.42-7.58 ms and each test about 0.95 s; T5 used 38.3 s of a 46.2 s GPU phase. Launch arguments are recorded for only 2 of 128 launches (`run_gpu.py:635`, `record=(L < 2)`). Soft-barrier timeout counts are kept (all 0). There is no per-instance timing and no %clock, %globaltimer or skew data. The kernel time is dominated by the stress loop: 7,168 stress threads x 512 dependent random RMWs, about 235 MB of 32 B traffic per launch, roughly 31 GB/s. This is my inference, not a measurement. The instances themselves need only microseconds.

**Overlap measured from the outcomes.** An outcome that is SC but cannot be produced by running each thread's operations as one uninterrupted block, in any order, proves that the roles' operations overlapped in time (or were reordered). Its frequency is therefore a lower bound on how often an instance raced. For the unfenced tests it is the right yardstick, since weak outcomes need a similar overlap plus a reordering.

| test | instances | interleaved-SC instances | fraction | per launch (min-max) | 95% bound on weak rate per instance | 95% bound per interleaved instance |
|---|---|---|---|---|---|---|
| MP | 458,752 | 21,377 | 4.66% | 93-256 of 3,584 | 6.5e-6 | 1.4e-4 |
| SB | 458,752 | 13,680 | 2.98% | 59-156 | 6.5e-6 | 2.2e-4 |
| LB | 458,752 | 26,266 | 5.73% | 138-299 | 6.5e-6 | 1.1e-4 |
| CoRR | 458,752 | 14,400 | 3.14% | 65-175 | 6.5e-6 | 2.1e-4 |
| 2+2W | 458,752 | 17,100 | 3.73% | 65-187 | 6.5e-6 | 1.8e-4 |
| MP+rel+acq / MP+F.ar / MP+F.sc | 458,752 each | 80,229 / 96,240 / 94,802 | 17.5 / 21.0 / 20.7% | | | |
| SB+F.sc / SB+F.ar | 458,752 each | 86,249 / 85,330 | 18.8 / 18.6% | | | |
| LB+acq+rel | 458,752 | 129,737 | 28.3% | | | |
| WRC / WRC+rel+acq | 294,912 each | 1,067 / 7,947 | 0.36 / 2.70% | 1-23 / 34-90 of 2,304 | 1.0e-5 | 2.8e-3 / 3.8e-4 |
| IRIW / IRIW+F.sc | 229,376 each | **22** / 622 | **0.0096** / 0.27% | 0-2 / 0-13 of 1,792 | 1.3e-5 | **0.14** / 4.8e-3 |

* **MP's outcome mix.** The reader ran entirely before the writer in 54.3% of instances (r0 = r1 = 0) and entirely after it in 41.0%. They overlapped in only 4.7%. SB (48.6 / 48.4 / 3.0%) and LB are similar.
* **Fenced variants.** These have longer windows, because each MEMBAR waits hundreds of cycles, and interleave 4-6 times more often (17-28%). The roles' start times are therefore spread far wider than the unfenced litmus window.
* **IRIW and WRC.** These need three or four threads to overlap, and almost never did. Their results carry essentially no information.

**Why the M7 design spreads the roles** (from code and SASS):
* **Shared warps.** Testing slots are mapped to threads `(a*s + b) % 256` with a random odd `a` (`silicon_ref.py:604,613`). The 128 testing slots of a CTA are therefore scattered over all 8 warps. Most warps mix testing lanes, stress lanes and both roles. Under ITS, those paths are executed one after another.
* **Barrier compiled per warp.** The per-instance counter barrier is compiled inside a warp-wide `BSSY B1 … BSYNC B1` region (`receipts/ptxas_sm75_20261227T020914Z/T5.sass.txt:5417, 5421, 5433, 5469` for `t5_lit01`). A warp's testing lanes leave together, only after the slowest of its ~16 instances has arrived, plus a poll round trip.
* **Stress.** It is untargeted random traffic over 4 MB, 4x the 1 MB L2. There is no pre-stress, no variation of the x-y distance and no tuning.

**Published GPU litmus practice.** I checked these against the author-hosted texts of the papers; the numbers below are from those texts.
* **Alglave et al., ASPLOS 2015** (100k iterations per test). On a GTX Titan (Kepler), inter-CTA MP, SB and LB showed **0 weak outcomes without incantations**. With memory stress and thread randomisation (and, for SB, synchronisation) they showed thousands per 100k: MP about 4.3k, SB about 6.7k, LB about 2.2k. The paper reports weak behaviour on its Nvidia chips only in combination with incantations.
* **Sorensen & Donaldson, PLDI 2016.** Stress must be tuned per chip: a critical patch size (32 words on Kepler, 64 on Fermi), a minimum distance between the test locations (none on Titan below 32 words), and load/store sequences that mix loads and stores, spread over 2 patches. The tuning took about half a billion litmus executions. Tuned stress exposed errors in 55 of 70 chip × application combinations, against 13 for the best untuned method and 3 without stress.
* **Kirkham et al., OOPSLA 2020.** On an Nvidia Quadro P5000 (Pascal), MP, SB, LB, S, R and 2+2W showed relaxed outcomes only in tuned environments. Those environments used targeted stress lines and patterns, pre-stress, a software barrier, thread shuffling and randomised workgroup counts. Even the best rates were 8-111 per 10k. IRIW showed none in 10 M iterations. Most configurations show nothing, so one untuned configuration should be expected to see little.
* **Levine et al., MC Mutants, ASPLOS 2023.** On an **RTX 2080 (Turing)**, single-instance testing rarely exposed the weakened-synchronisation (MP/LB/SB-shaped) behaviours. Parallel testing with many concurrent instances did much better. Stress did not help on Nvidia.
* **Levine et al., GPUHarbor, 2023.** Nvidia devices, Kepler to Ampere including Turing, showed weak behaviours at relatively low rates under parallel testing with random stress: about 10.8 M in 125.3 G tests over the six tests. Some Nvidia devices showed none on some tests.

**Plainly: "0 weak outcomes" in this run is evidence that the test was too weak to tell, not evidence that Turing is stronger than the model.**
* Only 3-6% of the unfenced 2-thread instances raced at all, and IRIW and WRC almost never did.
* The run used none of the environment features that the literature found necessary on Nvidia chips: tuned or targeted stress, a location-distance sweep, pre-stress, and dense parallel instances.
* Where such features were used, rates were small enough (about 1e-4 to 1e-2 per instance) that a weak test can easily miss them.

**What the data does support is narrow.** Under these exact conditions, the 95% upper bound on a weak outcome *per interleaved instance* is 1.4e-4 for MP, 2.2e-4 for SB and 1.1e-4 for LB. This is conditional on the interleavings falling in the reorder window. It says nothing about other conditions. For IRIW and WRC, nothing useful.

## 4. Defects (ranked; none changes this run's PASS)
| id | severity | defect | evidence |
|---|---|---|---|
| D1 | should_fix | T5 is not informative about weak behaviour: the roles rarely raced. | Section 3 table (`out/rederive_run1.json`, from `run1/…/tests/T5.json`). |
| D2 | should_fix | The T5 design spreads role start times, and the README overstates its alignment ("A bounded soft start barrier (4096 polls) lines the roles up"). | `silicon/README.md:77-78`. Testing/stress lanes and both roles share warps: `silicon_ref.py:604,613`. Spin inside a warp-wide BSSY/BSYNC: `receipts/ptxas_sm75_20261227T020914Z/T5.sass.txt:5417-5469`. Untargeted 4 MB stress. |
| D3 | should_fix | `check_t5` takes verdicts from the GPU-side `hist`, but checks only that the per-launch histograms sum to N. It never checks `hist == sum(per_launch)`. | `check_results.py:780-784`. This holds in this run (my check, all 15 tests). |
| D4 | note | Only launch 0's raw records (1 of 128) are cross-checked on geth; the other 127 launches are GPU-host summaries. Only launch 0's placement is regenerated, no per-launch placement hash is recorded, and launch arguments are kept for 2 of 128 launches. | `check_results.py:792, 803-806`; `silicon_ref.py:105` (`t5_transfer_raw_launches=1`); `run_gpu.py:635`. |
| D5 | note | Soft-barrier timeouts are put in `info` only and never become WARN or FAIL. | `check_results.py:787-788` (0 in this run). |
| D6 | note | The m5 CAS oracle never yields a PASS row. If its symbol were missing, nothing would show while the add and max/min rows exist. The README says "(m5 cas)". | `check_results.py:728, 750`. All 4 m5 symbols are present here. |
| D7 | note | The .s32 atom.max/min are not compared with m5; only the u32 fold is. | `check_results.py:675`. |
| D8 | note | The checker records an oracle's sha256 and build status but does not compare the sha256 with `library_sha256` in the build receipt. | `check_results.py:82`. All 4 match (my check). |
| D9 | note | For T1, T2, T3 and T6 no device bits travel to geth (codec residual 0); the evidence is SHA-256 equality with the prediction. This is sound but not stated. | `pack/index.json` residuals; `run_gpu.py:434, 761`; `check_results.py:383`. |
| D10 | note | The README status lines are stale after the run. | `silicon/README.md:6` ("No kernel from this folder has run on a GPU yet"), `:159` ("No silicon result exists yet"). |

## 5. Task 3: T5v2, a stronger litmus variant (built, not run)
Folder `t5v2/`. Details and design table are in `t5v2/README.md`. It has the same outcome encoding (r0..r3, final x, final y) and the same rules, applied with check_results.py's own functions: an outcome m6 forbids is a FINDING, and an allowed outcome is fine, observed or not.

**Changes from M7 T5:**
* **Rounds per launch.** 32 rounds with fresh locations give 114,688 instances per launch for 2-thread tests (32x M7). That is 3.67 M per test (8x), 1.84 M for IRIW and 2.36 M for WRC.
* **Alignment.** A grid-wide arrival counter per round. The last warp publishes T_go = %globaltimer + 12 us, and every testing warp spins on %globaltimer until T_go. Every wait is bounded.
* **Skew scanning.** Per round class, a programmed per-warp delay of 0, 0-63, 0-255 or 0-1023 cycles.
* **Warps.** Every testing warp runs one role for 32 instances (warp-pair placement), with no stress lanes and no mixed roles.
* **Placement.** `xcta`, with roles in distinct CTAs and %smid recorded so same-SM pairs can be separated, alternates with `intra`, with roles in different warps of one CTA, which is the same SM.
* **x-y distance.** 32, 64, 128 or 256 words, after Sorensen & Donaldson's critical distance.
* **Stress.** Per launch: random 4 MB RMW; targeted lines (2-16 lines, stride 128 B-1 KB, ld/st pattern); same-line stress on the unused sectors of the current round's x/y lines; or none. Pre-stress by the testing warps in about half the launches. The 32 launches cover every placement × stress × distance combination once.
* **Per-instance timing.** Per role: the %globaltimer value at release, %clock at release, cycles to the first litmus op, the op duration, %smid and flags. The checker reports aligned, same-SM and overlap fractions, skew quantiles by outcome class, and the interleaved fraction by placement, stress, distance, pre-stress and delay class.
* **Checker.** Additional checks: every launch's placement is regenerated against its recorded sha256, along with its invariants; test histogram == sum of launches == sum of delay classes; K x N instances per launch; every testing and stress thread finished; raw keys and timing reproduce the records for the transferred launches; timeouts are WARN. Exit codes are as in M7.

**Safety:**
* There is no CTA barrier and no warp collective at all, and every control decision of a testing warp is uniform across its lanes.
* All loops are bounded. Launch deadline 10 s; launches stop at 120 s; the worker is killed at 140 s; the command runs under `timeout 175`.
* Device memory is at most about 250 MB.
* Each run creates a new results folder.

**Validation on geth (no GPU):**
* **ptxas 12.8** (`t5v2/receipts/ptxas_20261227T032922Z/`): all 16 kernels assemble, with ≤ 34 registers, no spills, no stack, 0 barriers and no BAR/WARPSYNC. The SASS shows `STRONG.GPU` accesses, MEMBAR.SC.GPU / CCTL.IVALL / MEMBAR.ALL.GPU where required, the timer reads, and program order kept within each role.
* **Interpreter** (patched copy `t5v2/ptx_interp_v2.py`, diff in `ptx_interp_v2.diff`). The extracted final bundle ran all 15 tests at reduced size, covering both placements, all 4 stress modes, both mini distances and pre-stress on and off. There was no deadlock, out-of-bounds access or uninitialised register. The checker gave PASS (`t5v2/selftest_runs/bundle_test_d7b93bae577e/`).
* **Self-test** (`t5v2/receipts/selftest_t5v2_bundle_d7b93bae577e.json`): 16/16 cases give the expected verdict.
  * FINDINGS for an injected forbidden outcome, also through the catalogue fallback.
  * PASS for an injected allowed weak outcome.
  * FAIL for histogram, instance-count, configuration, placement-sha, thread-count and invalid-register tampering.
  * INCOMPLETE for corrupt or missing raw data and for an incomplete worker.
  * WARN for timeouts.
* **CUDA ctypes path** against M7's stub libcuda: the module is accepted and the parameters are marshalled correctly. As expected, the stub executes no kernel, so the worker reports error and the checker exits 3.

**Bundle:** `t5v2/bundle/t5v2_bundle_d7b93bae577e.tar.gz`, 79,978 bytes, sha256 `d7b93bae577e5a03127f9dc64e9cc46ac9bdb38a0b0846f173ca0daae4d5fbe1`. The bundles `fdf2978d9285` and `dea9dddbcfe4` in the same folder are superseded. Expected run time is about 1.5 min, hard-capped under 3 min.

**Commands for the GTX 1650 (Vast 67907896, `/usr/bin/python3`):**
1. geth: SG `file_export(server=geth, path=/mnt/geth-vol1/cc-gpu-machine-model-20261227/silicon-review/t5v2/bundle/t5v2_bundle_d7b93bae577e.tar.gz)` gives `<URL1>`.
2. GPU host: `mkdir -p /tmp/cc-gpu-mm-t5v2 && cd /tmp/cc-gpu-mm-t5v2 && curl -fsSL -o t5v2_d7b93bae577e.tgz '<URL1>' && echo 'd7b93bae577e5a03127f9dc64e9cc46ac9bdb38a0b0846f173ca0daae4d5fbe1  t5v2_d7b93bae577e.tgz' | sha256sum -c - && mkdir -p b_d7b93bae577e && tar xzf t5v2_d7b93bae577e.tgz -C b_d7b93bae577e && cd b_d7b93bae577e && sha256sum -c MANIFEST.sha256`
3. GPU host (check the GPU is idle): `nvidia-smi --query-gpu=name,driver_version,compute_cap,memory.used,utilization.gpu --format=csv; nvidia-smi --query-compute-apps=pid,process_name,used_memory --format=csv`
4. GPU host: `cd /tmp/cc-gpu-mm-t5v2/b_d7b93bae577e && nohup timeout 175 /usr/bin/python3 -I -B run_t5v2.py --root /tmp/cc-gpu-mm-t5v2/results > /tmp/cc-gpu-mm-t5v2/run_$(date -u +%Y%m%dT%H%M%SZ).log 2>&1 &`
5. GPU host, poll until `[t5v2] done:` appears: `tail -n 6 $(ls -t /tmp/cc-gpu-mm-t5v2/run_*.log | head -1)`. The line before it gives `<run_dir>/transfer.tar.xz`, its size and its sha256.
6. Copy back: SG `file_export(instance_id=67907896, path=<run_dir>/transfer.tar.xz)` gives `<URL2>`. Then on geth: `mkdir -p /mnt/geth-vol1/cc-gpu-machine-model-20261227/silicon-review/t5v2/results && cd /mnt/geth-vol1/cc-gpu-machine-model-20261227/silicon-review/t5v2/results && curl -fsSL -o <run_id>.transfer.tar.xz '<URL2>' && sha256sum <run_id>.transfer.tar.xz`. The sha256 must equal the one from step 5.
7. Check on geth: `python3 -I -B /mnt/geth-vol1/cc-gpu-machine-model-20261227/silicon-review/t5v2/check_t5v2.py /mnt/geth-vol1/cc-gpu-machine-model-20261227/silicon-review/t5v2/results/<run_id>.transfer.tar.xz --out /mnt/geth-vol1/cc-gpu-machine-model-20261227/silicon-review/t5v2/results/<run_id>.check_report.json`. Exit codes: 0 PASS, 1 FAIL, 2 FINDINGS, 3 incomplete or integrity problem.

**How to read the T5v2 result.**
* An observed outcome that m6 forbids is a FINDING.
* If no weak outcome appears again, look at `interleaved_fraction` and the timing sections. "0 weak" becomes informative only if the interleaved fraction is large, the aligned skews cluster near 0 and the overlap fraction is high.

## 6. Limits of this review
* No GPU was used. The T5v2 run time is estimated from geth timings, and the go-word latency under stress and the behaviour of %globaltimer on this GPU are unmeasured. %globaltimer reportedly has 32 ns units but updates only about every microsecond by default. The design records late arrivals, timeouts and aligned fractions, so a GPU run will show both.
* The SASS checked was produced by geth's ptxas 12.8; the driver JIT may produce different SASS.
* The interpreter is not a hardware model. Its memory is SC and its timers are fake; it validates logic, bounds and the pipeline only.
* The literature figures come from the author-hosted text versions of the papers (tyler-utah.github.io), read through a summariser; check them against the PDFs before quoting. Sorensen & Donaldson's tuning results are for Fermi, Kepler and Maxwell, not Turing.
* The rule-of-three bounds treat instances as independent, which within a launch they are not. They are indicative only.

## 7. Files (all in this folder)
* `REVIEW.md`: this file.
* `run1/20261227T022848Z_cuda_a36477304b98_9f6d86/`: the extracted transfer.
* `tools/rederive.py` and `out/rederive_run1.json`: the independent re-derivation of T1-T7. `tools/make_interp_v2.py` derives the patched interpreter.
* `t5v2/`:
  * code: `run_t5v2.py`, `t5v2_ref.py`, `t5v2_kernels.py`, `check_t5v2.py`, `selftest_t5v2.py`, `validate_t5v2_ptx.py`, `make_bundle_t5v2.py`, `ptx_interp_v2.py` (+ `.diff`), `README.md`;
  * byte-identical copies of the M7 files `silicon_ref.py`, `kernels.py`, `run_gpu.py`, `check_results.py` and `ptx_interp.py`;
  * `bundle/`, `receipts/` and `selftest_runs/`.
* `scratch/ptx1/`: the first ptxas trial.
