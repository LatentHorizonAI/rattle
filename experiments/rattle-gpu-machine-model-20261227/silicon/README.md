# M7 silicon conformance harness (sm_75: GTX 1650 / GTX 1660 SUPER)

Part M7 of the cc-gpu-machine-model suite. It checks the PTX/SIMT machine model of modules m1-m6 against
real Turing (sm_75) silicon in short GPU windows.

## Status (2026-12-27)
There have been two GPU runs, both on the same GTX 1650: Vast 67907896, driver 595.91.07 (nvidia-smi before and after each run), CUDA driver API 13020, sm_75, 14 SMs, uuid `7f692e31…`.

| | run 1: full suite T1-T7 | run 2: T5v2, the reviewer's stronger litmus test |
|---|---|---|
| lease | Lca75cd0fd5 | L6fb12feb6f |
| run id | `20261227T022848Z_cuda_a36477304b98_9f6d86` | `20261227T033917Z_t5v2_cuda_a36477304b98_736d23` |
| time (UTC) | 02:28:48-02:29:38; GPU phase 46.2 s | 03:39:17-03:39:47; GPU phase 30.0 s |
| bundle | `bundle/m7_silicon_bundle_b9b5585c779e.tar.gz`, sha256 `b9b5585c779ed47d3b05e38089f1cebe201d70646ba0fc2c3ec4ef7348243097` | `../silicon-review/t5v2/bundle/t5v2_bundle_d7b93bae577e.tar.gz`, sha256 `d7b93bae577e5a03127f9dc64e9cc46ac9bdb38a0b0846f173ca0daae4d5fbe1` |
| transfer | `results/<run1>.transfer.tar.xz`, sha256 `89a147fc9275dbb92c4feed383ab2fecd851279ef816ab4512358d63c97963b1` | `../silicon-review/t5v2/results/<run2>.transfer.tar.xz`, sha256 `d347f849e9450449429c3b3dde6b6f692857ed0890030ba93d274766d7a2a328` |
| check | checker v1: `results/<run1>.check_report.json` (sha256 `aed00b44239650c16accd59118b4453740ca6b8735e8555f8a83485df4ee474b`), **PASS**. Re-checked with checker v2: `results/<run1>.check_report_v2.json` (sha256 `f4831998e278bb1c0e46e394b981678eee87911e1a540f29256b20e81219494e`, stdout `results/check_stdout_v2.txt`), **PASS**, exit 0 | `check_t5v2.py`: `../silicon-review/t5v2/results/<run2>.check_report.json` (sha256 `f20342815cef9cc4b14e84c2b011343cc2977fa67fbd24e526db67c2d11323a7`), **PASS**, 90/90 checks |
| meaning | T1-T4, T6 and T7 mean what they say. T5 is literally correct but uninformative: the roles rarely raced. | Weak outcomes allowed by m6 were seen (MP 3, SB 3, LB 1), and no forbidden outcome. SC would be unsound for this chip. |

**Checker version.** `check_results.py` is now version 2 (sha256 `18f32a12d470689f21a47fa49b3be9aba896b11264bd702b89590d9a83bdafcb`). It fixes the checker gaps found by the review (see below). Version 1, the exact bytes that produced run 1's first report and that shipped in bundle b9b5585c779e, is kept as `check_results_v1.py` (sha256 `c916fab20cc58d2ded627d113316bbf1c79298dfc9de3750e57ce444e3e812a2`, equal to the sha256 recorded in run 1's `run_meta.json`).

**What the v2 re-check of run 1 shows** (receipt `receipts/v2/recheck_run1_20261227T041926Z.json`):
* All 277 rows of the v1 report are present with the same status.
* 40 rows are new:
  * 30 T5 rows PASS: aggregate histogram == sum of the per-launch histograms, and no soft-barrier timeouts, for each of the 15 tests;
  * the m5 CAS oracle row PASS: 192 words, 49,536 oracle calls;
  * 8 oracle-binding rows PASS;
  * the m5 .s32 row NOT_CHECKED, because m5 exports no .s32 functions.

