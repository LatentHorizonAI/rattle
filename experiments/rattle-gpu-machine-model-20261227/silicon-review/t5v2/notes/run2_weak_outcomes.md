# T5v2 run 2: the weak litmus outcomes, where they came from and what they mean

cc-opus55-gpu-mm-fs, 2026-12-27. Nothing here used a GPU. Every number below was re-derived from the GPU-side
records with my own code, `analyze_run2_weak.py` in this folder: its own litmus parser, its own SC and
whole-thread enumeration over full keys, outcome codes, key decoding, sums, Poisson bounds and a PTX audit. It does not
use `check_t5v2.py` or the `lit_*` functions of `check_results.py`. Output: `run2_weak_outcomes_v2.json`, stdout in
`analyze_run2_weak_v2.stdout.txt`. The first pass, `run2_weak_outcomes.json`, is superseded. A regex gap made its PTX
audit miss the litmus loads; every other number in it is the same.

## Inputs (each checked by sha256 against its reference)
* Run `20261227T033917Z_t5v2_cuda_a36477304b98_736d23`, from 03:39:17Z to 03:39:47Z. Worker 29.6 s, status `completed`.
  * Device: NVIDIA GeForce GTX 1650 (Vast 67907896, lease L6fb12feb6f), sm_75, 14 SMs.
  * Driver: 595.91.07 per nvidia-smi before and after the run; CUDA driver API 13020.
* `transfer.tar.xz` sha256: `d347f849e9450449429c3b3dde6b6f692857ed0890030ba93d274766d7a2a328`. Extracted copy: `results/run2_extract/`.
  * `tests/T5V2.json` sha256: `bebd19f32fcdc253da2d07fc93240624cdd11db1018d6e8b31f4a4eacea20760`.
  * `kernels/T5V2.ptx` sha256 `57be08c8036e632add0081f1c2a7970651e2dbe16478a03e82223a73a22bc49a`, equal to `run_meta.module_sha256`.
* `shared/litmus_catalogue.json` sha256 `8f3b2086…aeab3`, equal to the run's `catalogue_sha256`.
* The m6 oracle `gpu_mm_memmodel_proved.so` has sha256 `53db2fab…a9ad`. This equals `library_sha256` in its build receipt, which also records status `passed` and `unproved_option_used: false`.
* Reviewer's checker `check_t5v2.py`: verdict PASS, 90 of 90 checks PASS, no warnings.
  * My counts agree with its report for every test: instances, interleaved instances, codes and non-SC outcomes.

## 1. Where the weak outcomes came from
"Weak" means a well-formed outcome that no interleaving of the test's operations produces, so it is not SC. Run 2
saw seven of them, none in any other test.

