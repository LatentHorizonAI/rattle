# M4: CTA barriers and barrier-phased shared memory (`gpu_mm_barrier`)

Module M4 of the cc-gpu-machine-model suite (Turing sm_75: GTX 1650 / GTX 1660 SUPER). Folder
`/mnt/geth-vol1/cc-gpu-machine-model-20261227/m4-barrier/`, built by agent `cc-opus55-gpu-mm-m4`, independently
verified by `cc-opus55-gpu-mm-v4` and revised after that review by `cc-opus55-gpu-mm-f4`, all on 2026-12-27.

**What this is.** A precise, specification-level machine model of the PTX barrier and shared-memory
programming model (bar.sync / bar.arrive / bar.red, 16 named barriers, counted barriers, exited threads,
barrier-separated phases), written in AnTT; theorems about it checked by AnTT (and re-checked from a fresh
cache by the independent antt-core checker with both kernels); a C-ABI oracle written in Rattle whose Rattle
source bodies are proved to return the model's functions; 23 deliberately wrong variants that the checkers
reject; and a native test of the compiled oracle against independent Python references. After the review,
8 further theorems were added in `extras/exit-release/` (they import the unchanged theory), with 18 more
deliberately wrong variants, all rejected.

**What this is not.** It is not NVIDIA's hardware design: the RTL is proprietary and was not used. Nothing
here ran on a GPU. Whether real sm_75 silicon behaves like this model is a separate check (module `silicon`).
The compiled library is tested, not proved (see the next section).

## Trusted base, and what is proved versus tested

* **AnTT checking.** The theory and the review lemmas are checked by the AnTT checker and re-checked from fresh
  caches by antt-core with both kernels (`new` and `proved`). **Both kernels accept answers from the native ℕ
  extension** (`"native-extensions": ["nat"]` in `antt-project.json`, `--allow-native-ext nat` for antt-core), so
  that native code is trusted: in `receipts/dual_kernel.txt` 430 of the 4219 checked items took an answer from
  native code (the AnTT checker itself reports that native code answered in the checks of 255 kernel items of
  this library or of what it reaches); in the review receipt `receipts/v2/exit_release_dual_kernel.txt`, 519 of
  4360 items did (AnTT checker: 296 kernel items). No axioms, postulates or holes are used.
* **Rattle.** The Rattle compiler build (`compiler_sha256` e3139e4e...), its core-library interface and contracts
  (`core.rti`, `core.rtc`, `core.rto`, `core.contracts`, `core.theorem`, with their sha256 in
  `runs/final/build_receipt.json`), and the backend, the link and libc are trusted. The build receipt's own scope
  line says it does not prove the compiler, the CUDA driver, ptxas or GPU hardware.
* **The .so is TESTED, not proved.** `runs/final/gpu_mm_barrier_proved.so` is tested against independent Python
  references (`receipts/native_test.json`). Rattle's verdict covers the six exports' *source bodies* (each
  satisfies its `ensures exact` clause), and Rattle's own output (`runs/final/gpu_mm_barrier_proved.so.axioms`)
  says that the verdict is conditional, that no theorem covers the executable, and that it trusts the backend,
  the link, libc and all other code in the image.
* **Model fidelity** rests on the cited NVIDIA documentation (section "What NVIDIA documents ..." and
  `receipts/v2/nvidia_docs_evidence.json`), not on silicon.

## Files