**Selftest.** `selftest.py` v2 (`receipts/v2/selftest_20261227T041116Z.json`) ran 65 cases with 0 not ok in 346 s: the 55 cases of v1 plus 10 for the new checks. The v1 selftest is `selftest_v1.py`, and its receipts in `receipts/` are unchanged.

## Results
| test | what is compared | size (run 1) | result |
|---|---|---|---|
| T1 shfl.sync up/down/bfly/idx | (source lane, p) of every lane against the SHFL_SPEC reference and the m2 oracle `gpu_mm_warp_shfl_src` | 4 x 32,896 warps = 4,210,688 lanes | PASS, 0 mismatches; m2 == reference == silicon on every lane |
| T2 vote / ballot / match / activemask | every lane's 8-word record against the definitions over the participating set; m2 `gpu_mm_warp_ballot` | 2,048 warps, 65,536 lanes (48,837 participating) | PASS, 0 mismatches; activemask == the participating set on all 48,837 lanes (no WARN) |
| T3 bar.sync / bar.arrive | records against the reference, device mismatch counters, checksums, identical over 3 launches | 4 kernels (5 configurations) x 3 launches | PASS, 22/22 checks |
| T4 atomics | add/red totals, ticket permutation, linearisation chain, max/min finals and returned values, CAS winners, spinlock | 3 launches: 16,384 adds; a 2,048-value chain; 4,096 max/min; 64 words x 256 CAS contenders; 8,192 + 2,048 lock acquisitions (2.27 M and 0.54 M CAS attempts) | PASS, 31/31 checks; 0 lock violations, 0 timeouts. m5 rows PASS for add, .u32 max/min and (v2) CAS; the .s32 row is NOT_CHECKED |
| T5 litmus, 15 tests | every outcome code against m6 `gpu_mm_memmodel_allowed`; well-formedness; SC enumeration | 128 launches: 458,752 instances per 2-thread test, 229,376 IRIW, 294,912 WRC | PASS: 0 invalid, 0 non-SC, 0 forbidden, 0 soft-barrier timeouts. **Not informative about weak behaviour** (see the litmus table) |
| T6 SIMT divergence | per-lane v0..v5 and the post-reconvergence ballot against a per-thread interpreter | 20 programs, 40,960 threads | PASS, 0 bad threads |
| T7 special registers | slot bijection, ntid/nctaid, laneid, %smid uniform per CTA; m1 linear/lane/warp | 13 configurations, 133,149 threads | PASS |
| provenance | regenerated PTX == JIT-compiled PTX; scripts; transfer integrity; (v2) oracle binding | 7 modules, 122 transferred arrays | PASS; all 4 oracles bound to their build receipts |
| **T5v2 litmus, 15 tests (run 2)** | the same rules as T5, applied by `../silicon-review/t5v2/check_t5v2.py` | 32 launches x 32 rounds: 3,670,016 instances per 2-thread test, 1,835,008 IRIW, 2,097,152 WRC (48.2 M in all) | PASS. Weak outcomes observed, all allowed by m6: MP 3, SB 3, LB 1. 0 forbidden, 0 invalid |

**Litmus, run 1 against run 2.**
* *Interleaved* means an outcome that is SC but not reachable by running whole threads one after another. Its frequency is a lower bound on how often the roles raced.
* Run 1's interleaved fractions are the reviewer's re-derivation (`../silicon-review/REVIEW.md`, section 3). Run 2's come from `check_t5v2.py`, confirmed by `../silicon-review/t5v2/notes/analyze_run2_weak.py`.
* The bound is the one-sided 95% upper bound per interleaved instance (−ln 0.05 / n), given for forbidden outcomes and for unobserved allowed ones. It treats instances as independent, so it is indicative only.