| test | launch | placement | stress (this test's parameters) | x-y distance | pre-stress | delay class (programmed delay) | count | key r0 r1 r2 r3 x y | m6 |
|---|---|---|---|---|---|---|---|---|---|
| MP | 2 | xcta | targeted: 2 lines, stride 256 words, ld-st | 64 words | 8 iterations | 3 (0-1023 cycles) | 2 | 1 0 - - 1 1 | allowed |
| MP | 22 | xcta | none | 64 words | 0 | 3 (0-1023 cycles) | 1 | 1 0 - - 1 1 | allowed |
| SB | 2 | xcta | targeted: 4 lines, stride 64 words, ld-st | 64 words | 8 | 2 (0-255 cycles) | 2 | 0 0 - - 1 1 | allowed |
| SB | 2 | xcta | (same launch) | 64 words | 8 | 3 (0-1023 cycles) | 1 | 0 0 - - 1 1 | allowed |
| LB | 2 | xcta | targeted: 4 lines, stride 32 words, ld-st | 64 words | 8 | 3 (0-1023 cycles) | 1 | 1 1 - - 1 1 | allowed |

(`-` = register slot not used by the test, byte 0xFF.)

**A correction to the summary I was given.** It put all launch-2 outcomes in the top delay class. That holds for MP and LB. For SB, two of the three are in class 2 and one is in class 3.

**Launch 2's settings.** Placement, stress mode and distance follow a fixed schedule over L, so launch 2 is xcta / targeted / 64 words for every test. The targeted-stress parameters and the pre-stress count come from a per-test seed, so they differ between the tests (see the table).

**Rounds.** The delay class is round k mod 4: class 3 is rounds 3, 7, …, 31 and class 2 is rounds 2, 6, …, 30.
* Only rounds 0-3 of each launch are timed.
* None of the 7 weak keys appears in the timing summaries of rounds 0-3 (`timing_by_combo[...]['skew_by_key']`), so all 7 come from untimed rounds.
* Launches 2 and 22 are not among the raw-key launches (0 and 1). So there is no per-instance timing and no raw record of these 7 instances. They are known only through the GPU-host histograms, which are internally consistent: the test total equals the sum of the launches and the sum of the delay classes, and each launch holds K x N instances.

**Where they did not come from** (MP, SB and LB each had 1,835,008 instances per placement):
* **intra placement** (the two roles in different warps of one CTA, hence one SM): 0 weak. This is although intra raced more often than xcta: MP 29.1% against 15.7%, SB 27.8% against 15.9%, LB 41.8% against 31.7%.
* **Random-scratch or same-line stress:** 0 weak.
* **x-y distances 32, 128 and 256 words:** 0 weak. All 7 are at 64 words.
  * Each placement x stress combination meets each distance exactly once.
  * The two launches that produced weak outcomes (2 = xcta/targeted, 22 = xcta/none) are exactly the two 64-word launches among the 8 xcta launches with targeted or no stress.
  * With 7 events in 2 launches, chosen after the fact among several factors, this is suggestive, not established.
* **The launch's interleaved fraction:** the weak launches race less than average (MP launch 2: 13.0%; test average 22.4%). The interleaved fraction measures how often the roles overlapped, and it does not predict where weak outcomes appear. The placement does.

**Launch context.** The figures below cover rounds 0-3 of the same launch, 14,336 timed instances each. The threads persist over all rounds and every round uses the same placement. So the CTA-to-SM mapping, and therefore the same-SM fraction, is the same for the untimed rounds.

| launch (test) | interleaved | aligned | litmus intervals overlap (of aligned) | both roles on one SM | mean litmus duration, role 0 / role 1 (cycles) | mean release to first op (cycles) |
|---|---|---|---|---|---|---|
| L2 (MP) | 13.0% of 114,688 | 55.1% | 76.5% | 4.5% | 6,437 / 14,345 | 375 |
| L22 (MP) | 13.0% | 52.0% | 71.7% | 3.6% | 2,847 / 8,840 | 361 |
| L2 (SB) | 14.3% | 49.8% | 100% | 8.9% | 12,552 / 13,263 | 326 |
| L2 (LB) | 23.8% | 51.6% | 100% | 5.4% | 9,963 / 11,505 | 351 |

**Same SM or not.** In these launches 91-96% of instances had their roles on different SMs. The SM of the 7 weak instances themselves is not known, because their instance index is not recorded (see above). Since the same-SM (intra) launches showed no weak outcome at all, the weak instances were most likely cross-SM, but that is an inference.

**Device counters** for launches 2 and 22 of MP, SB and LB:
* 0 go-word timeouts, 0 timer-spin timeouts and 0 late warp-rounds.
* All 7,168 testing threads and all 7,168 stressing threads finished.
* MP's launch 22 recorded 0 stress iterations and had pre-stress 0 (LB's launch 22 had pre-stress 8).

**The timer release under random stress.** Late warp-rounds were 0 for targeted and no stress and about 1.5% for same-line stress. Under random 4 MB stress they were 89%: the 12 us margin was too short there, so those rounds were not lined up by the timer. This does not affect launches 2 and 22.