| File | Role |
|---|---|
| `GpuBarrier.antt` | the theory: 226 declarations, all `pub`, checked standalone with no holes (FROZEN: the receipts certify its bytes) |
| `crate.json`, `SpecLib.antt` (`pub mod GpuBarrier`), `Lib.antt` (default tactic) | the Rattle crate `gpu_mm_barrier` |
| `barrier.rt` | the six C-ABI exports; each `ensures` gives the result through theory functions |
| `runs/final/` | final full build: `build_receipt.json`, `gpu_mm_barrier_proved.so` (+ `.axioms`) |
| `receipts/dual_kernel.txt` | fresh-cache AnTT check + antt-core `--kernel both` |
| `mutants.py`, `receipts/mutants.json`, `mutants/mNN/` | 23 negative controls, each in its own crate copy |
| `test_native.py`, `receipts/native_test.json` | ctypes test of the `.so` against independent Python references |
| `extras/exit-release/` | review lemmas: `src/ExitRelease.antt` plus a byte copy of the theory (`src/GpuBarrier.antt`); `simulate_statements.py` |
| `extras/exit-release-mutants/`, `extras/exit-release-refutations/` | 18 statement mutants of the review theorems (`make_and_run.py`, `reparse_logs.py`), and AnTT proofs that each mutated statement is false |
| `extras/docs-evidence/`, `extras/prior-art/`, `extras/native-split/`, `extras/manifest.py` | scripts behind `receipts/v2/nvidia_docs_evidence.json`, `prior_art_openrattle.json`, `native_case_split.json`, `frozen_sha256.txt`, `manifest_sha256.txt` |
| `extras/run_all_in_one_slot.sh`, `extras/run_mutants_and_refutations.sh`, `extras/run_all.log` | the driver that produced the review receipts, and its log (`extras/run_receipts.sh` is an earlier variant with one gate call per step; it was not used) |
| `receipts/v2/` | receipts of the review additions (listed under Receipts) |
| `verify/` | the independent verifier's evidence (see "Independent verification") |
| `README_v1.md` | the README as reviewed (kept unchanged for the verifier's line references) |
| `dev/` | working drafts and logs (not deliverables) |

## The model

**(a) Barrier counters (Part A).** A barrier's state is `(arrived, generation)`. `arrive E s` is one
arrival with expected count `E`: if `arrived + 1 < E` the state becomes `(arrived + 1, generation)`,
otherwise the barrier releases: `(0, generation + 1)`. `released a E` is 1 exactly when an arrival with
`a` threads already arrived completes the barrier. A bar.sync waiter that arrived in generation `g` may
continue once the generation exceeds `g` (`waiter_released`). `BarKind` distinguishes `Sync` (bar.sync,
the issuing thread waits unless its own arrival completes the barrier) from `ArriveOnly` (bar.arrive)
through `blocks`; that bar.arrive never waits is part of the definition of `blocks` (`blocks ArriveOnly e s =
false`), not a consequence of a machine semantics. Named barriers: a CTA has ids 0..15 (`valid_bar_id`), each
with its own state; `bar_arrive id E bs` changes barrier `id` only. A thread count `b` is valid (`valid_count`)
when it is a positive multiple of 32 and at most the CTA size rounded up to whole warps. bar.red: arrivals
carry a predicate and the barrier accumulates the population count (`red_arrive`, `red_value`).

**Exited threads (episode model).** One barrier episode with `n` participants: each thread either
`Arrives` or `Exits`. A schedule is any list of thread ids; a thread acts at most once per episode (later events
of that thread, and ids `>= n`, do nothing). Whether an exited thread counts as arrived is the explicit
parameter `xc` of `ep_step` / `ep_run`. **`xc = true` is NVIDIA's documented behaviour for the default,
CTA-wide barrier; `xc = false` is a deliberate conservative choice** that is meaningful for counted barriers,
where NVIDIA does not document what an exit does (next section). Theorems 2b and 6 are stated for `xc = false`;
the review theorems in `extras/exit-release/` cover both values. (Some comments in the frozen theory are
superseded by this README: `GpuBarrier.antt:175-177` calls the sm_70+ behaviour "not precisely documented" and
`:288-290` reads Theorem 6 as covering "in particular the default E = n"; `:1436-1439` calls `barrier_progress`
with Theorem 6 "the dichotomy of the counter model"; and line 5's "nothing is assumed" must be read with the
trusted base above. The theory file is frozen because the receipts certify its bytes.)

**(b) One barrier phase (Part B).** `n` threads; thread `t` has a finite list of operations
`Ld r a` (r := shared[a]), `St a e` (shared[a] := e), `Comp r e` (r := e); addresses are concrete;
expressions `Lit c | Reg r | Tid | Add | Mul` read only the thread's own registers and its tid. Only the
results of `Lit`, `Add` and `Mul` are reduced modulo 2^32: `Reg r` returns the register's value and `Tid` the
thread id unchanged, and register and memory contents (the initial registers `r0`, the initial memory `m0`,
loaded values) are unbounded natural numbers. No theorem depends on a 32-bit range.
State `PState` = shared memory, per-thread registers, per-thread program counters.
A schedule is any list of thread ids; `step` runs the chosen thread's next operation, or does nothing if
that thread has finished or is not a participant (`t >= n`). `RaceFree n prog`: if `t < n` writes
address `a` and `u < n` reads or writes `a`, then `t = u` (for distinct threads, no address written by
one is read or written by the other). `Complete n prog s`: running `s` takes every thread `t < n`
through all `len (prog t)` of its operations (a property of the program counters alone, `pc_run`;
the lemma `run_pc` proves that `pc_run` is exactly the program-counter part of `run`).

**(c) Two phases with a real barrier (Part C).** `CState` adds a second program counter, per-thread
"arrived" flags and a barrier counter. A thread's events run its phase-1 operations, then its arrival
(Part A counter, `E = n`), then (while the generation is unchanged) nothing, then its phase-2 operations.
Any interleaving is allowed: fast threads reach the barrier early and wait while others are still in phase 1.
There are no exits and no bar.arrive threads in this machine.

## What NVIDIA documents about exited threads and barriers

Read on 2026-12-27 from NVIDIA's documentation with python urllib on geth. `receipts/v2/nvidia_docs_evidence.json`
records each page's URL, HTTP status, size and sha256, and for each rule below the text offset and the sha256 of
the sentence that states it (it stores no document text beyond short search phrases;
`extras/docs-evidence/nvidia_docs_evidence.py` re-fetches and re-locates everything). In paraphrase:

1. **`exit`, PTX ISA 8.3** (CUDA 12.3 archive): when threads exit, barriers that wait on *all* threads are
   checked; if the exiting threads are the only threads that have not yet reached a barrier for all threads of
   the CTA (or of the cluster), that barrier is released. **The current PTX ISA (9.5)** states it more generally:
   a barrier that is waiting only on arrivals from exited threads is always released.
2. **`bar` / `barrier`, PTX ISA** (8.3 and 9.5 agree): with no thread count `b`, all threads of the CTA
   participate (the default CTA-wide barrier); an explicit `b` must be a multiple of the warp size. The executing
   thread waits for the non-exited threads of its own warp and the warp's arrival is marked; `bar.sync` and
   `bar.red` also wait for the non-exited threads of all other participating warps; `bar.arrive` does not wait for
   other warps. `bar{.cta}.sync` is the `.aligned` form, and in conditional code an aligned barrier may be used
   only if every thread of the CTA evaluates the condition identically, otherwise behaviour is undefined. A warp
   must not execute more barrier instructions on a barrier than intended before it resets.
3. **CUDA C++ Programming Guide 11.0, section I.6.2** (Compute Capability 7.x, which includes Turing sm_75):
   from Volta on, `__syncthreads()` and `bar.sync` are enforced per thread and do not succeed until reached by
   all non-exited threads of the block. `__syncthreads()` in conditional code is allowed only if the condition
   evaluates identically across the block; otherwise the code is likely to hang or behave unexpectedly.
4. **Not documented:** how an exited thread counts against an explicit thread count `b` (a counted barrier). The
   8.3 `exit` rule speaks only of barriers that wait on all threads, and the 9.5 wording does not say which
   threads a counted barrier is waiting on.

Consequences for this module:

* For the default barrier (`E` = CTA size = `n`), the documented behaviour is modelled by `xc = true`:
  `ep_exits_counted_releases` and `exit_counting_decides` prove that the barrier then releases once every
  participant has arrived or exited. `xc = false` differs from this documented behaviour; it is the
  conservative reading for counted barriers only.
* A thread that keeps running but never reaches the barrier holds it up under either value of `xc`
  (`ep_absent_participant_blocks`). This agrees with points 2 and 3 (the barrier waits for every non-exited
  participating thread) when the barrier instruction is the non-aligned `barrier.sync`, whose per-thread
  semantics are defined on sm_70+. `bar.sync` is the aligned form, and divergent use of an aligned barrier is
  undefined (for `__syncthreads()`, "likely to hang"), so for such code the model's deadlock is one permitted
  outcome, not a documented one.
* PTX marks arrivals per warp; the model counts single threads (the two agree when whole warps arrive).

## Theorems of the frozen theory (all proved; AnTT names in `GpuBarrier.antt`)

Every row keeps the hypotheses of its AnTT statement.

| # | AnTT name | Statement in plain words |
|---|---|---|
| 1 | `barrier_counts` | For `E >= 1` and any `g`: after `k < E` arrivals from `(0, g)` the state is `(k, g)`; the `E`-th arrival gives `(0, g + 1)`; after any number of arrivals from `(0, g)`, `arrived < E` (it never reaches, let alone exceeds, `E` between releases). Helpers: `counts_from` (from `(a, g)`, `a + k < E` arrivals give `(a + k, g)`), `arrive_gen` (one arrival advances the generation by exactly `released a E`), `arrive_bounded` (`1 <= E`). |
| 2 | `sync_waits_for_all` | No early release: for any `E`, from any state `(a, g)`, if a bar.sync waiter of generation `g` is released after `k` more arrivals, then `E <= a + k`, i.e. `E` arrivals happened in generation `g`. `sync_waits_from_start`: from `(0, g)`, released implies `E <= k`. `release_frees_waiters`: if `E <= a + 1`, the arrival at `(a, g)` releases every waiter of generation `g`. `arrive_only_never_blocks` ("bar.arrive never waits"): **true by the definition of `blocks`** (`blocks ArriveOnly e s = false`, proof `refl`); no machine in the theory contains bar.arrive threads. `sync_blocks_until_release`: bar.sync blocks exactly when its own arrival left the generation unchanged (both sides use the same `ltb` test). |
| 2b | `barrier_separation` | Episode model, `E = n`, exits not counted (`xc = false`), any behaviours, any schedule, from `(0, g)`: if a bar.sync waiter of generation `g` has been released, then every participant `u < n` has acted and arrived (`beh u = Arrives`; none of them exited). |
| - | `named_self`, `named_other`, `named_commute` | For all ids (not only 0..15) and expected counts: an arrival at barrier `id` updates exactly barrier `id`; arrivals at two different ids commute pointwise. `valid_bar_id` separately bounds ids to 16. |
| 3 | `drf_schedule_independence` | **Main result.** For every `n`, every program `prog`, every initial memory and registers: if the phase is `RaceFree`, any two complete schedules give the same final shared memory (pointwise) and the same registers for every thread. General `n`, arbitrary schedules (finished threads and non-participants may appear in them). |
| 3 | `drf_canonical` | If the phase is `RaceFree` and the schedule is complete, the final state is the canonical state: an address written by thread `t < n` holds the value of `t`'s own local run of its whole program, every other address its initial value; the registers are each thread's local run. (Proof: the invariant `Inv`, preserved by every step (`inv_exec`, `inv_step`, `inv_run`), says that the state equals the canonical state of its own program counters; `load_value` is where race freedom is used.) |
| 3 | `seq_complete`, `drf_equals_sequential` | Complete schedules exist for every `n` and program (thread 0 to completion, then thread 1, ...), so Theorem 3 is never vacuous; every complete schedule of a race-free phase gives the sequential schedule's result. |
| 4 | `phases_compose` | For a list of phases that are all `RaceFree` and two lists of schedules that are all complete (`AllRaceFree`, `AllComplete`), the composition `run_phases` gives the same memory and registers. That phase `i + 1` starts from phase `i`'s final memory and registers is built into `run_phases` (Part C justifies it for two phases). |
| 4b | `barrier_phases_canonical`, `barrier_phases_independent`, `barrier_phases_match_composition` | Part C, `E = n`, no exits: if both phases are `RaceFree`, then every run (any interleaving) in which the barrier has released (`generation = g0 + 1`) and every thread has finished phase 2 ends in the canonical two-phase result; two such runs agree; and the result equals Theorem 4's composition for any complete per-phase schedules. |
| 4b | `barrier_progress`, `barrier_phases_reachable` | Release is reachable: with `n >= 1` threads, all participating and no exits, the single schedule `full_sched` (all of phase 1, then every arrival, then all of phase 2) is such a run for every pair of programs; for race-free phases the canonical result is therefore reached by an actual run. (This row used to call `barrier_progress` together with Theorem 6 a "dichotomy of the counter model"; that overstated it. The two halves are about different models (Part C and the episode model) and the release half is about one schedule: release is reachable for one schedule without exits, and impossible when an uncounted participant never arrives. The general statements are now proved: `ep_release_iff`, `c_release_iff_all_arrived` and `c_fair_schedule_releases` below.) |
| 4b | `exchange_demo` | Concrete instance: two threads write their own slots, meet at the barrier (thread 0 arrives first and its extra event while waiting does nothing), then each reads the other's slot: values 6 and 5. Both phases are certified race-free by the checker below. |
| 5 | `race_witness` | The hypothesis of Theorem 3 is needed: `t0: St 0 1`, `t1: Ld r0 0`; schedules `[0, 1]` and `[1, 0]` are both complete; thread 1's register 0 ends as 1 in one and 0 in the other; and the phase is not `RaceFree`. |
| 6 | `divergent_barrier_deadlock` | Episode model, exits not counted (`xc = false`), `n` participants, expected count `E >= n`, some participant `t0 < n` with `beh t0 = Exits`: for every schedule the generation stays `g`, fewer than `n` arrivals are recorded, and every bar.sync waiter of generation `g` stays blocked (in the counter model: it waits forever). **Plain reading, restricted:** on sm_75 this describes (a) a thread that keeps running but never again reaches a barrier with this id in the generation (then the deadlock holds for either `xc`, see `ep_absent_participant_blocks`), and (b) an exiting thread at a *counted* barrier, under the conservative assumption that exits are not counted. It does **not** describe an exiting thread at the default CTA-wide barrier: NVIDIA documents that exited threads do not hold that barrier up (`xc = true`, `ep_exits_counted_releases`). Because counting is per thread on sm_70+, a "skipping" thread that later reaches another barrier instruction on the same id is counted in the same generation, and one that later exits releases the default barrier; the one-event-per-thread episode model cannot express either case. |
| 6 | `exit_counting_matters` | The parameter is not vacuous: in a concrete 2-thread episode where thread 0 exits, the barrier releases if exits count (`xc = true`) and does not if they do not (by evaluation; `exit_counting_decides` below is the general form). |
| 7 | `bar_red_popc`, `red_and_popc`, `red_or_popc` | bar.red, counter level: if `E = 1 + (number of earlier predicates)`, then starting from `(0, g, 0)`, the completing arrival delivers `red_value` = the population count of all `E` predicates and resets the barrier to `(0, g + 1, 0)`. `red_value` is defined only at the completing arrival: no theorem says that every waiting participant receives it. `red_and_popc` / `red_or_popc` are identities on predicate lists (`.and` is true exactly when popc equals the list length, `.or` exactly when popc > 0), not barrier-level theorems. |
| - | `race_free_b_sound`, `demo_race_free`, `demo_complete`, `demo_deterministic`, `demo_value` | A Boolean checker `race_free_b` whose `true` answer implies `RaceFree` (soundness only; completeness is not claimed), and a 4-thread instance (store own slot, reload it, read a never-written address, add) certified by `refl`, hence schedule independent by Theorem 3. |
| - | `pair_race_sound`, `pair_race_complete` | The exported 2-thread race checker is exact for its fragment: `pair_race` reports a race iff the 2-thread, one-operation-each phase (encoding 0 = Ld, 1 = St, other = Comp) is not `RaceFree`. |

## Theorems added after the review (`extras/exit-release/src/ExitRelease.antt`)

Checked in a separate AnTT project whose `src/GpuBarrier.antt` is a byte copy of the frozen theory (sha256
`d2f05d97a65eceeea12fce9858918748730fedb20371f15f89164600e28e8d1b`, equal to `GpuBarrier.antt`, recorded in the
receipt), imported as `gpumodel.GpuBarrier`; no definition of the theory is changed. Fresh-cache check
(`receipts/v2/exit_release_check.txt`): `src/ExitRelease.antt: 48 declaration(s) admitted, 0 rejected, 0 with
holes`, library 274 declarations (226 + 48), `ANTT_CHECK_RC=0`; antt-core with both kernels
(`receipts/v2/exit_release_dual_kernel.txt`): 39 modules, 4360 items, `passed`, `ANTT_CORE_DUAL_RC=0`.

| AnTT name | Statement in plain words (with all hypotheses) |
|---|---|
| `ep_release_iff` | Episode model with expected count `E = n >= 1`, **either value of `xc`**, any behaviours `beh`, any schedule `s`, from `(0, g)`: if a bar.sync waiter of generation `g` is released, every participant `u < n` has acted and is counted (`counted xc (beh u)`: it arrives, or it exits and `xc = true`); conversely, if every participant has acted and is counted, the barrier state is exactly `(0, g + 1)`. |
| `ep_release_iff_sched` | The same with "has acted" replaced by "occurs in `s`" (from the initial episode a participant has acted exactly when it occurs in the schedule, `ep_acted_is_occurs`): released iff every participant occurs in `s` and is counted. |
| `ep_all_arrive_releases` | `E = n >= 1`, either `xc`: every schedule in which every participant `u < n` occurs and arrives (`beh u = Arrives`) releases the barrier: state `(0, g + 1)`, waiters of generation `g` released. |
| `ep_exits_counted_releases` | `xc = true`, `E = n >= 1`, any behaviours: every schedule in which every participant occurs releases the barrier (state `(0, g + 1)`), whether the participants arrive or exit. This is the model of NVIDIA's documented rule for the default CTA-wide barrier: exited threads do not hold it up. |
| `exit_counting_decides` | `E = n`, a participant `t0 < n` with `beh t0 = Exits`, and a schedule in which every participant occurs: with `xc = false` no waiter of generation `g` is released (from Theorem 6), with `xc = true` one is. The general-`n`, every-schedule form of `exit_counting_matters`. |
| `ep_absent_participant_blocks` | `E = n`, either `xc`, any behaviours: if some participant `t0 < n` does not occur in `s` (it keeps running and never reaches this barrier in the episode), the generation stays `g` and no waiter of generation `g` is released. |
| `c_release_iff_all_arrived` | Part C machine (`E = n >= 1`, no exits), any phase programs, any initial memory and registers, **any schedule**, from `c_init`; race freedom not needed: the generation is `g0 + 1` iff every thread `t < n` has arrived; and the generation is always `g0` or `g0 + 1`. |
| `c_fair_schedule_releases` | Part C machine, `n >= 1`, any programs and initial state: **every schedule** in which each thread `t < n` occurs more than `len (p1 t)` times (enough events for its phase-1 operations plus its arrival) makes every thread arrive and releases the barrier (generation `g0 + 1`). |

Helpers (also checked): `occurs`, `occ`, `count_all`, `counted_true`, `counted_of_arrives`, `and_tt`,
`and_not_false`, `updb_keep`, `updb_self`, `updb_miss_b`, `ep_step_acted_keep`, `ep_run_acted_keep`,
`ep_step_acted_self`, `ep_run_acted_occurs`, `ep_step_acted_other`, `ep_run_acted_absent`, `ep_acted_is_occurs`,
`XInv`, `x_count_case`, `x_step_b`, `x_run_inv`, `x_init`, `KInv`, `k_arrive`, `k_wait`, `k_none`, `k_act`,
`k_step_b`, `k_run`, `k_init`, `ca_none_keep`, `ca_keep`, `cs_keep`, `c_run_arrived_keep`, `ca_none_pc1`,
`ca_pc1_other`, `cs_pc1_other`, `ca_none_self`, `cs_self_b`, `fair_arrives`.

Negative controls: 18 mutants `extras/exit-release-mutants/m01`..`m18`, two or three per theorem above (3 for
`ep_release_iff` and `c_release_iff_all_arrived`, 2 for each of the others), each a copy of the project with one
statement made false and its proof text unchanged: dropped `1 <= n` (m01, m14, m18), release without "counted"
(m02, m05), a wrong final generation (m03, m13), only all-but-the-last participants required (m04, m09, m15),
a dropped scheduling or arrival hypothesis (m06, m07, m11), `xc = false` for the release theorem (m08), release
claimed for `xc = false` (m10), a non-participant as the absent thread (m12), "the generation never changes"
(m16), and `len (p1 t)` events claimed enough (m17). All 18 are rejected, and each fails in its own mutated
theorem (`receipts/v2/extras_mutants.json`: `all_rejected: true`, `all_fail_in_mutated_theorem: true`). In
addition each mutated statement is proved false in AnTT by a concrete counterexample
(`extras/exit-release-refutations/src/Refutations.antt`: 36 declarations, 18 statements and 18 refutations,
admitted with a fresh cache, `receipts/v2/refutations_check.txt`), so the rejections are not merely proofs
that no longer fit.

As an executable sanity check (tested, not proved), `extras/exit-release/simulate_statements.py` re-implements the
episode model and the control part of the Part C machine in Python and finds no counterexample to the eight
statements in 311,715 random instances (`receipts/v2/exit_release_simulation.json`).

## Oracle exports (`runs/final/gpu_mm_barrier_proved.so`)

All are `#[total]` Rattle functions; the crate's theorem stage proves that their Rattle source bodies satisfy
these `ensures exact` clauses (the compiled code is tested, see above).

| Symbol | C signature | `ensures` (theory function) |
|---|---|---|
| `gpu_mm_barrier_arrive` | `uint64_t (uint32_t arrived, uint32_t expected, uint32_t generation)` | `result ≡ arrive_packed expected arrived generation`, i.e. `(g' mod 2^32) * 2^32 + a'` where `(a', g') = arrive expected (arrived, generation)` |
| `gpu_mm_barrier_released` | `uint32_t (uint32_t arrived_before, uint32_t expected)` | `result ≡ released arrived_before expected` (1 iff `arrived_before + 1 >= expected`) |
| `gpu_mm_barrier_valid_count` | `uint32_t (uint32_t b, uint32_t cta_size)` | `result ≡ b2n (valid_count b cta_size)` |
| `gpu_mm_barrier_valid_id` | `uint32_t (uint32_t id)` | `result ≡ b2n (valid_bar_id id)` (`id < 16`) |
| `gpu_mm_barrier_blocks` | `uint32_t (uint32_t kind, uint32_t arrived, uint32_t expected)` | `result ≡ b2n (blocks (kind_of kind) expected (arrived, 0))` (kind 0 = bar.sync, other = bar.arrive) |
| `gpu_mm_barrier_pair_race` | `uint32_t (uint32_t k0, uint32_t a0, uint32_t k1, uint32_t a1)` | `result ≡ b2n (pair_race k0 a0 k1 a1)` (kind 0 = Ld, 1 = St, other = Comp; exact by `pair_race_sound` / `pair_race_complete`) |

## Receipts

Original receipts (FROZEN; they certify the original bytes):

| File | sha256 | What it shows |
|---|---|---|
| `GpuBarrier.antt` | `d2f05d97a65eceeea12fce9858918748730fedb20371f15f89164600e28e8d1b` | the checked theory text (identical to `antt/src/Lib.antt`, the copy checked by the dual-kernel run, and to `extras/exit-release/src/GpuBarrier.antt`) |
| `barrier.rt` | `54a4532d06b7516dd880c497954c18d643df0ade4f5f1a03b6db3315bf14a54a` | oracle source |
| `SpecLib.antt` / `Lib.antt` / `crate.json` | `a6a0c51091626709017b4468e278d7327debf3b65fb497e7ad3e8147ff1399d0` / `1bf218a6362d36c4f46c6d7a69db9fd6a07f463f7ce9509c79ed5b8aed5491ab` / `a8da7d1a932679661f316c493ca22a8f5abe7aeecbfdd7ba4849cc5605ca32df` | crate wiring |
| `receipts/dual_kernel.txt` | `0329da9c52537aa2c6bc5794e033fe12d27f76256e08b4afb4fa9ce03d7d85fb` | fresh cache: `226 declaration(s) admitted, 0 rejected, 0 with holes`, `ANTT_CHECK_RC=0`; antt-core `--kernel both`: `kernel: new`, `kernel: proved`, `checked: 4219 items`, `items that took an answer from native code: 430`, `passed`, `ANTT_CORE_DUAL_RC=0` |
| `runs/final/build_receipt.json` | `8510ab94e51b88cbaf6798648800aad9bf4044cf3e46bdc3caf1e2455c678ca0` | all stages (bodies, object, imports, shared-image, theorem, typing, verdict `-O3 --no-fallback`) exit 0; `status: passed`; `forbidden_token_scan: []`; `unproved_option_used: false`; theory sha `d2f05d97a65eceeea12fce9858918748730fedb20371f15f89164600e28e8d1b` |
| `runs/final/gpu_mm_barrier_proved.so` | `52a879ac99c051c0b0c8a4a9124fdf2ed58941ada60a41fca7c23e9222fdc4c4` | the compiled library; its `.axioms` file lists the six exports with proved source bodies, no axioms, and says no theorem covers the executable |
| `receipts/mutants.json` | `ba7870c2f79aa4a720375368ead1378843e88fd8bd8d737d01ab3cda1fe82318` | `total: 23, rejected: 23, all_rejected: true`: per mutant the edit, command, exit code and first error line |
| `receipts/native_test.json` | `1ed8534bb18285f3e63deb5e60cfcbdde1c1f0658c97b4dfb6f26037c56638cf` | `total_cases: 4,697,906`, `total_mismatches: 0`, `passed: true`, library sha as above (split by kind in `receipts/v2/native_case_split.json`) |
| `mutants.py` / `test_native.py` | `8eec2a9e8a814099ec3fc975087295182d1cd213cdaa6e6d1a5c9628f24714ab` / `0e1dd31a87d4ba1184c9ac70c9ccec913e42937d11064b281221a47809070a0c` | the scripts that produced the two receipts above (unchanged by the review) |

Review receipts (`receipts/v2/`) and review sources:

| File | sha256 | What it shows |
|---|---|---|
| `receipts/v2/exit_release_check.txt` | `1c037ccfca167c1e0b580aaf031bb1bb502d3efd92d60257e1dc2c48ef1ba739` | fresh-cache AnTT check of `extras/exit-release`: `src/GpuBarrier.antt: 226 declaration(s) admitted`, `src/ExitRelease.antt: 48 declaration(s) admitted, 0 rejected, 0 with holes`; library `gpumodel`: 3 modules, 274 declarations admitted, 0 not; native code answered in the checks of 296 kernel items; `ANTT_CHECK_RC=0`; the recorded sha256 of the theory copy equals the frozen theory's |
| `receipts/v2/exit_release_dual_kernel.txt` | `43a9bee9274a17b3d8a329d5e3317a5140cda9024cf752aecccc4d0c55133c6a` | antt-core `--kernel both --allow-native-ext nat` over that cache: `kernel: new`, `kernel: proved`, 39 modules, `checked: 4360 items`, `items that took an answer from native code: 519`, `passed`, `ANTT_CORE_DUAL_RC=0` |
| `receipts/v2/extras_mutants.json` | `3062b40dcd4acbcb406b769187d6c0cb10cc19f1a6f2030165b49d15c1ba1113` | `total: 18, rejected: 18, all_rejected: true, all_fail_in_mutated_theorem: true`: per mutant the theorem, the edit, why it is false, the command, exit code, first diagnostic, error position and failing declaration (error fields re-derived from the saved logs by `reparse_logs.py`) |
| `receipts/v2/extras_mutants_raw.json` | `ad8f31263e35fc6bde3e44989b823e6305c8af372693291d1c034fe462a52a9e` | the same run as written by `make_and_run.py run` (its `first_error_line` field holds the library summary line) |
| `receipts/v2/refutations_check.txt` | `1ba46aefb7803f6573abe420381b185d392f3fa83a6f5d70fbe88a3829f9abe3` | fresh-cache check of `extras/exit-release-refutations`: `src/Refutations.antt: 36 declaration(s) admitted, 0 rejected, 0 with holes` (the 18 mutated statements and a proof of the negation of each); library 4 modules, 310 declarations; `ANTT_CHECK_RC=0`. (Its header comment names `run_receipts.sh`; the check ran in the gate slot of `run_all_in_one_slot.sh`, see `extras/run_all.log`.) |
| `receipts/v2/exit_release_simulation.json` | `c1741129e12eca156b55e9d4b72ba9dd203371eefd1746047c7a52c4076804b8` | tested, not proved: 311,715 random instances of the eight review statements in a Python re-implementation, 0 violations |
| `receipts/v2/nvidia_docs_evidence.json` | `3bb3f31565e9ec701659236e2fc76879e059dec1962741e84b000558939fadba` | NVIDIA documentation evidence for the exit and barrier rules: URL, HTTP status, size and sha256 of each page (PTX ISA 8.3, PTX ISA 9.5, CUDA C++ Programming Guide 11.0), and for each rule the text offset and the sha256 of the stating sentence (no document text stored); `all_found: true` |
| `receipts/v2/native_case_split.json` | `92533557b05645440c284c35b4c3ee98332d78d487ab6a7d35ff9cdebad4ac72` | the native-test cases split into 4,614,904 that call the `.so` and 83,002 simulator-only, per check, derived from the frozen receipt and the frozen `test_native.py` |
| `receipts/v2/prior_art_openrattle.json` | `9ee4e1d6c99fbd66c28c9548bc537152a2b01dc58d5a1b28ae2ba6bd1a040f7c` | names-only index (git blobs, theorem and def names, `#guard` counts) of the OpenRattle Lean files `Barrier.lean`, `BarrierTests.lean`, `RaceCheck.lean` and its README |
| `receipts/v2/frozen_sha256.txt` | (rewritten after this README; same content) | the frozen files still have the sha256 values above, and every theory copy (extras project, refutation project, 18 mutants) equals the frozen theory: `ALL_MATCH=True` |
| `receipts/v2/manifest_sha256.txt` | (written after this README; it lists this README's sha256) | sha256 of every file the review added (caches excluded) and of this README |
| `extras/exit-release/src/ExitRelease.antt` | `d109097d68b643966c8e933911d8ebbd83cf4778740093bfa6db99fc1a517262` | the review lemmas (sha recorded in the check receipt) |
| `extras/exit-release-refutations/src/Refutations.antt` | `c7028327aab7e7a33ccf341ede6c7612c8b744afe2c3fa15d9d0c3cd6dabc091` | the refutations, generated by `extras/exit-release-mutants/make_and_run.py` (`5576c6c737c864bf1352a4e77d59642fae56264c4209efda6e3bf7d3dae2fdc4`) |
| `extras/run_all_in_one_slot.sh` | `3c167291323359fe8e12212a7ee8a93ff74196a3c528b007dab3ab351300a617` | the driver that produced the check, dual-kernel, mutant and refutation receipts |

## Proved versus tested

* **Proved in AnTT** (receipt `receipts/dual_kernel.txt`; also checked as the crate's `--spec` module in
  `runs/final`): every statement in the first theorem table, with the hypotheses stated there (general `n`,
  arbitrary programs, arbitrary schedules, arbitrary initial memory and registers). The review theorems: receipts
  `receipts/v2/exit_release_check.txt` and `receipts/v2/exit_release_dual_kernel.txt`. No axioms, postulates or
  holes (`forbidden_token_scan: []` in `runs/final/build_receipt.json`); the native ℕ extension is trusted (see
  Trusted base).
* **Proved in Rattle** (`runs/final/build_receipt.json`): the six exports' Rattle source bodies satisfy their
  `ensures exact` clauses, which give the results through the theory functions above. The compiled machine code
  is not covered by a theorem (Rattle's `.axioms` output says so); the backend, the link and libc are trusted. The
  theorem stage was shown to be non-vacuous: 7 wrong bodies (mutants m11 to m17) are refused, and the verifier's
  7 further wrong bodies (v01 to v07) are refused too.
* **Rejected mutants** (`receipts/mutants.json`): 16 theory mutants (early release, release without a new
  generation, read/write conflicts ignored, dropped race-freedom hypothesis, off-by-one participant bound,
  exits counted in the deadlock theorem, off-by-one no-early-release bound, a false race witness, a
  one-sided race checker, a leaking named-barrier arrival, a barrier machine that does not wait, a checker
  that ignores loads, a dropped `n <= E`, separation with exits counted, a barrier releasing on the first
  arrival, progress claimed without `n >= 1`) and 7 oracle-body mutants; all 23 exit 1. Review mutants:
  18 more, all rejected (`receipts/v2/extras_mutants.json`), and each mutated statement refuted in AnTT.
* **Tested, not proved** (`receipts/native_test.json`, `python3 -I test_native.py`): 4,697,906 cases, 0
  mismatches. They are of two kinds (`receipts/v2/native_case_split.json`, derived from the frozen receipt and
  the frozen `test_native.py`):
  * **4,614,904 cases call the compiled `.so`** and compare it with independent Python references written from
    the PTX description (exhaustive small boxes plus randomized and edge cases near 2^32): `arrive_single_step`
    219,600, `arrive_sequences` 800,336, `released` 290,000, `valid_count` 2,432,384, `valid_id` 24,122, `blocks`
    138,400, `pair_race` 100,900, `named_barriers` 600,000, `pair_race_dynamic` 162 (the export picks the phases,
    the Python simulator checks that both schedules agree), `divergent_barrier` 6,000 and `barrier_separation`
    3,000 (episodes whose arrivals are driven through the `arrive` export). `named_barriers` keeps the 16 barrier
    states in the test harness and calls the single-barrier `arrive` export (the oracle has no barrier-id input),
    so it adds nothing beyond the correctness of `arrive`.
  * **83,002 cases never call the `.so`**: they run only the test's own independent Python phase simulators,
    as a cross-check of the model's claims, not of the library: `drf_phase_determinism` 60,000 (3000 random
    race-free phases x 20 random complete schedules), `phases_compose` 8,000, `barrier_phases_machine` 15,000
    (1500 two-phase programs on a machine with a real counted barrier x 10 interleavings), `race_witness` 1,
    `exchange_demo` 1. As information only, 1751 of 1792 random racy phases showed schedule-dependent results.
  * The verifier re-ran the unmodified test (same counts, 0 mismatches) and checked 29 hand-computed values
    from the PTX rules against the `.so` (`verify/spot_check.txt`, 0 mismatches).
  * The review statements were also run through a Python re-implementation (311,715 random instances, 0
    violations, `receipts/v2/exit_release_simulation.json`); this does not involve the `.so`.
* **Not done here:** no GPU was used; no claim about silicon.

## Limits (what the model leaves out)

* A specification-level model of the PTX programming model as used on sm_75, not NVIDIA's hardware
  design or RTL, and not validated against silicon in this module.
* Shared memory inside a phase uses an interleaving semantics (each operation atomic, sequentially
  consistent). The PTX memory model with its relaxed orders is not modeled here (module M6). The memory
  effect of bar.sync (writes before the barrier visible to participants after it) is built into the
  model (one shared memory), not derived.
* Part C covers one barrier between two phases with `E = n`, no exits and no bar.arrive threads; chains of more
  phases are covered by the composition model (`phases_compose`), whose phase boundary Part C justifies for two
  phases.
* Exits: `xc = true` models NVIDIA's documented rule for the default CTA-wide barrier, `xc = false` is the
  conservative choice for counted barriers (whose exit behaviour is undocumented). Arrivals are counted per
  thread; PTX marks them per warp, and warp-granular counting with partially exited or partially arrived warps
  is not modeled, nor are the divergence rules of sm_6x and older.
* In the episode model a participant acts at most once per generation: repeated bar.arrive by one thread in
  the same generation, a thread that skips one barrier instruction and reaches another with the same id, and a
  thread that arrives and then exits are outside the episode theorems (the counter itself counts any arrivals).
  bar.arrive appears only in `blocks` and the oracle export, not in any machine, so "bar.arrive never waits" is
  definitional.
* Operations: one memory space (shared), concrete addresses, `Ld`/`St`/`Comp` only; no atomics, fences,
  vector or byte-granular accesses, address arithmetic, or cp.async. Only `Lit`, `Add` and `Mul` results wrap
  modulo 2^32; register and memory values are unbounded naturals. `bar.red` is modeled at the counter level
  only, not inside the phase machine, and no theorem says every waiting participant receives the reduced value.
* The model's generation is unbounded; the `arrive` export reports it modulo 2^32. `valid_count` follows
  this suite's specification (positive multiple of 32, at most the CTA size rounded up to whole warps).
* Housekeeping: to keep the folder under 200 MB without deleting anything, the builder replaced duplicate
  checker-cache files under `mutants/*/antt*/cache*` and `antt/cache*` by hard links to byte-identical files
  (util-linux `hardlink`, sha256 compare; logs `dev/hardlink_dedup.log`, `dev/hardlink_dedup2.log`). No
  receipt or source was touched; the verifier's fresh rebuild and dual-kernel run reproduce the results. The
  review added files only (no links, no deletions; about 24 MB, most of it checker caches).

## Prior art

* **The OpenRattle Lean PTX model** (private branch `experiments/native-windows/open-rattle`, folder
  `ptx-model/`, last change 79ea90ad of 2026-12-21; files and names indexed in
  `receipts/v2/prior_art_openrattle.json`) covers part of M4's scope directly and is the closest prior work:
  `PTXModel/Barrier.lean` is a CTA-level model with phase-locked `bar.sync` (`runCtaPhased`: within a phase the
  threads run sequentially, one after another, until each reaches `bar.sync` or `ret`; `classifyPhaseThreads`
  then requires all threads to wait at the same barrier id or all to have halted, otherwise the run fails with
  `divergentBarrier`), phase-scoped race detection on the recorded access trace (`checkPhaseRaceFree`) with the
  proofs `ctaConflicts_symm` and `ctaConflicts_irrefl`, scoped atomics and a tree reduction;
  `PTXModel/BarrierTests.lean` has 19 checked `#guard` tests, among them a divergent barrier exit (even threads
  `bar.sync`, odd threads `ret`), mismatched barrier ids and a missing-barrier shared-memory race;
  `PTXModel/RaceCheck.lean` is a trace race checker (`raceFree`) with `conflicts_symm` and `conflicts_irrefl`.
  Its README also reports co-simulation of two kernels against an RTX 5070 (sm_120).
  **What M4 adds:** theorems for every `n`, every program and every schedule rather than one sequential order
  per phase and checked examples (the Lean model's proved facts are the symmetry and irreflexivity of its
  conflict relations), in particular race freedom implies schedule independence (Theorem 3) and its
  composition over phases (Theorems 4, 4b); a real barrier counter under arbitrary interleavings (Part C) with
  release iff all arrived and progress for every fair-enough schedule (review theorems); counted barriers
  (expected count, `valid_count`) and the 16 named barriers with independence theorems; bar.arrive versus
  bar.sync and bar.red at the counter level; the explicit exit parameter `xc` with the deadlock (Theorem 6) and
  release (review) theorems, where the Lean model treats any `ret` before a `bar.sync` as a divergence error;
  and a C-ABI oracle with proved source bodies.
* Dot's `simt-generation-trace` (Marxist-Leninist/rattle @ c4167f29, masked-softmax-fp32) proves a
  fixed-cohort SIMT barrier-generation trace (per-member clocks; release only when every member arrived; a
  pending member without an arrival event keeps the generation from increasing; no exits, no counted or named
  barriers). Its README already cites the CUDA guide's per-thread enforcement for non-exited threads. M4 covers
  the general counter semantics, named and counted barriers, exits and deadlock, and race freedom implies
  schedule independence for general `n`.
* The earlier `experiments/gpu-execution-proof` crate proves, for a fixed sum4 kernel, that disjoint
  shared stores commute and that a same-slot store pair is a race; Theorem 3 here covers arbitrary
  race-free programs and schedules. Dot's `warp-collective-agreement` concerns warp collectives (module M2),
  not barriers.

## Independent verification (2026-12-27)

The verifier `cc-opus55-gpu-mm-v4` re-checked the module from its files; overall verdict **confirmed with
notes**: all formal claims check out, and the defects were in documentation and model fidelity, not in the
proofs. Its evidence is in `verify/`:

* **Rebuild: byte-identical.** All 7 stages exit 0 (bodies, object, imports, shared-image, theorem, typing,
  verdict `-O3 --no-fallback`); library sha256 `52a879ac99c051c0b0c8a4a9124fdf2ed58941ada60a41fca7c23e9222fdc4c4`,
  identical to `runs/final`; forbidden-token scan empty; `unproved_option_used: false`; identical `.axioms`.
  Files: `verify/rebuild/build_receipt.json`, `verify/rebuild.log`.
* **Dual kernel: passed.** Fresh cache `verify/antt/cache-fresh-1798339221717770268`: 226 declarations admitted,
  0 rejected, 0 with holes (`ANTT_CHECK_RC=0`); antt-core `--kernel both`: 37 modules, 4219 items, 430 with
  native answers, `passed`, `ANTT_CORE_DUAL_RC=0`. The checked text `verify/antt/src/Lib.antt` is byte-identical
  to `GpuBarrier.antt`. File: `verify/dual_kernel.txt`.
* **Extra mutants: 7 of 7 rejected.** New wrong oracle bodies `verify/mutants/v01`..`v07` (release one arrival
  late, keep the count on release, accept `b = 0`, compare with the unrounded CTA size, treat other kinds as
  bar.sync, treat Comp as a load, compute `released` in u32): six fail the returns-clause-exact goal with
  concrete counterexamples, v07 fails the u32 overflow obligation. Files: `verify/mutants/make_and_run.py`,
  `verify/mutants/results.json`, `verify/mutants/run.log`.
* **Native re-test: 4,697,906 cases, 0 mismatches**, every one of the 17 check results identical to the
  builder's (seeded), from an unmodified copy of `test_native.py` against the builder's `.so`; plus 29 values
  computed by hand from the PTX rules, 0 mismatches. Files: `verify/native/receipts/native_test.json`,
  `verify/native/run.log`, `verify/spot_check.py`, `verify/spot_check.txt`.
* **Audit: 16 of 16 theorem groups confirmed**, 0 refuted (no vacuous or contradictory hypotheses, wrong
  quantifier order or fixed-instance generality claims); a probe theory (`verify/probe/Probe.antt`, 230
  declarations admitted, `verify/probe/check.txt`) shows that `barrier_separation`'s hypothesis is satisfiable
  with `xc = false` and that the model releases with `xc = true` in a 3-thread instance. Every README number and
  sha256 matched a receipt.
* **Defects: 7** (2 should-fix, 5 notes) and **7 README fixes**; all are addressed below.

## Changes after review

`README_v1.md` is the README as reviewed; the verifier's line references (README.md:47, :52, :70, :78, :81,
:133-138, :176-177) point there. Its seven README fixes are covered by rows 1 (README.md:47 and :81 with the
theory comments at :176-177 and :289), 3 (:78), 4 (:70), 5 (:133-138), 6 (:52) and 2 (:176-177).

| # | Finding (severity) | What was done |
|---|---|---|
| 1 | Exit semantics (should-fix): the README and the theory called sm_70+ exit behaviour at bar.sync "not precisely documented", and Theorem 6 was read as covering "the default E = n" for an exiting thread, which documented sm_75 behaviour contradicts. | README fixed: new section "What NVIDIA documents about exited threads and barriers" (PTX ISA 8.3 and 9.5 `exit` and `bar`, CUDA guide 11.0 section I.6.2; evidence `receipts/v2/nvidia_docs_evidence.json`); `xc = false` presented as a deliberate conservative choice for counted barriers that differs from the documented default-barrier behaviour; Theorem 6's plain reading restricted (a live thread that never reaches the id again in the generation; counted barriers); the theory comments at `GpuBarrier.antt:175-177`, `:288-290` and `:1436-1439` declared superseded (frozen file). Lemmas added: `ep_exits_counted_releases` and `exit_counting_decides` (with `xc = true` the default barrier releases when the non-arriving participant has exited), `ep_release_iff`, `ep_release_iff_sched`, `ep_absent_participant_blocks`. |
| 2 | Prior art (should-fix): the OpenRattle Lean model's Barrier.lean and RaceCheck.lean were dismissed as "other parts of the suite". | README fixed: the prior-art section now describes `Barrier.lean`, `BarrierTests.lean` and `RaceCheck.lean` (phase-locked CTA barrier model, divergence and missing-barrier tests, race checker and its two proofs) and says what M4 adds; index `receipts/v2/prior_art_openrattle.json`. |
| 3 | "Dichotomy" overstated (note): no theorem said that every all-arrive schedule releases. | README fixed (progress row reworded: release reachable for one schedule, impossible when an uncounted participant never arrives). Lemmas added: `ep_all_arrive_releases` and `ep_release_iff` (episode model, every schedule, either `xc`), `c_release_iff_all_arrived` (Part C, every schedule) and `c_fair_schedule_releases` (Part C, every schedule giving each thread more than `len (p1 t)` events releases). |
| 4 | "bar.arrive never waits" is definitional (note). | README fixed (Theorem 2 row, model section and limits say it holds by the definition of `blocks`). Documented limit: no machine contains bar.arrive threads; adding them would need a new machine and is left open. |
| 5 | Native case counts mixed .so and simulator-only checks (note). | README fixed: 4,614,904 cases that call the `.so` and 83,002 simulator-only cases reported separately, per check; `named_barriers` explained. New script `extras/native-split/native_case_split.py` (reads the frozen receipt and script) and receipt `receipts/v2/native_case_split.json`; `test_native.py` was not changed. |
| 6 | 32-bit wording (note): only Lit, Add and Mul wrap. | README fixed (model section and limits). Documented limit: no 32-bit range invariant is proved; no theorem needs one. |
| 7 | Housekeeping hard links (note, no fix needed). | Kept the disclosure; added that the verifier's fresh rebuild reproduces the results and that the review added files only. |
| - | Trusted base, `.so` status, hypotheses in claims (review instructions). | New section "Trusted base, and what is proved versus tested" (native ℕ extension with item counts from both dual-kernel receipts; Rattle compiler, core contracts, backend, link, libc; the `.so` tested, not proved); every theorem row now carries its AnTT hypotheses (e.g. `E = n` and `xc = false` in 2b and 6, `RaceFree` and completion in 4 and 4b, the premise "E = 1 + number of earlier predicates" and the counter-level scope of Theorem 7, soundness only for `race_free_b`). |

The frozen files (`GpuBarrier.antt`, `barrier.rt`, `SpecLib.antt`, `Lib.antt`, `crate.json`, `runs/`, `mutants/`,
the original files in `receipts/`) are unchanged; their sha256 values above still hold
(`receipts/v2/frozen_sha256.txt`).

## Reproduce

```
cd /mnt/geth-vol1/cc-gpu-machine-model-20261227/m4-barrier
python3 ../tools/build_crate.py . runs/<new-dir>                                   # full build
../tools/antt_check.sh --fresh --dual "$PWD/antt" "$PWD/GpuBarrier.antt"           # dual kernel
MUT_TAG=_rN python3 mutants.py                                                      # 23 mutants (new antt dirs)
python3 -I test_native.py                                                           # native test
# review additions
cd extras/exit-release && ANTT_CACHE_DIR=$PWD/cache-<new> ../../../tools/gate.sh antt \
  /mnt/geth-vol1/dot-rattle-core-prep.ZVlEyG/source/rattle/build/cargo/release/antt check -j 1 src
../../../tools/gate.sh antt /mnt/geth-vol1/gram-upgrade.4WrPYF/corebuild/release/antt-core \
  --kernel both --allow-native-ext nat --hashes $PWD/cache-<new>
python3 -I simulate_statements.py ../../dev/sim_recheck.json                     # Python sanity check
cd ../exit-release-mutants && python3 -I make_and_run.py make && ../../../tools/gate.sh antt python3 -I make_and_run.py run
python3 -I reparse_logs.py
cd ../exit-release-refutations && ANTT_CACHE_DIR=$PWD/cache-<new> ../../../tools/gate.sh antt \
  /mnt/geth-vol1/dot-rattle-core-prep.ZVlEyG/source/rattle/build/cargo/release/antt check -j 1 src
cd .. && python3 -I docs-evidence/nvidia_docs_evidence.py ../dev/docs_recheck.json     # re-fetch and re-locate
python3 -I native-split/native_case_split.py ../dev/split_recheck.json                   # recompute the case split
python3 -I manifest.py                                                                   # frozen sha256 + manifest
```

The `receipts/v2` check receipts were produced by `extras/run_all_in_one_slot.sh`, which ran the review steps
above (fresh-cache check, antt-core `--kernel both`, the mutants, the refutation project) one after the other
inside a single gate slot (`tools/gate.sh antt bash extras/run_all_in_one_slot.sh`, slot open 05:13:01 to
05:13:30 UTC, `extras/run_all.log`), with the same binaries, arguments and cache directories; each receipt starts
with the exact command it ran. One slot was used instead of one gate call per step because the gate was yielding
up to 20 minutes per call to another project's job.