| test | m6 on the weak outcome | run 1: weak / interleaved | run 2: weak / interleaved | run 2: 95% bound per interleaved instance |
|---|---|---|---|---|
| MP | allowed | 0 / 4.66% | **3** / 22.4% | (observed: 3.7e-6, 95% CI 7.5e-7 – 1.1e-5) |
| MP+rel+acq | forbidden | 0 / 17.5% | 0 / 87.1% | 9.4e-7 |
| MP+F.ar | forbidden | 0 / 21.0% | 0 / 90.3% | 9.0e-7 |
| MP+F.sc | forbidden | 0 / 20.7% | 0 / 90.5% | 9.0e-7 |
| SB | allowed | 0 / 2.98% | **3** / 21.9% | (observed: 3.7e-6, 7.7e-7 – 1.1e-5) |
| SB+F.sc | forbidden | 0 / 18.8% | 0 / 87.4% | 9.3e-7 |
| SB+F.ar | allowed | 0 / 18.6% | 0 / 87.1% | 9.4e-7 |
| LB | allowed | 0 / 5.73% | **1** / 36.7% | (observed: 7.4e-7, 1.9e-8 – 4.1e-6) |
| LB+acq+rel | forbidden | 0 / 28.3% | 0 / 98.6% | 8.3e-7 |
| CoRR | forbidden | 0 / 3.14% | 0 / 11.5% | 7.1e-6 |
| 2+2W | allowed | 0 / 3.73% | 0 / 23.9% | 3.4e-6 |
| IRIW | allowed | 0 / 0.0096% | 0 / 5.0% | 3.3e-5 |
| IRIW+F.sc | forbidden | 0 / 0.27% | 0 / 26.6% | 6.1e-6 |
| WRC+rel+acq | forbidden | 0 / 2.70% | 0 / 28.4% | 5.0e-6 |
| WRC | allowed | 0 / 0.36% | 0 / 5.2% | 2.7e-5 |

**Where the 7 weak outcomes came from.** All 7 come from launches 2 and 22 of run 2. Both use xcta placement (the roles in distinct CTAs) and an x-y distance of 64 words.
* Launch 2 used targeted stress, with 8 pre-stress iterations. It produced MP 2, SB 3 and LB 1.
* Launch 22 used no stress at all. It produced MP 1.
* The outcomes fell in delay class 3 (0-1023 cycles), except two SB outcomes in class 2 (0-255 cycles).
* None came from the intra (same-SM) placement, although it raced more often (for MP and SB about twice as often).

Why they are not artifacts, what they mean for the model, the rates, and what remains untested are in `../silicon-review/t5v2/notes/run2_weak_outcomes.md`. In short:
* the register and final values are well formed;
* every location is fresh;
* the placements regenerate to their recorded sha256s;
* the device counters are clean;
* a PTX audit shows that no stress pattern ever touches an x or y word;
* the no-stress launch 22 still produced one.

## The reviewer's findings and what was done
The review is `../silicon-review/REVIEW.md`. Its verdict: T1-T4, T6 and T7 PASS mean what they say; T5 in run 1 was too weak to tell.