## 2. Why these are not artifacts
1. **The values are well formed.**
   * Every weak key holds only values the test writes (0 or 1), 0xFF in the unused register slots, and final x = final y = 1.
   * Register bytes are set to 0xFF before every launch. Byte r is written only by the role that loads r (PTX audit: `st.global.u8 [%rd14+r]` appears only in that role's code). So a 0 is a loaded value, not an unwritten slot.
   * My well-formedness check over all 48,234,496 instances of the 15 tests: 0 invalid.
2. **Every location is fresh.**
   * Before every launch the host zeroes the whole location buffer (`memset32(loc, 0, K*N*bsz/4)`).
   * Each round uses its own instance blocks: x = loc + (k·N + i)·bsz and y = x + yoff. The x and y of an instance are therefore written only by that instance's own roles in that round.
   * The gather kernel reads x, y and the register word after the litmus kernel has finished (same stream).
   * A stale value from another round or launch is therefore impossible. In MP, r0 = 1 with r1 = 0 means the reader saw the writer's later store (y) but not its earlier store (x).
3. **The placements and counters are clean.**
   * For each of the three tests, in launch 2 and in launch 22 (MP), I regenerated the launch configuration and placement with `t5v2_ref.launch_cfg` and `assign`. Both equal the record, and the placement's sha256 equals the one recorded at launch time. Every instance has its two roles in two distinct CTAs.
   * `check_t5v2.py` also verified that warps are role-homogeneous, that every histogram sum holds and that every thread finished.
   * There were no timeouts and no late warps in these launches.
   * A late or timed-out warp would not make an outcome invalid anyway. It runs the same litmus code; alignment changes only how often the roles race.
4. **Nothing else touches x or y.**
   * I audited all 15 kernels in the run's own PTX mechanically: every memory instruction's address is traced back to its kernel parameter (`stress_audit_ptx` in the JSON).
   * The location buffer `p_loc` is used only by the roles' litmus operations (`st/ld .relaxed/.release/.acquire.gpu` on `%rd12` = x and `%rd13` = y) and by same-line stress (`SLINE`).
   * Random stress (`SBODY`), targeted stress (`STGT`) and pre-stress (`PRE`) address only `p_scratch`, a separate 4 MB allocation: `scratch + 4*((LCG>>8) & smask)` and `scratch + 4*((warp mod tn)*tstride + lane)`.
   * Same-line stress writes `loc + inst*bsz + (it&1)*yoff + 64 + 4*(lane&15)`, that is bytes 64-127 of the x line and of the y line, the unused 32-byte sectors.
   * I enumerated every distance used (32, 64, 128 and 256 words). None of these bytes is the x or y word of any instance: their offsets modulo bsz never fall in [0,4) or [yoff, yoff+4) (`line_stress_offsets`).
   * Launch 2 used targeted stress, which touches only scratch.
5. **Weak outcomes appear without stress.**
   * MP's launch 22 had stress `none` (0 stress iterations recorded on the device) and pre-stress 0. No thread other than the two roles touched any location word; only the arrival counter, go word and timer reads, in separate buffers, were active.
   * MP showed its weak outcome there anyway. The outcome does not need stress, so it cannot come from stress traffic aliasing x or y.
6. **The two derivations are independent.** `check_t5v2.py`, through `check_results`' `lit_*` functions, and my own code agree on every count: 3, 3 and 1 non-SC outcomes, and the same interleaved counts for all 15 tests.
7. **What the data cannot exclude.**
   * The 7 instances have no raw record (see section 1).
   * **The SASS offline.** In the SASS that ptxas 12.8 produces for these kernels on geth (`../receipts/ptxas_20261227T032922Z/T5V2.sass.txt`), each role of MP, SB and LB issues its two accesses in program order. I checked `t5v2_lit01`, `05` and `08`, mapping each address register through the byte it is stored to:
     * MP's reader: `LDG.E.STRONG.GPU [y]`, then `[x]`; its writer: `STG.E.STRONG.GPU [x]`, then `[y]`;
     * SB: each role stores, then loads;
     * LB: each role loads, then stores.
   * **The SASS on the device.** The driver JIT's SASS (driver 595.91.07) is not visible. If it matches, the reordering happened after issue, in the memory system; that cannot be observed directly.
   * Either way it is behaviour of the PTX program on this device and driver, which is what the model describes.

## 3. What they mean for the model
* **Observed outcomes are a subset of what m6 allows.**
  * For all 15 tests, every observed outcome code is one that `gpu_mm_memmodel_allowed` allows. I called it through ctypes on the receipt-bound .so.
  * The three weak codes (MP 1, SB 0, LB 3) are allowed by m6, and the catalogue marks them allowed.
  * Run 2 therefore does not refute m6.
* **SC would be unsound for this chip.**
  * No interleaving of MP, SB or LB produces these three outcomes (my SC enumeration), yet this GTX 1650 with driver 595.91.07 produced them.
  * A model that admits only SC executions would forbid behaviour the device exhibits. The relaxations that m6 keeps for relaxed .gpu accesses between CTAs are needed, not merely conservative.
* **What each weak outcome shows** (all between distinct CTAs, most likely distinct SMs):
  * MP: another SM saw two relaxed stores to different words out of program order.
  * SB: each role's load missed the other role's earlier store (store buffering).
  * LB: each role's load returned the store that the other role issues after its own load (load-to-store reordering).
* **No forbidden outcome was observed** in the 8 tests that have one: MP+rel+acq, MP+F.ar, MP+F.sc, SB+F.sc, LB+acq+rel, CoRR, IRIW+F.sc and WRC+rel+acq. This agrees with m6. It is evidence, not proof (bounds in section 4).
* **A comparison on matched launches** (indicative only):
  * In launches 2 and 22, plain MP showed 3 weak outcomes in 229,376 instances.
  * MP+rel+acq, MP+F.ar and MP+F.sc showed none in 229,376 instances each, with 87-95% of them interleaved.
  * If those three behaved like plain MP, about 9 would be expected; P(0) is about 1e-4.
  * The comparison is only indicative: the random parts of the launch settings, such as pre-stress and targeted lines, differ between tests, and the weak outcomes cluster in a few launches.
  * On the same footing, SB+F.sc and LB+acq+rel showed 0 where SB showed 3 and LB 1.
* **Allowed but not observed:** the weak outcomes of 2+2W, IRIW, WRC and SB+F.ar.
  * m6 allows them. Not seeing them does not count against m6, since allowed does not mean required.
  * But these relaxations are untested on this chip. Testing cannot show whether m6 is more permissive than the hardware.

## 4. Rates and simple 95% bounds
**Definitions.**
* An *interleaved* instance is one whose outcome is SC but cannot be produced by running whole threads one after another, which proves that the roles' operations overlapped in time.
* The bounds treat instances as independent. They are not: the weak outcomes cluster in 2 of 32 launches.
* So the bounds are indicative only, and they are conditional on this run's mix of placements, stress, distances and delays.

**Observed weak outcomes (all allowed by m6), with exact Poisson 95% intervals:**

| test | weak | instances | per instance (95%) | interleaved instances | per interleaved instance (95%) |
|---|---|---|---|---|---|
| MP | 3 | 3,670,016 | 8.2e-7 (1.7e-7 – 2.4e-6) | 820,719 (22.4%) | 3.7e-6 (7.5e-7 – 1.1e-5) |
| SB | 3 | 3,670,016 | 8.2e-7 (1.7e-7 – 2.4e-6) | 802,580 (21.9%) | 3.7e-6 (7.7e-7 – 1.1e-5) |
| LB | 1 | 3,670,016 | 2.7e-7 (6.9e-9 – 1.5e-6) | 1,348,155 (36.7%) | 7.4e-7 (1.9e-8 – 4.1e-6) |

Within the xcta placement only, the rates per interleaved instance are:
* MP: 3 / 287,471 = 1.0e-5;
* SB: 3 / 292,532 = 1.0e-5;
* LB: 1 / 581,755 = 1.7e-6.

**Forbidden outcomes: 0 observed in every test.** The bound is the one-sided 95% upper bound per interleaved instance, −ln(0.05)/n ≈ 3/n:

| test | forbidden code | interleaved instances (fraction) | 95% upper bound per interleaved instance |
|---|---|---|---|
| MP+rel+acq | 1 | 3,197,693 (87.1%) | 9.4e-7 |
| MP+F.ar | 1 | 3,312,611 (90.3%) | 9.0e-7 |
| MP+F.sc | 1 | 3,322,012 (90.5%) | 9.0e-7 |
| SB+F.sc | 0 | 3,208,558 (87.4%) | 9.3e-7 |
| LB+acq+rel | 3 | 3,618,509 (98.6%) | 8.3e-7 |
| CoRR | 1 | 423,428 (11.5%) | 7.1e-6 |
| IRIW+F.sc | 5 | 488,464 of 1,835,008 (26.6%) | 6.1e-6 |
| WRC+rel+acq | 3 | 594,775 of 2,097,152 (28.4%) | 5.0e-6 |

**Interleaving in fenced tests.** A fence or release/acquire holds the second access back for a long time, so in fenced tests the interleaved outcome (for MP: r0 = 0, r1 = 1) is the natural result when the roles start together. The high fractions show that the roles ran concurrently. They do not show that the reordering window was probed as finely as in the unfenced tests.

**Allowed weak outcomes not observed (95% upper bound per interleaved instance):**
* 2+2W: 3.4e-6 (23.9% interleaved);
* IRIW: 3.3e-5 (5.0%);
* WRC: 2.7e-5 (5.2%);
* SB+F.ar: 9.4e-7 (87.1%).

**Relation to run 1.**
* Run 1 (M7 T5) had 21,377 interleaved MP instances (4.66%).
* At run 2's rate of 3.7e-6 per interleaved instance, about 0.08 weak MP outcomes were expected in run 1. Its "0 weak" is what one would expect and carried no information, as the review said.
* Run 2's 95% bounds per interleaved instance on the forbidden outcomes are tighter than run 1's (run 1 counts from the review's table):
  * 28-40 times for the fenced 2-thread tests and CoRR (run 1: 2.3e-5 to 2.1e-4);
  * 75 times for WRC+rel+acq;
  * about 800 times for IRIW+F.sc.

## 5. What remains untested
* **2+2W, IRIW and WRC:** their (allowed) weak outcomes were not observed.
  * The interleaved fractions were 23.9%, 5.0% and 5.2%.
  * IRIW and WRC need 3 or 4 roles to overlap, and still rarely did, so their null results say little.
  * SB+F.ar's allowed weak outcome was also not seen, at 87% interleaving.
* **Scope of the evidence:**
  * one device (one GTX 1650, 14 SMs) and one driver (595.91.07);
  * one PTX JIT compile, one seed and one 30-second run;
  * other Turing parts, other drivers, other clocks and thermal states, and other GPUs are untested.
* **Sampled executions:** this is never a proof that a forbidden outcome cannot occur.
* **Kinds of access:** only .gpu scope, global memory, aligned 32-bit words, and relaxed, acquire, release, fence.acq_rel and fence.sc.
  * Not tested: .cta and .sys scopes, shared memory, mixed sizes, RMW-based litmus tests, and larger shapes (ISA2, S, R, 3.SB, …).
* **The weak instances themselves:** there are no raw records or per-instance timings for them on geth (section 1).
  * A confirmatory run that keeps raw keys for every launch, or that concentrates on xcta placement at a 64-word distance, would pin down their SMs and skews.
  * It would also show whether the distance and placement effects are real.
* **Reproducibility:** 7 events in 2 launches. The rate and its dependence on the configuration are not established.