| id | finding | what was done |
|---|---|---|
| D1 | T5 did not inform about weak behaviour: the roles rarely raced (3-6% interleaved in the unfenced 2-thread tests). | Addressed by run 2 (T5v2, the reviewer's design). Unfenced 2-thread tests interleaved 22-37% (CoRR 11.5%), and the fenced or release/acquire 2-thread tests 87-99% (IRIW+F.sc and WRC+rel+acq 27-28%). Allowed weak outcomes were observed. Run 1's T5 PASS stands, but says nothing about weak behaviour. |
| D2 | The README overstated T5's alignment ("lines the roles up"). | Corrected in the T5 test description below. |
| D3 | `check_t5` never checked hist == sum(per_launch). | **Fixed** in v2 (one row per test). Selftest C36 moves one instance between two keys of the aggregate only; v1 accepted that, v2 rejects it. Run 1: the equality holds for all 15 tests. |
| D4 | Only launch 0 of 128 is cross-checked against raw records. No per-launch placement hash; launch arguments kept for 2 of 128 launches. | **Documented limit**: not fixable for run 1 on geth. Launches 1-3 kept their raw records only on the GPU host, and launches 4-127 never saved any. T5v2 records every launch's placement sha256, and its checker regenerates all of them. |
| D5 | Soft-barrier timeouts never became WARN. | **Fixed**: one row per test, PASS at 0 timeouts and WARN otherwise (selftest C37). Run 1: 0 timeouts. |
| D6 | The m5 CAS oracle never produced a PASS row, and a missing symbol was silent. | **Fixed.** The CAS row folds every contender's CAS through `gpu_mm_atomics_cas` (winner first, from 0) and must reproduce each word's final value and every returned old value: PASS or FAIL. A required symbol missing from a *loaded* oracle is ERROR, both in the test row and in a provenance row, giving INCOMPLETE_OR_INTEGRITY_ERROR (exit 3). An unbuilt oracle is still NOT_CHECKED. Selftest: a wrong CAS oracle gives FAIL; a removed CAS symbol gives ERROR. Run 1: PASS. |
| D7 | The .s32 atom.max/min were not compared with m5. | The m5 oracle exports no .s32 functions: it models the .u32 forms only (`m5-atomics/README.md`). v2 compares .s32 whenever an oracle exports `gpu_mm_atomics_max_s32` and `_min_s32`; otherwise a NOT_CHECKED row says why. Run 1: NOT_CHECKED. The selftest exercises both branches: a correct .s32 pair passes, and an unsigned max posing as .s32 fails. **Open:** an .s32 model in m5. |
| D8 | The oracle .so was not bound to its build receipt. | **Fixed**: binding rows per oracle check sha256(.so) == `library_sha256`, status `passed` and `unproved_option_used` false; anything else is ERROR. A present but unloadable oracle is also ERROR. The selftest covers a receipt with a wrong `library_sha256` and a missing receipt. Run 1: all 4 bound (m1 `628de1d8…`, m2 `a9d5f0c1…`, m5 `17248284…`, m6 `53db2fab…`). |
| D9 | The zero-residual codec semantics was undocumented. | Documented in the next section. |
| D10 | The README status lines were stale. | Fixed by this README. The pre-run README is kept as `README_v1.md`, whose line numbers the review cites. |

**Also new in v2 (provenance).** The checker never runs on the GPU host: `run_gpu.py` does not import it. A run made with the previous checker is therefore accepted only if that checker is preserved byte-identical as `check_results_v1.py`, and the report records it under `checker_superseded`. Any other mismatch is a WARN, as before (selftest C38). Everything else in the checker is unchanged; see the version-2 note in its docstring.

## What the transfer carries (the zero-residual codec)
**How arrays are packed.** Each raw device array goes into `transfer.tar.xz` in one of two ways:
* raw (xz);
* or, when `silicon_ref.predict` has a deterministic prediction for it, as xz(device bytes XOR prediction).

**How geth checks them.** geth recomputes the prediction from the run's profile and seed and XORs it back. It accepts the array only if the SHA-256 of the decoded bytes equals the SHA-256 that the GPU host computed from the bytes copied off the device:
* the hash is taken in `run_gpu.py` `save_raw` and re-verified in `pack` before encoding;
* geth compares it in `check_results.py` `Results.raw`.

**What actually travelled in run 1.**
* The residual was zero for all 48 predicted arrays of T1, T2, T3 and T6, and for the 13 T7 counter arrays: the transferred bodies are all zero bytes. **For those arrays no device bit travels to geth.**
* The 13 T7 record arrays had nonzero residuals: warpid, smid and the packed nsmid/nwarpid are hardware-dependent, so those bits travel.
* T4 (33 arrays) and launch 0 of each T5 test (15 arrays) were sent raw.

**What the evidence for zero-residual arrays rests on.** The evidence that the device produced exactly the predicted bytes is SHA-256(device bytes, computed on the GPU host) == SHA-256(prediction, computed on geth). That rests on three things:
1. the GPU-host hashing code, `run_gpu.py`, whose sha256 the provenance check binds to the file on geth;
2. the same predictor on both sides, `silicon_ref.py`, also bound by sha256;
3. the collision resistance of SHA-256.

**Why this is sound.** Any difference between silicon and the prediction would have produced a nonzero residual, and those exact bits would have travelled. The checker's independent references are then compared with the decoded arrays, which for these tests equal the prediction, so those checks also confirm the predictor against an independent implementation. The review repeated this for all 122 arrays.

## Scope
* **One device, one driver.**
  * Device: one GTX 1650 (14 SMs, 4 GB, Vast 67907896).
  * Driver: 595.91.07, with one driver JIT compile per module.
  * Both runs were on the same instance, about 70 minutes apart, with one seed each.
  * The GTX 1660 SUPER and every other part, driver and clock or thermal state are untested.
* **Sampled executions: evidence, never a proof.** A PASS means the model and the silicon agree on every tested input and every sampled execution. It is never a proof, and each oracle is proved only relative to its own theory.
* **Litmus results.**
  * Seeing no weak outcome does not show that the outcome is impossible.
  * Run 1's T5 was too weak to tell anything.
  * Run 2 observed weak outcomes that the model allows, which refutes SC as a model of this chip. It observed no forbidden outcome, but that cannot prove the forbidden outcomes impossible.
  * The tested space is .gpu scope, global memory, aligned 32-bit words, and relaxed/acquire/release/fence.acq_rel/fence.sc accesses only.
* **Harness tests are not evidence.** The PTX interpreter (`ptx_interp.py`), the synthetic results and the stub libcuda used by `selftest.py` only test the harness. They are **not** conformance evidence, and the checker labels such inputs as non-silicon.
* **What is tested.** NVIDIA's RTL is proprietary. What is tested is the PTX programming model as implemented by this hardware, driver JIT and driver.
  * The SASS that the driver JIT emits is not visible to us.
  * `validate_ptx.py` and the optional offline-SASS step record what the toolkit `ptxas` produces, for comparison.

## Files
| file | role |
|---|---|
| `run_gpu.py` | GPU-host runner: CUDA driver API via ctypes on `libcuda.so.1` (cuInit, cuDeviceGet, cuCtxCreate_v2, cuModuleLoadDataEx with JIT info/error logs, cuModuleGetFunction, cuMemAlloc/HtoD/DtoH/Memset, cuLaunchKernel, event polling). Uses the stdlib only (no numpy). Written for Python 3.8 or later; run with 3.12 on geth and on the GTX 1650. Writes a new results folder and the transfer pack. |
| `kernels.py` | PTX text of every kernel (`.version 7.5`, `.target sm_75`, `.address_size 64`), including the T5 litmus kernels generated from the catalogue and the T6 AST-to-PTX compiler. |
| `silicon_ref.py` | Deterministic configuration generators (a splitmix64 PRNG that does not depend on the Python version), profiles, and the codec predictor for the pack. |
| `check_results.py` | geth-side checker (version 2) with its own independent references plus the proved oracles through ctypes. |
| `check_results_v1.py` | Version 1 of the checker, byte-identical: it produced run 1's first report and shipped in bundle b9b5585c779e. |
| `selftest.py` | Shows that the checker accepts correct data and rejects every kind of corruption (stages A-D). Version 2 adds the cases for the v2 checks; `selftest_v1.py` is version 1. Run it with `--receipt-dir receipts/v2`. |
| `ptx_interp.py` | Interpreter for the PTX subset in use. For harness testing only. |
| `validate_ptx.py` | Offline `ptxas -arch=sm_75` and SASS check (no GPU). |
| `make_bundle.py` | Builds `bundle/m7_silicon_bundle_<sha12>.tar.gz` for the GPU host. |
| `stub/libcuda_stub.c` | Fake libcuda for `selftest.py` stage D. It is never used on a GPU host. |
| `litmus_catalogue.json` | Byte-identical copy of `shared/litmus_catalogue.json`. `make_bundle.py` and the checker verify this. |
| `v2_tools/` | `patch_check_results.py` and `patch_selftest.py` derive the v2 files from the v1 files by exact replacements, each asserted to occur once. `make_recheck_receipt.py` writes the re-check receipt. Trial outputs there (`trial_*`, `check_results_v2_draft1.py`) are working files, not evidence. |
| `README_v1.md` | The README as it was before the GPU runs. |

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
  and every returned value must be a prior value that does not exceed the final (m5 .u32 max/min fold; m5
  models the .u32 forms only, so the .s32 results are checked against the independent reference only and the
  report says so in a NOT_CHECKED oracle row).
  `atom.cas` on 64 words x 256 contenders: exactly one winner per word, and every other contender sees the
  winner. Every contender's CAS is folded through the m5 oracle `gpu_mm_atomics_cas` (winner first, from 0), and
  the fold must reproduce each word's final value and every returned old value (a PASS/FAIL row since checker v2).
  A CAS spinlock (`atom.acquire.gpu.cas` / `st.release.gpu`) protects a weak, non-atomic
  counter, run by lane 0 of 512 warps (16 acquisitions each) and by all 32 lanes of 16 warps (4 each; this
  exercises independent thread scheduling). Retries are bounded at 2^18 with nanosleep backoff. The counter
  must equal the number of acquisitions, there must be no mutual-exclusion violation (a volatile owner word)
  and the lock must be released. Timeouts are reported as WARN.
* **T5 litmus.** All 15 tests of `shared/litmus_catalogue.json`, inter-CTA, one generated kernel per test.
  Each launch runs 128 x floor(4*nSM/R) instances (3584 for 2-thread tests on the 14-SM GTX 1650), and each
  instance has its own x and y in separate 128-byte lines. The R roles of an instance are placed in R distinct
  CTAs at randomized (CTA, thread) slots, with a new placement on every launch. A bounded per-instance start
  barrier (4096 polls) was meant to line the roles up. **Run 1 shows it did not.**
  * The spin is compiled inside a warp-wide BSSY/BSYNC region.
  * Testing lanes, stress lanes and both roles share warps, so independent thread scheduling serialises them.
  * Only 3-6% of the unfenced 2-thread instances interleaved (`../silicon-review/REVIEW.md`, section 3).

  Stress threads (the other half of every CTA, plus the CTAs left over by
  the role layout) hammer a 4 MB scratch buffer with volatile loads and stores for 512 iterations. There are
  128 launches per test, and the outcome histogram is kept per launch. Since checker v2 the aggregate histogram
  must equal the sum of the per-launch histograms, and soft-barrier timeouts are a WARN. Verdicts come from the m6
  oracle `gpu_mm_memmodel_allowed(test, code)` for every code. The checker's own reference is an SC enumeration
  of the test plus the catalogue verdict for the named weak outcome. The stronger variant that replaced it for
  weak-behaviour questions is T5v2 (`../silicon-review/t5v2/`: grid-wide %globaltimer release, role-homogeneous
  warps, xcta and intra placements, x-y distances 32-256 words, targeted, same-line, random or no stress).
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

## GPU window: commands (as used for run 1)
**Rebuild the bundle first.** `check_results.py` has changed since bundle b9b5585c779e was built (the bundle carries
`check_results_v1.py`'s bytes; the checker is not executed on the GPU host, so run 1 is unaffected). Before a new GPU run:
* rebuild with `python3 -I make_bundle.py`, which writes only to `bundle/`;
* keep any new bundle receipt under `receipts/v2/`;
* add `-B` to the step-7 command, so that no `__pycache__` is written next to the checker.

The steps below are the record of run 1.

Run these on the GTX 1650 (Vast 67907896, python `/usr/bin/python3`) or on the GTX 1660 SUPER (Vast 59491631,
python `/opt/conda/bin/python3`). Each command is one SG call; `<...>` marks a value returned by the previous step.
1. geth: the bundle used for run 1 is `bundle/m7_silicon_bundle_b9b5585c779e.tar.gz`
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
   2 for FINDINGS and 3 for an incomplete or integrity problem (since v2 this includes an oracle that is not
   bound to its build receipt or that lacks a required symbol).

Fallback when `file_export` is unavailable: run `base64 -w 6000 <file> > <file>.b64` on the source host and
print one line per call with `sed -n '<k>p' <file>.b64`. On the destination, append each line with
`printf '%s\n' '<line>' >> <file>.b64`, then run `base64 -d <file>.b64 > <file>` and compare the sha256.
The bundle is about 57 KB; run 1's transfer was 184,684 bytes.

**Measured on run 1:** 46.2 s for the GPU phase (estimated beforehand at 1-3 minutes) and 49.9 s in all. The raw
device outputs (`raw/*.bin.z`) stayed on the GPU host in `<run_dir>`, and any of them could be fetched with
`file_export` while the instance exists.

## Receipts (every claim above points here)
* **Environment** probes of both GPU hosts (read-only; no CUDA context): `receipts/env_probe_20261227.txt`.
* **ptxas:** all 7 PTX modules assemble for sm_75 with ptxas 12.8, with resource usage and SASS checks (litmus fences,
  acquire L1 invalidation, release barriers, barrier ids and counts, spinlock acquire/release). Receipt:
  `receipts/ptxas_sm75_20261227T020914Z/ptxas_receipt.json`, with the SASS in `*.sass.txt` next to it.
* **v1 selftest** (checker acceptance and rejection, the interpreter end-to-end run, oracle cross-checks, the ctypes
  path against the stub): `receipts/selftest_20261227T021903Z.json` (summary `receipts/selftest_20261227T021903Z.txt`).
* **v2 selftest**, 65 cases including the 10 new ones: `receipts/v2/selftest_20261227T041116Z.json` (summary `.txt`).
  Its working folder is `selftest_runs/20261227T041116Z/`.
* **GPU bundle** of run 1: `receipts/bundle_b9b5585c779e.txt`.
* **Run 1:** `results/` holds the transfer, the v1 report with `check_stdout.txt`, and the v2 report with
  `check_stdout_v2.txt`. The v2 re-check receipt (sha256s, row-by-row comparison of v1 and v2, oracle binding) is
  `receipts/v2/recheck_run1_20261227T041926Z.json`.
* **Run 2:** `../silicon-review/t5v2/results/` holds the transfer, the report, `check_r2_stdout.txt` and the extracted
  copy. The analysis is in `../silicon-review/t5v2/notes/` (`run2_weak_outcomes.md`, `analyze_run2_weak.py`,
  `run2_weak_outcomes_v2.json`).
* **Review:** `../silicon-review/REVIEW.md` and `../silicon-review/out/rederive_run1.json`.
* **Superseded:** `receipts/selftest_20261227T020928Z.*`, `receipts/bundle_d8d5e3864868.txt` and
  `receipts/bundle_6decd4178f42.txt`, together with the bundles `c936f88975f6`, `d8d5e3864868` and `6decd4178f42`
  in `bundle/`, were produced by earlier versions of the same code. `scratch/` holds trial runs only.

## Open issues / limits
* **The 7 weak outcomes of run 2 are known only through the GPU-host histograms**, which are internally consistent.
  * Launches 2 and 22 were not raw-key launches, and the outcomes fell in untimed rounds, so their own raw records,
    SMs and skews are unknown.
  * A confirmatory run should keep raw keys for every launch, or concentrate on xcta placement at a 64-word distance.
  * The rate (7 events in 2 launches) and its dependence on placement and distance are not established.
* **Untested allowed outcomes.** The allowed weak outcomes of 2+2W, IRIW, WRC and SB+F.ar were not observed (interleaved
  fractions 23.9%, 5.0%, 5.2% and 87.1%). Whether m6 is more permissive than the hardware there is untested.
* **T5v2's timer release under random stress.** 89% of warp-rounds were late (the 12 us margin was too short there).
  Targeted and no-stress launches had none.
* **Run 1's T5 (D4).** Only launch 0's raw records were cross-checked on geth, and launch arguments are kept for 2
  of 128 launches. This cannot be fixed after the fact.
* **.s32 atom.max/min** have no model in m5: they are checked against the independent reference only.
* **activemask.** On silicon it may legitimately be a proper subset of the participating set; that is reported as
  WARN, not as a model failure. Run 1 saw no such case.
* **Co-residency.** T5 depends on co-residency of the CTAs for its soft barrier. If another tenant occupies SMs (the
  1660 SUPER had a 1.4 GB job at probe time), the soft-barrier timeouts are counted and, since v2, reported as WARN,
  and the test still terminates.
* **SASS.** The driver JIT (driver 595 or 615) may compile the PTX differently from the ptxas 12.8 used on geth. The
  optional offline-SASS step records the host toolkit's ptxas output, which is still not the driver's own.
